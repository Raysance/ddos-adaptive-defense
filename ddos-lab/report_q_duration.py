"""Report and full-scale plots for the prespecified 32-second experiment."""
import argparse
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('evaluation', type=Path)
    p.add_argument('--test-data', type=Path, required=True)
    p.add_argument('--train-data', type=Path, required=True)
    p.add_argument('--old-evaluation', type=Path, required=True)
    p.add_argument('--font', type=Path, required=True)
    a = p.parse_args()
    data = json.loads((a.evaluation / 'summary.json').read_text())
    old = json.loads((a.old_evaluation / 'summary.json').read_text())
    protocols = ('http', 'syn', 'udp')
    names = {'global_quota': 'naive共享额度', 'mlp16_fixed': '原MLP固定限额', 'prior16': '原MLP风险先验',
             'q16': '原MLP＋原Q', 'mlp32_fixed': '新MLP固定限额', 'prior32': '新MLP风险先验', 'q32': '新MLP＋新Q'}
    pct = lambda x: f'{100*x:.2f}%'
    lines = ['# 32秒回合：冻结模型与重新训练对照', '',
             '全部组使用同一批24个32秒测试回合、同样的服务器容量和三档额度。新模型使用另采的36个训练回合和12个验证回合；'
             '没有拿测试回合重新训练或选择。结果为真实到达流量上的队列回放模拟，尚未部署实时防火墙。', '',
             '## 整体正常访问成功率', '',
             '| 策略 | HTTP | SYN | UDP |', '|---|---:|---:|---:|']
    for name, label in names.items():
        lines.append('| ' + label + ' | ' + ' | '.join(pct(data['summary'][protocol][name]['normal_success']) for protocol in protocols) + ' |')
    lines += ['', '![32秒整体对照](figures/success32.png)', '',
              '## 后半段是否仍有效', '',
              '先用0–5秒积累特征；[5,16)为11秒，[16,32)为16秒。两段之间不重置队列、风险窗口或滑动限额。'
              '下表均以各自时段全部到达的正常尝试为分母。', '',
              '| 协议 | 原Q前段 | 原Q后段 | 新Q前段 | 新Q后段 |', '|---|---:|---:|---:|---:|']
    for protocol in protocols:
        t = data['intervals'][protocol]
        values = [t[interval][name]['normal_success'] for name in ('q16', 'q32') for interval in ('early_5_16', 'late_16_32')]
        lines.append('| ' + protocol.upper() + ' | ' + ' | '.join(map(pct, values)) + ' |')
    lines += ['', '![前后段成功率](figures/early-late.png)', '',
              '两段到达的流量组成不同，前后差异不等于时间长度的纯因果效应。需结合限额失败和容量失败判断。', '',
              '## 失败来源', '', '| 协议 | 策略 | 正常成功 | 限额失败 | 容量失败 |', '|---|---|---:|---:|---:|']
    for protocol in protocols:
        for name in ('mlp16_fixed', 'q16', 'mlp32_fixed', 'q32'):
            r = data['summary'][protocol][name]
            lines.append(f'| {protocol.upper()} | {names[name]} | ' + ' | '.join(pct(r[k]) for k in
                         ('normal_success', 'normal_limited', 'normal_capacity_failed')) + ' |')
    lines += ['', '## 原模型在16秒与32秒测试上的表现', '',
              '| 协议 | 历史16秒新种子测试 | 本轮32秒测试 |', '|---|---:|---:|']
    for protocol in protocols:
        lines.append(f'| {protocol.upper()} | {pct(old["summary"][protocol]["q_new"]["normal_success"])} | '
                     f'{pct(data["summary"][protocol]["q16"]["normal_success"])} |')
    lines += ['', '两批测试种子不同，32秒计划也不是旧16秒计划的原样延长。生成器随机数消耗和整回合预算归一化随时长变化，'
              '不能把差值全部归因于回合变长。最公平的控制器比较是本轮同一批32秒事件上的各策略。', '',
              '## MLP本身的识别情况', '', '| 协议 | MLP | 攻击识别率 | 正常误报率 |', '|---|---|---:|---:|']
    for protocol in protocols:
        for tag in ('mlp16', 'mlp32'):
            r = data['classification'][protocol][tag]
            lines.append(f'| {protocol.upper()} | {tag} | {pct(r["attack_recall"])} | {pct(r["normal_false_positive_rate"])} |')
    lines += ['', 'MLP均使用原3个特征、3→32→16→1网络、5秒滑动观察；Q仍每秒决策。'
              '新训练拥有更多窗口和决策步骤，且采集资源安排变化，重训收益不能只归因于时长。'
              '本轮新模型只预定一个训练种子；不据测试挑选种子，也不声称解决了此前SYN种子敏感问题。', '',
              '## 采集质量', '']
    for label, root in [('测试', a.test_data), ('训练/验证', a.train_data)]:
        audit = json.loads((root / 'audit.json').read_text())['summary']
        lines.append(f'- {label}：{audit["episodes"]}回合，{audit["window_samples"]:,}个重叠窗口；抓包内核丢包{audit["capture_drops"]}；'
                     f'攻击调度跳过{audit["attack_deadline_misses"]:,}次、正常调度跳过{audit["normal_deadline_misses"]:,}次。')
    lines += ['', '两核并发质量试跑已整批排除于训练，完整保留其失败及中断记录；正式训练用4核VM的两路独立网络，'
              '每路固定两核，3GB内存。测试采集仍用原2核配置，其中若干回合与质量试跑并行；全部测试回合保留，未按模型成绩删选。', '',
              '每协议测试12回合，但仅4个独立正常场景/重复块。模拟不含动作引发的TCP重传、HTTP反压和跨协议资源竞争；'
              '只能作为这一合成分布和队列模型下的证据。', '',
              '## 文件', '',
              '- summary.json：总体、分时段及MLP分类指标。',
              '- episode-results.json.gz / second-results.json.gz：完整逐回合、逐秒统计。',
              '- mlp-predictions.json.gz：新旧MLP逐窗口风险分数。',
              '- figures/：PNG/PDF，全部成功率纵轴为0–100%。', '']
    (a.evaluation / 'report.md').write_text('\n'.join(lines))
    figures = a.evaluation / 'figures'; figures.mkdir(exist_ok=True)
    font_manager.fontManager.addfont(str(a.font))
    family = font_manager.FontProperties(fname=str(a.font)).get_name()
    plt.rcParams.update({'font.family': family, 'font.size': 11, 'axes.unicode_minus': False,
                         'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#bac4ce',
                         'text.color': '#22313f', 'axes.labelcolor': '#22313f', 'pdf.fonttype': 42})
    def save(fig, name):
        for ext in ('png', 'pdf'):
            fig.savefig(figures / f'{name}.{ext}', dpi=180, facecolor='white')
        plt.close(fig)
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.7), sharey=True)
    fig.subplots_adjust(left=.065, right=.985, top=.77, bottom=.22, wspace=.16)
    fig.suptitle('32秒回合｜原模型与重训模型的正常访问成功率', x=.065, y=.96, ha='left', fontsize=20, weight='bold')
    fig.text(.065, .865, '同一批到达流量、相同容量与额度；前5秒积累特征，随后连续回放27秒。', fontsize=11)
    order = ('global_quota', 'mlp16_fixed', 'q16', 'mlp32_fixed', 'q32')
    labels = ('共享额度', '原MLP固定', '原MLP＋Q', '新MLP固定', '新MLP＋Q')
    for ax, protocol in zip(axes, protocols):
        values = [100*data['summary'][protocol][name]['normal_success'] for name in order]
        ax.bar(range(5), values, color=['#b8c1ca', '#8aabbf', '#2676b5', '#e6bd86', '#d78a32'], width=.65, zorder=3)
        for i, v in enumerate(values):
            ax.text(i, max(2, v-7), f'{v:.1f}%', ha='center', va='center', fontsize=10)
        ax.set_xticks(range(5), labels, rotation=25, ha='right', fontsize=10)
        ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 20)); ax.grid(axis='y', color='#e5eaf0', zorder=0)
        ax.set_title(protocol.upper(), pad=12)
    axes[0].set_ylabel('正常访问成功率（%）')
    fig.text(.065, .035, '新模型只用独立训练/验证数据；测试不调参。结果为队列回放模拟，未部署实时防火墙。', fontsize=10)
    save(fig, 'success32')
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.4), sharey=True)
    fig.subplots_adjust(left=.065, right=.985, top=.77, bottom=.18, wspace=.16)
    fig.suptitle('持续运行检查｜第16秒不重置任何控制状态', x=.065, y=.96, ha='left', fontsize=20, weight='bold')
    fig.text(.065, .865, '分别统计前段[5,16)与后段[16,32)；流量组成会变化，前后差值不是纯时长效应。', fontsize=11)
    for ax, protocol in zip(axes, protocols):
        for j, (name, color, label) in enumerate([('q16', '#2676b5', '原MLP＋原Q'), ('q32', '#d78a32', '新MLP＋新Q')]):
            values = [100*data['intervals'][protocol][interval][name]['normal_success'] for interval in ('early_5_16', 'late_16_32')]
            x = np.arange(2) + (j-.5)*.34
            ax.bar(x, values, width=.32, color=color, zorder=3, label=label)
            for xx, v in zip(x, values): ax.text(xx, max(2, v-7), f'{v:.1f}%', ha='center', va='center', fontsize=10)
        ax.set_xticks([0, 1], ['前段：5–16秒', '后段：16–32秒'])
        ax.set_ylim(0, 100); ax.grid(axis='y', color='#e5eaf0', zorder=0); ax.set_title(protocol.upper())
    axes[0].set_ylabel('正常访问成功率（%）')
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, loc='lower center', bbox_to_anchor=(.76, .065), ncol=2, frameon=False, fontsize=10)
    fig.text(.065, .025, '成功包括通过限额且在模拟服务器1秒期限内完成；被限流和容量不足均算失败。', fontsize=10)
    save(fig, 'early-late')


if __name__ == '__main__':
    main()
