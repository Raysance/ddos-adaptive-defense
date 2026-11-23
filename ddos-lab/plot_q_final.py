"""Full-scale scientific figures from archived evaluation; no fitting or smoothing."""
import argparse
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import ListedColormap, BoundaryNorm


def save(fig, folder, name):
    fig.savefig(folder / (name + '.png'), dpi=180, facecolor='white')
    fig.savefig(folder / (name + '.pdf'), facecolor='white')
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('final', type=Path)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--font', type=Path, required=True)
    a = p.parse_args()
    font_manager.fontManager.addfont(str(a.font))
    family = font_manager.FontProperties(fname=str(a.font)).get_name()
    plt.rcParams.update({'font.family': family, 'font.size': 11, 'axes.unicode_minus': False,
                         'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.edgecolor': '#bcc4cc', 'text.color': '#22313f',
                         'axes.labelcolor': '#22313f', 'xtick.color': '#536273',
                         'ytick.color': '#536273', 'pdf.fonttype': 42})
    folder = a.final / 'figures'
    folder.mkdir(exist_ok=True)
    spec = json.loads((a.final / 'selection.json').read_text())
    protocols = ('http', 'syn', 'udp')
    names = ('共享额度', '旧 Q', 'MLP 固定', '风险先验', '新 Q')
    policies = ('global_quota', 'q_old', 'mlp_static', 'untrained_prior', 'q_new')
    colors = ('#b8c1ca', '#9eabb9', '#2676b5', '#8aabbf', '#d78a32')
    for label, title in [('new_seed_test', '新种子流量'), ('reused_test', '原留出集复评')]:
        data = json.loads((a.final / label / 'summary.json').read_text())
        fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.6), sharey=True)
        fig.subplots_adjust(left=.065, right=.985, top=.76, bottom=.21, wspace=.16)
        fig.suptitle(f'{title}｜正常访问成功率', x=.065, y=.96, ha='left', fontsize=20, weight='bold')
        fig.text(.065, .865, '冻结 MLP 与服务器容量，同一批到达流量比较五种策略；结果来自队列回放模拟。', fontsize=11)
        for ax, protocol in zip(axes, protocols):
            values = [100 * data['summary'][protocol][name]['normal_success'] for name in policies]
            ax.bar(range(5), values, color=colors, width=.65, zorder=3)
            for i, v in enumerate(values):
                ax.text(i, max(1, v - 7), f'{v:.1f}%', ha='center', va='center', fontsize=10, color='#142c3c')
            sensitivity = [100 * r['normal_success'] for n, r in data['summary'][protocol].items() if n.startswith('q_seed_')]
            if sensitivity:
                ax.scatter(np.linspace(3.86, 4.14, len(sensitivity)), sensitivity, s=24,
                           facecolors='white', edgecolors='#475665', linewidths=1.2, zorder=4)
            ax.set_xticks(range(5), names, rotation=20, ha='right', fontsize=10)
            ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 20))
            ax.grid(axis='y', color='#e5eaf0', zorder=0)
            attempts = data['summary'][protocol]['q_new']['normal_attempts']
            ax.set_title(f'{protocol.upper()}  ·  {attempts:,} 次正常尝试', fontsize=12, pad=13)
        axes[0].set_ylabel('成功访问 / 正常尝试（%）')
        fig.text(.065, .035, '白点为另外两个训练种子的结果，未据此挑选主种子。风险先验未训练，用于区分人工约束和学习的贡献。', fontsize=10, color='#536273')
        save(fig, folder, label + '-success')

    fig, axes = plt.subplots(3, 3, figsize=(13.2, 12))
    fig.subplots_adjust(left=.11, right=.97, top=.87, bottom=.10, wspace=.31, hspace=.34)
    fig.suptitle('Q 表实际选档｜风险、负载和上一档', x=.11, y=.97, ha='left', fontsize=21, weight='bold')
    fig.text(.11, .923, '数字为每 IP 最近 1 秒额度。方向一致性由显式约束保证；原始 Q 值另行保存。', fontsize=11)
    cmap = ListedColormap(['#d7e7f3', '#76a8cc', '#d78a32'])
    norm = BoundaryNorm([-.5, .5, 1.5, 2.5], 3)
    risklabels = ['[0,.25)', '[.25,.5)', '[.5,.75)', '[.75,1]']
    loadlabels = ['[0,.3)', '[.3,.6)', '[.6,.9)', '[.9,1]']
    for col, protocol in enumerate(protocols):
        policy = np.load(a.final / protocol / 'policy.npy').reshape(4, 4, 3)
        visits = np.load(a.final / protocol / 'visits.npy').sum(axis=1).reshape(4, 4, 3)
        limits = spec['calibration'][protocol]['limits']
        for old in range(3):
            ax = axes[old, col]
            ax.imshow(policy[:, :, old], cmap=cmap, norm=norm, aspect='auto', origin='upper')
            for r in range(4):
                for load in range(4):
                    action = policy[r, load, old]
                    value = limits[action]
                    suffix = '*' if visits[r, load, old] == 0 else ''
                    ax.text(load, r, f'{value:g}{suffix}', ha='center', va='center', fontsize=12, color='#173448')
            ax.set_xticks(range(4), loadlabels, fontsize=9)
            ax.set_yticks(range(4), risklabels, fontsize=9)
            ax.set_title(f'{protocol.upper()} · 当前{("宽松", "中档", "严格")[old]}', fontsize=12, pad=10)
            if col == 0: ax.set_ylabel('MLP 风险分数', fontsize=10)
            if old == 2: ax.set_xlabel('队列压力（预计剩余处理秒数 / 1 秒）', fontsize=9)
    fig.text(.11, .045, '浅蓝 = 宽松，蓝 = 中档，橙 = 严格。* = 训练未访问的状态，动作受先验和约束影响。', fontsize=10)
    fig.text(.11, .020, 'HTTP：请求；SYN：包（5.5 额度最多容纳 5 包）；UDP：IP 字节。', fontsize=10)
    save(fig, folder, 'action-tables')

    fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.3), sharey=True)
    fig.subplots_adjust(left=.065, right=.985, top=.76, bottom=.19, wspace=.18)
    fig.suptitle('训练过程｜验证成功率并非随训练持续上升', x=.065, y=.96, ha='left', fontsize=20, weight='bold')
    fig.text(.065, .865, '每 5 遍检查一次验证集；只在正遍数中选检查点，未训练先验保留作对照。', fontsize=11)
    for ax, protocol in zip(axes, protocols):
        history = json.loads((a.candidate / protocol / 'training-history.json').read_text())
        points = [r for r in history if 'validation' in r]
        ax.plot([r['pass'] for r in points], [100*r['validation']['normal_success'] for r in points],
                color='#2676b5', marker='.', linewidth=1.7)
        ax.axhline(100*history[0]['validation']['normal_success'], linestyle='--', color='#a9b2bd', linewidth=1.2)
        chosen = spec['protocols'][protocol]
        ax.scatter([chosen['selected_pass']], [100*chosen['validation']['normal_success']],
                   color='#d78a32', s=60, zorder=4)
        ax.set_title(protocol.upper()); ax.set_xlabel('训练遍数')
        ax.set_ylim(0, 100); ax.set_xlim(0, 80)
        ax.grid(color='#e5eaf0')
    axes[0].set_ylabel('正常访问成功率（%）')
    fig.text(.065, .035, '蓝线：训练后的验证结果；灰色虚线：未训练风险先验；橙点：冻结的已训练检查点。坐标均为 0–100%。', fontsize=10)
    save(fig, folder, 'validation-history')


if __name__ == '__main__':
    main()
