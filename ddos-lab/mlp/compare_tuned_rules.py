"""Historical tuned comparison: scalar thresholds, AND/OR, and a depth-two tree.

All cutoffs are selected on validation only. On v3 this is an exploratory
follow-up requested after the primary test results; it does not replace them.
"""
import argparse
import csv
import json
from itertools import combinations
from pathlib import Path
import joblib
import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.tree import DecisionTreeClassifier, export_text
from mlp.train_mlp import matrix, metrics


def choose_cutoff(y, score, objective):
    candidates = np.r_[np.nextafter(score.min(), -np.inf), np.unique(score),
                       np.nextafter(score.max(), np.inf)]
    best = None
    for threshold in candidates:
        predicted = score >= threshold
        recall = float(np.mean(predicted[y == 1]))
        fpr = float(np.mean(predicted[y == 0]))
        if objective == 'validation_fpr_5pct' and fpr > .05:
            continue
        key = ((recall, -fpr, float(threshold)) if objective == 'validation_fpr_5pct'
               else ((recall + 1 - fpr) / 2, -fpr, float(threshold)))
        if best is None or key > best[0]:
            best = (key, float(threshold), recall, fpr)
    return best[1:]


def fit_boolean_pair(train, validation, test, y, features, indices, operation, objective):
    """Fit two oriented thresholds from a fixed training-quantile grid, on validation."""
    i, j = indices
    direction = [(-1 if features[k] == 'handshake_completion' else 1) for k in (i, j)]
    grids = []
    for k, sign in zip((i, j), direction):
        scores = sign * train[:, k]
        validation_scores = sign * validation[:, k]
        grids.append(np.unique(np.r_[np.nextafter(min(scores.min(), validation_scores.min()), -np.inf),
                                    np.quantile(scores, np.linspace(0, 1, 21)),
                                    np.nextafter(max(scores.max(), validation_scores.max()), np.inf)]))
    combine = np.logical_and if operation == 'AND' else np.logical_or
    best = None
    for left in grids[0]:
        a = direction[0] * validation[:, i] >= left
        for right in grids[1]:
            prediction = combine(a, direction[1] * validation[:, j] >= right)
            recall = float(prediction[y == 1].mean())
            fpr = float(prediction[y == 0].mean())
            if objective == 'validation_fpr_5pct' and fpr > .05:
                continue
            key = ((recall, -fpr) if objective == 'validation_fpr_5pct'
                   else ((recall + 1 - fpr) / 2, -fpr))
            if best is None or key > best[0]:
                best = (key, left, right, recall, fpr)
    _, left, right, recall, fpr = best
    prediction = combine(direction[0] * test[:, i] >= left, direction[1] * test[:, j] >= right)
    parameters = {'features': [features[i], features[j]], 'directions': direction,
                  'oriented_thresholds': [float(left), float(right)], 'operator': operation}
    return prediction.astype(float), parameters, recall, fpr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset')
    parser.add_argument('--models', required=True)
    parser.add_argument('--exploratory', action='store_true')
    args = parser.parse_args()
    data, models = Path(args.dataset), Path(args.models)
    output = models / 'rule-comparison'
    output.mkdir(exist_ok=False)
    schema = json.loads((data / 'feature-schema.json').read_text())
    rows = list(csv.DictReader((data / 'features.csv').open()))
    records, rules = [], {}
    for protocol, features in schema['features'].items():
        split = {s: [r for r in rows if r['protocol'] == protocol and r['split'] == s]
                 for s in ('train', 'validation', 'test')}
        x = {s: matrix(rs, features) for s, rs in split.items()}
        y = {s: np.array([int(r['label']) for r in rs]) for s, rs in split.items()}
        imputer = SimpleImputer(strategy='median', keep_empty_features=True)
        imputer.fit(x['train'])
        x = {s: imputer.transform(v) for s, v in x.items()}
        tree = DecisionTreeClassifier(max_depth=2, min_samples_leaf=20,
                                      class_weight='balanced', random_state=2718)
        tree.fit(x['train'], y['train'])
        joblib.dump({'imputer': imputer, 'tree': tree, 'features': features},
                    output / f'{protocol}-depth2.joblib', compress=3)
        rules[protocol] = export_text(tree, feature_names=features, decimals=4)
        mlp = joblib.load(models / f'{protocol}-train-mixed_full/model.joblib')
        scorers = {'depth2_rules': {s: tree.predict_proba(x[s])[:, 1] for s in ('validation', 'test')},
                   'mlp': {s: mlp.predict_proba(matrix(split[s], features))[:, 1] for s in ('validation', 'test')}}
        for i, feature in enumerate(features):
            for sign, direction in ((1, 'high'), (-1, 'low')):
                scorers[f'{feature}_{direction}'] = {s: sign * x[s][:, i] for s in ('validation', 'test')}
        for method, scores in scorers.items():
            for objective in ('validation_balanced_accuracy', 'validation_fpr_5pct'):
                threshold, vr, vf = choose_cutoff(y['validation'], scores['validation'], objective)
                predicted = (scores['test'] >= threshold).astype(float)
                result = metrics(y['test'], predicted)
                # Binary outputs do not define a useful ranking ROC-AUC here.
                result.pop('roc_auc')
                result.update(protocol=protocol, method=method, objective=objective,
                              threshold=threshold, validation_recall=vr, validation_fpr=vf)
                records.append(result)
        for indices in combinations(range(len(features)), 2):
            for operation in ('AND', 'OR'):
                for objective in ('validation_balanced_accuracy', 'validation_fpr_5pct'):
                    predicted, parameters, vr, vf = fit_boolean_pair(
                        x['train'], x['validation'], x['test'], y['validation'],
                        features, indices, operation, objective)
                    result = metrics(y['test'], predicted)
                    result.pop('roc_auc')
                    result.update(protocol=protocol,
                                  method=operation + '(' + ','.join(parameters['features']) + ')',
                                  objective=objective, parameters=parameters,
                                  validation_recall=vr, validation_fpr=vf)
                    records.append(result)
        fixed = metrics(y['test'], scorers['mlp']['test'])
        fixed.update(protocol=protocol, method='mlp', objective='original_fixed_0.5', threshold=.5)
        records.append(fixed)
    payload = {'exploratory_after_primary_test': args.exploratory,
               'notes': ['Primary MLP weights and primary 0.5-threshold results are unchanged.',
                         'Training fits imputation/tree; validation selects all comparison cutoffs; test only evaluates.',
                         'The 5% false-positive cap applies to validation, not guaranteed test FPR.',
                         'All three feature pairs are compared under AND and OR. Candidate thresholds use 21 training quantiles plus endpoints; validation selects them.',
                         'A depth-two tree is a simple learned combination rule, not a fully engineered firewall.',
                         'Overlapping windows and few independent episodes limit generalization claims.'],
               'results': records, 'depth2_rules': rules}
    (output / 'results.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    lines = ['# 同输入的规则与 MLP 对照', '',
             '这是原主模型冻结后的补充分析。' + ('本轮在已查看主测试结果后加入，属于探索性分析，不能冒充预先约定的确认性检验。' if args.exploratory else ''), '',
             '所有方法读取同样三个特征。单特征阈值和比较用的 MLP 阈值仅在验证集选择；深度为 2、叶节点至少 20 个训练样本的规则树仅用训练集拟合。另比较三组特征对的 AND / OR，共六种简单组合规则，阈值候选来自训练分位数，由验证集选择。握手完成率使用低值方向，其余指标使用高值方向。主报告的 MLP 阈值仍为 0.5。', '',
             '| 协议 | 方法 | 选阈值目标 | 测试识别率 | 测试误报率 |',
             '|---|---|---|---:|---:|']
    for r in records:
        lines.append(f'| {r["protocol"].upper()} | {r["method"]} | {r["objective"]} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} |')
    lines += ['', '5% 误报约束只约束验证集。测试集可能偏离，不能称为测试误报率完全相同的比较。各行均保留，不根据测试表现只挑对 MLP 有利的规则。', '']
    for protocol, rule in rules.items():
        lines += [f'## {protocol.upper()} 的组合规则', '', '```text', rule.strip(), '```', '']
    (output / 'report.md').write_text('\n'.join(lines))
    print(json.dumps([r for r in records if r['method'] in ('mlp', 'depth2_rules')], indent=2))


if __name__ == '__main__':
    main()
