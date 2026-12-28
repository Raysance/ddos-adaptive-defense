"""Describe the complete scalar-rule tradeoff against a frozen MLP operating point."""
import argparse
import csv
import hashlib
import json
import math
from itertools import groupby
from pathlib import Path

from mlp.naive_rules import RULE_FEATURES

QUANTILES = (.99, .95, .90, .80, .70, .60, .50, .25, 0.)


def point(threshold, tp, fp, positives, negatives):
    return dict(threshold=threshold, tp=tp, fp=fp, fn=positives-tp, tn=negatives-fp,
                attack_recall=tp/positives, normal_false_positive_rate=fp/negatives)


def threshold_curve(values, labels):
    """All distinct predictions for x > threshold, including both endpoints."""
    if len(values) != len(labels) or not values:
        raise ValueError('Expected equally sized nonempty values and labels')
    if any(not math.isfinite(x) or x < 0 for x in values) or set(labels) != {0, 1}:
        raise ValueError('Expected nonnegative finite rates and both binary classes')
    positives, negatives = sum(labels), len(labels)-sum(labels)
    tp, fp = positives, negatives
    curve = [point(-1., tp, fp, positives, negatives)]
    for threshold, group in groupby(sorted(zip(values, labels)), key=lambda pair: pair[0]):
        for _, label in group:
            tp -= label
            fp -= 1-label
        curve.append(point(threshold, tp, fp, positives, negatives))
    return curve


def compare_frontier(curve, mlp):
    tn, fp = mlp['confusion_matrix'][0]
    fn, tp = mlp['confusion_matrix'][1]
    return {
        'mlp': dict(tp=tp, fp=fp, tn=tn, fn=fn, attack_recall=tp/(tp+fn),
                    normal_false_positive_rate=fp/(fp+tn)),
        'max_rule_recall_at_no_higher_fpr': max((r for r in curve if r['fp'] <= fp),
                                              key=lambda r: (r['tp'], -r['fp'])),
        'min_rule_fpr_at_no_lower_recall': min((r for r in curve if r['tp'] >= tp),
                                             key=lambda r: (r['fp'], -r['tp'])),
        'rule_thresholds_strictly_dominating_mlp': sum(
            r['tp'] >= tp and r['fp'] <= fp and (r['tp'] > tp or r['fp'] < fp) for r in curve),
    }


def pareto_points(curve):
    """Keep nondominated (FP minimized, TP maximized) deterministic rule points."""
    frontier, best_tp = [], -1
    for r in sorted(curve, key=lambda r: (r['fp'], -r['tp'])):
        if r['tp'] > best_tp:
            frontier.append(r)
            best_tp = r['tp']
    return frontier


def plot_curves(output, protocols, font=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.ticker import PercentFormatter
    if font:
        font_manager.fontManager.addfont(font)
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=font).get_name()
    plt.rcParams.update({'axes.unicode_minus': False, 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False})
    chinese = bool(font)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.9))
    for ax, (protocol, result) in zip(axes, protocols.items()):
        curve = result['pareto_frontier']
        # At each false-positive budget, show the best attainable rule recall.
        ax.step([r['normal_false_positive_rate'] for r in curve] + [1.],
                [r['attack_recall'] for r in curve] + [curve[-1]['attack_recall']], where='post',
                color='#d78a32', linewidth=2, label='单阈值规则的帕累托前沿' if chinese else 'Rule Pareto frontier')
        p95 = next(r for r in result['quantile_points'] if r['quantile'] == .95)
        ax.scatter(p95['normal_false_positive_rate'], p95['attack_recall'], s=65, color='#d78a32',
                   edgecolors='white', zorder=4, label='原 P95 规则' if chinese else 'Original P95 rule')
        mlp = result['frontier']['mlp']
        ax.scatter(mlp['normal_false_positive_rate'], mlp['attack_recall'], marker='*', s=210,
                   color='#2676b5', edgecolors='white', zorder=5,
                   label='MLP（固定 0.5）' if chinese else 'MLP: fixed 0.5')
        ax.set(title=protocol.upper(), xlim=(-.02, 1.02), ylim=(-.02, 1.04),
               xlabel='正常误报率（越低越好）' if chinese else 'False-positive rate (lower is better)',
               ylabel='攻击识别率（越高越好）' if chinese else 'Attack recall (higher is better)')
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(alpha=.15)
        ax.legend(loc='lower right', fontsize=8)
    fig.suptitle('MLP 固定点与单阈值规则前沿' if chinese else 'Fixed MLP versus the scalar-rule frontier',
                 fontsize=18, x=.06, ha='left', y=.99)
    fig.text(.06, .035, '橙线：各误报预算内规则的最高识别率；蓝星：MLP 固定 0.5。越靠左上越好。仅描述当前测试集。'
             if chinese else 'Orange: best rule recall within each false-positive budget. Blue: fixed MLP at 0.5. Descriptive test analysis only.',
             fontsize=9, color='#526071')
    fig.tight_layout(rect=(0, .08, 1, .93), w_pad=2)
    fig.savefig(output / 'threshold-tradeoff.png', dpi=180, facecolor='white')
    fig.savefig(output / 'threshold-tradeoff.pdf', facecolor='white')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset')
    parser.add_argument('--reference', required=True, help='Verified frozen P95/MLP results.json')
    parser.add_argument('--output', required=True)
    parser.add_argument('--font')
    args = parser.parse_args()
    data, reference, output = Path(args.dataset), Path(args.reference), Path(args.output)
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    frozen = json.loads(reference.read_text())
    if sha(data / 'features.csv') != frozen['input_sha256']['features.csv']:
        raise ValueError('Dataset differs from frozen MLP reference')
    with (data / 'features.csv').open() as source:
        rows = list(csv.DictReader(source))
    protocols = {}
    for protocol, (feature, unit) in RULE_FEATURES.items():
        training = sorted(float(r[feature]) for r in rows
                          if r['protocol'] == protocol and r['split'] == 'train' and r['label'] == '0')
        test = [r for r in rows if r['protocol'] == protocol and r['split'] == 'test']
        values, labels = [float(r[feature]) for r in test], [int(r['label']) for r in test]
        curve = threshold_curve(values, labels)
        positive, negative = sum(labels), len(labels)-sum(labels)
        mlp = next(r for r in frozen['results'] if r['protocol'] == protocol and r['method'] == 'mlp')
        if mlp['attack'] != positive or mlp['normal'] != negative:
            raise ValueError('Frozen MLP class counts differ')
        quantile_points = []
        for q in QUANTILES:
            threshold = training[max(0, math.ceil(q*len(training))-1)]
            predicted = [x > threshold for x in values]
            tp = sum(pred and label == 1 for pred, label in zip(predicted, labels))
            fp = sum(pred and label == 0 for pred, label in zip(predicted, labels))
            quantile_points.append(dict(point(threshold, tp, fp, positive, negative), quantile=q))
        protocols[protocol] = dict(feature=feature, unit=unit, quantile_points=quantile_points,
                                   curve=curve, pareto_frontier=pareto_points(curve),
                                   frontier=compare_frontier(curve, mlp))
    output.mkdir(parents=True, exist_ok=False)
    with (output / 'all-thresholds.csv').open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=['protocol', 'feature'] + list(curve[0]), lineterminator='\n')
        writer.writeheader()
        for protocol, result in protocols.items():
            writer.writerows(dict(r, protocol=protocol, feature=result['feature']) for r in result['curve'])
    summaries = {p: {k: v for k, v in result.items() if k != 'curve'} for p, result in protocols.items()}
    notes = [
        'Fixed rule features and quantiles; no generator, data, MLP or deployed threshold changes.',
        'Quantile examples use only normal training rows. Validation is not used.',
        'Full empirical curves enumerate every distinct test prediction of x > threshold, including all-positive/all-negative endpoints.',
        'Pareto points minimize FP and maximize TP; plotted steps show best rule recall within each FP budget, without randomized threshold mixing.',
        'Matched-recall/FPR points are descriptive test-set frontier bounds, NOT validation-selected deployment settings.',
        'Comparisons apply only to these scalar rules and this test set, not tuned multifeature rules or future traffic.',
        'Finite correlated windows and few independent episodes limit generalization; no significance claim.',
    ]
    payload = dict(protocols=summaries, notes=notes, quantiles=list(QUANTILES),
                   reference_sha256=sha(reference), input_sha256=frozen['input_sha256'],
                   curve_sha256=sha(output / 'all-thresholds.csv'),
                   source_sha256={Path(__file__).name: sha(Path(__file__))})
    (output / 'results.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n')
    lines = ['# 单阈值从宽松到严格的完整比较', '',
             '原 v4 数据与 MLP 不变；HTTP 看请求速率，SYN 看 SYN 速率，UDP 看 IP 字节速率。均为严格超过阈值判攻击，降低阈值会更严格。',
             '示例阈值由正常训练窗口的固定分位数确定。完整曲线另覆盖测试集每个不同取值对应的分类结果，含全放行和全判攻击端点。', '',
             '## 逐档收紧', '', '| 协议 | 正常训练分位 | 阈值 | 攻击识别率 | 正常误报率 |', '|---|---|---:|---:|---:|']
    for protocol, result in protocols.items():
        for r in result['quantile_points']:
            lines.append(f'| {protocol.upper()} | P{r["quantile"]*100:g} | {r["threshold"]:g} {result["unit"]} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} |')
        m = result['frontier']['mlp']
        lines.append(f'| {protocol.upper()} | 原 MLP | 风险 ≥0.5 | {m["attack_recall"]:.2%} | {m["normal_false_positive_rate"]:.2%} |')
    lines += ['', '## 完整曲线与 MLP 固定操作点', '',
              '达到至少 MLP 识别率时，单阈值规则能取得的最低误报率如下。离散样本可能使规则识别率略高于 MLP。', '',
              '| 协议 | MLP 识别率 | 规则识别率 | 规则最低误报率 | MLP 误报率 |', '|---|---:|---:|---:|---:|']
    for protocol, result in protocols.items():
        f = result['frontier']; m = f['mlp']; r = f['min_rule_fpr_at_no_lower_recall']
        lines.append(f'| {protocol.upper()} | {m["attack_recall"]:.2%} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} | {m["normal_false_positive_rate"]:.2%} |')
    lines += ['', '| 协议 | 误报不高于 MLP 时，规则最高识别率 | MLP 识别率 | 两项同时优于 MLP 的规则阈值数 |', '|---|---:|---:|---:|']
    for protocol, result in protocols.items():
        f = result['frontier']
        lines.append(f'| {protocol.upper()} | {f["max_rule_recall_at_no_higher_fpr"]["attack_recall"]:.2%} | {f["mlp"]["attack_recall"]:.2%} | {f["rule_thresholds_strictly_dominating_mlp"]} |')
    lines += ['', '以上匹配点是在测试曲线上计算的描述性边界，不是用验证集选出的部署阈值；本次不替换 P95 默认配置。',
              '结论只针对这三个指定单指标规则与当前测试集，不代表战胜调优组合规则，也不代表对新流量的保证。',
              'all-thresholds.csv 保留全部阈值与混淆计数；results.json 保留固定档位、帕累托点与输入校验值。橙色阶梯表示各误报预算内最高的规则识别率，不插值生成新分类器。蓝星始终是原 MLP 的 0.5 操作点，没有扫描 MLP 阈值。', '',
              '![完整阈值曲线](threshold-tradeoff.png)', '']
    (output / 'report.md').write_text('\n'.join(lines))
    plot_curves(output, protocols, args.font)
    print(json.dumps({p: r['frontier'] for p, r in protocols.items()}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
