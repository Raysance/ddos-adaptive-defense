"""Matplotlib figures of real captured traffic, not illustrative synthetic waveforms."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager


def main():
    p = argparse.ArgumentParser()
    p.add_argument('dataset')
    p.add_argument('--output', required=True)
    p.add_argument('--font')
    p.add_argument('--profile', default='mixed', choices=['mixed'])
    p.add_argument('--repetition', type=int, default=0)
    p.add_argument('--pattern', choices=['steady', 'pulse', 'switching'])
    a = p.parse_args()
    root, out = Path(a.dataset), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    if a.font:
        font_manager.fontManager.addfont(a.font)
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=a.font).get_name()
    plt.rcParams.update({'axes.unicode_minus': False, 'font.size': 10, 'axes.spines.top': False,
                         'axes.spines.right': False, 'savefig.facecolor': '#fafbfd',
                         'figure.facecolor': '#fafbfd', 'axes.facecolor': '#ffffff'})
    folders = sorted((root / 'episodes').iterdir(), key=lambda f: json.loads((f / 'plan.json').read_text())['difficulty'])
    folders = [f for f in folders if f.name.startswith(a.profile + '-') and f.name.endswith(f'r{a.repetition:02d}')]
    if a.pattern:
        folders = [f for f in folders if json.loads((f / 'plan.json').read_text()).get('pattern') == a.pattern]
    if len(folders) != 3:
        raise ValueError('Plotting needs one matched episode at each difficulty')
    rows = list(csv.DictReader((root / 'features.csv').open()))
    rows = [r for r in rows if r['episode'] in {f.name for f in folders}]
    colors = ['#2679b8', '#de7042']
    names = ['简单', '中等', '困难']
    protocols = ['http', 'syn', 'udp']
    timelines = {f.name: list(csv.DictReader((f / 'timeline.csv').open())) for f in folders}
    fig, axes = plt.subplots(3, 3, figsize=(13.5, 9), sharex=True)
    statistics = []
    for row, protocol in enumerate(protocols):
        key, divisor = ('byte_rate', 1024) if protocol == 'udp' else ('event_rate', 1)
        maximum = max(float(v[key]) / divisor for data in timelines.values() for v in data if v['protocol'] == protocol)
        for col, folder in enumerate(folders):
            ax = axes[row, col]
            for label in (0, 1):
                series = [r for r in timelines[folder.name] if r['protocol'] == protocol and int(r['label']) == label]
                times = np.array([float(r['time']) for r in series])
                values = np.array([float(r[key]) / divisor for r in series])
                ax.step(times, values, where='post', color=colors[label], linewidth=1.3,
                        label='攻击流量' if label else '正常流量')
                ax.fill_between(times, values, step='post', alpha=.10, color=colors[label])
                statistics.append({'difficulty': col + 1, 'protocol': protocol, 'label': label,
                                   'mean_rate': round(float(values.mean()), 3),
                                   'peak_250ms_rate': round(float(values.max()), 3),
                                   'units': 'KiB/s' if protocol == 'udp' else 'requests/s' if protocol == 'http' else 'packets/s'})
            attack = statistics[-1]
            ax.text(.03, .94, f"攻击均值 {attack['mean_rate']:.1f} · 峰值 {attack['peak_250ms_rate']:.0f}",
                    transform=ax.transAxes, va='top', fontsize=9, color='#5b6270')
            ax.set_ylim(0, maximum * 1.2)
            ax.grid(alpha=.16)
            ax.tick_params(axis='x', labelbottom=True)
            ax.set_xlabel('实验时间 / 秒')
            if row == 0:
                ax.set_title(names[col], fontsize=15, pad=12)
            if col == 0:
                ax.set_ylabel({'http': 'HTTP 请求 / 秒', 'syn': 'SYN 包 / 秒', 'udp': 'UDP 入站 KiB / 秒'}[protocol])
    axes[0, 0].legend(loc='upper right', fontsize=8)
    title = {'steady': '持续型', 'pulse': '脉冲型', 'switching': '切换型'}.get(a.pattern, '混合')
    fig.suptitle(f'{title}攻击的实际流量', fontsize=20, x=.07, ha='left', y=.99)
    fig.text(.07, .945, '相同正常访问计划 · 三类流量同时运行 · 每 0.25 秒统计一次 · 三列使用相同纵轴尺度', color='#525d6d')
    fig.tight_layout(rect=(0, 0, 1, .93), h_pad=2)
    fig.savefig(out / 'traffic-pulses.png', dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(3, 3, figsize=(13.5, 9))
    xy = {'http': ('request_rate', 'requests_per_connection', '请求 / 秒', '每条连接的请求数'),
          'syn': ('syn_rate', 'handshake_completion', 'SYN 包 / 秒', '握手完成率'),
          'udp': ('packet_rate', 'byte_rate', 'UDP 包 / 秒', '入站 KiB / 秒')}
    for i, protocol in enumerate(protocols):
        x, y, xlabel, ylabel = xy[protocol]
        allrows = [r for r in rows if r['protocol'] == protocol and r[y] and r[y] != 'nan']
        xmax = max(float(r[x]) for r in allrows) * 1.1
        ymax = max(float(r[y]) for r in allrows) * 1.1 / (1024 if protocol == 'udp' else 1)
        for j in range(3):
            ax = axes[i, j]
            for label in (0, 1):
                subset = [r for r in allrows if int(r['difficulty']) == j + 1 and int(r['label']) == label]
                ax.scatter([float(r[x]) for r in subset], [float(r[y]) / (1024 if protocol == 'udp' else 1) for r in subset],
                           s=17, alpha=.55, c=colors[label], edgecolors='none', label='攻击' if label else '正常')
            ax.set(xlim=(0, xmax), ylim=(-.03 if protocol == 'syn' else 0, max(ymax, 1.05) if protocol == 'syn' else ymax),
                   xlabel=xlabel, ylabel=ylabel if j == 0 else '')
            ax.grid(alpha=.16)
            if i == 0:
                ax.set_title(names[j], fontsize=15)
    axes[0, 0].legend()
    fig.suptitle('MLP 输入数据：正常与攻击是否容易区分', fontsize=19, x=.07, ha='left', y=.99)
    fig.text(.07, .945, '每个点 = 一个来源的最近 5 秒统计；窗口每 1 秒移动。相邻点相关，本图不能代替独立测试准确率。', color='#525d6d')
    fig.tight_layout(rect=(0, 0, 1, .93), h_pad=2)
    fig.savefig(out / 'feature-distributions.png', dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.8), sharex=True)
    for j, folder in enumerate(folders):
        plan = json.loads((folder / 'plan.json').read_text())
        ips = sorted(a['ip'] for a in plan['actors'] if a['role'] == 'attack' and a['protocol'] == 'http')
        counts = np.zeros((len(ips), plan['duration'] * 2))
        for line in (folder / 'http-ingress.jsonl').read_text().splitlines():
            r = json.loads(line)
            t = r['time'] - plan['start']
            if r['ip'] in ips and 0 <= t < plan['duration']:
                counts[ips.index(r['ip']), int(t * 2)] += 1
        axes[j].imshow(counts > 0, aspect='auto', interpolation='nearest', cmap='Oranges', vmin=0, vmax=1,
                       extent=(0, plan['duration'], len(ips) + .5, .5))
        axes[j].set(yticks=range(1, len(ips) + 1), xlabel='时间 / 秒', ylabel='来源编号' if j == 0 else '')
        axes[j].set_title(f'{names[j]} · {len(ips)} 个候选来源')
    fig.suptitle('HTTP 攻击来源的活跃与轮换', fontsize=19, x=.07, ha='left')
    fig.text(.07, .875, '橙色 = 该来源在这 0.5 秒内有实际请求到达；编号仅用于展示，不作为模型输入。', color='#525d6d')
    fig.tight_layout(rect=(0, 0, 1, .85))
    fig.savefig(out / 'source-activity.png', dpi=160)
    plt.close(fig)
    (out / 'measured-rates.json').write_text(json.dumps(statistics, ensure_ascii=False, indent=2))
    print(json.dumps(statistics, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
