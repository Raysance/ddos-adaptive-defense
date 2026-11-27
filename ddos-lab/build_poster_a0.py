"""A0 portrait poster proof: frozen evidence, vector charts, no explanatory fine print."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import cairosvg
import pymupdf as fitz
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Rectangle
from matplotlib import font_manager
import numpy as np
import pandas as pd
import seaborn as sns
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor

from q_policy_v4 import assert_policy

ROOT=Path(__file__).resolve().parent.parent
SHA=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
INK='#263238';MUTED='#526773';GREEN='#00A982';PURPLE='#636EFA'


def save_plot(fig, path):
    fig.savefig(path, facecolor='white')
    plt.close(fig)


def scatter(source, target):
    data=pd.read_csv(source)
    assert len(data)==54
    x=data.manual_failure.to_numpy();y=data.q_failure.to_numpy()
    assert int((y<x-1e-9).sum())==40 and int((abs(y-x)<=1e-9).sum())==14
    assert np.all(x>=0) and np.all(x<=60) and np.all(y>=0) and np.all(y<=60)
    data['protocol']=data.protocol.str.upper()
    palette={'HTTP':PURPLE,'SYN':'#8A929B','UDP':GREEN}
    sns.set_theme(style='ticks',font='DejaVu Sans',font_scale=.85)
    g=sns.JointGrid(data=data,x='manual_failure',y='q_failure',height=5,ratio=5,space=.08,
                   xlim=(0,60),ylim=(0,60),marginal_ticks=False)
    g.ax_joint.fill_between([0,60],[0,0],[0,60],color=GREEN,alpha=.045,lw=0)
    g.ax_joint.plot([0,60],[0,60],color='#A2ACB3',ls=(0,(4,3)),lw=.9,zorder=0)
    sns.scatterplot(data=data,x='manual_failure',y='q_failure',hue='protocol',style='protocol',
                    palette=palette,s=45,alpha=.9,edgecolor='white',linewidth=.5,ax=g.ax_joint)
    g.ax_joint.set_aspect('equal',adjustable='box')
    bins=np.arange(0,65,5)
    for p,color in palette.items():
        sub=data[data.protocol==p]
        sns.histplot(data=sub,x='manual_failure',bins=bins,element='step',fill=True,
                     color=color,alpha=.10,lw=.9,ax=g.ax_marg_x)
        sns.histplot(data=sub,y='q_failure',bins=bins,element='step',fill=True,
                     color=color,alpha=.10,lw=.9,ax=g.ax_marg_y)
    g.ax_joint.set(xlabel='Normal failures without Q (%)',ylabel='Normal failures with Q (%)',
                   xticks=range(0,61,15),yticks=range(0,61,15))
    g.ax_joint.xaxis.label.set_size(10.5);g.ax_joint.yaxis.label.set_size(10.5)
    g.ax_joint.tick_params(labelsize=9,length=3)
    g.ax_joint.legend(title=None,loc='upper left',frameon=False,fontsize=9.5)
    g.ax_joint.text(39,43,'No change',rotation=45,fontsize=9,color=MUTED)
    g.ax_joint.text(42,8,'Fewer failures',ha='center',fontsize=10,color='#00896A')
    for ax in [g.ax_joint,g.ax_marg_x,g.ax_marg_y]:
        for spine in ax.spines.values():spine.set_linewidth(.7);spine.set_color('#94A3AD')
    g.figure.savefig(target,bbox_inches='tight',pad_inches=.035,facecolor='white')
    plt.close(g.figure)
    return {'points':54,'improved':40,'unchanged':14,'worse':0,'axes':[0,60],'histogram_bin_pp':5}


def policy(source,target):
    spec=json.loads((source/'selection.json').read_text())
    colors=['#D7E7F3','#76A8CC','#E6A251']
    edgesx=[0,.3,.6,.9,1];edgesy=[0,.25,.5,.75,1]
    anchors={'http':{1:(.34,.42),2:(.81,.875)},
             'syn':{0:(.43,.125),1:(.43,.50),2:(.5,.875)},
             'udp':{0:(.49,.125),1:(.64,.50),2:(.5,.875)}}
    fig,axes=plt.subplots(1,3,figsize=(12.3,1.95),sharex=True,sharey=True)
    fig.subplots_adjust(left=.055,right=.99,bottom=.24,top=.83,wspace=.16)
    checks=[]
    for p,ax in zip(('http','syn','udp'),axes):
        path=source/p/'policy.npy';assert SHA(path)==spec['protocols'][p]['policy_sha256']
        full=np.load(path,allow_pickle=False);assert_policy(full)
        vals=full.reshape(4,4,3)[:,:,1]
        visits=np.load(source/p/'visits.npy',allow_pickle=False).sum(axis=1).reshape(4,4,3)[:,:,1]
        mesh=ax.pcolormesh(edgesx,edgesy,vals,cmap=ListedColormap(colors),
                          norm=BoundaryNorm([-.5,.5,1.5,2.5],3),shading='flat',edgecolors='face',lw=0)
        np.testing.assert_array_equal(mesh.get_array().reshape(4,4),vals)
        for r in range(4):
            for c in range(4):
                if visits[r,c]==0:
                    ax.add_patch(Rectangle((edgesx[c],edgesy[r]),edgesx[c+1]-edgesx[c],edgesy[r+1]-edgesy[r],
                                          facecolor='none',edgecolor='#82919B',lw=0,hatch='//',alpha=.6))
        for action,(x,y) in anchors[p].items():
            ax.text(x,y,['Loose','Moderate','Strict'][action],fontsize=9,ha='center',va='center',color='#243E50',weight='bold')
        ax.set(xlim=(0,1),ylim=(0,1),xticks=[0,.5,1],yticks=[0,.5,1])
        ax.set_title(p.upper(),loc='left',fontsize=11,weight='bold',pad=5)
        ax.tick_params(length=0,labelsize=8.5,pad=3)
        sns.despine(ax=ax)
        for side in ('left','bottom'):ax.spines[side].set_color('#A7B6C1');ax.spines[side].set_linewidth(.6)
        checks.append(dict(protocol=p,states=16,visited=int((visits>0).sum()),policy_sha256=SHA(path)))
    fig.text(.005,.53,'MLP risk',rotation=90,va='center',fontsize=10,color=INK)
    fig.text(.525,.025,'Queue pressure',ha='center',fontsize=10,color=INK)
    save_plot(fig,target)
    return checks


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--pdf',type=Path,required=True)
    a=ap.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    a.pdf=a.pdf.resolve();a.pdf.parent.mkdir(parents=True,exist_ok=True)
    if a.pdf.exists():raise FileExistsError(a.pdf)
    work=out/'components';work.mkdir()
    plt.rcParams.update({'pdf.fonttype':42,'svg.fonttype':'path','hatch.linewidth':.35})
    sources={
        'pipeline':ROOT/'artifacts/poster/pipeline-20261127/pipeline-current.png',
        'mlp':ROOT/'artifacts/mlp/mlp-frontiers-inset-20261127/mlp-frontiers-inset.pdf',
        'flow':ROOT/'artifacts/poster/results-set-20261127/data/flow-layout.json',
        'counts':ROOT/'artifacts/poster/results-set-20261127/data/traffic-outcomes-counts.csv',
        'paired':ROOT/'artifacts/poster/results-set-20261127/data/paired-coordinates.csv',
        'q':ROOT/'artifacts/qlearning/q-final-20261123/selection.json',
    }
    hashes={k:SHA(v) for k,v in sources.items()}
    renderer=ROOT/'ddos-lab/figure-renderer/render_poster_flows.cjs'
    subprocess.run(['node',str(renderer),str(sources['flow']),str(work/'flows.svg')],check=True)
    svg=work/'flows.svg';svg.write_text('\n'.join(s.rstrip() for s in svg.read_text().splitlines())+'\n')
    cairosvg.svg2pdf(url=str(svg),write_to=str(work/'flows.pdf'))
    scatter_audit=scatter(sources['paired'],work/'scatter.pdf')
    policy_audit=policy(sources['q'].parent,work/'policy.pdf')

    fontdir=Path(matplotlib.get_data_path())/'fonts/ttf'
    pdfmetrics.registerFont(TTFont('Poster',str(fontdir/'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('Poster-Bold',str(fontdir/'DejaVuSans-Bold.ttf')))
    W,H=841*mm,1189*mm
    base=work/'typesetting.pdf';c=canvas.Canvas(str(base),pagesize=(W,H))
    c.setTitle('Risk-Aware DDoS Defense - A0 poster proof')
    c.setAuthor('Ruiyang Li; Xuanyin Wu')
    boxes=[]

    def label(x,y,text,size=26,color=INK,bold=False,max_width=None):
        font='Poster-Bold' if bold else 'Poster'
        width=pdfmetrics.stringWidth(text,font,size)/mm
        if max_width is not None:assert width<=max_width,(text,width,max_width)
        c.setFillColor(HexColor(color));c.setFont(font,size)
        c.drawString(x*mm,H-y*mm-size*.82,text)
        boxes.append(dict(kind='text',text=text,x=x,y=y,w=width,h=size/mm))

    def para(x,y,w,text,size=25,leading=34,color=INK):
        style=ParagraphStyle('poster',fontName='Poster',fontSize=size,leading=leading,textColor=HexColor(color))
        p=Paragraph(text,style);pw,ph=p.wrap(w*mm,1000)
        p.drawOn(c,x*mm,H-y*mm-ph)
        boxes.append(dict(kind='paragraph',text=text,x=x,y=y,w=w,h=ph/mm))
        return ph/mm

    def section(y,text):
        label(24,y,text,31,bold=True)

    def key(x,y,text,color,dashed=False):
        c.setStrokeColor(HexColor(color));c.setLineWidth(4)
        c.setDash([11,7] if dashed else [])
        c.line(x*mm,H-(y+4)*mm,(x+20)*mm,H-(y+4)*mm)
        c.setDash([]);label(x+26,y,text,25)

    label(24,23,'Risk-Aware DDoS Defense',86,bold=True,max_width=605)
    label(24,61,'MLP risk estimation + constrained Q-learning',33,max_width=610)
    label(24,82,'Per-source detection and adaptive quotas for HTTP, SYN and UDP.',26,max_width=620)
    label(668,29,'Ruiyang Li',27,bold=True,max_width=149)
    label(668,45,'Xuanyin Wu',27,bold=True,max_width=149)
    label(668,67,'Computer Networks',23,max_width=149)
    label(668,82,'Course Project · 2026',23,max_width=149)
    c.setStrokeColor(HexColor(GREEN));c.setLineWidth(5)
    c.line(24*mm,H-102*mm,817*mm,H-102*mm)

    section(115,'01  FROM DETECTION TO CONTROL')
    label(577,141,'Detect per source',30,bold=True,max_width=240)
    para(577,160,240,'Three protocol-specific MLPs turn five-second traffic statistics into a risk score for each IP.',25,34)
    label(577,190,'MLP architecture: 3 → 32 → 16 → 1',24,color=MUTED,max_width=240)
    label(577,215,'Adapt the quota',30,bold=True,max_width=240)
    para(577,234,240,'Three shared Q tables use risk, queue pressure and the previous quota. Each selects Loose, Moderate or Strict every second.',25,34)
    label(577,282,'48 states per table; 3 quota actions.',24,color=MUTED,max_width=240)
    label(577,306,'Compare fairly',30,bold=True,max_width=240)
    para(577,325,240,'Freeze the MLP; replay the same arrivals and capacity. Control tests use 180 s traces: 54 protocol episodes and six normal-plan blocks per protocol.',24,33)
    para(577,381,240,'Synthetic local traffic; separate protocol queues.',24,33,color=MUTED)

    section(417,'02  DETECTION TRADE-OFF')
    key(557,419,'MLP',GREEN)
    key(659,419,'Rate-only rule',PURPLE,True)
    label(24,611,'MLP leads across most false-positive budgets; the UDP rule leads below 0.75% FPR.',25,max_width=793)

    section(636,'03  DEFENSE OUTCOMES')
    key(496,638,'MLP + manual tiers',PURPLE)
    key(704,638,'MLP + Q',GREEN)
    label(24,963,'Normal failures fall by 14.5% (HTTP), 3.2% (SYN) and 31.8% (UDP) relative to manual tiers.',25,max_width=793)
    label(24,977,'HTTP attack admission rises from 23.12% to 31.87%. Flow widths are normalized separately.',25,max_width=793)

    section(1003,'04  HOW Q CHOOSES LIMITS')
    label(586,1005,'Previous quota: Moderate',25,max_width=231)
    label(24,1154,'Hatching marks unvisited states. Monotone action constraints are imposed; these maps show policy structure.',23,max_width=793)
    c.showPage();c.save()

    doc=fitz.open(base);page=doc[0]
    placements=[]
    def put_pdf(source,x,y,w,h,clip=None,tag=None):
        src=fitz.open(source)
        r=src[0].rect if clip is None else fitz.Rect(clip)
        dest=fitz.Rect(x*mm,y*mm,(x+w)*mm,(y+h)*mm)
        actual=page.show_pdf_page(dest,src,0,clip=r,keep_proportion=True)
        placements.append(dict(name=tag or Path(source).name,x=x,y=y,w=w,h=h,clip=list(r)))
        src.close()
    raster=fitz.open(sources['pipeline']);pipe=fitz.open('pdf',raster.convert_to_pdf())
    pr=pipe[0].rect
    clip=fitz.Rect(0,pr.height*124/941,pr.width,pr.height)
    pw=535;ph=pw*(941-124)/1672
    page.show_pdf_page(fitz.Rect(24*mm,137*mm,(24+pw)*mm,(137+ph)*mm),pipe,0,clip=clip)
    placements.append(dict(name='unchanged pipeline body',x=24,y=137,w=pw,h=ph,source_crop_top_px=124))
    pipe.close();raster.close()
    put_pdf(sources['mlp'],24,438,793,166.5,clip=[0,27,885.6,213],tag='MLP; title and footer replaced by poster text')
    put_pdf(work/'flows.pdf',24,662,507,295.75,tag='normal and attack outcomes')
    put_pdf(work/'scatter.pdf',546,663,271,291,tag='paired episodes; all 54 points')
    put_pdf(work/'policy.pdf',24,1022,793,125.72,tag='same exact previous-moderate policy slice')
    doc.set_metadata({'title':'Risk-Aware DDoS Defense - A0 poster proof','author':'Ruiyang Li; Xuanyin Wu',
                      'subject':'Frozen local DDoS trace evaluation; MLP and constrained Q-learning'})
    doc.save(a.pdf,garbage=4,deflate=True);doc.close()
    final=fitz.open(a.pdf)
    assert len(final)==1
    np.testing.assert_allclose([final[0].rect.width,final[0].rect.height],[W,H],atol=.02)
    for b in boxes+placements:
        assert 0<=b['x'] and 0<=b['y'] and b['x']+b['w']<=841 and b['y']+b['h']<=1189,b
    text=final[0].get_text()
    for phrase in ('Ruiyang Li','Xuanyin Wu','23.12%','31.87%','0.75%','Previous quota: Moderate'):
        assert phrase in text,phrase
    final.close()
    assert hashes=={k:SHA(v) for k,v in sources.items()}
    manifest=dict(version='A0 portrait poster proof v1',page_mm=[841,1189],
                  sources={k:dict(path=str(v.relative_to(ROOT)),sha256=hashes[k]) for k,v in sources.items()},
                  figures=4,pipeline_source_unchanged=True,
                  pipeline_note='Original artwork body embedded without altering arrows; headline cropped only. Existing feedback-arrow semantic review remains pending.',
                  no_new_data_or_models=True,scatter=scatter_audit,policy=policy_audit,
                  print_typography='Poster body 23-33 pt; main headline 86 pt; chart labels scaled from vector components.',
                  layout=placements,text_boxes=boxes,script_sha256=SHA(__file__),renderer_sha256=SHA(renderer),
                  pdf_path=str(a.pdf.relative_to(ROOT)),pdf_sha256=SHA(a.pdf))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    data_dir=out/'data';data_dir.mkdir()
    for key in ('flow','counts','paired'):shutil.copy2(sources[key],data_dir/sources[key].name)
    code=out/'code';code.mkdir()
    shutil.copy2(__file__,code/Path(__file__).name);shutil.copy2(renderer,code/renderer.name)
    (out/'README.md').write_text(
        '# A0 竖版 poster 第一版\n\n'
        '完整视觉样张，英文正文。姓名顺序为李睿阳、伍玄胤。统一绿/紫方法配色、无大号数字卡片、无额外细字脚注。'
        '四张数据图与现有主流程已实际拼版，不是占位线框。正式 PDF 位于 `'+str(a.pdf.relative_to(ROOT))+'`。\n\n'
        '排版使用 ReportLab，矢量图用 PyMuPDF 合成，Sankey 继续使用 Plotly 的 d3-sankey。MLP 原曲线和内嵌差值图直接嵌入；'
        '流向图只重排标签与节点间距，散点保留全部 54 点、相同坐标和直方图箱；选档仍为相同策略的中档切片。'
        'HTTP 放行代价与 UDP 极低误报例外均保留在正常字号正文中。未重训、未改流量。\n\n'
        '本版只用于审核总体视觉，不声明印刷定稿。主流程原图只在页面中略去重复标题；原文件未变，已有反馈箭头语义待审事项仍保留。'
        '流向图分别归一化正常/攻击流量，攻击单位为 HTTP 请求、SYN 包、UDP IP 字节；通过限流器不等于攻击成功。'
        '54 个协议回合来自 36 个网络回合，每协议只有六个正常计划块；这是离线独立协议队列回放。\n\n'
        '复现：`DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib uv run --python 3.13 --with numpy --with pandas --with matplotlib --with seaborn --with cairosvg --with reportlab --with pymupdf '
        'python ddos-lab/build_poster_a0.py --output artifacts/poster/poster-a0-reproduce --pdf output/pdf/poster-a0-reproduce.pdf`\n')
    print(json.dumps(dict(pdf=str(a.pdf),artifacts=str(out),page_mm=[841,1189],figures=4,source_files_unchanged=True)))


if __name__=='__main__':main()
