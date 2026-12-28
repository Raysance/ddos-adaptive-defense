"""Three-group presentation of frozen results; select rules on validation, never test."""
import argparse
import hashlib
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('models')
    parser.add_argument('--font')
    args = parser.parse_args()
    root = Path(args.models) / 'rule-comparison'
    source = root / 'results.json'
    records = json.loads(source.read_text())['results']
    if args.font:
        font_manager.fontManager.addfont(args.font)
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=args.font).get_name()
    plt.rcParams.update({'axes.unicode_minus': False, 'font.size': 11,
                         'axes.spines.top': False, 'axes.spines.right': False})
    def validation_score(r):
        return ((r['validation_recall'] + 1 - r['validation_fpr']) / 2,
                -r['validation_fpr'], r['method'])
    selected = []
    names = ['单阈值', '简单组合规则', 'MLP']
    fig, axes = plt.subplots(2, 3, figsize=(13, 7))
    for col, protocol in enumerate(('http', 'syn', 'udp')):
        candidates = [r for r in records if r['protocol'] == protocol and
                      r['objective'] == 'validation_balanced_accuracy']
        scalars = [r for r in candidates if r['method'].endswith(('_high', '_low'))]
        combinations = [r for r in candidates if r['method'] == 'depth2_rules' or
                        r['method'].startswith(('AND(', 'OR('))]
        mlp = next(r for r in records if r['protocol'] == protocol and
                   r['method'] == 'mlp' and r['objective'] == 'original_fixed_0.5')
        chosen = [max(scalars, key=validation_score), max(combinations, key=validation_score), mlp]
        selected.extend(dict(r, display_group=name) for r, name in zip(chosen, names))
        for row, (metric, title) in enumerate((('attack_recall', '攻击识别率 ↑'),
                                              ('normal_false_positive_rate', '正常误报率 ↓'))):
            ax = axes[row, col]
            bars = ax.bar(names, [r[metric] for r in chosen], color=['#91a4b8', '#df9b54', '#3278ba'], width=.62)
            for bar, record in zip(bars, chosen):
                ax.text(bar.get_x()+bar.get_width()/2, record[metric]+.025,
                        f'{record[metric]:.2%}', ha='center', va='bottom', fontsize=11)
            ax.set_ylim(0, 1.15)
            ax.set_yticks([0, .25, .5, .75, 1])
            ax.yaxis.set_major_formatter(PercentFormatter(1))
            ax.set_axisbelow(True)
            ax.grid(axis='y', alpha=.18)
            ax.set_title(f'{protocol.upper()} · {title}', pad=12)
    fig.suptitle('相同输入下，MLP 与简单规则的取舍', fontsize=20, x=.055, ha='left', y=.98)
    fig.text(.055, .915, '规则按验证集表现选出，MLP 保持原阈值 0.5；两项测试指标同时展示，不能只比较其中一项。', fontsize=10, color='#4b5b6b')
    fig.text(.055, .025, '本地合成流量的短回合留出测试；全部候选与阈值见 results.json。相邻窗口相关，结果不能代表公网泛化。', fontsize=9, color='#4b5b6b')
    fig.tight_layout(rect=(0, .06, 1, .89), h_pad=2.5)
    fig.savefig(root / 'poster-comparison.png', dpi=180, facecolor='white')
    plt.close(fig)
    (root / 'poster-comparison.json').write_text(json.dumps({
        'selection': 'Best validation balanced accuracy within scalar and combination groups; ties prefer lower validation FPR. No test-based method selection.',
        'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'records': selected}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
