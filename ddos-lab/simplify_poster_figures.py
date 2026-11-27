"""Promote the frozen MLP frontier and show an explicit middle-quota Q-policy slice."""
import argparse
import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import shutil

import cairosvg
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch, Rectangle
import numpy as np
import seaborn as sns

from q_policy_v4 import assert_policy


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mlp-output', type=Path, required=True)
    p.add_argument('--q-output', type=Path, required=True)
    a = p.parse_args()
    root = Path(__file__).resolve().parent.parent
    mlp_source = root / 'artifacts/mlp/mlp-figure-compact-20261127'
    q_source = root / 'artifacts/qlearning/q-final-20261123'
    source_spec = json.loads((q_source / 'selection.json').read_text())
    for out in (a.mlp_output, a.q_output):
        out.mkdir(parents=True, exist_ok=False)

    # Copy the already-approved six-curve figure verbatim; no refitting or new thresholds.
    for extension in ('svg', 'pdf'):
        source = mlp_source / f'combined-frontier.{extension}'
        destination = a.mlp_output / f'mlp-frontier.{extension}'
        shutil.copy2(source, destination)
        assert sha(source) == sha(destination)
    cairosvg.svg2png(url=str(a.mlp_output / 'mlp-frontier.svg'),
                    write_to=str(a.mlp_output / 'mlp-frontier.png'), output_width=3600)
    write_json(a.mlp_output / 'manifest.json', dict(
        source=str(mlp_source.relative_to(root)), layout='one full-range six-curve frontier; no confusion flows',
        source_sha256={f'combined-frontier.{ext}': sha(mlp_source / f'combined-frontier.{ext}') for ext in ('svg', 'pdf')},
        source_manifest_sha256=sha(mlp_source / 'manifest.json'),
        source_figure_copied_verbatim=True, new_training=False, data_changed=False,
        threshold_changed=False, comparator='protocol-specific single-rate rule; not all fixed policies',
        caveat='UDP rule leads below approximately 0.75% false-positive budget.'))
    (a.mlp_output / 'README.md').write_text(
        '# MLP 单图版\n\n直接沿用已核验的六条完整阈值前沿，去掉三个混淆计数流向图。'
        'SVG/PDF 与上一版独立曲线逐字节一致，PNG 仅作导出。坐标均为 0–100%，无缩放、平滑或阈值重选。\n\n'
        '实线为 MLP，虚线为对应协议的单速率规则；星形为 MLP 原门槛 0.5，圆点为正常训练 P95 门槛。'
        '这是同一误报预算下的最高识别率前沿，不能写成 MLP 在所有阈值或所有固定策略下都更好。'
        'UDP 在约 0.75% 以下误报预算时有规则占优的区间，图中保留提示。\n\n'
        '[原数据与核验记录](../mlp-figure-compact-20261127/README.md)\n')

    sns.set_theme(style='white', font='DejaVu Sans', font_scale=.95)
    plt.rcParams.update({'svg.fonttype': 'path', 'pdf.fonttype': 42, 'hatch.linewidth': .55})
    colors = ['#D7E7F3', '#76A8CC', '#E6A251']
    cmap = ListedColormap(colors)
    norm = BoundaryNorm([-.5, .5, 1.5, 2.5], cmap.N)
    risk_edges, load_edges = np.array([0, .25, .5, .75, 1]), np.array([0, .3, .6, .9, 1])
    names = ('Loose', 'Moderate', 'Strict')
    fig, axes = plt.subplots(1, 3, figsize=(11.8, 4.25), sharex=True, sharey=True)
    fig.subplots_adjust(left=.07, right=.985, bottom=.23, top=.73, wspace=.18)
    fig.text(.07, .95, 'Q policy · three quota tiers', fontsize=18, fontweight='bold', color='#263238')
    fig.text(.07, .865, 'Previous quota fixed at Moderate', fontsize=11, color='#596B78')
    rows, audit = [], {}
    for protocol, ax in zip(('http', 'syn', 'udp'), axes):
        policy_path, visits_path = q_source / protocol / 'policy.npy', q_source / protocol / 'visits.npy'
        assert sha(policy_path) == source_spec['protocols'][protocol]['policy_sha256']
        deployed = np.load(policy_path, allow_pickle=False)
        assert_policy(deployed)
        full_policy = deployed.reshape(4, 4, 3)
        full_visits = np.load(visits_path, allow_pickle=False).sum(axis=1).reshape(4, 4, 3)
        values, visited = full_policy[:, :, 1], full_visits[:, :, 1] > 0
        # Coordinates are the actual, unequal pressure-bin widths; risk increases upwards.
        mesh = ax.pcolormesh(load_edges, risk_edges, values, cmap=cmap, norm=norm,
                             shading='flat', edgecolors='face', linewidth=0, rasterized=False)
        np.testing.assert_array_equal(np.asarray(mesh.get_array()).reshape(4, 4), values)
        for risk in range(4):
            for load in range(4):
                if not visited[risk, load]:
                    ax.add_patch(Rectangle((load_edges[load], risk_edges[risk]),
                        load_edges[load+1]-load_edges[load], risk_edges[risk+1]-risk_edges[risk],
                        facecolor='none', edgecolor='#536B7B', linewidth=0, hatch='///'))
                action = int(values[risk, load])
                rows.append(dict(protocol=protocol, previous_action=1, previous_tier='Moderate',
                                 risk_low=risk_edges[risk], risk_high=risk_edges[risk+1],
                                 pressure_low=load_edges[load], pressure_high=load_edges[load+1],
                                 state_index=risk*12+load*3+1, action=action, tier=names[action],
                                 quota=source_spec['calibration'][protocol]['limits'][action],
                                 training_visits=int(full_visits[risk, load, 1])))
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, .5, 1], yticks=[0, .5, 1],
               xticklabels=['0', '0.5', '1'], yticklabels=['0', '0.5', '1'], xlabel='Queue pressure')
        ax.set_title(protocol.upper(), loc='left', pad=10, fontsize=13, fontweight='bold')
        ax.tick_params(axis='both', length=0, labelsize=9, pad=5)
        ax.spines[['top', 'right']].set_visible(False)
        for side in ('left', 'bottom'):
            ax.spines[side].set_color('#A9B7C1')
            ax.spines[side].set_linewidth(.7)
        audit[protocol] = dict(policy_sha256=sha(policy_path), visits_sha256=sha(visits_path),
                               displayed_states=16, visited_states=int(visited.sum()),
                               values=values.tolist(), exact_previous_action_slice=True)
    axes[0].set_ylabel('MLP risk score')
    handles = [Patch(facecolor=color, edgecolor='none', label=name) for color, name in zip(colors, names)]
    handles.append(Patch(facecolor='white', edgecolor='#536B7B', hatch='///', linewidth=0,
                         label='Unvisited in training'))
    fig.legend(handles=handles, loc='lower left', bbox_to_anchor=(.065, .045), ncol=4,
               frameon=False, fontsize=10, handlelength=1.6, columnspacing=2.2)
    fig.text(.07, .018, 'Deployed actions include explicit monotonicity constraints; this is one policy slice, not the full Q table.',
             color='#687C89', fontsize=8)
    for extension in ('svg', 'pdf', 'png'):
        fig.savefig(a.q_output / f'q-policy-simple.{extension}', dpi=260, facecolor='white')
    svg_path = a.q_output / 'q-policy-simple.svg'
    svg_path.write_text('\n'.join(line.rstrip() for line in svg_path.read_text().splitlines()) + '\n')
    plt.close(fig)
    with (a.q_output / 'displayed-states.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    write_json(a.q_output / 'manifest.json', dict(
        source=str(q_source.relative_to(root)), selection_sha256=sha(q_source / 'selection.json'),
        previous_action=1, previous_tier='Moderate', selection_reason='neutral middle tier; common initialization',
        full_states_per_protocol=48, shown_states_per_protocol=16, no_averaging=True,
        policy_changed=False, new_training=False, constraints_are_imposed=True,
        unvisited_states_hatched=True, source_hashes_and_slice_checks=audit,
        packages={name: version(name) for name in ('numpy', 'matplotlib', 'seaborn', 'CairoSVG')},
        script_sha256=sha(__file__)))
    (a.q_output / 'README.md').write_text(
        '# Q 策略简化展示\n\n三个面板分别对应 HTTP、SYN、UDP。横轴是实际的归一化队列压力，纵轴是 MLP 风险分数，'
        '颜色仅表示宽松、适中、严格。去掉逐格数字和内部网格线，以连续色块呈现决策区域。\n\n'
        '**所有面板均固定上一档为适中（索引 1）**，采用中间档以降低阅读成本，不是根据最好看的结果挑选。'
        '每协议精确展示 48 个状态中的 16 个，没有把三个上一档平均、合并或重新训练。另两档仍在原九宫格中。'
        '压力分箱宽度不相等，图使用实际边界 0/0.3/0.6/0.9/1，风险边界为 0/0.25/0.5/0.75/1。\n\n'
        '斜线表示该状态在训练中未访问，输出受到先验和显式单调约束影响；不能把规则方向解释为全部由学习自行发现。'
        '图用于解释部署选档，防御收益由原请求流向与配对对照图证明。完整数据在 displayed-states.csv，'
        '每格状态索引、实际额度和训练访问次数均可核查。\n\n'
        '[完整九宫格](../q-final-20261123/figures/action-tables.pdf) · '
        '[实际收益图（保持原样）](../q-flows-20261127/q-flow-comparison.pdf)\n')
    for out in (a.mlp_output, a.q_output):
        shutil.copy2(__file__, out / Path(__file__).name)
    print(json.dumps(dict(mlp='original frontier copied exactly', q='48 displayed cells verified against frozen policy',
                         coverage={p: v['visited_states'] for p, v in audit.items()})))


if __name__ == '__main__':
    main()
