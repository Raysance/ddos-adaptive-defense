"""Frozen Q results using unmodified SciencePlots styles and Seaborn examples."""
import argparse
from collections import defaultdict
from importlib.metadata import version
import json
from pathlib import Path
import shutil
import zipfile

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import seaborn as sns

from plot_q_poster import collect, csv_out, sha, PROTOCOLS

STYLES = ('science', 'no-latex', 'nature', 'bright')
STYLE_COMMIT = 'b9b16959570bd2fbc9ff5118bacc423c3bddd592'


def block_data(paired):
    values = defaultdict(lambda: [0, 0, 0])
    for r in paired:
        v = values[(r['protocol'],r['normal_seed_block'])]
        v[0] += r['normal_attempts']
        v[1] += r['normal_attempts']-r['manual_successes']
        v[2] += r['normal_attempts']-r['q_successes']
    result = [dict(protocol=p, normal_seed_block=k, normal_attempts=n,
                   manual_failures=a, q_failures=b, reduction=100*(a-b)/a)
              for (p,k),(n,a,b) in values.items()]
    assert len(result)==18
    return result


def draw(totals, cumulative, paired, blocks):
    # SciencePlots supplies all rc styling. No bespoke font / colour theme.
    colors = plt.rcParams['axes.prop_cycle'].by_key()['color']
    palette = dict(zip(PROTOCOLS,colors[:3]))
    fig, axes = plt.subplots(2,2,figsize=(7.2,4.45),layout='constrained')

    # Seaborn official example: horizontal_boxplot + stripplot.
    ax=axes[0,0]
    data=pd.DataFrame(blocks)
    sns.boxplot(data=data,x='reduction',y='protocol',hue='protocol',
                order=PROTOCOLS,hue_order=PROTOCOLS,palette=palette,
                whis=[0,100],width=.5,linewidth=.65,legend=False,ax=ax)
    # Reproducible position jitter is display-only; x values are unchanged.
    np.random.seed(2711)
    sns.stripplot(data=data,x='reduction',y='protocol',order=PROTOCOLS,
                  size=2.5,color='.25',jitter=.12,ax=ax)
    for i,r in enumerate(totals):
        x=r['relative_failure_reduction_pct']
        ax.scatter(x,i,marker='D',s=17,facecolors='white',edgecolors='black',linewidths=.6,zorder=5)
        ax.text(x,i-.34,f'{x:.1f}%',ha='center',va='center',fontsize=6.5)
    ax.set(xlim=(0,45),xticks=[0,10,20,30,40],yticks=[0,1,2],
           ylim=(2.55,-.58),yticklabels=['HTTP','SYN','UDP'],xlabel='Normal failure reduction (%)',ylabel='')
    ax.tick_params(axis='y',which='both',length=0,right=False)
    ax.legend(handles=[Line2D([],[],linestyle='none',marker='D',markerfacecolor='white',
                             markeredgecolor='black',markersize=3,label='Pooled')],
              loc='upper right',fontsize=6)

    # Seaborn official grouped-bar example; these are counts, not sample estimates.
    ax=axes[0,1]
    parts=[]
    for r in totals:
        for label,key in [('Quota','quota_failure_reduction_per_1000'),
                          ('Capacity','capacity_failure_reduction_per_1000'),
                          ('Net','extra_successes_per_1000')]:
            parts.append(dict(protocol=r['protocol'].upper(),component=label,value=r[key]))
    sns.barplot(data=pd.DataFrame(parts),x='protocol',y='value',hue='component',
                palette=[colors[0],colors[-1],colors[1]],errorbar=None,saturation=1,
                edgecolor='none',ax=ax)
    ax.axhline(0,color='black',lw=.5)
    ax.set(xlabel='',ylabel='Net gain (per 1,000)',ylim=(-10,100),yticks=[0,25,50,75,100])
    ax.legend(title=None,loc='upper left',ncol=3,fontsize=6,handlelength=1.1,columnspacing=.8)
    assert len(ax.containers)==3
    ax.bar_label(ax.containers[2],fmt='%.1f',padding=2,fontsize=6.5)

    # SciencePlots official line-plot example, with all original 1-s observations.
    ax=axes[1,0]
    for p,marker,linestyle in zip(PROTOCOLS,('o','s','^'),('-','--',':')):
        rows=[r for r in cumulative if r['protocol']==p]
        ax.plot([r['window_end'] for r in rows],
                [r['cumulative_extra_per_1000_full_run'] for r in rows],
                label=p.upper(),color=palette[p],marker=marker,markevery=30,
                markersize=2.5,markerfacecolor='white',linestyle=linestyle)
    ax.axhline(0,color='.7',lw=.4)
    ax.set(xlim=(0,180),ylim=(-2,100),xticks=[0,60,120,180],yticks=[0,25,50,75,100],
           xlabel='Time (s)',ylabel='Cumulative gain (per 1,000)')
    ax.legend(loc='upper left',fontsize=6.5)

    # Seaborn official annotated-heatmap example with a standard diverging map.
    ax=axes[1,1]
    heat=np.zeros((6,9))
    for r in paired:
        row=(0 if r['profile']==r['protocol'] else 3)+r['repetition']-1
        col=PROTOCOLS.index(r['protocol'])*3+r['difficulty']-1
        heat[row,col]=r['gain_pp']
    assert np.max(np.abs(heat))<20
    sns.heatmap(heat,annot=True,fmt='.1f',cmap='RdBu_r',center=0,vmin=-20,vmax=20,
                linewidths=.4,annot_kws={'fontsize':5.5},
                xticklabels=['D1','D2','D3']*3,
                yticklabels=['S1','S2','S3','M1','M2','M3'],
                cbar_kws={'label':'Success gain (pp)','ticks':[-20,0,20],'shrink':.85,'pad':.02},ax=ax)
    ax.collections[0].colorbar.solids.set_rasterized(False)
    ax.tick_params(which='both',length=0,top=False,right=False)
    ax.tick_params(axis='x',rotation=0,labelsize=6)
    ax.tick_params(axis='y',rotation=0,labelsize=6)
    for x,p in ((1.5,'HTTP'),(4.5,'SYN'),(7.5,'UDP')):
        ax.text(x,-.18,p,ha='center',va='bottom',fontsize=6.5)
    for x in (3,6): ax.axvline(x,color='white',lw=1.5)
    ax.axhline(3,color='white',lw=1.5)
    for ax,label in zip(axes.flat,('a  Failure reduction','b  Gain attribution',
                                  'c  Sustained benefit','d  Paired episodes')):
        # 8-pt bold panel labels are explicitly recommended in nature.mplstyle.
        ax.set_title(label,loc='left',fontsize=8,fontweight='bold',pad=12)
    return fig,parts


CAPTION = """Frozen MLP + Q-learning versus MLP + manual risk tiers, evaluated on identical 180-s captured traces by queue replay. a, Relative normal-failure reduction. Each point pools D1–D3 for one normal-plan block; n=6 blocks per protocol. Boxes show median and interquartile range, whiskers cover the observed minimum and maximum; white diamonds pool all attempts. These are descriptive distributions, not confidence intervals. b, Additional normal successes per 1,000 attempts: fewer quota failures plus fewer capacity failures equals the net gain. Negative capacity components mean more capacity failures. c, Cumulative paired differences from second 5, divided by each protocol's full-run normal-attempt total; 18 timelines per protocol, without smoothing. d, All 54 protocol episodes: Q−manual success rate in percentage points. S/M denote single/mixed attack profiles; 1–3 are normal-plan repetitions; D1–D3 share that plan. A common zero-centred colour scale covers −20 to +20 pp. Totals are 136,122 / 89,734 / 49,516 normal attempts (HTTP/SYN/UDP); manual→Q failure rates are 17.74→15.16%, 9.70→9.39%, 24.79→16.91%. This is post-hoc descriptive analysis; HTTP attack work admitted rises from 23.12% to 31.87%, so business gains are not uniform security improvements. Separate simulated protocol queues, not an online shared-capacity firewall.

冻结模型在180秒抓包流量上的队列回放结果；对照均为MLP＋人工风险分档策略。a：每协议六个正常计划组，每组汇总三档难度；箱体为中间50%范围，须线为观测最小/最大值，白色菱形为全体尝试汇总，不是置信区间。b：限流失败减少＋容量失败减少＝正常成功增加，容量分量为负代表该类失败增多。c：第5秒起累计成功数差，固定除以全程尝试数，汇总18条时间线且未平滑。d：全部54个协议回合，S/M为单协议/混合场景，D1–D3共享正常计划。SYN收益小，UDP困难档收益也有限；HTTP放过的攻击工作量上升，不能宣称安全和负载指标全部改善。该图为事后描述性整理，尚非在线防火墙实验。
"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    style_dir=out/'vendor/SciencePlots'
    styles=[style_dir/f'{name}.mplstyle' for name in STYLES]
    assert all(p.is_file() for p in styles)
    hashes={n:sha(args.source/n) for n in ('summary.json','episode-results.json.gz','second-results.json.gz')}
    totals,cumulative,paired,minutes=collect(args.source)
    assert min(r['cumulative_extra_per_1000_full_run'] for r in cumulative)>=-2
    blocks=block_data(paired)
    with plt.style.context(styles):
        # Export options do not change the upstream visual preset.
        with plt.rc_context({'pdf.fonttype':42,'svg.fonttype':'none'}):
            fig,parts=draw(totals,cumulative,paired,blocks)
            for ext in ('pdf','svg','png'):
                target=out/f'q-scienceplots.{ext}'
                fig.savefig(target,dpi=600)
                if ext=='svg':
                    target.write_text('\n'.join(line.rstrip() for line in target.read_text().splitlines())+'\n')
            fig.savefig(out/'preview.png',dpi=250)
            plt.close(fig)
    data=out/'data';data.mkdir(exist_ok=True)
    for name,rows in (('outcomes',totals),('blocks',blocks),('components',parts),
                      ('cumulative',cumulative),('paired-episodes',paired),('minutes',minutes)):
        csv_out(data/f'{name}.csv',rows)
    (out/'caption.txt').write_text(CAPTION)
    (out/'README.md').write_text(README)
    manifest=dict(source_directory=str(args.source),source_sha256=hashes,
                  comparison={'baseline':'risk_prior','method':'q_frozen'},
                  new_training_or_tuning=False,generated_or_modified_traffic=False,
                  post_hoc_descriptive_analysis=True,simulation_only=True,significance_claim=False,
                  protocols=3,episodes=36,protocol_episodes=54,normal_plan_blocks_per_protocol=6,
                  source_style=dict(repository='https://github.com/garrettj403/SciencePlots',
                                    commit=STYLE_COMMIT,release='2.2.2',styles=STYLES,
                                    styles_modified=False,stars=9442,forks=825,checked='2026-11-27'),
                  style_sha256={p.name:sha(p) for p in styles},
                  packages={n:version(n) for n in ('numpy','pandas','matplotlib','seaborn')},
                  display_jitter_seed=2711,plot_script_sha256=sha(__file__),
                  aggregation_script_sha256=sha(Path(__file__).with_name('plot_q_poster.py')))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    code=out/'code';code.mkdir(exist_ok=True)
    for name in ('plot_q_science.py','plot_q_poster.py'):
        shutil.copy2(Path(__file__).with_name(name),code/name)
    assert all(sha(args.source/n)==v for n,v in hashes.items())
    files=sorted(p for p in out.rglob('*') if p.is_file() and p.name!='SHA256SUMS' and p.suffix!='.zip')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(out)}\n' for p in files))
    with zipfile.ZipFile(out/'Q-SciencePlots.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in files+[out/'SHA256SUMS']:z.write(p,p.relative_to(out))
    print(json.dumps(dict(output=str(out),style='SciencePlots 2.2.2 nature + bright',source_files_unchanged=True)))


README = """# SciencePlots 官方样式版

主文件为q-scienceplots.pdf；同时提供600dpi PNG、可编辑文字的SVG与preview.png。图注单独放在caption.txt，数据与模型未修改。

## 开源来源

使用[SciencePlots 2.2.2](https://github.com/garrettj403/SciencePlots/releases/tag/2.2.2)，提交b9b16959570bd2fbc9ff5118bacc423c3bddd592。2026-11-27查询为9,442 stars、825 forks；2026-06-23发布2.2.2，包含Matplotlib 3.11兼容修复。[官方样例源码](https://github.com/garrettj403/SciencePlots/blob/b9b16959570bd2fbc9ff5118bacc423c3bddd592/examples/plot-examples.py)。

直接加载官方science、no-latex、nature、bright四个样式文件，均未修改；按此顺序保留nature字体，使用项目提供的Paul Tol bright配色。no-latex是项目自带的数学文字渲染选项，不是另行发明的主题。字体、线宽、刻度和颜色由样式文件控制；仅调整多面板尺寸、标题和数据标签。vendor/SciencePlots保留原文件与MIT许可证。

图型参考Seaborn官方[箱线图加观测点](https://seaborn.pydata.org/examples/horizontal_boxplot.html)、[分组柱图](https://seaborn.pydata.org/examples/grouped_barplot.html)与[标注热力图](https://seaborn.pydata.org/examples/spreadsheet_heatmap.html)。Seaborn仓库查询为14,123 stars、2,174 forks，2026-10-08仍有推送。没有拷贝他人的实验数据。

## 统计口径

主对照是MLP＋人工风险策略risk_prior，而非naive共享限额。a的失败包括限流拒绝与容量超时，相对降幅为100×(人工失败−Q失败)/人工失败。每个正常计划跨三档难度汇总，共六个点；箱体中位数不同于菱形所示的尝试数加权整体结果。箱须覆盖观测范围，不作置信区间解释。

b的三个分量按每千次正常尝试标准化；负容量分量完整保留。c是逐秒成功次数差的累计值，固定使用该协议全程正常尝试数作分母；未平滑，不将累积上升解释为瞬时效果增强。d保留54个协议回合，色标对称为±20个百分点。共享正常计划的难度、重叠的MLP窗口不可算作独立重复。

HTTP/SYN/UDP成功率相对人工策略增加2.58/0.31/7.88个百分点，正常失败相对减少14.54%/3.18%/31.80%。SYN收益小、UDP困难档收益小；HTTP攻击工作量放行比例23.12%→31.87%，队列压力17.03%→36.47%。完整代价见outcomes.csv。该图是队列回放的事后描述性分析，不是在线防火墙测试，也不含TCP反压或跨协议共享容量。

## 复现

在仓库根目录运行：

```bash
uv run --python 3.13 --with numpy --with matplotlib --with seaborn python ddos-lab/plot_q_science.py \\
  --source artifacts/qlearning/q180-20261126/evaluation \\
  --output artifacts/qlearning/q-scienceplots-20261127
```

输出目录中的vendor样式已归档，因此无需依赖未来版本的SciencePlots。精确Python依赖版本、源码与上游数据哈希见manifest.json。SHA256SUMS核查输出，Q-SciencePlots.zip包含源码、样式、数据、图注和成图。
"""


if __name__=='__main__':main()
