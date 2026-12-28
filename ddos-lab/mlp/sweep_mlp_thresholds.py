"""Compare complete rule and frozen-MLP score frontiers without retraining."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from mlp.naive_rules import RULE_FEATURES
from mlp.sweep_rule_thresholds import threshold_curve, pareto_points, point


def risk_curve(scores, labels):
    if any(not 0 <= score <= 1 for score in scores):
        raise ValueError('MLP scores must be within [0, 1]')
    # Convert x > t into score >= nextafter(t, +inf), preserving tied scores.
    curve = threshold_curve(scores, labels)
    return [dict(r, threshold=0. if i == 0 else math.nextafter(r['threshold'], math.inf))
            for i, r in enumerate(curve)]


def row_key(row):
    return row['protocol'], row['episode'], row['ip'], float(row['window_end'])


def align_predictions(test, predictions):
    lookup = {}
    for row in predictions:
        key = row_key(row)
        if key in lookup:
            raise ValueError('Duplicate frozen prediction')
        lookup[key] = row
    if len({row_key(r) for r in test}) != len(test) or set(lookup) != {row_key(r) for r in test}:
        raise ValueError('Frozen predictions do not match the test sample IDs')
    scores = []
    for row in test:
        pred = lookup[row_key(row)]
        score = float(pred['risk'])
        if int(pred['label']) != int(row['label']) or int(pred['prediction']) != int(score >= .5):
            raise ValueError('Frozen labels or 0.5 predictions do not match')
        scores.append(score)
    return scores


def envelope(frontier, negatives):
    result, index = [], 0
    for budget in range(negatives+1):
        while index+1 < len(frontier) and frontier[index+1]['fp'] <= budget:
            index += 1
        result.append(frontier[index]['tp'])
    return result


def compare_envelopes(rule, mlp, positives, negatives):
    rule_tp, mlp_tp = envelope(rule, negatives), envelope(mlp, negatives)
    budgets, intervals = [], []
    for fp, (r, m) in enumerate(zip(rule_tp, mlp_tp)):
        status = 'mlp_better' if m > r else 'rule_better' if r > m else 'equal'
        budgets.append(dict(fp_budget=fp, fpr_budget=fp/negatives,
                            rule_tp=r, mlp_tp=m, rule_recall=r/positives, mlp_recall=m/positives,
                            outcome=status))
        if not intervals or intervals[-1]['outcome'] != status:
            intervals.append(dict(outcome=status, start_fp_budget=fp, end_fp_budget=fp,
                                  fpr_from_inclusive=fp/negatives))
        intervals[-1]['end_fp_budget'] = fp
        intervals[-1]['fpr_to_exclusive'] = min((fp+1)/negatives, 1.)
        intervals[-1]['includes_one'] = fp == negatives
    return budgets, intervals


def plot(output, protocols, font=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.ticker import PercentFormatter
    chinese = bool(font)
    if font:
        font_manager.fontManager.addfont(font)
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=font).get_name()
    plt.rcParams.update({'axes.unicode_minus': False, 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False})
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.1))
    for ax, (protocol, result) in zip(axes, protocols.items()):
        for method, color, name in [('rule', '#d78a32', '规则：流量阈值' if chinese else 'Rule: traffic threshold'),
                                    ('mlp', '#2676b5', 'MLP：风险分阈值' if chinese else 'MLP: risk-score threshold')]:
            curve = result[f'{method}_pareto']
            ax.step([r['normal_false_positive_rate'] for r in curve]+[1.],
                    [r['attack_recall'] for r in curve]+[curve[-1]['attack_recall']],
                    where='post', color=color, linewidth=2, label=name)
        default = result['mlp_05']
        ax.scatter(default['normal_false_positive_rate'], default['attack_recall'],
                   marker='*', s=180, color='#2676b5', edgecolors='white', zorder=5,
                   label='原 MLP：0.5' if chinese else 'Original MLP: 0.5')
        p95 = result['p95']
        ax.scatter(p95['normal_false_positive_rate'], p95['attack_recall'],
                   s=55, color='#d78a32', edgecolors='white', zorder=5,
                   label='原规则：P95' if chinese else 'Original rule: P95')
        ax.set(title=protocol.upper(), xlim=(-.02, 1.02), ylim=(-.02, 1.04),
               xlabel='正常误报率（越低越好）' if chinese else 'False-positive rate (lower is better)',
               ylabel='攻击识别率（越高越好）' if chinese else 'Attack recall (higher is better)')
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(alpha=.15)
        ax.legend(loc='lower right', fontsize=8)
    fig.suptitle('MLP 与单阈值规则的帕累托前沿' if chinese else 'MLP and scalar-rule Pareto frontiers',
                 fontsize=18, x=.06, ha='left', y=.99)
    fig.text(.06, .04, '两种阈值含义不同，统一比较识别率与误报率；线表示各误报预算内的最高识别率。固定 v4 数据和权重。'
             if chinese else 'Different threshold meanings; common recall/FPR metrics. Best recall within each FPR budget. Frozen v4 data and weights.',
             fontsize=9, color='#526071')
    fig.tight_layout(rect=(0, .09, 1, .93), w_pad=2)
    fig.savefig(output/'dual-frontiers.png', dpi=180, facecolor='white')
    fig.savefig(output/'dual-frontiers.pdf', facecolor='white')
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset')
    p.add_argument('--models', required=True)
    p.add_argument('--rule-reference', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--font')
    args = p.parse_args()
    data, models, reference, output = map(Path, (args.dataset, args.models, args.rule_reference, args.output))
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    previous = json.loads(reference.read_text())
    if sha(data/'features.csv') != previous['input_sha256']['features.csv']:
        raise ValueError('Dataset hash differs from frozen reference')
    with (data/'features.csv').open() as file:
        rows = list(csv.DictReader(file))
    with (models/'predictions.csv').open() as file:
        predictions = [r for r in csv.DictReader(file) if r['training_regime'] == 'mixed_full']
    protocols, threshold_rows, budget_rows = {}, [], []
    for protocol, (feature, unit) in RULE_FEATURES.items():
        model = models/f'{protocol}-train-mixed_full/model.joblib'
        if sha(model) != previous['input_sha256'][f'{protocol}-model.joblib']:
            raise ValueError('Model weights differ from frozen reference')
        test = [r for r in rows if r['protocol'] == protocol and r['split'] == 'test']
        pred = [r for r in predictions if r['protocol'] == protocol]
        scores = align_predictions(test, pred)
        labels = [int(r['label']) for r in test]
        positives, negatives = sum(labels), len(labels)-sum(labels)
        rule = threshold_curve([float(r[feature]) for r in test], labels)
        mlp = risk_curve(scores, labels)
        rpareto, mpareto = pareto_points(rule), pareto_points(mlp)
        if rpareto != previous['protocols'][protocol]['pareto_frontier']:
            raise ValueError('Rule frontier differs from prior scan')
        fixed = point(.5, sum(s >= .5 and y == 1 for s, y in zip(scores, labels)),
                      sum(s >= .5 and y == 0 for s, y in zip(scores, labels)), positives, negatives)
        for key, value in previous['protocols'][protocol]['frontier']['mlp'].items():
            if fixed[key] != value:
                raise ValueError('Original MLP operating point differs')
        budgets, intervals = compare_envelopes(rpareto, mpareto, positives, negatives)
        result = dict(rule_feature=feature, unit=unit, normal_samples=negatives, attack_samples=positives,
                      rule_pareto=rpareto, mlp_pareto=mpareto, mlp_05=fixed,
                      p95=next(r for r in previous['protocols'][protocol]['quantile_points'] if r['quantile'] == .95),
                      intervals=intervals,
                      mlp_never_worse_on_this_test=all(r['mlp_tp'] >= r['rule_tp'] for r in budgets),
                      examples=[dict(budgets[math.floor(q*negatives)], requested_fpr_budget=q)
                                for q in (0., .01, .05, .10, .20)])
        protocols[protocol] = result
        budget_rows.extend(dict(r, protocol=protocol) for r in budgets)
        for method, operator, curve in [('rule', '>', rule), ('mlp', '>=', mlp)]:
            threshold_rows.extend(dict(r, protocol=protocol, method=method, operator=operator) for r in curve)
    output.mkdir(parents=True, exist_ok=False)
    for name, records in [('all-thresholds.csv', threshold_rows), ('budget-comparison.csv', budget_rows)]:
        with (output/name).open('w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=list(records[0]), lineterminator='\n')
            writer.writeheader(); writer.writerows(records)
    notes = [
        'Rule threshold is a traffic rate in physical units; MLP threshold is a risk-score cutoff. The axes compare recall and FPR, not threshold numbers.',
        'Only thresholds vary. Data, labels, features, MLP weights and the P95/default-0.5 settings are unchanged.',
        'All attainable deterministic classifications are included, with all-positive/all-negative endpoints. A saturated score of 1 can need an endpoint cutoff above 1 for all-negative.',
        'Empirical Pareto steps give the best recall within each false-positive budget, without random mixing or smoothing.',
        'This is descriptive analysis on the already-viewed test set, not threshold selection for deployment or independent evidence of generalization.',
        'Only the three specified scalar-rule features are compared; results do not apply to all multifeature rules.',
    ]
    payload = dict(protocols=protocols, notes=notes, input_sha256=previous['input_sha256'],
                   reference_sha256=sha(reference), predictions_sha256=sha(models/'predictions.csv'),
                   output_sha256={name: sha(output/name) for name in ('all-thresholds.csv', 'budget-comparison.csv')},
                   source_sha256={name: sha(Path(__file__).with_name(name))
                                  for name in ('sweep_mlp_thresholds.py', 'sweep_rule_thresholds.py', 'naive_rules.py')})
    (output/'results.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n')
    lines = ['# MLP 与单阈值规则的双前沿', '',
             '只扫描判断阈值，复用 v4 数据和冻结 MLP 分数。规则阈值是请求/包/字节速率，MLP 阈值是风险分数；两者通过识别率和误报率比较，不比较阈值本身。',
             'P95 仍是正式朴素基线，MLP 原操作点仍为 0.5；本次没有为部署另选阈值，也没有重新生成数据或训练模型。', '',
             '| 协议 | MLP 前沿在所有误报预算下均不劣于规则 |', '|---|---|']
    for protocol, r in protocols.items():
        lines.append(f'| {protocol.upper()} | {"是（部分区间重合）" if r["mlp_never_worse_on_this_test"] else "否，存在交叉"} |')
    lines += ['', '## 相同误报预算下的最高识别率', '',
              '| 协议 | 允许误报上限 | 规则识别率 | MLP 识别率 |', '|---|---:|---:|---:|']
    for protocol, r in protocols.items():
        for e in r['examples']:
            lines.append(f'| {protocol.upper()} | {e["requested_fpr_budget"]:.0%} | {e["rule_recall"]:.2%} | {e["mlp_recall"]:.2%} |')
    lines += ['', '## 前沿的领先与重合区间', '',
              '区间以误报预算表示，通常左闭右开，最后一个包含 100%。来自有限测试样本，不是连续分布或显著性结论。', '',
              '| 协议 | 误报预算区间 | 较优方法 |', '|---|---|---|']
    names = {'rule_better': '规则', 'mlp_better': 'MLP', 'equal': '重合'}
    for protocol, r in protocols.items():
        for interval in r['intervals']:
            end = ']' if interval['includes_one'] else ')'
            bounds = f'[{interval["fpr_from_inclusive"]:.4%}, {interval["fpr_to_exclusive"]:.4%}{end}'
            lines.append(f'| {protocol.upper()} | {bounds} | {names[interval["outcome"]]} |')
    lines += ['', '三个子图统一显示完整的 0–100% 坐标范围，不设置局部放大。UDP 在低误报区域存在交叉，不能将三类结果统一描述为 MLP 全程完全包络。',
              '所有结果仅针对当前测试集和指定单指标规则；相邻窗口相关，尚未证明真实业务泛化。', '',
              '![MLP 与规则双前沿](dual-frontiers.png)', '']
    (output/'report.md').write_text('\n'.join(lines))
    plot(output, protocols, args.font)
    print(json.dumps({p: dict(never_worse=r['mlp_never_worse_on_this_test'], intervals=r['intervals'], examples=r['examples'])
                      for p, r in protocols.items()}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
