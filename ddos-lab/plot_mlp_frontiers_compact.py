"""Compact poster layout of frozen MLP frontiers, with a common 5% FPR readout."""
import argparse
import csv
import json
from pathlib import Path
import shutil

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

from plot_mlp_frontiers_separate import panel, save, sha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parent.parent
    source = root / 'artifacts/mlp/dual-frontier-v4-20261121'
    curve_path = source / 'budget-comparison.csv'
    threshold_path = source / 'all-thresholds.csv'
    rows = list(csv.DictReader(curve_path.open()))
    thresholds = list(csv.DictReader(threshold_path.open()))
    sns.set_theme(style='white', font='DejaVu Sans', font_scale=.9)
    plt.rcParams.update({'pdf.fonttype': 42, 'svg.fonttype': 'path'})
    fig, axes = plt.subplots(1, 3, figsize=(14, 3.3), sharey=True)
    fig.subplots_adjust(left=.065, right=.985, bottom=.245, top=.745, wspace=.13)
    audits = []
    readouts = []
    for p, ax in zip(('http', 'syn', 'udp'), axes):
        audits.append(panel(ax, p, rows))
        ax.legend_.remove()
        ax.set(xlabel='', ylabel='')
        ax.set_title(p.upper(), fontsize=12, fontweight='bold', loc='left', pad=8)
        ax.tick_params(labelsize=9)
        values = {}
        for method in ('mlp', 'rule'):
            eligible = [r for r in thresholds if r['protocol'] == p and r['method'] == method
                        and float(r['normal_false_positive_rate']) <= .05]
            best = max(eligible, key=lambda r: (float(r['attack_recall']), -float(r['normal_false_positive_rate'])))
            recall = 100 * float(best['attack_recall'])
            assert abs(recall - 100 * int(best['tp']) / (int(best['tp']) + int(best['fn']))) < 1e-10
            assert int(best['fp']) / (int(best['fp']) + int(best['tn'])) <= .05
            values[method] = recall
            readouts.append(dict(protocol=p, method=method, fpr_budget=.05,
                                 recall=recall / 100,
                                 attained_fpr=float(best['normal_false_positive_rate']),
                                 tp=int(best['tp']), fp=int(best['fp']), fn=int(best['fn']), tn=int(best['tn'])))
        # Identical location and budget in every panel; no selected deployment threshold.
        ax.text(.49, .49, 'Recall at 5% FPR budget', transform=ax.transAxes,
                fontsize=9, color='#596B78')
        ax.plot([.49, .97], [.425, .425], transform=ax.transAxes, color='#E0E7EA', lw=.7)
        for x, method, color, label in ((.49, 'mlp', '#00A982', 'MLP'), (.77, 'rule', '#636EFA', 'Rule')):
            ax.text(x, .255, f'{values[method]:.1f}%', transform=ax.transAxes,
                    fontsize=18, fontweight='bold', color=color)
            ax.text(x, .12, label, transform=ax.transAxes, fontsize=9, color='#596B78')
    fig.text(.065, .925, 'Detection trade-off', fontsize=17, fontweight='bold', color='#263238')
    fig.text(.065, .835, 'Same false-positive budget · Higher recall is better', fontsize=10, color='#596B78')
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper right', bbox_to_anchor=(.99, .99), ncol=2,
               frameon=False, fontsize=10.5, handlelength=2.8, columnspacing=2)
    fig.text(.017, .495, 'Attacks detected (%)', rotation=90, va='center', fontsize=10.5, color='#263238')
    fig.text(.525, .105, 'Allowed false positives (%)', ha='center', fontsize=10.5, color='#263238')
    fig.text(.065, .018, 'Frozen test data; thresholds swept for both methods. Deployment thresholds unchanged. UDP rule leads below ~0.75% FPR.',
             fontsize=8.2, color='#687C89')
    save(fig, out / 'mlp-frontiers-compact')
    with (out / 'readouts.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(readouts[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(readouts)
    for p in (curve_path, threshold_path):
        shutil.copy2(p, out / p.name)
        assert sha(p) == sha(out / p.name)
    manifest = dict(source_sha256={p.name: sha(p) for p in (curve_path, threshold_path)},
                    previous_layout_inches=[12.3, 4.3], current_layout_inches=[14, 3.3],
                    axes=[0, 100], coordinate_audit=audits,
                    readout='Maximum observed recall at FPR <= 5%, separately for each method; descriptive only',
                    readouts=readouts, no_new_training=True, no_new_threshold_selection=True,
                    script_sha256=sha(__file__),
                    outputs={ext: sha(out / f'mlp-frontiers-compact.{ext}') for ext in ('png', 'pdf', 'svg')})
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (out / 'README.md').write_text(
        '# MLP 紧凑版候选\n\n'
        '三协议仍分开；坐标均为 0–100%，全部原曲线逐项核验。缩短图高，合并图例与轴标题。'
        '右下角显示统一 5% 误报预算内的最高识别率，直接从原 all-thresholds.csv 的整数混淆计数计算，'
        '不使用插值，也未调整实际部署阈值。三协议和两种方法使用相同口径。\n\n'
        '未修改模型、流量或测试集；UDP 极低误报区间规则领先的说明保留。旧图保留。'
        '本目录为版式候选，不覆盖已归档的四图集合。\n\n'
        '复现：`uv run --python 3.13 --with numpy --with matplotlib --with seaborn '
        'python ddos-lab/plot_mlp_frontiers_compact.py --output artifacts/mlp/mlp-compact-reproduce`\n')
    shutil.copy2(__file__, out / Path(__file__).name)
    print(json.dumps(readouts, indent=2))


if __name__ == '__main__':
    main()
