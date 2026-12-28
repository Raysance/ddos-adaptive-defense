"""Full-scale plots and auditable report for the 180-second frozen test."""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from evaluation.evaluate_q_long import POLICIES, PROTOCOLS, intervals
from qlearning.train_q_v4 import pool

NAMES = {'global_quota': 'naive共享额度', 'mlp_fixed': 'MLP固定限额',
         'risk_prior': '未训练风险策略', 'q_frozen': 'MLP＋冻结Q'}
COLORS = {'global_quota': '#aab5bf', 'mlp_fixed': '#2676b5', 'risk_prior': '#83a99b', 'q_frozen': '#d78a32'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('evaluation', type=Path)
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--font', type=Path, required=True)
    a = p.parse_args()
    data = json.loads((a.evaluation / 'summary.json').read_text())
    audit = json.loads((a.dataset / 'audit.json').read_text())
    with gzip.open(a.evaluation / 'second-results.json.gz', 'rt') as stream: steps = json.load(stream)
    with gzip.open(a.evaluation / 'transition-results.json.gz', 'rt') as stream: transitions = json.load(stream)
    figures = a.evaluation / 'figures'; figures.mkdir(exist_ok=True)
    font_manager.fontManager.addfont(str(a.font))
    plt.rcParams.update({'font.family': font_manager.FontProperties(fname=str(a.font)).get_name(),
                        'font.size': 11, 'axes.unicode_minus': False, 'axes.spines.top': False,
                        'axes.spines.right': False, 'axes.edgecolor': '#bac4ce', 'text.color': '#22313f',
                        'axes.labelcolor': '#22313f', 'pdf.fonttype': 42})
    def save(fig, name):
        for ext in ('png', 'pdf'): fig.savefig(figures / f'{name}.{ext}', dpi=180, facecolor='white')
        plt.close(fig)
    def canvas(title, subtitle, *, bottom=.18):
        fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.6), sharey=True)
        fig.subplots_adjust(left=.065, right=.985, top=.76, bottom=bottom, wspace=.17)
        fig.suptitle(title, x=.065, y=.96, ha='left', fontsize=20, weight='bold')
        fig.text(.065, .865, subtitle, fontsize=11)
        for ax, protocol in zip(axes, PROTOCOLS):
            ax.set_title(protocol.upper(), pad=10)
            ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 20)); ax.grid(axis='y', color='#e5eaf0', zorder=0)
        axes[0].set_ylabel('正常访问成功率（%）')
        return fig, axes
    fig, axes = canvas('180秒持续运行｜冻结模型的整体表现', '36个测试回合；同一实际到达流量、相同服务器容量、相同限额档位。', bottom=.22)
    for ax, protocol in zip(axes, PROTOCOLS):
        values = [100*data['summary'][protocol][name]['normal_success'] for name in POLICIES]
        ax.bar(range(4), values, color=[COLORS[n] for n in POLICIES], width=.65, zorder=3)
        for i, value in enumerate(values): ax.text(i, max(2, value-7), f'{value:.1f}%', ha='center', va='center', fontsize=10)
        ax.set_xticks(range(4), ['共享额度', '固定MLP', '风险先验', 'MLP＋Q'], rotation=20, ha='right')
    fig.text(.065, .035, '16秒训练的模型全部冻结；无测试调参。真实抓包后的队列回放模拟，尚非在线防火墙。', fontsize=10)
    save(fig, 'success180')
    fig, axes = canvas('后半段是否退化｜每10秒正常访问成功率', '前5秒积累特征；随后连续控制175秒，期间不重置队列、风险窗口或滑动限额。', bottom=.24)
    for ax, protocol in zip(axes, PROTOCOLS):
        bins = data['ten_second_bins'][protocol]
        for name in POLICIES:
            ax.plot([(b['start']+b['end'])/2 for b in bins],
                    [100*b['policies'][name]['normal_success'] for b in bins],
                    color=COLORS[name], label=NAMES[name], linewidth=2 if name == 'q_frozen' else 1.6,
                    linestyle='--' if name == 'risk_prior' else '-', marker='o', markersize=3)
        ax.set_xlim(0, 180); ax.set_xticks([0, 60, 120, 180]); ax.set_xlabel('回合时间（秒）')
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, loc='lower center', bbox_to_anchor=(.51, .055), ncol=4, frameon=False)
    fig.text(.065, .015, '同一时间格按全部正常尝试数加权；末格[175,180)仅5秒。流量组成变化会影响曲线。', fontsize=10)
    save(fig, 'timeline180')
    fig, axes = canvas('预先指定回合｜困难混合流量的3分钟轨迹', 'mixed-switching-d3-r00，在采集前指定；单回合用于解释动态，不代表全部实验。', bottom=.24)
    for ax, protocol in zip(axes, PROTOCOLS):
        for name in POLICIES:
            y = []
            for low, high in intervals():
                selected = [r for r in steps if r['episode'] == data['prespecified_example'] and
                            r['protocol'] == protocol and r['policy'] == name and low <= r['second'] < high]
                stats = pool(selected)
                y.append(100*stats['normal_success'] if stats['normal_attempts'] else np.nan)
            ax.plot([(low+high)/2 for low, high in intervals()], y, color=COLORS[name], label=NAMES[name],
                    linewidth=2 if name == 'q_frozen' else 1.6, linestyle='--' if name == 'risk_prior' else '-')
        ax.set_xlim(0, 180); ax.set_xticks([0, 60, 120, 180]); ax.set_xlabel('回合时间（秒）')
    fig.legend(handles, labels, loc='lower center', bbox_to_anchor=(.51, .045), ncol=4, frameon=False)
    save(fig, 'prespecified-example180')
    pct = lambda value: f'{100*value:.2f}%'
    lines = ['# 180秒持续运行：冻结MLP与Q表', '',
             '36个全新测试回合，四场景×三难度×三个重复，每回合180秒。原16秒训练的v4 MLP和Q-v4动作表冻结，'
             '没有重训、调阈值或根据本轮结果挑模型。所有控制器使用同一实际到达流量。', '',
             '## 整体正常成功率', '', '| 策略 | HTTP | SYN | UDP |', '|---|---:|---:|---:|']
    for name in POLICIES:
        lines.append('| ' + NAMES[name] + ' | ' + ' | '.join(pct(data['summary'][p][name]['normal_success']) for p in PROTOCOLS) + ' |')
    differences = {p: 100*(data['summary'][p]['q_frozen']['normal_success']-data['summary'][p]['mlp_fixed']['normal_success']) for p in PROTOCOLS}
    hard_udp = data['difficulties']['udp']['3']
    lines += ['', 'Q相对固定MLP的整体差值为' + '、'.join(f'{p.upper()} {differences[p]:+.2f}个百分点' for p in PROTOCOLS) + '。'
              f'UDP困难档为{pct(hard_udp["q_frozen"]["normal_success"])}对{pct(hard_udp["mlp_fixed"]["normal_success"])}，'
              '增益很小；整体优势不能推广为每种协议、每档难度都明显改善。']
    lines += ['', '“未训练风险策略”仍使用训练好的MLP，只是选限额时不用学到的Q表：风险<0.25选宽松，'
              '0.25≤风险<0.75选中等，风险≥0.75选严格；每秒最多调整一档，不根据服务器负载改变目标档位。'
              '它沿用Q方案的风险分档和切换限制，用于单独检查学习Q表的收益。'
              '“MLP固定限额”对照则以1/3、2/3分风险，直接映射到三档，没有上述每次最多调一档的限制。']
    prior_gains = {p: 100*(data['summary'][p]['q_frozen']['normal_success']-data['summary'][p]['risk_prior']['normal_success']) for p in PROTOCOLS}
    lines += ['', '相对人工风险策略，Q的整体增益为' + '、'.join(f'{p.upper()} {prior_gains[p]:+.2f}个百分点' for p in PROTOCOLS) + '。'
              'SYN额外收益很小，UDP收益主要来自简单和中等档。这轮不支持“越困难，Q优势越大”，'
              '也没有与精心调优的负载反馈规则比较，不能声称Q不可替代或优于所有人工策略。']
    lines += ['', '![整体对照](figures/success180.png)', '', '## 最后一分钟是否仍有效', '',
              '第1分钟只计算[5,60)，第2、3分钟分别为[60,120)、[120,180)。所有正常请求以其到达时刻分组，'
              '允许等待最后请求的完成/超时结果，不因回合结束漏算失败。', '',
              '| 协议 | Q第1分钟 | Q第2分钟 | Q第3分钟 | 第3分钟固定MLP | 第3分钟风险先验 | 第3分钟共享额度 |',
              '|---|---:|---:|---:|---:|---:|---:|']
    for protocol in PROTOCOLS:
        m = data['minutes'][protocol]
        values = [m[f'minute{i}']['policies']['q_frozen']['normal_success'] for i in (1, 2, 3)]
        values += [m['minute3']['policies'][n]['normal_success'] for n in ('mlp_fixed', 'risk_prior', 'global_quota')]
        lines.append('| ' + protocol.upper() + ' | ' + ' | '.join(map(pct, values)) + ' |')
    lines += ['', '![10秒时间曲线](figures/timeline180.png)', '', '## 成功、限额失败与容量失败', '',
              '成功必须同时通过限额、并在模拟服务器的1秒期限内完成。以下三项以所有实际到达的正常尝试为分母，相加为100%。', '',
              '| 协议 | 策略 | 正常成功 | 限额失败 | 容量失败 | 平均队列压力 | 切档比例 |', '|---|---|---:|---:|---:|---:|---:|']
    for protocol in PROTOCOLS:
        for name in POLICIES:
            r = data['summary'][protocol][name]
            lines.append(f'| {protocol.upper()} | {NAMES[name]} | ' + ' | '.join(pct(r[k]) for k in
                         ('normal_success', 'normal_limited', 'normal_capacity_failed', 'queue_pressure', 'switch_rate')) + ' |')
    lines += ['', '共享额度没有逐IP档位，所以切档比例为0。平均队列压力是模拟排队工作量除以处理能力后的等待秒数（再按1秒期限归一化），'
              '并非宿主机CPU占用。', '', '## 各难度与独立重复', '',
              '| 协议 | 难度 | 固定MLP | 风险先验 | 冻结Q |', '|---|---:|---:|---:|---:|']
    for protocol in PROTOCOLS:
        for d in ('1', '2', '3'):
            lines.append(f'| {protocol.upper()} | {d} | ' + ' | '.join(pct(data['difficulties'][protocol][d][n]['normal_success'])
                         for n in ('mlp_fixed', 'risk_prior', 'q_frozen')) + ' |')
    lines += ['', '每协议18个回合，但三个难度共用同一正常计划，因此只有6个独立正常场景/重复块。'
              '下表按块配对，报告Q相对固定MLP的差值范围；不把重叠窗口或同一块的三档难度当成独立样本。', '',
              '| 协议 | Q优于固定MLP的块数 | 最小差值（百分点） | 最大差值（百分点） |', '|---|---:|---:|---:|']
    for protocol in PROTOCOLS:
        differences = [100*(b['q_frozen']['normal_success']-b['mlp_fixed']['normal_success']) for b in data['independent_normal_blocks'][protocol].values()]
        lines.append(f'| {protocol.upper()} | {sum(v>0 for v in differences)}/6 | {min(differences):+.2f} | {max(differences):+.2f} |')
    lines += ['', '## 攻击模式切换前后（描述性）', '',
              '仅选前段至少5秒、后段至少10秒的计划模式边界。边界向上取整至下一整秒（误差不足1秒），'
              '统计前5秒、后0–5秒和后5–10秒。真实发包存在调度偏差，且正常流量也变化；'
              '这些结果不是因果恢复时间，多个边界也不独立。计划信息仅用于事后分析，从未传给控制器。', '',
              '| 协议 | 策略 | 边界数 | 前5秒成功 | 后0–5秒成功 | 后5–10秒成功 |', '|---|---|---:|---:|---:|---:|']
    for protocol in PROTOCOLS:
        for name in ('mlp_fixed', 'q_frozen'):
            values, counts = [], []
            for interval in ('before', 'after_0_5', 'after_5_10'):
                selected = [r for r in transitions if r['protocol'] == protocol and r['policy'] == name and r['interval'] == interval]
                denominator = sum(r['normal_attempts'] for r in selected)
                values.append(pct(sum((r['normal_success'] or 0)*r['normal_attempts'] for r in selected)/denominator) if denominator else '无样本')
                counts.append(len(selected))
            assert len(set(counts)) == 1
            lines.append(f'| {protocol.upper()} | {NAMES[name]} | {counts[0]} | ' + ' | '.join(values) + ' |')
    lines += ['', '## 预先指定示例', '', '![预定困难混合回合](figures/prespecified-example180.png)', '',
              '## 容量和采集质量', '', '| 协议 | 服务器每秒容量 | 每IP宽松/中等/严格额度（1秒滑窗） |', '|---|---:|---|']
    for protocol in PROTOCOLS:
        c = data['calibration'][protocol]
        lines.append(f'| {protocol.upper()} | {c["capacity"]} | {c["limits"]} |')
    s = audit['summary']
    lines += ['', f'HTTP单位为请求，SYN为包，UDP为IP字节。{s["episodes"]}回合、{s["window_samples"]:,}个重叠特征窗口；'
              f'抓包内核丢包{s["capture_drops"]}；攻击调度跳过{s["attack_deadline_misses"]:,}次，正常调度跳过{s["normal_deadline_misses"]:,}次。'
              '这些跳过没有伪装成已到达流量，也未按模型成绩筛除回合。逐回合实测速率相对计划偏差及CPU/内存见audit.json。', '',
              '四核VM，两路独立namespace，每路固定两核；3GB内存。仅运行副本扩大时长与累计事件数上限，每秒速率和其他分布未修改。', '',
              '## 结论边界', '',
              '- 这是实际抓包后的动作相关队列回放，未部署实时防火墙；没有模拟动作引起的TCP重传、HTTP反压和跨协议共享资源竞争。',
              '- 前5秒仅积累MLP特征；队列在第5秒从空状态开始，此后175秒不重置。按到达时刻归属成功与失败。',
              '- Q-v4的单调性、最多跨一档及无循环约束是显式加入的先验，不是全部由强化学习自己发现；保留未训练风险策略对照。',
              '- 180秒计划因随机数消耗与全回合预算归一化，并不是16/32秒的同一前缀。跨批差值不能完全解释为时长效应。',
              '- 本轮只检验当前合成分布上的持续控制，不能由3分钟推断长期真实网络部署效果。', '',
              '全部原始到达、计划、特征、逐秒结果和哈希均归档；失败与不占优的结果同样保留。', '']
    (a.evaluation / 'report.md').write_text('\n'.join(lines))


if __name__ == '__main__':
    main()
