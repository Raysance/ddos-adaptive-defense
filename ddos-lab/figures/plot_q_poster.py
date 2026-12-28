"""Four descriptive poster figures from frozen 180-second results; no fitting."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import zipfile
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import FancyBboxPatch

PROTOCOLS = ('http', 'syn', 'udp')
MANUAL, Q = 'risk_prior', 'q_frozen'
BLUE, ORANGE, GREEN = '#2676b5', '#d78a32', '#709d93'
INK, MUTED, GRID, RED = '#22313f', '#607180', '#e5eaf0', '#b85e54'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_gzip(path):
    with gzip.open(path, 'rt') as f:
        return json.load(f)


def csv_out(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)


def collect(source):
    summary = json.loads((source / 'summary.json').read_text())
    episodes = read_gzip(source / 'episode-results.json.gz')
    seconds = read_gzip(source / 'second-results.json.gz')
    assert len(episodes) == 216 and len(seconds) == 37800
    totals, cumulative, paired, minutes = [], [], [], []
    for p in PROTOCOLS:
        rows = {name: [r for r in episodes if r['protocol'] == p and r['policy'] == name] for name in (MANUAL, Q)}
        assert all(len(group) == 18 for group in rows.values())
        a = {k: sum(r[k] for r in rows[MANUAL]) for k in ('probe_attempts', 'probe_successes', 'normal_limited', 'normal_capacity_failed', 'attack_units', 'attack_admitted_units')}
        b = {k: sum(r[k] for r in rows[Q]) for k in a}
        n = a['probe_attempts']; assert n == b['probe_attempts'] > 0
        for name, values in ((MANUAL, a), (Q, b)):
            assert values['probe_attempts'] == values['probe_successes'] + values['normal_limited'] + values['normal_capacity_failed']
            assert np.isclose(values['probe_successes']/n, summary['summary'][p][name]['normal_success'])
        af, bf = n-a['probe_successes'], n-b['probe_successes']
        extra = b['probe_successes']-a['probe_successes']
        quota, capacity = a['normal_limited']-b['normal_limited'], a['normal_capacity_failed']-b['normal_capacity_failed']
        assert extra == quota + capacity
        totals.append({'protocol': p, 'normal_attempts': n, 'manual_successes': a['probe_successes'],
            'q_successes': b['probe_successes'], 'manual_failures': af, 'q_failures': bf,
            'manual_failure_pct': 100*af/n, 'q_failure_pct': 100*bf/n,
            'relative_failure_reduction_pct': 100*(af-bf)/af,
            'success_gain_pp': 100*extra/n, 'extra_successes': extra, 'extra_successes_per_1000': 1000*extra/n,
            'quota_failure_reduction_per_1000': 1000*quota/n, 'capacity_failure_reduction_per_1000': 1000*capacity/n,
            'manual_attack_admitted_pct': 100*a['attack_admitted_units']/a['attack_units'],
            'q_attack_admitted_pct': 100*b['attack_admitted_units']/b['attack_units'],
            'manual_queue_pressure_pct': 100*summary['summary'][p][MANUAL]['queue_pressure'],
            'q_queue_pressure_pct': 100*summary['summary'][p][Q]['queue_pressure']})
        # Pair actual observed counts, not rounded percentages, within each second.
        p_steps = [r for r in seconds if r['protocol'] == p and r['policy'] in (MANUAL, Q)]
        cumulative_extra = cumulative_attempts = 0
        cumulative.append({'protocol': p, 'window_end': 5, 'cumulative_extra_successes': 0,
                           'cumulative_attempts': 0, 'full_run_normal_attempts': n, 'cumulative_extra_per_1000_full_run': 0.})
        for second in range(5, 180):
            subset = {name: [r for r in p_steps if r['policy'] == name and r['second'] == second] for name in (MANUAL, Q)}
            assert all(len(group) == 18 for group in subset.values())
            attempts = {name: sum(r['probe_attempts'] for r in group) for name, group in subset.items()}
            assert attempts[MANUAL] == attempts[Q]
            cumulative_attempts += attempts[MANUAL]
            cumulative_extra += sum(r['probe_successes'] for r in subset[Q])-sum(r['probe_successes'] for r in subset[MANUAL])
            cumulative.append({'protocol': p, 'window_end': second+1, 'cumulative_extra_successes': cumulative_extra,
                               'cumulative_attempts': cumulative_attempts, 'full_run_normal_attempts': n,
                               'cumulative_extra_per_1000_full_run': 1000*cumulative_extra/n})
        assert cumulative_attempts == n and cumulative_extra == extra
        for profile in (p, 'mixed'):
            for repetition in range(3):
                for difficulty in (1, 2, 3):
                    name = f'{profile}-switching-d{difficulty}-r{repetition:02d}'
                    aa = next(r for r in rows[MANUAL] if r['episode'] == name)
                    bb = next(r for r in rows[Q] if r['episode'] == name)
                    assert aa['probe_attempts'] == bb['probe_attempts']
                    paired.append({'protocol': p, 'episode': name, 'profile': profile, 'repetition': repetition+1,
                        'difficulty': difficulty, 'normal_seed_block': aa['normal_seed_block'],
                        'normal_attempts': aa['probe_attempts'], 'manual_successes': aa['probe_successes'],
                        'q_successes': bb['probe_successes'],
                        'gain_pp': 100*(bb['probe_successes']-aa['probe_successes'])/aa['probe_attempts']})
        assert len({r['normal_seed_block'] for r in paired if r['protocol'] == p}) == 6
        for minute, (low, high) in enumerate(((5, 60), (60, 120), (120, 180)), 1):
            ss = {name: [r for r in p_steps if r['policy'] == name and low <= r['second'] < high] for name in (MANUAL, Q)}
            nn = sum(r['probe_attempts'] for r in ss[MANUAL])
            delta = sum(r['probe_successes'] for r in ss[Q])-sum(r['probe_successes'] for r in ss[MANUAL])
            expected = summary['minutes'][p][f'minute{minute}']['policies']
            assert np.isclose(delta/nn, expected[Q]['normal_success']-expected[MANUAL]['normal_success'])
            minutes.append({'protocol': p, 'minute': minute, 'start': low, 'end': high,
                            'normal_attempts': nn, 'extra_successes': delta, 'extra_successes_per_1000_segment': 1000*delta/nn})
    return totals, cumulative, paired, minutes


def canvas(number, title, subtitle):
    fig = plt.figure(figsize=(16, 9), facecolor='white')
    fig.text(.055, .95, f'{number:02d}  /  冻结模型 · 180秒测试', color=MUTED, fontsize=12)
    fig.text(.055, .883, title, fontsize=25, weight='bold', color=INK)
    fig.text(.055, .825, subtitle, fontsize=12.7, color=MUTED)
    return fig


def footer(fig, text):
    fig.text(.055, .045, text, fontsize=10.5, color=MUTED)


def outcome(totals):
    fig = canvas(1, '正常访问的失败，减少了多少？', '主对照：训练好的MLP＋人工分档限额。两组使用相同到达流量、容量与额度。')
    for i, r in enumerate(totals):
        x = .055 + i*.315
        fig.add_artist(FancyBboxPatch((x, .205), .285, .56, boxstyle='round,pad=0.008,rounding_size=0.012',
                       transform=fig.transFigure, facecolor='#f5f7fa', edgecolor='#e1e6ec', linewidth=.8, zorder=0))
        fig.text(x+.023, .713, r['protocol'].upper(), fontsize=18, weight='bold')
        fig.text(x+.023, .625, f'{r["relative_failure_reduction_pct"]:.1f}%', fontsize=43, color=ORANGE, weight='bold')
        fig.text(x+.023, .583, '正常失败的相对降幅', fontsize=13, color=MUTED)
        fig.text(x+.023, .532, f'{r["manual_failure_pct"]:.2f}%  →  {r["q_failure_pct"]:.2f}%', fontsize=17)
        ax = fig.add_axes([x+.062, .335, .197, .145], facecolor='none')
        ax.barh([1, 0], [100, 100], height=.30, color='#e2e8ee')
        ax.barh([1, 0], [r['manual_failure_pct'], r['q_failure_pct']], height=.30, color=[BLUE, ORANGE])
        ax.set_yticks([1, 0], ['人工', 'Q'], fontsize=11)
        ax.set_xlim(0, 100); ax.set_ylim(-.5, 1.6); ax.set_xticks([0, 50, 100], ['0', '50', '100%'], fontsize=10)
        ax.tick_params(axis='y', length=0, pad=8); ax.spines[['left', 'right', 'top']].set_visible(False)
        fig.text(x+.023, .272, f'对应成功率：+{r["success_gain_pp"]:.2f} 个百分点', fontsize=12)
        fig.text(x+.023, .232, f'正常尝试数 N = {r["normal_attempts"]:,}', fontsize=11, color=MUTED)
    fig.text(.055, .143, '蓝：人工策略的失败部分    橙：Q策略的失败部分    浅灰：正常成功部分', fontsize=12, color=MUTED)
    fig.text(.055, .098, '相对降幅 =（人工失败率 − Q失败率）÷ 人工失败率；失败包括被限流和因容量不足而超时。', fontsize=11.5)
    footer(fig, '36回合 × 180秒；模型冻结、测试不调参。结果来自真实抓包后的队列回放，尚非在线防火墙实验。')
    return fig


def decomposition(totals):
    fig = canvas(2, '多完成的正常请求，从哪里来？', '统一折算到每1,000次正常尝试；三个分量直接由同一批请求的结果计数相减。')
    for i, r in enumerate(totals):
        ax = fig.add_axes([.08+i*.305, .32, .255, .40])
        gain, cost, net = (r[k] for k in ('quota_failure_reduction_per_1000', 'capacity_failure_reduction_per_1000', 'extra_successes_per_1000'))
        assert np.isclose(gain+cost, net)
        ax.bar(0, gain, width=.58, color=BLUE, zorder=3)
        ax.bar(1, abs(cost), bottom=min(gain, net), width=.58, color=BLUE if cost>=0 else RED, zorder=3)
        ax.bar(2, net, width=.58, color=ORANGE, zorder=3)
        for j, (height, label) in enumerate(((gain, gain), (max(gain, net), cost), (net, net))):
            ax.text(j, height+4, f'{label:+.1f}', ha='center', fontsize=14, weight='bold')
        if gain == 0: ax.plot([-.29, .29], [0, 0], color=BLUE, linewidth=3, clip_on=False)
        ax.plot([.29, .71], [gain, gain], '--', color='#9daab6', linewidth=1)
        ax.plot([1.29, 1.71], [net, net], '--', color='#9daab6', linewidth=1)
        ax.set_xticks([0, 1, 2], ['限流失败\n净减少', '容量失败\n净减少', '正常成功\n净增加'], fontsize=11.5)
        ax.set_ylim(0, 100); ax.set_yticks([0, 25, 50, 75, 100]); ax.grid(axis='y', color=GRID, zorder=0)
        ax.set_title(r['protocol'].upper(), fontsize=18, pad=18, weight='bold')
        if i == 0: ax.set_ylabel('每1,000次正常尝试的净变化（次）', fontsize=12)
        else: ax.set_yticklabels([])
        fig.text(.08+i*.305, .231, f'攻击通过：{r["manual_attack_admitted_pct"]:.2f}% → {r["q_attack_admitted_pct"]:.2f}%', fontsize=12)
        fig.text(.08+i*.305, .189, f'队列压力：{r["manual_queue_pressure_pct"]:.2f}% → {r["q_queue_pressure_pct"]:.2f}%', fontsize=12, color=MUTED)
    fig.text(.055, .118, '净成功增加 = 限流失败净减少 + 容量失败净减少。红色负值表示该类失败增多；这里展示净差，不追认具体被挽救的请求。', fontsize=11)
    footer(fig, '箭头为人工 → Q。攻击通过指穿过限流器的攻击工作量（HTTP请求 / SYN包 / UDP字节）；队列压力为归一化等待量。')
    return fig


def sustained(cumulative, minutes):
    fig = canvas(3, '服务收益能否在三分钟内持续积累？', '纵轴为累计净增加的正常成功次数，按该协议完整测试中的正常尝试总数折算到每1,000次。')
    ax = fig.add_axes([.08, .275, .83, .44])
    colors = dict(zip(PROTOCOLS, (BLUE, GREEN, ORANGE)))
    for p in PROTOCOLS:
        rows = [r for r in cumulative if r['protocol'] == p]
        x = [r['window_end'] for r in rows]; y = [r['cumulative_extra_per_1000_full_run'] for r in rows]
        ax.plot(x, y, color=colors[p], linewidth=2.8, label=p.upper())
        ax.scatter([180], [y[-1]], color=colors[p], s=34, zorder=4)
        ax.text(184, y[-1], f'+{y[-1]:.1f}', color=colors[p], va='center', fontsize=15, weight='bold')
    low = min(0., min(r['cumulative_extra_per_1000_full_run'] for r in cumulative))
    ax.set_ylim(min(-5, math.floor(low/20)*20), 100); ax.set_xlim(0, 202)
    ax.set_xticks([0, 30, 60, 90, 120, 150, 180]); ax.set_yticks([0, 25, 50, 75, 100])
    ax.axhline(0, color='#8e9ba8', linewidth=1.1); ax.grid(axis='both', color=GRID, linewidth=.8)
    ax.set_xlabel('回合时间（秒）', fontsize=12); ax.set_ylabel('累计净成功增量（每1,000次正常尝试）', fontsize=12)
    ax.legend(loc='lower left', bbox_to_anchor=(0., 1.01), ncol=3, frameon=False, fontsize=13)
    last = {p: next(r['extra_successes_per_1000_segment'] for r in minutes if r['protocol']==p and r['minute']==3) for p in PROTOCOLS}
    fig.text(.08, .17, '最后一分钟，同段每1,000次正常尝试多成功：  ' + '    /    '.join(f'{p.upper()}  {last[p]:+.1f}次' for p in PROTOCOLS), fontsize=13)
    fig.text(.055, .105, '逐秒累计、无平滑；曲线累加不代表瞬时收益变强。最后一分钟的数字使用该分钟自身的尝试数作分母。', fontsize=11.5)
    footer(fig, '起点为第5秒，此前只积累MLP特征；之后连续控制175秒，未在中间重置队列或限额。')
    return fig


def consistency(paired):
    fig = canvas(4, '收益是否只来自少数好看的回合？', '全部54个协议回合逐一配对：格内数值 = Q正常成功率 − 人工策略正常成功率（百分点）。')
    bound = max(5, 5*math.ceil(max(abs(r['gain_pp']) for r in paired)/5))
    cmap = LinearSegmentedColormap.from_list('q_gain', [BLUE, '#f7f9fb', ORANGE])
    norm = TwoSlopeNorm(vmin=-bound, vcenter=0, vmax=bound)
    for i, p in enumerate(PROTOCOLS):
        values = np.zeros((6, 3))
        rows = [r for r in paired if r['protocol']==p]
        for r in rows:
            row = (0 if r['profile']==p else 3)+r['repetition']-1
            values[row, r['difficulty']-1] = r['gain_pp']
        ax = fig.add_axes([.135+i*.275, .255, .235, .43])
        im = ax.imshow(values, cmap=cmap, norm=norm, aspect='auto')
        for row in range(6):
            for col in range(3):
                value = values[row, col]
                label = f'+{value:.2f}' if value>0 else f'{value:.2f}'
                ax.text(col, row, label, ha='center', va='center', fontsize=12,
                        color='white' if abs(value)>bound*.65 else INK)
        ax.set_xticks([0, 1, 2], ['简单', '中等', '困难'], fontsize=12); ax.xaxis.tick_top()
        ax.set_yticks(range(6), ['单协议 R1', '单协议 R2', '单协议 R3', '混合 R1', '混合 R2', '混合 R3'] if i==0 else ['']*6, fontsize=11)
        ax.tick_params(axis='both', length=0, pad=8)
        ax.set_xticks(np.arange(-.5, 3, 1), minor=True); ax.set_yticks(np.arange(-.5, 6, 1), minor=True)
        ax.grid(which='minor', color='white', linewidth=2); ax.tick_params(which='minor', length=0)
        for spine in ax.spines.values(): spine.set_visible(False)
        positive = sum(r['gain_pp']>1e-12 for r in rows)
        ties = sum(abs(r['gain_pp'])<=1e-12 for r in rows)
        ax.set_title(f'{p.upper()}\n{positive}/18回合提升 · {ties}回合持平', fontsize=15, pad=36)
    cax = fig.add_axes([.30, .15, .45, .023])
    bar = fig.colorbar(im, cax=cax, orientation='horizontal', ticks=[-bound, -bound/2, 0, bound/2, bound])
    bar.set_label('Q − 人工策略（百分点）；暖色为净改善', fontsize=11.5, labelpad=6)
    footer(fig, '36个实验回合含混合场景，展开为54个协议回合。每协议仅6个独立正常计划；同一行三档难度配对，不作为独立重复。')
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--font', type=Path, required=True)
    a = parser.parse_args(); a.output.mkdir(parents=True, exist_ok=True)
    font_manager.fontManager.addfont(str(a.font))
    plt.rcParams.update({'font.family': font_manager.FontProperties(fname=str(a.font)).get_name(),
        'font.size': 12, 'axes.unicode_minus': False, 'axes.spines.top': False, 'axes.spines.right': False,
        'axes.edgecolor': '#b8c4cf', 'text.color': INK, 'axes.labelcolor': INK, 'xtick.color': INK, 'ytick.color': INK,
        'pdf.fonttype': 42, 'svg.fonttype': 'path'})
    tables = collect(a.source)
    data_dir = a.output / 'data'; data_dir.mkdir(exist_ok=True)
    for name, rows in zip(('01-outcomes', '03-cumulative', '04-paired-episodes', '03-minute-gains'), tables):
        csv_out(data_dir / f'{name}.csv', rows)
    totals, cumulative, paired, minutes = tables
    names = ('01-failure-reduction', '02-gain-decomposition', '03-cumulative-benefit', '04-paired-heatmap')
    figures = a.output / 'figures'; figures.mkdir(exist_ok=True)
    with PdfPages(a.output / 'Q-poster-four-figures.pdf') as book:
        for name, maker in zip(names, (lambda: outcome(totals), lambda: decomposition(totals),
                                       lambda: sustained(cumulative, minutes), lambda: consistency(paired))):
            fig = maker()
            for ext in ('png', 'pdf', 'svg'):
                target = figures / f'{name}.{ext}'
                fig.savefig(target, dpi=300, facecolor='white')
                if ext == 'svg':
                    target.write_text('\n'.join(line.rstrip() for line in target.read_text().splitlines())+'\n')
            book.savefig(fig, facecolor='white'); plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(20, 11.25))
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1, wspace=.015, hspace=.015)
    for ax, name in zip(axes.ravel(), names):
        ax.imshow(plt.imread(figures / f'{name}.png')); ax.set_axis_off()
    fig.savefig(a.output / 'overview.png', dpi=200, facecolor='white'); plt.close(fig)
    sources = {name: sha(a.source/name) for name in ('summary.json', 'episode-results.json.gz', 'second-results.json.gz')}
    manifest = {'source_directory': str(a.source), 'source_sha256': sources, 'plot_script_sha256': sha(__file__),
                'comparison': {'baseline': MANUAL, 'method': Q}, 'post_hoc_descriptive_analysis': True,
                'new_training_or_tuning': False, 'generated_or_modified_traffic': False,
                'experiments': 36, 'protocol_episodes': 54, 'independent_normal_blocks_per_protocol': 6,
                'figures': list(names), 'all_protocols_difficulties_repetitions_retained': True,
                'significance_claim': False, 'simulation_only': True}
    (a.output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    report = ['# Q策略：四张Poster图', '', '全部图复用180秒测试的冻结结果，无训练、无调参、无新增流量。主对照始终为训练好的MLP＋人工风险分档策略（risk_prior），不是较弱的共享总额度组。', '',
        '## 四张图及统计方法', '',
        '1. **失败相对降幅**：正常失败=限流失败+容量失败。相对降幅=(人工失败数−Q失败数)/人工失败数。图中同时给出原始失败率、成功率百分点差与正常尝试数。条形比例完整显示0–100%，未截断坐标。',
        '2. **收益分解**：每1,000次尝试的净成功增加=1,000×(Q成功数−人工成功数)/正常尝试数。其值严格等于限流失败净减少与容量失败净减少之和。该分解为计数差，不将特定请求认定为被挽救。图下保留攻击通过比例及队列压力，避免把业务收益等同于更强攻击过滤。',
        '3. **累计净收益**：按每秒到达的请求归属其最终成功/失败结果，从第5秒累计Q与人工的成功数差。统一除以该协议全回合正常尝试总数，再乘1,000；分母不会随时间改变。累加上升不等于瞬时收益越来越强。最后一分钟另按该分钟自己的尝试数计算净增量。逐秒直连，无平滑。',
        '4. **全部配对回合热力图**：每格为一个协议回合的成功率百分点差，54格全部保留，未选择好看的回合。色标以0为中心，正负对称、覆盖全部差值；该图画的是差值，不是放大绝对成功率。每协议6个独立正常计划，各计划的三档难度共用正常输入，不能把18回合或重叠窗口当18次独立重复。', '',
        '## 主要数字', '', '| 协议 | 人工失败率 | Q失败率 | 失败相对减少 | 每1,000次正常尝试净多成功 |', '|---|---:|---:|---:|---:|']
    for r in totals:
        report.append(f'| {r["protocol"].upper()} | {r["manual_failure_pct"]:.2f}% | {r["q_failure_pct"]:.2f}% | {r["relative_failure_reduction_pct"]:.1f}% | {r["extra_successes_per_1000"]:.1f} |')
    report += ['', '## 解读边界', '',
        '- HTTP、UDP整体有收益；SYN收益很小。UDP困难档相对人工策略只提升约1.27个百分点，不能讲成“越困难Q优势越大”。',
        '- HTTP攻击工作量通过限流器的比例由23.12%升至31.87%，队列压力也上升；Q更偏向正常业务成功，未同时改善所有安全与资源指标。UDP/SYN各项代价同样在图2中展示。',
        '- 这是对已有测试结果的事后描述性可视化，不是新增的预注册验证。没有显著性检验，也不宣称优于所有调优人工规则。',
        '- 三个协议仍分别模拟队列容量。结果来自真实抓包后的队列回放，未包含在线执行造成的TCP重传、反压或跨协议资源竞争。', '',
        '## 文件与复现', '', 'figures/含4张300dpi PNG、矢量PDF和SVG；Q-poster-four-figures.pdf为四页合集；overview.png为预览；data/含所有绘图数字。manifest.json记录来源与哈希。', '',
        '生成脚本位于ddos-lab/figures/plot_q_poster.py，可在ddos-lab 目录运行：', '', '```bash',
        'uv run --python 3.13 --with numpy --with matplotlib python -m figures.plot_q_poster \\\n  --source ../artifacts/qlearning/q180-20261126/evaluation \\\n  --output ../artifacts/qlearning/q-poster-20261126 \\\n  --font "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"', '```', '',
        '完整上游结果仍保存在artifacts/qlearning/q180-20261126/evaluation/，本包不替换或覆盖它。', '']
    (a.output/'README.md').write_text('\n'.join(report))
    bundle = a.output/'Q-poster-figures.zip'
    with zipfile.ZipFile(bundle, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for path in sorted(a.output.rglob('*')):
            if path.is_file() and path not in (bundle, a.output/'SHA256SUMS'):
                z.write(path, path.relative_to(a.output))
        z.write(__file__, 'code/plot_q_poster.py')
    files = sorted(p for p in a.output.rglob('*') if p.is_file() and p.name != 'SHA256SUMS')
    (a.output/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(a.output)}\n' for p in files))
    assert all(sha(a.source/name)==expected for name, expected in sources.items())
    print(json.dumps({'figures': len(names), 'totals': totals, 'source_files_unchanged': True}, indent=2))


if __name__ == '__main__':
    main()
