"""Write a Markdown report and score-separation figures from frozen anomaly evaluation."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

PROTOCOLS = ('http', 'syn', 'udp')
METHOD_LABELS = {
    'kmeans': 'K-Means (k=2)',
    'autoencoder': 'AutoEncoder 3-8-2-8-3',
    'rule_p95': 'P95 单速率规则（对照）',
    'mlp_supervised': '监督 MLP（对照）',
}
FEATURE_MEANING = {
    'http': [
        ('request_rate', '5 秒窗口内 HTTP 请求数除以 5（请求/秒）；反映访问频率'),
        ('burst_excess', '0.1 秒分桶计数的样本方差/均值 − 1，下界 0；衡量到达的突发集中程度'),
        ('requests_per_connection', '窗口请求数 / 不同 TCP 连接数；连接复用程度'),
    ],
    'syn': [
        ('syn_rate', '5 秒窗口内 SYN 包数（含重传）除以 5（包/秒）；反映半连接请求频率'),
        ('handshake_completion', '已收到 SYN+ACK 且可观察满 1 秒的连接中，1 秒内完成握手的比例'),
        ('syn_retransmission_ratio', '重复 SYN 占全部初始 SYN 报文的比例'),
    ],
    'udp': [
        ('packet_rate', '5 秒窗口内入站 UDP 包数除以 5（包/秒）'),
        ('byte_rate', '5 秒窗口内入站 IP 层字节数除以 5（字节/秒）；同时受包长和包频影响'),
        ('burst_excess', '0.1 秒分桶计数的样本方差/均值 − 1，下界 0；衡量突发程度'),
    ],
}


def pct(value):
    return '—' if value is None else f'{100 * value:.2f}%'


def num(value, digits=3):
    return '—' if value is None else f'{value:.{digits}f}'


def find(entries, **keys):
    for entry in entries:
        if all(entry.get(k) == v for k, v in keys.items()):
            return entry
    return None


def table(headers, rows):
    lines = ['', '| ' + ' | '.join(headers) + ' |',
             '|' + '|'.join(['---'] * len(headers)) + '|']
    lines += ['| ' + ' | '.join(str(cell) for cell in row) + ' |' for row in rows]
    return '\n'.join(lines)


def plot_scores(predictions_path, figure_dir):
    groups = defaultdict(lambda: {0: [], 1: []})
    with Path(predictions_path).open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            if row['regime'] != 'mixed':
                continue
            key = (row['protocol'], row['method'])
            groups[key][int(row['label'])].append(float(row['anomaly_score']))
    figure_dir.mkdir(parents=True, exist_ok=True)
    produced = []
    for (protocol, method), values in sorted(groups.items()):
        if method not in ('kmeans', 'autoencoder') or not values[0] or not values[1]:
            continue
        fig, ax = plt.subplots(figsize=(5.2, 3.2))
        lo = min(min(values[0]), min(values[1]))
        hi = max(max(values[0]), max(values[1]))
        bins = np.linspace(lo, hi, 40) if hi > lo else 10
        ax.hist(values[0], bins=bins, alpha=.6, label='normal (label 0)', density=True)
        ax.hist(values[1], bins=bins, alpha=.6, label='attack (label 1)', density=True)
        ax.set_xlabel('anomaly score (label not used in fitting)')
        ax.set_ylabel('density')
        ax.set_title(f'{protocol.upper()} · {METHOD_LABELS.get(method, method)} · primary test')
        ax.legend(fontsize=8)
        fig.tight_layout()
        for suffix in ('png', 'pdf'):
            path = figure_dir / f'{protocol}-{method}-scores.{suffix}'
            fig.savefig(path, dpi=160)
            produced.append(path.name)
        plt.close(fig)
    return produced


def write_report(evaluation, output):
    models = evaluation['models']
    baselines = evaluation['baselines']
    baseline_entries = baselines.get('rule_p95', []) + baselines.get('mlp_supervised', [])
    unsupervised = evaluation.get('unsupervised', [])
    datasets = evaluation['datasets']
    lines = [
        '# 无监督异常检测实验报告', '',
        '本报告由 `ddos-lab/anomaly/report_anomaly.py` 根据冻结模型在留出测试集上的评估结果生成，'
        '数值来自 `evaluation.json`，未手工填写。', '',
        '**方法边界。** K-Means 与 AutoEncoder 在拟合阶段只读取 `split == train` 的特征列，'
        '不读取 `label`；标签只在模型冻结后的评估阶段用于计算识别率、误报率和 ROC-AUC。'
        '「未知攻击」用 regime=`easy`（只用简单档训练）在困难档测试来近似，并非真实互联网新攻击。', '',
        '## 1. 数据与划分', '',
        f'- 主数据集：`{datasets["primary"]}`（仅 `split == test` 参与报告指标）',
        f'- 额外留出数据集：{datasets["holdout"] or "未提供"}',
        '- 特征窗口：5 秒窗口、1 秒步长；每协议 3 个输入特征。', '',
        '### 特征及物理含义', '',
    ]
    rows = []
    for protocol in PROTOCOLS:
        for name, meaning in FEATURE_MEANING[protocol]:
            rows.append([protocol.upper(), f'`{name}`', meaning])
    lines += [table(['协议', '特征', '物理含义与计算方式'], rows), '']

    lines += ['## 2. 主结果（主数据集测试集，混合训练 regime=mixed）', '',
              '主表列出各协议的全部测试窗口（复杂度 all）。']
    rows = []
    for protocol in PROTOCOLS:
        for method in ('kmeans', 'autoencoder'):
            entry = find(models, protocol=protocol, method=method, regime='mixed',
                         dataset='primary', test_difficulty='all')
            if entry:
                rows.append([protocol.upper(), METHOD_LABELS[method], entry['samples'],
                             pct(entry['attack_recall']), pct(entry['normal_false_positive_rate']),
                             num(entry['roc_auc']), pct(entry['f1']), pct(entry['volume_recognition'])])
        for method in ('rule_p95', 'mlp_supervised'):
            entry = find(baseline_entries, protocol=protocol, method=method,
                         dataset='primary', test_difficulty='all')
            if entry:
                rows.append([protocol.upper(), METHOD_LABELS[method], entry['samples'],
                             pct(entry['attack_recall']), pct(entry['normal_false_positive_rate']),
                             num(entry['roc_auc']), pct(entry['f1']), pct(entry['volume_recognition'])])
    lines += [table(['协议', '方法', '窗口数', '攻击识别率', '正常误报率', 'ROC-AUC',
                     'F1', '按流量加权识别率'], rows), '',
              '攻击识别率 = 攻击窗口中被判为异常的占比；正常误报率 = 正常窗口中被判为异常的占比。'
              '「按流量加权识别率」按 `tail_attack_units`（HTTP 请求、SYN 包、UDP IP 字节）加权，'
              '是事后覆盖率而不是实时拦截率。', '']

    lines += ['## 3. 未知攻击模拟（easy 训练 → 困难档测试）', '',
              'regime=`easy` 只用训练集简单档（difficulty 1）拟合；下表均为测试集 difficulty 3。']
    rows = []
    for protocol in PROTOCOLS:
        for method in ('kmeans', 'autoencoder'):
            easy = find(models, protocol=protocol, method=method, regime='easy',
                        dataset='primary', test_difficulty='3')
            mixed = find(models, protocol=protocol, method=method, regime='mixed',
                         dataset='primary', test_difficulty='3')
            if easy or mixed:
                rows.append([protocol.upper(), METHOD_LABELS[method],
                             pct(easy['attack_recall']) if easy else '—',
                             pct(easy['normal_false_positive_rate']) if easy else '—',
                             num(easy['roc_auc']) if easy else '—',
                             pct(mixed['attack_recall']) if mixed else '—',
                             pct(mixed['normal_false_positive_rate']) if mixed else '—'])
    lines += [table(['协议', '方法', 'easy 训练→困难档 识别率', 'easy 训练→困难档 误报率',
                     'easy 训练→困难档 ROC-AUC', 'mixed 训练→困难档 识别率',
                     'mixed 训练→困难档 误报率'], rows), '']

    lines += ['## 4. 跨难度明细（regime=mixed，主数据集测试集）', '']
    rows = []
    for protocol in PROTOCOLS:
        for method in ('kmeans', 'autoencoder'):
            for level in ('1', '2', '3', 'all'):
                entry = find(models, protocol=protocol, method=method, regime='mixed',
                             dataset='primary', test_difficulty=level)
                if entry:
                    rows.append([protocol.upper(), METHOD_LABELS[method], level, entry['samples'],
                                 pct(entry['attack_recall']),
                                 pct(entry['normal_false_positive_rate']), num(entry['roc_auc'])])
    lines += [table(['协议', '方法', '测试难度', '窗口数', '攻击识别率', '正常误报率', 'ROC-AUC'],
                    rows), '']

    holdout_entries = [e for e in models if e['dataset'] == 'holdout']
    if holdout_entries:
        lines += ['## 5. 额外留出数据集（全部窗口，模型未重训）', '']
        rows = []
        for protocol in PROTOCOLS:
            for method in ('kmeans', 'autoencoder'):
                entry = find(models, protocol=protocol, method=method, regime='mixed',
                             dataset='holdout', test_difficulty='all')
                if entry:
                    rows.append([protocol.upper(), METHOD_LABELS[method], entry['samples'],
                                 pct(entry['attack_recall']),
                                 pct(entry['normal_false_positive_rate']),
                                 num(entry['roc_auc']), pct(entry['volume_recognition'])])
        lines += [table(['协议', '方法', '窗口数', '攻击识别率', '正常误报率', 'ROC-AUC',
                         '按流量加权识别率'], rows), '']

    if unsupervised:
        lines += ['## 6. 无标签分离统计（K-Means，主数据集测试集）', '',
                  '轮廓系数只使用特征与簇分配，不使用标签；它衡量簇内紧密度与簇间分离度。']
        rows = [[s['protocol'].upper(), s['regime'], s['predicted_normal_windows'],
                 s['predicted_anomaly_windows'], num(s.get('silhouette'))] for s in unsupervised]
        lines += [table(['协议', 'regime', '判为正常的窗口', '判为异常的窗口', '轮廓系数(抽样)'],
                        rows), '']

    lines += [
        '## 7. 复现命令', '',
        '```bash',
        'cd ddos-lab',
        'python -m anomaly.train_anomaly ../artifacts/datasets/mlp-v4-20261121 \\',
        '  --output results/anomaly-v1',
        'python -m anomaly.evaluate_anomaly results/anomaly-v1 \\',
        '  --dataset ../artifacts/datasets/mlp-v4-20261121 \\',
        '  --holdout ../artifacts/datasets/q-holdout180-20261126 \\',
        '  --mlp-predictions ../artifacts/mlp/mlp-v4-20261121/predictions.csv \\',
        '  --output results/anomaly-v1-eval',
        'python -m anomaly.report_anomaly results/anomaly-v1-eval --output results/anomaly-v1-report',
        '```', '',
        '## 8. 局限', '',
        '- 合成隔离网络流量，不是真实互联网攻击分布。',
        '- 每个协议测试集只有 2 个独立场景块，相邻窗口重叠，不能当作大量独立样本。',
        '- K-Means 的异常簇在训练集上按“速率特征标准化均值更高”的预设规则选出，'
        '没有用测试标签调簇；AutoEncoder 阈值取训练重构误差的 95% 分位，'
        '训练集同时含正常与攻击窗口，因此阈值不是仅由正常流量校准。',
        '- 交叉难度（easy→困难档）只是“未知攻击”的近似；特征尺度变化未被显式建模。',
        '- 识别结果未接入在线限流/封禁，不能当作实时防御效果。', '',
    ]
    return '\n'.join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('evaluation_dir', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    evaluation = json.loads((a.evaluation_dir / 'evaluation.json').read_text(encoding='utf-8'))
    a.output.mkdir(parents=True, exist_ok=False)
    figures = []
    predictions = a.evaluation_dir / 'predictions.csv'
    if predictions.exists():
        figures = plot_scores(predictions, a.output / 'figures')
    report = write_report(evaluation, a.output)
    if figures:
        report += '\n## 9. 异常分数分布图\n\n'
        report += '\n'.join(f'- `figures/{name}`' for name in figures) + '\n'
    (a.output / 'report.md').write_text(report, encoding='utf-8')
    print(a.output / 'report.md')


if __name__ == '__main__':
    main()
