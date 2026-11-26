"""Selected visual references: Plotly Sankey + Seaborn joint/marginal plots."""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
import cairosvg
from PIL import Image
from plot_q_poster import collect, read_gzip, csv_out, sha, PROTOCOLS


def joint_plot(paired,path):
    data=pd.DataFrame(paired)
    data['manual_failure']=100*(1-data['manual_successes']/data['normal_attempts'])
    data['q_failure']=100*(1-data['q_successes']/data['normal_attempts'])
    data['protocol']=data['protocol'].str.upper()
    # Official Seaborn JointGrid workflow, using empirical histograms, not KDE.
    sns.set_theme(style='ticks',font='DejaVu Sans',font_scale=.9)
    palette=dict(zip(('HTTP','SYN','UDP'),sns.color_palette('colorblind',3)))
    g=sns.JointGrid(data=data,x='manual_failure',y='q_failure',height=6.1,ratio=5,space=.08,
                    xlim=(0,60),ylim=(0,60),marginal_ticks=False)
    g.ax_joint.fill_between([0,60],[0,0],[0,60],color='#00A982',alpha=.045,lw=0)
    g.ax_joint.fill_between([0,60],[0,60],[60,60],color='.7',alpha=.035,lw=0)
    g.ax_joint.plot([0,60],[0,60],ls='--',lw=.9,color='.55',zorder=0)
    sns.scatterplot(data=data,x='manual_failure',y='q_failure',hue='protocol',style='protocol',
                    palette=palette,s=45,alpha=.86,edgecolor='white',linewidth=.5,ax=g.ax_joint)
    # Equal axes make the no-change diagonal meaningful; all observations included.
    g.ax_joint.set_aspect('equal',adjustable='box')
    bins=np.arange(0,65,5)
    for p,color in palette.items():
        rows=data[data.protocol==p]
        sns.histplot(data=rows,x='manual_failure',bins=bins,element='step',fill=True,
                     color=color,alpha=.12,linewidth=.9,ax=g.ax_marg_x)
        sns.histplot(data=rows,y='q_failure',bins=bins,element='step',fill=True,
                     color=color,alpha=.12,linewidth=.9,ax=g.ax_marg_y)
    g.ax_joint.set(xlabel='Normal failure with manual strategy (%)',
                   ylabel='Normal failure with Q-learning (%)',xticks=range(0,61,15),yticks=range(0,61,15))
    g.ax_joint.legend(title=None,loc='upper left',frameon=False,fontsize=9)
    g.ax_joint.text(40,43,'No change',rotation=45,color='.45',fontsize=8)
    g.ax_joint.text(21,47,'More failures\nwith Q-learning',ha='center',color='.55',fontsize=9)
    g.ax_joint.text(44,8,'Fewer failures\nwith Q-learning',ha='center',color='#008A6B',fontsize=10)
    g.figure.savefig(path,format='svg',bbox_inches='tight',pad_inches=.03)
    plt.close(g.figure)
    return data.to_dict('records')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
    source=a.source.resolve()
    hashes={n:sha(source/n) for n in ('summary.json','episode-results.json.gz','second-results.json.gz')}
    totals,cumulative,paired,minutes=collect(source)
    episodes=read_gzip(source/'episode-results.json.gz')
    flow_rows=[]; protocols=[]
    for p,t in zip(PROTOCOLS,totals):
        policies=[]
        for name in ('risk_prior','q_frozen'):
            rr=[r for r in episodes if r['protocol']==p and r['policy']==name]
            n=sum(r['probe_attempts'] for r in rr)
            counts=[sum(r[k] for r in rr) for k in ('probe_successes','normal_limited','normal_capacity_failed')]
            assert sum(counts)==n
            values=[1000*x/n for x in counts]
            policies.append(values)
            for label,count,value in zip(('completed','rate_limited','capacity_failure'),counts,values):
                flow_rows.append(dict(protocol=p,policy=name,outcome=label,count=count,normal_attempts=n,per_1000=value))
        protocols.append(dict(protocol=p,manual=policies[0],q=policies[1],failure_reduction=t['relative_failure_reduction_pct']))
    improved=sum(r['gain_pp']>1e-9 for r in paired)
    tied=sum(abs(r['gain_pp'])<=1e-9 for r in paired)
    worse=len(paired)-improved-tied
    layout=dict(protocols=protocols,improved=improved,tied=tied,worse=worse)
    data_dir=out/'data';data_dir.mkdir(exist_ok=True)
    (data_dir/'flow-layout.json').write_text(json.dumps(layout,indent=2)+'\n')
    csv_out(data_dir/'flow-counts.csv',flow_rows)
    csv_out(data_dir/'outcomes.csv',totals)
    work=out/'components';work.mkdir(exist_ok=True)
    paired_coordinates=joint_plot(paired,work/'joint.svg')
    csv_out(data_dir/'paired-coordinates.csv',paired_coordinates)
    node_script=Path(__file__).resolve().parent/'figure-renderer/render_flows.cjs'
    subprocess.run(['node',str(node_script),str(data_dir/'flow-layout.json'),str(work/'flows.svg')],check=True)
    root=ET.fromstring((work/'joint.svg').read_text())
    root.set('x','878');root.set('y','105');root.set('width','885');root.set('height','850')
    # SVG composition preserves the two source renderers' vector geometry.
    joint=ET.tostring(root,encoding='unicode')
    combined=(work/'flows.svg').read_text().replace('<!-- JOINT_PLOT -->',joint)
    combined='\n'.join(s.rstrip() for s in combined.splitlines())+'\n'
    (out/'q-flow-comparison.svg').write_text(combined)
    cairosvg.svg2pdf(bytestring=combined.encode(),write_to=str(out/'q-flow-comparison.pdf'))
    cairosvg.svg2png(bytestring=combined.encode(),write_to=str(out/'q-flow-comparison.png'),output_width=5400,output_height=3090)
    with Image.open(out/'q-flow-comparison.png') as image:
        image.resize((2100,1202),Image.Resampling.LANCZOS).save(out/'preview.png')
    (out/'caption.txt').write_text(CAPTION)
    (out/'README.md').write_text(README)
    manifest=dict(source_directory=str(a.source),source_sha256=hashes,
                  comparison={'baseline':'risk_prior','method':'q_frozen'},
                  new_training_or_tuning=False,generated_or_modified_traffic=False,simulation_only=True,
                  post_hoc_descriptive_analysis=True,significance_claim=False,
                  experiments=36,protocol_episodes=54,normal_plan_blocks_per_protocol=6,
                  improved=improved,tied=tied,worse=worse,
                  source_references=['https://plotly.com/python/sankey-diagram/',
                                     'https://seaborn.pydata.org/examples/joint_histogram.html'],
                  sankey_engine='@plotly/d3-sankey 0.12.3 (Plotly.js dependency)',
                  packages={n:version(n) for n in ('numpy','pandas','matplotlib','seaborn','CairoSVG')},
                  plot_script_sha256=sha(__file__),sankey_script_sha256=sha(node_script),
                  aggregation_script_sha256=sha(Path(__file__).with_name('plot_q_poster.py')))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    code=out/'code';code.mkdir(exist_ok=True)
    for name in ('plot_q_flows.py','plot_q_poster.py'):
        shutil.copy2(Path(__file__).with_name(name),code/name)
    renderer=code/'figure-renderer';renderer.mkdir(exist_ok=True)
    for name in ('render_flows.cjs','package.json','package-lock.json'):
        shutil.copy2(node_script.parent/name,renderer/name)
    license_file=node_script.parent/'node_modules/@plotly/d3-sankey/LICENSE'
    if license_file.exists():shutil.copy2(license_file,renderer/'d3-sankey-LICENSE')
    assert all(sha(source/n)==v for n,v in hashes.items())
    # Normalise generated SVG whitespace without changing geometry.
    for p in work.glob('*.svg'):p.write_text('\n'.join(s.rstrip() for s in p.read_text().splitlines())+'\n')
    files=sorted(p for p in out.rglob('*') if p.is_file() and p.name!='SHA256SUMS' and p.suffix!='.zip')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(out)}\n' for p in files))
    with zipfile.ZipFile(out/'Q-flow-figure.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in files+[out/'SHA256SUMS']:z.write(p,p.relative_to(out))
    print(json.dumps(dict(output=str(out),improved=improved,tied=tied,worse=worse,source_files_unchanged=True)))


CAPTION="""Frozen MLP + Q-learning versus MLP + manual risk tiers, evaluated by queue replay on the same 180-s captured traces. a–c, Aggregate outcomes of normal attempts. Each policy contributes 1,000 normalized attempts per protocol; link widths are proportional to counts. The two source nodes are two separate policy replays, not two disjoint user populations. Right-hand percentages are manual→Q, not percentages of the combined destination node. Headline reductions are relative reductions in all normal failures (quota rejection plus capacity timeout). The flow diagram does not assert which individual requests changed outcome between policies. d, All 54 protocol episodes (points may overlap), with manual failure on x and Q failure on y; equal 0–60% axes and the diagonal mark no change. Each point below the diagonal has fewer failures under Q. Marginal plots are empirical histograms with common 5-percentage-point bins, not KDE or confidence intervals. There are 40 improvements, 14 ties, and no regressions in these paired episodes. Only six normal-plan blocks per protocol are available; difficulties reuse a normal plan, so these 54 protocol episodes are not 54 independent replicates. The result is post-hoc descriptive analysis. HTTP attack work admitted increases from 23.12% to 31.87%; service gains do not imply all security metrics improve. The experiment uses separate simulated protocol queues and omits online TCP backpressure and shared resource competition.

a–c：同一批流量分别运行人工策略和Q策略，每组归一化为1,000次正常尝试；带宽代表计数，右侧百分比均按“人工→Q”排列，不按合并后的目标节点计算。标题为正常失败相对减少比例，失败包括限流拒绝和容量超时。这里没有追认具体哪一个请求被挽救。d：全部54个协议回合，每点的横轴为人工失败率，纵轴为Q失败率；落在对角线下方表示Q失败更少。两轴共同使用0–60%，边缘为5个百分点等宽直方图，无平滑或置信区间。40个协议回合改善、14个持平；每协议仅六个正常计划块，不能当54次独立重复。现有结果属于事后队列回放分析；HTTP攻击工作量放行比例上升，业务收益不代表全部安全与负载指标均改善。
"""

README="""# 请求流向与配对结果：用户选定参考图后的版本

主文件q-flow-comparison.pdf是一张四面板矢量figure；同时提供SVG、5400×3090 PNG与预览。中英文图注在caption.txt。

## 开源参考和实现

用户选定的两张参考分别为[Plotly官方Sankey示例](https://plotly.com/python/sankey-diagram/)和[Seaborn联合/边缘分布示例](https://seaborn.pydata.org/examples/joint_histogram.html)。2026-11-27核查：Plotly.py有18,942 stars、2,910 forks，2026-11-24发布7.2.0；Seaborn有14,123 stars、2,174 forks，2026-10-08仍有仓库推送。

流向几何直接调用Plotly.js使用的@plotly/d3-sankey 0.12.3；其依赖与调用方式可核查[Plotly.js源码](https://github.com/plotly/plotly.js/blob/master/src/traces/sankey/render.js)。这是用同一布局引擎导出静态SVG，并非声称由Plotly Python直接渲染。联合图使用Seaborn JointGrid、scatterplot与histplot。只替换实验数据、标签和面板尺寸；无自行生成的平滑曲线、模拟点或虚构流量转移。最终由CairoSVG合成为PDF/PNG，无需浏览器。

## 数据口径

- 三个协议各有人工/Q两个源节点，各归一化为1,000次正常尝试。目标类别为完成、限流拒绝、容量失败。每个源的三条流严格加和为1,000；左右合并的是两次对照运行，不能误称为独立的2,000名用户。
- 右侧数字始终是“人工百分比→Q百分比”。失败相对减少为100×(人工失败数−Q失败数)/人工失败数，对应HTTP/SYN/UDP为14.54%/3.18%/31.80%；成功率增益仍为2.58/0.31/7.88个百分点。
- 联合图保留全部54个协议回合，横纵轴相同且从0起，不截断观察值。边缘直方图使用共同的5个百分点箱宽，没有KDE平滑。40个改善、14个持平、0个变差是描述性计数，不是独立样本显著性结论。
- 每协议仅六个正常计划块；同一正常计划的三档难度不算独立重复。数据来自真实抓包后的独立协议队列回放，尚非在线防火墙部署，不包含TCP反压或跨协议共享容量。
- 代价保留：HTTP攻击工作量通过比例23.12%→31.87%，平均队列压力17.03%→36.47%；SYN增益小，UDP困难档增益也小，不能宣称全面优于人工策略。完整原始计数和代价见data/，来源哈希见manifest.json。

## 复现

```bash
npm ci --prefix ddos-lab/figure-renderer
uv run --python 3.13 --with seaborn --with cairosvg --with pillow python ddos-lab/plot_q_flows.py \\
  --source artifacts/qlearning/q180-20261126/evaluation \\
  --output artifacts/qlearning/q-flows-20261127
```

macOS若Cairo在Homebrew中，可给第二条命令加前缀 `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`。SVG中包含全部绘图几何，未依赖外部图片或字体文件；PDF字体嵌入情况由交付前检查确认。源码、Node锁文件、数据、图注均随zip保存。
"""


if __name__=='__main__':main()
