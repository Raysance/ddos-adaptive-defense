"""Generate auditable tables/figures from frozen-test predictions."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from mlp_common import FEATURES


def main():
    p = argparse.ArgumentParser()
    p.add_argument('models')
    p.add_argument('--dataset', required=True)
    p.add_argument('--font')
    a = p.parse_args()
    root, dataset = Path(a.models), Path(a.dataset)
    if a.font:
        font_manager.fontManager.addfont(a.font)
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=a.font).get_name()
    plt.rcParams.update({'axes.unicode_minus': False, 'font.size': 10, 'savefig.facecolor': '#fafbfd',
                         'figure.facecolor': '#fafbfd', 'axes.spines.top': False, 'axes.spines.right': False})
    records = json.loads((root / 'evaluation.json').read_text())
    manifest = json.loads((dataset / 'manifest.json').read_text())
    audit = json.loads((dataset / 'audit.json').read_text())['summary']
    run = json.loads((root / 'run.json').read_text())
    lookup = {(r['protocol'], r['training_regime'], r['test_difficulty']): r for r in records}
    regimes = ['1', '2', '3', 'mixed']
    names = ['仅简单', '仅中等', '仅困难', '三档混合']
    fig, axes = plt.subplots(2, 3, figsize=(13, 7))
    for j, protocol in enumerate(FEATURES):
        for i, (metric, title) in enumerate([('attack_recall', '攻击召回率'), ('normal_false_positive_rate', '正常误报率')]):
            grid = np.array([[lookup[(protocol, regime, level)][metric] for level in ('1', '2', '3')] for regime in regimes])
            ax = axes[i, j]
            ax.imshow(grid, vmin=0, vmax=1, cmap='Blues' if i == 0 else 'Oranges', aspect='auto')
            for row in range(4):
                for col in range(3):
                    ax.text(col, row, f'{grid[row, col]:.1%}', ha='center', va='center',
                            color='white' if grid[row, col] > .6 else '#172534', fontsize=12)
            ax.set(xticks=range(3), xticklabels=['简单测试', '中等测试', '困难测试'],
                   yticks=range(4), yticklabels=names if j == 0 else [''] * 4)
            ax.set_title(f'{protocol.upper()} · {title}', pad=10)
    fig.suptitle('训练难度是否影响跨难度识别？', fontsize=19, x=.06, ha='left', y=.99)
    fig.text(.06, .935, '每种协议的四组训练样本数与类别比例相同；所有模型使用同一份留出测试集。', color='#526071')
    fig.tight_layout(rect=(0, 0, 1, .91), h_pad=2)
    fig.savefig(root / 'difficulty-matrix.png', dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(12, 4.7))
    for ax, protocol in zip(axes, FEATURES):
        r = lookup[(protocol, 'mixed_full', 'all')]
        c = np.array(r['confusion_matrix'])
        normalized = c / c.sum(axis=1, keepdims=True)
        ax.imshow(normalized, vmin=0, vmax=1, cmap='Blues')
        for i in range(2):
            for j in range(2):
                ax.text(j, i, f'{c[i,j]}\n{normalized[i,j]:.1%}', ha='center', va='center',
                        color='white' if normalized[i,j] > .6 else '#172534', fontsize=13)
        ax.set(xticks=[0, 1], xticklabels=['预测正常', '预测攻击'], yticks=[0, 1],
               yticklabels=['实际正常', '实际攻击'], title=f'{protocol.upper()} · 准确率 {r["accuracy"]:.1%}')
    fig.suptitle('三档混合全量模型：独立测试结果', fontsize=18, x=.05, ha='left')
    fig.text(.05, .88, '每个计数为一个 IP 的 5 秒窗口；比例按真实类别归一化。', color='#526071')
    fig.tight_layout(rect=(0, 0, 1, .85), w_pad=2)
    fig.savefig(root / 'confusion-matrices.png', dpi=160)
    plt.close(fig)

    flat = [{k: v for k, v in r.items() if not isinstance(v, (dict, list))} for r in records]
    fields = list(dict.fromkeys(k for r in flat for k in r))
    with (root / 'metrics.csv').open('w', newline='') as out:
        w = csv.DictWriter(out, fieldnames=fields, lineterminator='\n')
        w.writeheader()
        w.writerows(flat)

    quality_note = (
        f"本轮 {audit['episodes']} 轮采集，抓包内核丢包 {audit['capture_drops']}；"
        f"攻击端发送队列满 {audit['generator_queue_full_errors']} 次，"
        f"攻击/正常端因调度迟到跳过 {audit.get('attack_deadline_misses', 0)} / "
        f"{audit.get('normal_deadline_misses', 0)} 个计划事件。"
        f"最差轮次全部攻击事件的调度迟到 P99 为 {audit['max_attack_schedule_lag_p99_seconds']:.3f} 秒"
        "（包含跳过事件）；这不是网络 RTT。三档实际到达流量不能视为严格等量。"
        "保留全部轮次并在 audit.json 中记录，不按测试结果删选。"
    )
    retries_path = dataset / 'collection-retries.json'
    if retries_path.exists():
        retries = json.loads(retries_path.read_text())
        quality_note += (f' 有 {len(retries)} 次未完成采集因运行故障按原配置重试，'
                         '失败原始记录保存在 failed-attempts/，原因见 collection-retries.json；'
                         '这些未完成尝试不进入训练或测试。')
    splits = run['split_episode_counts']
    lines = ['# MLP 分类实验结果', '',
             '这是隔离虚拟网络中生成的数据，评估单位是源 IP 的 5 秒窗口。结果只适用于当前生成器分布，不代表公网 DDoS 泛化能力或实际拦截效果。', '',
             quality_note, '',
             '## 全量混合模型', '',
             '主模型在查看测试结果前指定为三档混合全量训练。四组等量对照单独列出。', '',
             '| 类型 | 训练窗口 | 测试窗口 | 准确率 | 平衡准确率 | 攻击召回率 | 正常误报率 | 攻击流量识别覆盖率 |',
             '|---|---:|---:|---:|---:|---:|---:|---:|']
    for protocol in FEATURES:
        r = lookup[(protocol, 'mixed_full', 'all')]
        config = json.loads((root / f'{protocol}-train-mixed_full' / 'config.json').read_text())
        lines.append(f'| {protocol.upper()} | {config["training_samples"]} | {r["samples"]} | {r["accuracy"]:.2%} | {r["balanced_accuracy"]:.2%} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} | {r["attack_volume_recognition"]:.2%} |')
    lines += ['', '## 主模型按攻击难度拆分', '',
              '使用上面同一个三档混合全量模型；这里只拆分测试数据，不重新训练或调整阈值。', '',
              '| 类型 | 难度 | 正常窗口 | 攻击窗口 | 攻击召回率 | 正常误报率 |',
              '|---|---|---:|---:|---:|---:|']
    for protocol in FEATURES:
        for difficulty, name in zip(('1', '2', '3'), ('简单', '中等', '困难')):
            r = lookup[(protocol, 'mixed_full', difficulty)]
            lines.append(f'| {protocol.upper()} | {name} | {r["normal"]} | {r["attack"]} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} |')
    lines += ['', '## 等量训练对照', '',
              '| 类型 | 训练来源 | 训练窗口 | 测试准确率 | 攻击召回率 | 正常误报率 |',
              '|---|---|---:|---:|---:|---:|']
    for protocol in FEATURES:
        for regime, name in zip(regimes, names):
            r = lookup[(protocol, regime, 'all')]
            config = json.loads((root / f'{protocol}-train-{regime}' / 'config.json').read_text())
            lines.append(f'| {protocol.upper()} | {name} | {config["training_samples"]} | {r["accuracy"]:.2%} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} |')
    lines += ['', '## 仅按速率阈值判断的基线', '',
              '| 类型 | 阈值来源 | 阈值 | 准确率 | 攻击召回率 | 正常误报率 |', '|---|---|---:|---:|---:|---:|']
    for protocol in FEATURES:
        r = lookup.get((protocol, 'naive_p95', 'all'))
        source = '正常训练 P95' if r is not None else '旧版验证集择优'
        if r is None:
            r = lookup[(protocol, 'rate_threshold', 'all')]
        unit = r.get('unit', '次/秒')
        lines.append(f'| {protocol.upper()} | {source} | {r["threshold"]:.2f} {unit} | {r["accuracy"]:.2%} | {r["attack_recall"]:.2%} | {r["normal_false_positive_rate"]:.2%} |')
    lines += ['', '## 数据和统计边界', '',
              f'- {audit["episodes"]} 个实验轮次按 {splits["train"]}/{splits["validation"]}/{splits["test"]} 分为训练、验证、测试；单次 {manifest["duration"]} 秒。场景为 {", ".join(sorted({p["profile"] for p in manifest["episodes"]}))}；生成器版本为 {manifest.get("generator_version", "v1")}。',
              '- 相邻窗口重叠，不能把数千窗口当作数千次独立网络实验。同一场景/重复编号的三档共用正常计划；JSON 中的区间按这个配对场景块 bootstrap。每协议的独立测试场景块数为 ' + '、'.join(f'{p.upper()} {lookup[(p, "mixed_full", "all")]["independent_normal_scenario_blocks"]}' for p in FEATURES) + '，小样本区间仅供初步描述，不用来声称统计显著性。',
              '- 真实来源标记只用于监督训练和评价，不是输入特征。不同划分的正常流量种子也不重用。',
              '- 模型固定 3→32→16→1；阈值 0.5。归一化与缺失值填补只在训练数据拟合；验证集选训练轮数，测试集不参与选择。',
              '- 攻击流量覆盖率使用每个窗口最后 1 秒的增量，避免重复计数；HTTP 按请求、SYN 按原始攻击 SYN、UDP 按 IP 字节。最初 4 秒的冷启动不纳入这一指标。',
              '- SYN 的完整掩护建连不自动算作攻击窗口。握手完成率排除未成熟样本，缺失率在数据检查中记录。',
              '- 当前正常 TCP 主要来自无丢包的局域网，握手完成率很高；这一点可能使 SYN 分类比真实网络容易。',
              '- HTTP、UDP 的正常高频和攻击低频可能在三个特征上重合；高召回与低误报不保证同时实现。',
              '- 单轮正常与攻击共用起止边界，统计窗口也从回合起点计时；攻击内部随机切换不读取防御窗口。本轮没有验证正常背景先运行、攻击随机接入或长期连续运行的情况。累计流量时长不等于单次连续运行时长。',
              '- 速率和字节率属于绝对量，模型可能依赖当前生成器的数值范围。log1p 与标准化并不提供尺度不变性；相对特征也不能保证鲁棒性。目前仅验证同一生成规则的留出数据，尚未验证训练范围之外的速率、不同正常访问规模或外部攻击来源。',
              '- 后续鲁棒性实验应先冻结模型与阈值，再独立改变攻击速率及正常访问规模，使用新的场景种子采集并分别报告召回率与误报率；不能只缩放 CSV 后声称完成真实流量泛化测试。',
              '- 未运行在线 MLP 自动拦截，未训练 Q 表，未证明攻击使服务器过载。', '',
              '## 图与可复现文件', '',
              '- `difficulty-matrix.png`：四组等量训练 × 三档测试，分别显示攻击召回率和正常误报率。',
              '- `confusion-matrices.png`：三个全量模型的混淆矩阵。',
              '- `metrics.csv` / `evaluation.json`：完整指标及置信区间；`predictions.csv`：逐样本预测。',
              '- 每个模型目录含 `model.joblib`、可移植 `weights.npz`、配置、训练曲线和训练样本索引。',
              '- 对应数据位于同版本的 `artifacts/datasets/`。', '']
    (root / 'report.md').write_text('\n'.join(lines))


if __name__ == '__main__':
    main()
