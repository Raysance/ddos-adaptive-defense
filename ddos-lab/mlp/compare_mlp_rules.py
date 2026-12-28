"""Compare frozen MLPs with normal-training P95 single-feature rules."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import joblib
import numpy as np
from mlp.naive_rules import RULE_FEATURES, calibrate_normal_p95, predict_rule
from mlp.train_mlp import matrix, metrics


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset')
    p.add_argument('--models', required=True)
    p.add_argument('--output', required=True)
    a = p.parse_args()
    data, models, output = Path(a.dataset), Path(a.models), Path(a.output)
    with (data / 'features.csv').open() as source:
        rows = list(csv.DictReader(source))
    schema = json.loads((data / 'feature-schema.json').read_text())
    # Freeze all rules before evaluating test outcomes.
    rules = {protocol: calibrate_normal_p95(rows, protocol) for protocol in RULE_FEATURES}
    records, hashes = [], {'features.csv': sha256(data / 'features.csv')}
    for protocol, rule in rules.items():
        test = [r for r in rows if r['protocol'] == protocol and r['split'] == 'test']
        if not test:
            raise ValueError(f'{protocol}: missing test rows')
        features = schema['features'][protocol]
        model_path = models / f'{protocol}-train-mixed_full/model.joblib'
        config = json.loads(model_path.with_name('config.json').read_text())
        if config['features'] != features or config['dataset_sha256'] != hashes['features.csv']:
            raise ValueError(f'{protocol}: model does not match dataset/features')
        model = joblib.load(model_path)
        scores = {'naive_p95': np.array(predict_rule(test, rule), dtype=float),
                  'mlp': model.predict_proba(matrix(test, features))[:, 1]}
        labels = np.array([int(r['label']) for r in test])
        hashes[f'{protocol}-model.joblib'] = sha256(model_path)
        for method, score in scores.items():
            result = metrics(labels, score)
            if method == 'naive_p95':
                result.pop('roc_auc')
            records.append(dict(result, protocol=protocol, method=method))
    payload = {'comparison': 'normal-training P95 vs frozen MLP at 0.5',
               'rules': rules, 'input_sha256': hashes, 'results': records,
               'notes': ['No rule tuning on validation or attack rows; fixed feature and P95 policy.',
                         'Generator, dataset and MLP weights are unchanged.',
                         'Supplementary analysis after viewing v4 test results, not a new held-out experiment.',
                         'This simpler baseline does not supersede archived tuned-rule results.',
                         'P95 calibration does not guarantee 5% test FPR.']}
    lines = ['# 朴素单阈值与 MLP 对照', '',
             'HTTP 用请求速率、SYN 用 SYN 到达速率、UDP 用入站 IP 字节速率。',
             '各协议阈值是正常训练窗口排序后的第 ceil(0.95 × N) 个值，严格超过才判攻击。',
             '不读取验证样本或攻击样本校准规则，不搜索阈值、方向、组合，也不训练规则树。', '',
             '| 协议 | 指标 | 阈值（严格超过） | 正常训练窗口 |', '|---|---|---:|---:|']
    for protocol, rule in rules.items():
        lines.append(f'| {protocol.upper()} | {rule["feature"]} | {rule["threshold"]:.2f} {rule["unit"]} | {rule["normal_training_samples"]} |')
    lines += ['', '| 协议 | 方法 | 攻击识别率 | 正常误报率 |', '|---|---|---:|---:|']
    for r in records:
        name = '朴素 P95 单阈值' if r['method'] == 'naive_p95' else '原 MLP（0.5）'
        lines.append(f'| {r["protocol"].upper()} | {name} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} |')
    lines += ['', '本次复用 v4 冻结模型和测试数据，是查看既有测试结果后的补充比较，不是新采集的独立验证。',
              'P95 不保证测试误报率为 5%。同时报告召回与误报；不能由此声称 MLP 胜过调优组合规则或所有防火墙。',
              '历史调优对照仍在原模型归档的 rule-comparison/。校验信息和完整指标见 results.json。', '']
    output.mkdir(parents=True, exist_ok=False)
    (output / 'results.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    (output / 'report.md').write_text('\n'.join(lines))
    print(json.dumps({'rules': rules, 'results': records}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
