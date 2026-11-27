"""Frozen detection frontiers with compact inset curves of signed recall difference."""
import argparse
import csv
import json
from pathlib import Path
import shutil

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

from plot_mlp_frontiers_separate import panel, save, sha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parent.parent
    source = root / 'artifacts/mlp/dual-frontier-v4-20261121/budget-comparison.csv'
    rows = list(csv.DictReader(source.open()))
    sns.set_theme(style='white', font='DejaVu Sans', font_scale=.9)
    plt.rcParams.update({'pdf.fonttype': 42, 'svg.fonttype': 'path'})
    fig, axes = plt.subplots(1, 3, figsize=(12.3, 3.2), sharey=True)
    fig.subplots_adjust(left=.065, right=.985, bottom=.245, top=.765, wspace=.14)
    audits, differences = [], []
    for p, ax in zip(('http', 'syn', 'udp'), axes):
        audits.append(panel(ax, p, rows))
        ax.legend_.remove()
        ax.set(xlabel='', ylabel='')
        ax.set_title(p.upper(), loc='left', fontsize=12, fontweight='bold', pad=8)
        ax.grid(False, axis='x')
        chosen = [r for r in rows if r['protocol'] == p]
        x = np.array([float(r['fpr_budget']) * 100 for r in chosen])
        gain = np.array([(float(r['mlp_recall']) - float(r['rule_recall'])) * 100 for r in chosen])
        # Identical axes in all three insets. The negative UDP interval remains visible.
        inset = ax.inset_axes([.47, .15, .48, .36])
        inset.set_facecolor('white')
        inset.step(x, gain, where='post', color='#009B78', lw=1.15)
        inset.fill_between(x, 0, gain, where=gain >= 0, step='post', color='#00A982', alpha=.13, linewidth=0)
        inset.fill_between(x, 0, gain, where=gain < 0, step='post', color='#D96B57', alpha=.35, linewidth=0)
        inset.axhline(0, color='#A4AFB5', lw=.55)
        inset.set(xlim=(0, 100), ylim=(-10, 60), xticks=[0, 50, 100], yticks=[0, 50])
        inset.set_title('Recall gain (pp)', loc='left', fontsize=8.5, color='#536670', pad=4)
        inset.tick_params(labelsize=6.7, length=2, pad=2, color='#A4AFB5')
        inset.grid(False)
        sns.despine(ax=inset)
        for side in ('left', 'bottom'):
            inset.spines[side].set_color('#B5C0C6')
            inset.spines[side].set_linewidth(.55)
        inset.spines['left'].set_bounds(0, 50)
        inset.spines['bottom'].set_bounds(0, 100)
        np.testing.assert_array_equal(inset.lines[0].get_xdata(), x)
        np.testing.assert_array_equal(inset.lines[0].get_ydata(), gain)
        differences.extend(dict(protocol=p, fpr_budget_pct=float(a), recall_gain_pp=float(b)) for a, b in zip(x, gain))
    fig.text(.065, .94, 'Detection trade-off', fontsize=17, fontweight='bold', color='#263238')
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper right', bbox_to_anchor=(.99, 1.01), ncol=2,
               frameon=False, fontsize=10, handlelength=2.6, columnspacing=2)
    fig.text(.017, .51, 'Attacks detected (%)', rotation=90, va='center', fontsize=10.5, color='#263238')
    fig.text(.525, .105, 'Allowed false positives (%)', ha='center', fontsize=10.5, color='#263238')
    fig.text(.065, .018, 'Insets: MLP − rule at the same FPR budget. Frozen test data; threshold sweeps. UDP rule leads below ~0.75% FPR.',
             fontsize=8.1, color='#687C89')
    save(fig, out / 'mlp-frontiers-inset')
    with (out / 'recall-difference.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(differences[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(differences)
    shutil.copy2(source, out / source.name)
    assert sha(source) == sha(out / source.name)
    manifest = dict(source=str(source.relative_to(root)), source_sha256=sha(source),
                    original_size_inches=[12.3, 4.3], current_size_inches=[12.3, 3.2],
                    main_axes=[0, 100], inset_x_axes=[0, 100], inset_y_axes=[-10, 60],
                    inset_definition='100 * (MLP recall - rule recall), in percentage points, at the same FPR budget',
                    coordinate_audit=audits, difference_rows=len(differences),
                    data_or_models_changed=False, no_new_threshold_selection=True,
                    script_sha256=sha(__file__),
                    outputs={ext: sha(out / f'mlp-frontiers-inset.{ext}') for ext in ('png', 'pdf', 'svg')})
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (out / 'README.md').write_text(
        '# MLP 紧凑内嵌曲线版（待审核）\n\n'
        '移除大号数值块。图宽不变、图高由 4.3 降至 3.2 英寸，图例和轴标题共用。'
        '每个主图右下的小图为相同误报预算下 MLP 识别率减去规则识别率，单位为百分点。'
        '三个小图共用 x=0–100%、y=−10–60 pp，无局部放大，不选择单个有利预算。'
        '小图是原两条曲线的差值，不是新增实验或独立证据。\n\n'
        '主图完整曲线和 0–100% 坐标不变；UDP 负差值未裁掉，正文也保留极低误报下规则领先的说明。'
        '旧图及被否决的数值块候选留档；当前目录仅改展示，未改数据、网络或部署门槛。\n\n'
        '复现：`uv run --python 3.13 --with numpy --with matplotlib --with seaborn '
        'python ddos-lab/plot_mlp_frontiers_inset.py --output artifacts/mlp/mlp-inset-reproduce`\n')
    shutil.copy2(__file__, out / Path(__file__).name)
    print(json.dumps(dict(panels=3, original_points_unchanged=True, difference_points=len(differences))))


if __name__ == '__main__':
    main()
