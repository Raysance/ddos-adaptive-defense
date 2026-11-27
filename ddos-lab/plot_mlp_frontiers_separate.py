"""Separate the unchanged empirical frontiers by protocol, with one shared method palette."""
import argparse
import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import shutil

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(fig, stem):
    for extension in ('png', 'pdf', 'svg'):
        fig.savefig(stem.with_suffix('.' + extension), dpi=240, facecolor='white')
    path = stem.with_suffix('.svg')
    path.write_text('\n'.join(line.rstrip() for line in path.read_text().splitlines()) + '\n')
    plt.close(fig)


def panel(ax, protocol, rows):
    selected = [r for r in rows if r['protocol'] == protocol]
    x = 100 * np.array([float(r['fpr_budget']) for r in selected])
    mlp = 100 * np.array([float(r['mlp_recall']) for r in selected])
    rule = 100 * np.array([float(r['rule_recall']) for r in selected])
    assert np.all(np.diff(x) >= 0) and x[0] == 0 and x[-1] == 100
    ax.fill_between(x, mlp, rule, where=mlp >= rule, step='post', color='#00A982', alpha=.07, linewidth=0)
    ax.fill_between(x, mlp, rule, where=mlp < rule, step='post', color='#EF553B', alpha=.12, linewidth=0)
    line1, = ax.step(x, mlp, where='post', color='#00A982', lw=2.2, label='MLP', clip_on=False)
    line2, = ax.step(x, rule, where='post', color='#636EFA', lw=1.8, ls=(0, (4, 2.5)), label='Rate-only rule', clip_on=False)
    np.testing.assert_array_equal(line1.get_xdata(), x)
    np.testing.assert_array_equal(line1.get_ydata(), mlp)
    np.testing.assert_array_equal(line2.get_ydata(), rule)
    ax.set(xlim=(0, 100), ylim=(0, 100), xticks=[0, 25, 50, 75, 100], yticks=[0, 25, 50, 75, 100],
           xlabel='Allowed false positives (%)', ylabel='Attacks detected (%)')
    ax.set_title(protocol.upper(), fontsize=14, fontweight='bold', loc='left', pad=12, color='#263238')
    ax.grid(color='#E8EDF0', lw=.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=3, color='#8699A6', labelsize=9)
    sns.despine(ax=ax)
    for side in ('left', 'bottom'):
        ax.spines[side].set_color('#8699A6')
        ax.spines[side].set_linewidth(.8)
    ax.legend(loc='lower right', frameon=False, fontsize=10, handlelength=2.6)
    return dict(protocol=protocol, points=len(x), coordinates_unchanged=True,
                mlp_never_worse_on_this_test=bool(np.all(mlp >= rule)),
                rule_leads_at_budgets_pct=x[mlp < rule].tolist())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parent.parent
    source = root / 'artifacts/mlp/dual-frontier-v4-20261121/budget-comparison.csv'
    rows = list(csv.DictReader(source.open()))
    sns.set_theme(style='white', font='DejaVu Sans', font_scale=.9)
    plt.rcParams.update({'pdf.fonttype': 42, 'svg.fonttype': 'path'})
    fig, axes = plt.subplots(1, 3, figsize=(12.3, 4.3))
    fig.subplots_adjust(left=.06, right=.985, bottom=.19, top=.76, wspace=.27)
    fig.text(.06, .94, 'Detection trade-off', fontsize=17, fontweight='bold', color='#263238')
    fig.text(.06, .865, 'At the same false-positive budget, higher is better.', fontsize=10.5, color='#596B78')
    audits = [panel(ax, protocol, rows) for ax, protocol in zip(axes, ('http', 'syn', 'udp'))]
    fig.text(.06, .035, 'Same frozen test data; thresholds swept for both methods. UDP: rule leads below approximately 0.75% FPR.',
             color='#687C89', fontsize=8.5)
    save(fig, args.output / 'mlp-frontiers-separated')
    for protocol in ('http', 'syn', 'udp'):
        fig, ax = plt.subplots(figsize=(5.15, 4.2))
        fig.subplots_adjust(left=.15, right=.96, bottom=.23, top=.81)
        panel(ax, protocol, rows)
        fig.text(.15, .94, 'Same false-positive budget → higher is better', fontsize=9.4, color='#596B78')
        note = 'UDP: rule leads below approximately 0.75% FPR.' if protocol == 'udp' else 'Same frozen test data; thresholds swept for both methods.'
        fig.text(.15, .035, note, fontsize=8, color='#687C89')
        save(fig, args.output / f'mlp-{protocol}')
    shutil.copy2(source, args.output / 'budget-comparison.csv')
    assert sha(source) == sha(args.output / 'budget-comparison.csv')
    manifest = dict(source=str(source.relative_to(root)), source_sha256=sha(source),
                    layout='three separate protocol panels; two methods per panel',
                    palette={'MLP': '#00A982', 'rate_only_rule': '#636EFA'},
                    marker_removal='No 0.5-star or P95-circle markers; original operating points unchanged',
                    axes=[0, 100], no_smoothing=True, no_new_training=True, no_new_threshold_selection=True,
                    coordinate_audit=audits, script_sha256=sha(__file__),
                    packages={p: version(p) for p in ('numpy', 'matplotlib', 'seaborn')})
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (args.output / 'README.md').write_text(
        '# MLP 按协议拆分的检测权衡图\n\n'
        '合并版为三个独立坐标面板，每个只画两条线：绿色实线 MLP，紫色虚线单速率规则。'
        '另有 HTTP、SYN、UDP 三份独立 PNG/PDF/SVG，便于分别摆放。\n\n'
        '横轴表示允许的正常误报预算，纵轴为该预算内最高攻击识别率。读图时比较同一个横坐标，曲线越高越好。'
        '这是两种方法扫描阈值后的经验前沿，不是一个固定部署门槛下的结果。'
        '星号（MLP 0.5）和圆点（P95）仅从本图省略，实际门槛没有修改。\n\n'
        '直接复用原 budget-comparison.csv，每条曲线的所有坐标已逐项核验；坐标仍为 0–100%，'
        '没有平滑、缩放、调参或重新训练。浅绿填充表示 MLP 更高的区域，浅红表示规则更高的区域。'
        'UDP 极低误报预算下的交叉保留。不能外推为优于所有固定策略或全部组合规则。\n\n'
        '复现：在项目根目录运行 `uv run --python 3.13 --with numpy --with matplotlib --with seaborn '
        'python ddos-lab/plot_mlp_frontiers_separate.py --output artifacts/mlp/mlp-frontiers-reproduce`，输出目录须不存在。\n')
    shutil.copy2(__file__, args.output / Path(__file__).name)
    print(json.dumps(audits))


if __name__ == '__main__':
    main()
