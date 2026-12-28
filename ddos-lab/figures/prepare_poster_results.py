"""Four requested poster figures, using only frozen data/models and existing plotting engines."""
import argparse
import csv
from importlib.metadata import version
import json
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

import cairosvg
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch, Rectangle
import numpy as np
import seaborn as sns

from figures.plot_q_poster import read_gzip, csv_out, sha
from qlearning.q_policy_v4 import assert_policy


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n')


def svg_exports(svg_path, width):
    text = '\n'.join(s.rstrip() for s in svg_path.read_text().splitlines())+'\n'
    svg_path.write_text(text)
    cairosvg.svg2pdf(bytestring=text.encode(), write_to=str(svg_path.with_suffix('.pdf')))
    cairosvg.svg2png(bytestring=text.encode(), write_to=str(svg_path.with_suffix('.png')), output_width=width)


def policy_figure(source, out):
    spec=json.loads((source/'selection.json').read_text())
    colors=['#D7E7F3','#76A8CC','#E6A251']
    names=['Loose','Moderate','Strict']
    cmap=ListedColormap(colors);norm=BoundaryNorm([-.5,.5,1.5,2.5],3)
    xedges=np.array([0,.3,.6,.9,1]);yedges=np.array([0,.25,.5,.75,1])
    anchors={'http':{1:(.35,.40),2:(.87,.875)},
             'syn':{0:(.45,.125),1:(.45,.5),2:(.5,.875)},
             'udp':{0:(.5,.125),1:(.65,.5),2:(.5,.875)}}
    sns.set_theme(style='white',font='DejaVu Sans',font_scale=.9)
    plt.rcParams.update({'pdf.fonttype':42,'svg.fonttype':'path','hatch.linewidth':.4})
    fig,axes=plt.subplots(1,3,figsize=(12,4.8),sharex=True,sharey=True)
    fig.subplots_adjust(left=.07,right=.985,bottom=.31,top=.72,wspace=.18)
    fig.text(.07,.94,'From risk and queue pressure to the next quota',fontsize=17,weight='bold',color='#263238')
    fig.text(.07,.86,'Previous quota = Moderate     ·     Region labels show the next quota tier',fontsize=10.8,color='#596B78')
    audit=[];displayed=[]
    for p,ax in zip(('http','syn','udp'),axes):
        path=source/p/'policy.npy'
        assert sha(path)==spec['protocols'][p]['policy_sha256']
        full=np.load(path,allow_pickle=False);assert_policy(full)
        values=full.reshape(4,4,3)[:,:,1]
        visits=np.load(source/p/'visits.npy',allow_pickle=False).sum(axis=1).reshape(4,4,3)[:,:,1]
        mesh=ax.pcolormesh(xedges,yedges,values,cmap=cmap,norm=norm,shading='flat',edgecolors='face',linewidth=0)
        np.testing.assert_array_equal(np.asarray(mesh.get_array()).reshape(4,4),values)
        for r in range(4):
            for c in range(4):
                if visits[r,c]==0:
                    ax.add_patch(Rectangle((xedges[c],yedges[r]),xedges[c+1]-xedges[c],yedges[r+1]-yedges[r],
                                          facecolor='none',edgecolor='#687C89',linewidth=0,hatch='//',alpha=.65))
                action=int(values[r,c])
                displayed.append(dict(protocol=p,previous_action=1,risk_bin=r,pressure_bin=c,
                                      action=action,tier=names[action],quota=spec['calibration'][p]['limits'][action],
                                      training_visits=int(visits[r,c])))
        for action,(x,y) in anchors[p].items():
            r=int(np.searchsorted(yedges[1:-1],y,side='right'))
            c=int(np.searchsorted(xedges[1:-1],x,side='right'))
            assert values[r,c]==action
            ax.text(x,y,names[action],ha='center',va='center',fontsize=11,weight='bold',color='#243E50',
                    bbox=dict(facecolor='white',alpha=.45,edgecolor='none',pad=2))
        ax.set(xlim=(0,1),ylim=(0,1),xticks=[0,.5,1],yticks=[0,.5,1],
               xticklabels=['0\nLow','0.5','1\nHigh'],yticklabels=['0  Low','0.5','1  High'],xlabel='Server queue pressure')
        ax.set_title(p.upper(),loc='left',fontsize=13,weight='bold',pad=10)
        ax.tick_params(length=0,pad=5,labelsize=9)
        sns.despine(ax=ax)
        for side in ('left','bottom'):
            ax.spines[side].set_color('#A9B7C1');ax.spines[side].set_linewidth(.7)
        audit.append(dict(protocol=p,policy_sha256=sha(path),shown_states=16,visited_states=int((visits>0).sum())))
    axes[0].set_ylabel('IP risk score from MLP')
    # One concrete readout, from an actually visited HTTP state, explains how to read the plot.
    example_risk=.85;example_pressure=.75
    row=next(r for r in displayed if r['protocol']=='http' and r['risk_bin']==3 and r['pressure_bin']==2)
    assert row['tier']=='Strict' and row['quota']==15 and row['training_visits']>0
    axes[0].scatter([example_pressure],[example_risk],s=36,facecolor='white',edgecolor='#263238',lw=1.1,zorder=5)
    fig.text(.07,.145,'HTTP example: risk 0.85 + queue pressure 0.75 → Strict → 15 requests/s',fontsize=10.5,color='#263238')
    legend=[Patch(facecolor=c,edgecolor='none',label=n) for c,n in zip(colors,names)]
    legend.append(Patch(facecolor='white',edgecolor='#687C89',hatch='//',linewidth=0,label='Unvisited in training'))
    fig.legend(handles=legend,loc='lower left',bbox_to_anchor=(.065,.06),ncol=4,frameon=False,fontsize=9.5,columnspacing=2)
    fig.text(.07,.025,'One slice of the deployed policy; monotonic action constraints are imposed. Not a performance comparison.',fontsize=8.3,color='#687C89')
    for ext in ('png','pdf','svg'):
        fig.savefig(out/f'04-q-policy.{ext}',dpi=250,facecolor='white')
    plt.close(fig)
    svg=out/'04-q-policy.svg';svg.write_text('\n'.join(x.rstrip() for x in svg.read_text().splitlines())+'\n')
    csv_out(out/'data/q-policy-states.csv',displayed)
    return dict(previous_action=1,previous_tier='Moderate',policy_changed=False,policy_checks=audit,
                example=dict(protocol='http',risk=example_risk,queue_pressure=example_pressure,
                             next_quota=15,training_visits=row['training_visits']))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    data=out/'data';data.mkdir()
    root=Path(__file__).resolve().parents[2]
    source=root/'artifacts/qlearning/q180-20261126/evaluation'
    old=root/'artifacts/qlearning/q-flows-20261127'
    mlp=root/'artifacts/mlp/mlp-frontiers-separated-20261127'
    old_manifest=json.loads((old/'manifest.json').read_text())
    for name,expected in old_manifest['source_sha256'].items():
        assert sha(source/name)==expected
    for ext in ('png','pdf','svg'):
        shutil.copy2(mlp/f'mlp-frontiers-separated.{ext}',out/f'01-mlp-tradeoff.{ext}')
        assert sha(mlp/f'mlp-frontiers-separated.{ext}')==sha(out/f'01-mlp-tradeoff.{ext}')
    episodes=read_gzip(source/'episode-results.json.gz')
    protocols=[];raw=[]
    units={'http':'HTTP requests','syn':'SYN packets','udp':'IP bytes'}
    for p in ('http','syn','udp'):
        populations={name:[r for r in episodes if r['protocol']==p and r['policy']==policy]
                     for name,policy in [('manual','risk_prior'),('q','q_frozen')]}
        assert all(len(r)==18 for r in populations.values())
        normal={};attack={};totals={}
        for name,rs in populations.items():
            keys=('probe_attempts','probe_successes','normal_limited','normal_capacity_failed','attack_units','attack_admitted_units')
            counts={k:sum(r[k] for r in rs) for k in keys}
            assert counts['probe_attempts']==sum(counts[k] for k in ('probe_successes','normal_limited','normal_capacity_failed'))
            assert 0<=counts['attack_admitted_units']<=counts['attack_units']
            normal[name]=[1000*counts[k]/counts['probe_attempts'] for k in ('probe_successes','normal_limited','normal_capacity_failed')]
            attack[name]=[1000*(counts['attack_units']-counts['attack_admitted_units'])/counts['attack_units'],
                          1000*counts['attack_admitted_units']/counts['attack_units']]
            assert np.isclose(sum(normal[name]),1000) and np.isclose(sum(attack[name]),1000)
            totals[name]=counts
            raw.append(dict(protocol=p,policy=name,attack_unit=units[p],**counts))
        assert totals['manual']['probe_attempts']==totals['q']['probe_attempts']
        assert totals['manual']['attack_units']==totals['q']['attack_units']
        for episode in populations['manual']:
            match=next(e for e in populations['q'] if e['episode']==episode['episode'])
            assert episode['probe_attempts']==match['probe_attempts'] and episode['attack_units']==match['attack_units']
        manual_fail=1000-normal['manual'][0];q_fail=1000-normal['q'][0]
        protocols.append(dict(protocol=p,normal_attempts=totals['manual']['probe_attempts'],attack_unit=units[p],
                              normal=normal,attack=attack,normal_failure_reduction_pct=100*(manual_fail-q_fail)/manual_fail,
                              attack_admitted_delta_pp=(attack['q'][1]-attack['manual'][1])/10))
    csv_out(data/'traffic-outcomes-counts.csv',raw)
    write_json(data/'flow-layout.json',dict(protocols=protocols))
    renderer=Path(__file__).with_name('figure-renderer')/'render_traffic_outcomes.cjs'
    subprocess.run(['node',str(renderer),str(data/'flow-layout.json'),str(out/'02-traffic-outcomes.svg')],check=True)
    svg_exports(out/'02-traffic-outcomes.svg',4500)

    # Extract the already-approved Seaborn joint plot, preserving all 54 points and bins.
    chart=ET.fromstring((old/'components/joint.svg').read_text())
    chart.set('x','35');chart.set('y','110');chart.set('width','830');chart.set('height','830')
    paired=list(csv.DictReader((old/'data/paired-coordinates.csv').open()))
    assert len(paired)==54
    improvements=sum(float(r['q_failure'])<float(r['manual_failure'])-1e-9 for r in paired)
    ties=sum(abs(float(r['q_failure'])-float(r['manual_failure']))<=1e-9 for r in paired)
    worse=54-improvements-ties
    assert (improvements,ties,worse)==(40,14,0)
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="1040" viewBox="0 0 900 1040">
<rect width="900" height="1040" fill="white"/>
<g font-family="Arial,Helvetica,sans-serif" fill="#263238">
<text x="44" y="42" font-size="28" font-weight="bold">With Q vs without Q · paired episodes</text>
<text x="44" y="77" font-size="17" fill="#66747D">Without Q = same MLP + manual tiers. Below the diagonal is better.</text>
</g>{ET.tostring(chart,encoding='unicode')}
<g font-family="Arial,Helvetica,sans-serif">
<text x="70" y="965" font-size="24" fill="#00A982" font-weight="bold">40 improved</text>
<text x="325" y="965" font-size="22" fill="#66747D">14 unchanged</text>
<text x="610" y="965" font-size="22" fill="#66747D">0 worse</text>
<text x="70" y="1008" font-size="15" fill="#66747D">54 protocol episodes; 6 independent normal-plan blocks per protocol.</text>
</g></svg>'''
    (out/'03-paired-scatter.svg').write_text(svg)
    svg_exports(out/'03-paired-scatter.svg',2250)
    shutil.copy2(old/'data/paired-coordinates.csv',data/'paired-coordinates.csv')
    assert sha(data/'paired-coordinates.csv')==sha(old/'data/paired-coordinates.csv')
    policy=policy_figure(root/'artifacts/qlearning/q-final-20261123',out)
    manifest=dict(version='four-poster-result-figures',figures=['MLP trade-off','normal and attack flow','paired scatter','Q policy slice'],
                  comparison={'without_mlp':'protocol-specific single-rate rule',
                              'without_q':'frozen MLP + manual risk tiers (risk_prior)',
                              'with_q':'same frozen MLP + learned constrained Q policy (q_frozen)'},
                  source_sha256={n:sha(source/n) for n in old_manifest['source_sha256']},
                  mlp_source_manifest_sha256=sha(mlp/'manifest.json'),
                  original_scatter_svg_sha256=sha(old/'components/joint.svg'),
                  data_or_models_changed=False,new_training=False,simulation_only=True,
                  normal_unit='attempts',attack_unit_by_protocol=units,
                  attack_outcomes='rate-limited or passed limiter; no claim of successful attacks',
                  normalization='each protocol, traffic class and policy separately to 1000; no pooling normal/attack',
                  policy=policy,script_sha256=sha(__file__),renderer_sha256=sha(renderer),
                  packages={p:version(p) for p in ('numpy','matplotlib','seaborn','CairoSVG')})
    write_json(out/'manifest.json',manifest)
    (out/'README.md').write_text('''# 四张 poster 数据图

1. **01-mlp-tradeoff**：三协议各自比较 MLP 与单速率规则。直接复制已确认的拆分版；两种方法均为阈值扫描前沿，不是新选部署门槛。UDP 极低误报区间例外保留。
2. **02-traffic-outcomes**：正常流量有完成、限流拒绝、容量失败三个结局；攻击工作量有被限流和通过限流器两个结局。三个协议分别展示，两组使用相同流量、MLP 风险、容量和额度。
3. **03-paired-scatter**：独立展示原散点图。横轴为不使用 Q（人工选档）的正常失败率，纵轴为使用 Q 的正常失败率，越低于对角线越好。原 54 个点、边缘直方图及坐标范围均未改变。
4. **04-q-policy**：固定上一档为适中，展示三个协议的选档区域。每个区域直接写出档位，并给出一个经数据核验、训练已访问的 HTTP 例子：风险 0.85、压力 0.75 时选择严格档，即 15 请求/秒。它解释机制，不单独证明收益。

## 口径

“不使用 Q”沿用原图的人工风险策略 `risk_prior`，不是没有防御，也不是 naive 共享总额度。两组共用同一个 MLP。正常、攻击分别归一化到每 1,000 次尝试/工作单位；不能把两类宽度作为实际流量配比。HTTP 攻击工作单位是请求，SYN 是包，UDP 是 IP 字节；没有把 UDP 字节冒充包数。两组是配对回放，不是两批独立用户。

HTTP 的 Q 策略提高正常成功率，同时攻击通过限流器的比例由 23.12% 增至 31.87%，图中保留这项代价。SYN 和 UDP 攻击通过比例分别约 7.05%→6.98%、22.72%→22.69%。通过限流器不等于攻击成功，也不等于被服务器完成处理。

所有结果来自已有 180 秒抓包后的队列回放，不是新增在线防火墙实验。54 个协议回合来自 36 个网络回合，每协议仅 6 个独立正常计划块。Q 的单调方向包含人工约束；热力图斜线表示训练未访问状态，另两种上一档见原完整九宫格。

## 文件与复现

每张图都有 PNG、PDF、SVG。`data/` 保存原始分子/分母、归一化数值、配对坐标和展示状态；`manifest.json` 保留来源哈希。未改流量、训练数据、模型或 Q 表。Sankey 使用原项目的 Plotly.js 同款 @plotly/d3-sankey 引擎；散点复用已确认的 Seaborn 图形。

从项目根目录运行（输出目录须不存在）：

```bash
npm ci --prefix figures/figure-renderer
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib uv run --python 3.13 --with numpy --with matplotlib --with seaborn --with cairosvg python -m figures.prepare_poster_results --output ../artifacts/poster/results-set-reproduce
```
''')
    code=out/'code';code.mkdir()
    shutil.copy2(__file__,code/Path(__file__).name)
    shutil.copy2(renderer,code/renderer.name)
    write_json(out/'output-sha256.json',{f.name:sha(f) for f in out.iterdir() if f.is_file() and f.suffix in ('.png','.svg','.pdf')})
    print(json.dumps(dict(figures=4,paired_points=len(paired),flow_panels=6,policy=policy)))


if __name__=='__main__':
    main()
