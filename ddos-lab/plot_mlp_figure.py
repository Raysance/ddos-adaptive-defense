"""MLP-only figure from frozen v4 predictions and already-archived frontiers."""
import argparse
import csv
from importlib.metadata import version
import json
import math
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
import cairosvg
from PIL import Image
from plot_q_poster import csv_out,sha,PROTOCOLS
from sweep_mlp_thresholds import align_predictions

NORMAL,ATTACK,MLP,RULE='#1f77b4','#ff7f0e','#00A982','#636EFA'


def score_plot(result,path):
    fig,ax=plt.subplots(figsize=(5.5,2.25),layout='constrained')
    largest=0
    for key,color,label in [('0',NORMAL,'Normal'),('1',ATTACK,'Attack')]:
        values=np.asarray(result['classes'][key]['fractions'])*100
        largest=max(largest,float(values.max()))
        ax.stairs(values,result['bin_edges'],color=color,fill=True,alpha=.15,lw=0)
        ax.stairs(values,result['bin_edges'],color=color,lw=1.4,label=label)
    ax.axvline(.5,color='.45',ls='--',lw=.8)
    top=10*math.ceil((largest+2)/10)
    ax.text(.51,top*.8,'0.5',fontsize=8,color='.4')
    ax.set(xlim=(0,1),ylim=(0,top),xticks=[0,.25,.5,.75,1],
           xlabel='MLP risk score',ylabel='Within-class windows (%)')
    ax.legend(loc='upper center',ncol=2,frameon=False,fontsize=8)
    sns.despine(ax=ax)
    fig.savefig(path,format='svg',bbox_inches='tight',pad_inches=.03)
    plt.close(fig)


def tradeoff_plot(result,rows,path,protocol):
    fig,ax=plt.subplots(figsize=(5.5,3.65),layout='constrained')
    x=np.array([float(r['fpr_budget']) for r in rows])*100
    y=np.array([float(r['mlp_recall']) for r in rows])*100
    z=np.array([float(r['rule_recall']) for r in rows])*100
    # Exact empirical envelopes, not interpolated or smoothed scores.
    ax.fill_between(x,y,z,where=y>=z,step='post',color=MLP,alpha=.1,lw=0)
    ax.fill_between(x,y,z,where=y<z,step='post',color=RULE,alpha=.18,lw=0)
    ax.step(x,y,where='post',color=MLP,lw=1.5,label='MLP')
    ax.step(x,z,where='post',color=RULE,lw=1.3,ls='--',label='Rate-only rule')
    a,b=result['mlp_05'],result['p95']
    ax.scatter(100*a['normal_false_positive_rate'],100*a['attack_recall'],marker='*',s=75,
                facecolor=MLP,edgecolor='white',linewidth=.5,zorder=5,clip_on=False,label='MLP cutoff 0.5')
    ax.scatter(100*b['normal_false_positive_rate'],100*b['attack_recall'],s=27,
                facecolor=RULE,edgecolor='white',linewidth=.5,zorder=5,clip_on=False,label='Rule cutoff P95')
    ax.set(xlim=(0,100),ylim=(0,100),xticks=[0,25,50,75,100],yticks=[0,25,50,75,100],
           xlabel='False-positive budget (%)',ylabel='Best attack recall (%)')
    ax.legend(loc='lower right',frameon=False,fontsize=8,handlelength=1.8)
    if protocol=='udp':
        ax.text(3,44,'Rule leads below\n0.75% FPR',fontsize=8,color=RULE)
    sns.despine(ax=ax)
    fig.savefig(path,format='svg',bbox_inches='tight',pad_inches=.03)
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
    repo=Path(__file__).resolve().parent.parent
    models=repo/'artifacts/mlp/mlp-v4-20261121'
    diagnostics=repo/'artifacts/mlp/mlp-diagnostics-v4-20261121'
    sweep=repo/'artifacts/mlp/dual-frontier-v4-20261121'
    feature_path=repo/'artifacts/datasets/mlp-v4-20261121/features.csv'
    source_paths=[feature_path,models/'predictions.csv',models/'evaluation.json',diagnostics/'results.json',
                  diagnostics/'risk-distribution.csv',sweep/'results.json',sweep/'budget-comparison.csv']
    source_paths += [models/f'{p}-train-mixed_full/model.joblib' for p in PROTOCOLS]
    hashes={str(p.relative_to(repo)):sha(p) for p in source_paths}
    front=json.loads((sweep/'results.json').read_text())
    scores=json.loads((diagnostics/'results.json').read_text())
    assert sha(feature_path)==front['input_sha256']['features.csv']
    assert sha(models/'predictions.csv')==front['predictions_sha256']
    with feature_path.open() as f: features=list(csv.DictReader(f))
    with (models/'predictions.csv').open() as f:
        predictions=[r for r in csv.DictReader(f) if r['training_regime']=='mixed_full']
    with (sweep/'budget-comparison.csv').open() as f: budgets=list(csv.DictReader(f))
    payload=[];confusion=[];score_rows=[];budget5=[]
    components=out/'components';components.mkdir(exist_ok=True)
    sns.set_theme(style='ticks',font='DejaVu Sans',font_scale=.83)
    for p in PROTOCOLS:
        assert sha(models/f'{p}-train-mixed_full/model.joblib')==front['input_sha256'][f'{p}-model.joblib']
        test=[r for r in features if r['protocol']==p and r['split']=='test']
        pred=[r for r in predictions if r['protocol']==p]
        risks=np.asarray(align_predictions(test,pred));labels=np.array([int(r['label']) for r in test])
        actual=dict(tn=int(((risks<.5)&(labels==0)).sum()),fp=int(((risks>=.5)&(labels==0)).sum()),
                    fn=int(((risks<.5)&(labels==1)).sum()),tp=int(((risks>=.5)&(labels==1)).sum()))
        original=front['protocols'][p];distribution=scores['distributions'][p]
        for name,n in actual.items():assert n==original['mlp_05'][name]
        assert [[actual['tn'],actual['fp']],[actual['fn'],actual['tp']]]==distribution['metrics']['confusion_matrix']
        for label in (0,1):
            counts,_=np.histogram(risks[labels==label],bins=distribution['bin_edges'])
            assert counts.tolist()==distribution['classes'][str(label)]['counts']
        for row,risk in zip(test,risks):
            score_rows.append({k:row[k] for k in ('protocol','episode','ip','window_end','difficulty','label')}|{'risk':float(risk)})
        b=next(r for r in original['examples'] if r['requested_fpr_budget']==.05)
        selected=[r for r in budgets if r['protocol']==p and float(r['fpr_budget'])<=.05+1e-12][-1]
        assert int(selected['mlp_tp'])==b['mlp_tp'] and int(selected['rule_tp'])==b['rule_tp']
        budget5.append(dict(protocol=p,**b,recall_gain_pp=100*(b['mlp_recall']-b['rule_recall'])))
        confusion.append(dict(protocol=p,**actual,normal=actual['tn']+actual['fp'],attack=actual['tp']+actual['fn'],
                              recall=original['mlp_05']['attack_recall'],fpr=original['mlp_05']['normal_false_positive_rate']))
        payload.append(dict(protocol=p,confusion=actual,budget5=b,
                            recall=original['mlp_05']['attack_recall'],fpr=original['mlp_05']['normal_false_positive_rate']))
        score_plot(distribution,components/f'{p}-scores.svg')
        tradeoff_plot(original,[r for r in budgets if r['protocol']==p],components/f'{p}-frontier.svg',p)
    assert len(score_rows)==2602
    data=out/'data';data.mkdir(exist_ok=True)
    (data/'layout.json').write_text(json.dumps(payload,indent=2)+'\n')
    csv_out(data/'confusion.csv',confusion);csv_out(data/'budget5.csv',budget5);csv_out(data/'scores.csv',score_rows)
    shutil.copy2(sweep/'budget-comparison.csv',data/'all-budgets.csv')
    shutil.copy2(diagnostics/'risk-distribution.csv',data/'score-bins.csv')
    renderer=Path(__file__).resolve().parent/'figure-renderer/render_mlp.cjs'
    subprocess.run(['node',str(renderer),str(data/'layout.json'),str(components/'flow-base.svg')],check=True)
    embedded=[]
    for i,p in enumerate(PROTOCOLS):
        for name,y,height in [('scores',460,240),('frontier',760,425)]:
            elem=ET.fromstring((components/f'{p}-{name}.svg').read_text())
            elem.set('x',str(40+700*i));elem.set('y',str(y));elem.set('width','620');elem.set('height',str(height))
            embedded.append(ET.tostring(elem,encoding='unicode'))
    combined=(components/'flow-base.svg').read_text().replace('<!-- PLOTS -->',''.join(embedded))
    combined='\n'.join(s.rstrip() for s in combined.splitlines())+'\n'
    (out/'mlp-figure.svg').write_text(combined)
    cairosvg.svg2pdf(bytestring=combined.encode(),write_to=str(out/'mlp-figure.pdf'))
    cairosvg.svg2png(bytestring=combined.encode(),write_to=str(out/'mlp-figure.png'),output_width=6300,output_height=3780)
    with Image.open(out/'mlp-figure.png') as image:
        image.resize((2100,1260),Image.Resampling.LANCZOS).save(out/'preview.png')
    (out/'caption.txt').write_text(CAPTION)
    (out/'README.md').write_text(README)
    manifest=dict(input_sha256=hashes,source_root=str(repo),new_training=False,new_predictions=False,new_threshold_selection=False,
                  modified_traffic=False,post_hoc_descriptive_analysis=True,heldout_windows=2602,
                  primary_models='three frozen mixed_full v4 MLPs',fixed_threshold=.5,
                  comparator='single rate feature: HTTP requests/s; SYN packets/s; UDP IP bytes/s',
                  not_compared_against='best tuned multifeature rules',histogram_bins=20,histogram_smoothed=False,
                  frontier_axes=[0,100],headline='best observed recall under <=5% test FPR budget, not a deployed cutoff',
                  packages={n:version(n) for n in ('numpy','matplotlib','seaborn','CairoSVG')},
                  script_sha256=sha(__file__),renderer_sha256=sha(renderer))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    code=out/'code';code.mkdir(exist_ok=True)
    for name in ('plot_mlp_figure.py','plot_q_poster.py','sweep_mlp_thresholds.py','sweep_rule_thresholds.py','naive_rules.py'):
        shutil.copy2(Path(__file__).with_name(name),code/name)
    node_dir=code/'figure-renderer';node_dir.mkdir(exist_ok=True)
    for name in ('render_mlp.cjs','package.json','package-lock.json'):
        shutil.copy2(renderer.parent/name,node_dir/name)
    assert all(sha(repo/p)==h for p,h in hashes.items())
    for p in components.glob('*.svg'):p.write_text('\n'.join(s.rstrip() for s in p.read_text().splitlines())+'\n')
    for p in data.glob('*.csv'):p.write_text('\n'.join(s.rstrip() for s in p.read_text().splitlines())+'\n')
    files=sorted(p for p in out.rglob('*') if p.is_file() and p.name!='SHA256SUMS' and p.suffix!='.zip')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(out)}\n' for p in files))
    with zipfile.ZipFile(out/'MLP-figure.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in files+[out/'SHA256SUMS']:z.write(p,p.relative_to(out))
    print(json.dumps(dict(output=str(out),heldout_windows=len(score_rows),headline=budget5,inputs_unchanged=True)))


CAPTION="""Three frozen, protocol-specific MLPs on the existing v4 held-out test set (HTTP/SYN/UDP: 766/1,057/779 overlapping source-IP windows). Upper flows show actual confusion counts at the original score cutoff 0.5; each ribbon represents test windows, not requests or independent people. Source colours encode ground-truth normal/attack labels. Middle panels show within-class score histograms with 20 fixed bins of width 0.05, no smoothing; vertical scales differ to show each distribution, and all bins are retained. Scores are not calibrated attack probabilities. Lower panels reproduce the existing empirical threshold-sweep frontiers: maximum observed attack recall within each false-positive budget, for the MLP score and a rate-only rule (HTTP request rate, SYN packet rate, UDP IP-byte rate). Both axes retain 0–100%; stars mark MLP cutoff 0.5 and circles the original P95 rule threshold, estimated from normal training data. Headline values are best recalls under ≤5% test FPR budget, not the operating point used in the confusion flows and not newly selected deployment thresholds. HTTP/SYN/UDP recall is 52.94/97.83/73.16% for MLP versus 28.64/69.29/66.84% for the scalar rule under that budget. UDP's scalar rule is better below approximately 0.752% FPR. At cutoff 0.5, HTTP's false-positive rate is 24.53%, so neither perfect separation nor universal rule dominance is claimed. This is post-hoc descriptive reuse of synthetic local-network data; overlapping windows are correlated, no significance claim is made, and performance against the best tuned multifeature rules or real-world traffic is not established. No model, prediction, generator or deployed threshold was changed.

三个协议各用一个冻结的v4全量MLP，测试窗口分别为766/1,057/779。上方流向图为原门槛0.5的真实混淆计数，单位是IP统计窗口；中间为固定20箱、每类各自归一化的分数分布，未平滑、未删箱，纵轴随协议分布改变，分数不是校准概率；下方复用此前完整阈值扫描，比较同一误报预算内最高识别率，坐标均保留0–100%。顶部数字是≤5%测试误报预算下的曲线读数，与上方门槛0.5的流向不是同一操作点，没有据此重新选择部署阈值。对照仅是单速率规则；UDP在约0.752%以下误报预算时规则更好，HTTP在0.5时误报率仍达24.53%。这些是本地合成流量的事后描述性结果，窗口相关，不能外推为真实网络或所有组合规则上的优势。数据、预测、模型和原部署门槛均未修改。
"""

README="""# MLP 专用 Figure

本图只展示MLP，不含Q学习或服务队列结果。文件mlp-figure.pdf为单页矢量主图，另有6300×3780 PNG、SVG、预览及中英文图注caption.txt。

## 三层证据

每列是一个协议。上层是0.5门槛的真实类别→预测类别流向；中层是正常/攻击的风险分数分布；下层是冻结分数的完整阈值权衡。顶部直接报告≤5%误报预算时MLP与单速率规则的最高识别率。

| 协议 | MLP识别率（≤5% FPR） | 单速率规则识别率 | 差值 |
|---|---:|---:|---:|
| HTTP | 52.94% | 28.64% | +24.30个百分点 |
| SYN | 97.83% | 69.29% | +28.53个百分点 |
| UDP | 73.16% | 66.84% | +6.32个百分点 |

5%是预算上限；有限正常样本下实际可用预算分别为4.80%、4.9347%、4.7619%。这些值来自2026-11-21已归档阈值扫描，不是新训练或新部署的阈值。流向图仍按原0.5门槛，所以其中的识别率/误报率与顶部预算比较不同。

## 开源图型

流向图继续沿用用户认可的[Plotly Sankey官方示例](https://plotly.com/python/sankey-diagram/)，布局直接调用Plotly.js使用的@plotly/d3-sankey。分数直方图使用Seaborn/Matplotlib的经验分布绘法，参考[Seaborn联合及边缘直方图](https://seaborn.pydata.org/examples/joint_histogram.html)；曲线仍是原有的阈值扫描数据，不生成新点或平滑。样式与上一张Q流向图保持同一套字体、流程配色与矢量导出方式。

## 数据与核验

输入为mlp-v4-20261121的三个mixed_full模型、原predictions.csv、features.csv，以及原dual-frontier和mlp-diagnostics归档。通过样本键逐一对应测试标签与冻结分数；重新核算0.5混淆计数、20箱分数直方图和5%预算读数，与原归档完全一致。三个模型文件及全部输入有SHA-256核查，未重训或生成新预测。

必须保留的限制：对照只用HTTP请求速率、SYN包速率、UDP字节速率，不能将结果外推为优于调优组合规则；UDP在极低误报预算下存在交叉；HTTP原0.5门槛误报率24.53%，图中如实显示；相邻5秒IP窗口重叠，2,602个窗口不是2,602次独立实验；风险分数不是已校准概率。完整原实验规则对照仍见../mlp-v4-20261121/rule-comparison/report.md。

## 复现

```bash
npm ci --prefix ddos-lab/figure-renderer
uv run --python 3.13 --with numpy --with matplotlib --with seaborn --with cairosvg --with pillow python ddos-lab/plot_mlp_figure.py \\
  --output artifacts/mlp/mlp-figure-20261127
```

macOS使用Homebrew Cairo时可为Python命令添加前缀 `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`。code/归档源码和Node锁文件，data/保留混淆计数、逐窗口分数、分箱及完整误报预算扫描；manifest.json记录来源，SHA256SUMS核验产物。
"""


if __name__=='__main__':main()
