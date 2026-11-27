"""Narrative-led A0 poster revision using the exact frozen figures from the first proof."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

import matplotlib
import pymupdf as fitz
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor

ROOT=Path(__file__).resolve().parent.parent
INK='#263238';MUTED='#526773';GREEN='#00A982';PURPLE='#636EFA'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

COPY={
    'problem': 'Traffic limits trade attack suppression against collateral blocking. Tight limits can reject legitimate bursts; loose limits admit more attack traffic. A detector estimates suspiciousness, but the defender still has to decide how much traffic to accept as conditions change.',
    'approach': 'We separate <b>risk estimation</b> from <b>quota selection</b>. Three MLPs score sources in HTTP, SYN and UDP. Three Q-learning policies combine those scores with queue pressure and the previous quota, aiming to preserve normal access under attack.',
    'risk': '<b>Learn risk.</b> Train each MLP on labeled normal/attack windows, using five seconds of statistics per IP. HTTP uses request rate, burstiness and connection reuse. SYN uses SYN rate, handshake completion and retransmissions. UDP uses packet rate, byte rate and burstiness.',
    'control': '<b>Learn control.</b> Freeze the MLPs, then try quota actions on identical replayed arrivals. Q-learning rewards normal completions and penalizes failures and needless switching; future rewards also influence the update.',
    'act': '<b>Apply the policy.</b> Each protocol shares a 48-state Q table across IPs. Every second it selects Loose, Moderate or Strict; a sliding-window limiter enforces the quota.',
    'setup': '<b>Evaluate fairly.</b> Mix independent normal clients with three difficulty levels of local attacks. Split data by episode. Control tests use 180-second traces with the same arrivals and capacity for both policies.',
    'detection': 'We compare MLP scores with a <b>single-rate rule</b> on the same held-out windows. Sweeping both thresholds reveals the recall / false-positive trade-off.<br/><br/>MLP leads over most budgets. UDP is an exception below about <b>0.75% FPR</b>. Insets show the signed recall gap at the same budget.',
    'outcomes': 'Both policies share the same MLP, quota levels and server capacity. Q reduces normal failures by <b>14.5% / 3.2% / 31.8%</b> for HTTP / SYN / UDP. In the paired plot, <b>40</b> protocol episodes improve and <b>14</b> tie.',
    'policy': 'At a fixed previous quota, the maps show the next limit.<br/><br/>Higher risk or queue pressure <b>cannot loosen it</b>. We impose that direction; Q-learning chooses among allowed actions. Hatching marks states unseen in training.',
    'takeaway': 'Q improves normal service, but HTTP attack admission increases from <b>23.12% to 31.87%</b>. Detection accuracy alone does not capture this trade-off.',
    'scope': 'These are local, synthetic, per-protocol queue replays. The 54 protocol episodes share six normal-plan blocks per protocol. Next, test online with shared resources.',
}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--pdf',type=Path,required=True)
    a=ap.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    pdf=a.pdf.resolve();pdf.parent.mkdir(parents=True,exist_ok=True)
    if pdf.exists():raise FileExistsError(pdf)
    v1=ROOT/'artifacts/poster/poster-a0-v1-20261127'
    sources={
        'pipeline':ROOT/'artifacts/poster/pipeline-20261127/pipeline-current.png',
        'mlp':ROOT/'artifacts/mlp/mlp-frontiers-inset-20261127/mlp-frontiers-inset.pdf',
        'flow':v1/'components/flows.pdf',
        'scatter':v1/'components/scatter.pdf',
        'policy':v1/'components/policy.pdf',
        'evaluation_manifest':v1/'manifest.json',
    }
    hashes={k:sha(p) for k,p in sources.items()}
    old=json.loads(sources['evaluation_manifest'].read_text())
    assert old['qa']['all_30_flow_percentages_verified']
    fonts=Path(matplotlib.get_data_path())/'fonts/ttf'
    pdfmetrics.registerFont(TTFont('Poster',str(fonts/'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('Poster-Bold',str(fonts/'DejaVuSans-Bold.ttf')))
    pdfmetrics.registerFontFamily('Poster',normal='Poster',bold='Poster-Bold')
    W,H=841*mm,1189*mm
    c=canvas.Canvas(str(out/'typesetting.pdf'),pagesize=(W,H))
    c.setTitle('Risk-Aware DDoS Defense - narrative poster v2')
    boxes=[]

    def text(x,y,s,size=28,bold=False,color=INK,width=None):
        font='Poster-Bold' if bold else 'Poster'
        w=pdfmetrics.stringWidth(s,font,size)/mm
        if width is not None:assert w<=width,(s,w,width)
        c.setFont(font,size);c.setFillColor(HexColor(color))
        c.drawString(x*mm,H-y*mm-size*.82,s)
        boxes.append(dict(kind='text',text=s,x=x,y=y,w=w,h=size/mm))

    def paragraph(key,x,y,w,max_h,size=28,leading=37):
        s=ParagraphStyle('body',fontName='Poster',fontSize=size,leading=leading,textColor=HexColor(INK))
        p=Paragraph(COPY[key],s);pw,ph=p.wrap(w*mm,1000)
        assert ph/mm<=max_h,(key,ph/mm,max_h)
        p.drawOn(c,x*mm,H-y*mm-ph)
        boxes.append(dict(kind='body',key=key,x=x,y=y,w=w,h=ph/mm,text=COPY[key]))
        return ph/mm

    def heading(x,y,label,width=793):text(x,y,label,31,bold=True,width=width)
    def key(x,y,label,color,dashed=False):
        c.setLineWidth(3);c.setStrokeColor(HexColor(color));c.setDash([10,6] if dashed else [])
        c.line(x*mm,H-(y+4)*mm,(x+15)*mm,H-(y+4)*mm);c.setDash([])
        text(x+20,y,label,24)
    def rule(y):
        c.setStrokeColor(HexColor('#DCE4E8'));c.setLineWidth(.9)
        c.line(24*mm,H-y*mm,817*mm,H-y*mm)

    text(24,23,'Risk-Aware DDoS Defense',86,bold=True,width=605)
    text(24,61,'MLP risk estimation + constrained Q-learning',33,width=610)
    text(24,82,'Learning whom to limit, then deciding how much to admit.',27,width=620)
    text(668,29,'Ruiyang Li',27,bold=True,width=149)
    text(668,45,'Xuanyin Wu',27,bold=True,width=149)
    text(668,67,'Computer Networks',23,width=149)
    text(668,82,'Course Project · 2026',23,width=149)
    c.setStrokeColor(HexColor(GREEN));c.setLineWidth(5)
    c.line(24*mm,H-102*mm,817*mm,H-102*mm)

    heading(24,115,'01  THE CHALLENGE',388)
    heading(429,115,'OUR APPROACH',388)
    paragraph('problem',24,136,388,62)
    paragraph('approach',429,136,388,62)
    rule(202)

    heading(24,214,'02  DETECT RISK, THEN CHOOSE A LIMIT')
    y=236
    for name in ('risk','control','act','setup'):
        y+=paragraph(name,518,y,299,238-(y-236),27,36)+10
    assert y-10<=474,('method block overflow',y)
    rule(480)

    heading(24,493,'03  DETECTION',227)
    key(507,494,'MLP',GREEN)
    key(641,494,'Rate-only rule',PURPLE,True)
    paragraph('detection',24,517,227,126,27,36)
    rule(650)

    heading(24,663,'04  ADAPTIVE DEFENSE',475)
    key(286,665,'Manual tiers',PURPLE)
    key(414,665,'Q policy',GREEN)
    text(518,664,'What changes with Q?',30,bold=True,width=299)
    paragraph('outcomes',518,684,299,59,27,36)
    # Keep normalization in the body at the same reading size, not as fine print.
    text(24,970,'Each traffic class is normalized separately.',25,width=475)
    rule(987)

    heading(24,999,'05  POLICY LOGIC',227)
    text(563,1000,'Previous quota: Moderate',25,width=254)
    paragraph('policy',24,1022,227,87,26,34)
    rule(1115)

    text(24,1125,'TAKEAWAY',29,bold=True,width=388)
    text(429,1125,'SCOPE & NEXT STEP',29,bold=True,width=388)
    paragraph('takeaway',24,1142,388,35,25,32)
    paragraph('scope',429,1142,388,35,25,32)
    c.showPage();c.save()

    doc=fitz.open(out/'typesetting.pdf');page=doc[0];placements=[]
    def put(name,x,y,w,h,clip=None):
        s=fitz.open(sources[name]);r=s[0].rect if clip is None else fitz.Rect(clip)
        target=fitz.Rect(x*mm,y*mm,(x+w)*mm,(y+h)*mm)
        page.show_pdf_page(target,s,0,clip=r,keep_proportion=True)
        placements.append(dict(name=name,x=x,y=y,w=w,h=h,clip=list(r)))
        s.close()
    raster=fitz.open(sources['pipeline']);p=fitz.open('pdf',raster.convert_to_pdf());r=p[0].rect
    clip=fitz.Rect(0,r.height*124/941,r.width,r.height)
    pw=475;ph=pw*(941-124)/1672
    page.show_pdf_page(fitz.Rect(24*mm,236*mm,(24+pw)*mm,(236+ph)*mm),p,0,clip=clip)
    placements.append(dict(name='pipeline',x=24,y=236,w=pw,h=ph,source_crop_top_px=124))
    p.close();raster.close()
    put('mlp',269,516,548,115.1,clip=[0,27,885.6,213])
    put('flow',24,689,475,277.08)
    put('scatter',533,744,284,232)
    put('policy',269,1022,548,86.88)
    doc.set_metadata({'title':'Risk-Aware DDoS Defense - A0 poster v2','author':'Ruiyang Li; Xuanyin Wu',
                      'subject':'Narrative-led poster; frozen local experiment results'})
    doc.save(pdf,garbage=4,deflate=True);doc.close()
    assert hashes=={k:sha(p) for k,p in sources.items()}
    for b in boxes+placements:
        assert 0<=b['x'] and 0<=b['y'] and b['x']+b['w']<=841 and b['y']+b['h']<=1189,b
    # Validate explanatory text against figure slots; no body may be covered by a plot.
    for body in boxes:
        for art in placements:
            ix=min(body['x']+body['w'],art['x']+art['w'])-max(body['x'],art['x'])
            iy=min(body['y']+body['h'],art['y']+art['h'])-max(body['y'],art['y'])
            assert ix<=.1 or iy<=.1,('text/figure overlap',body,art)
    final=fitz.open(pdf);extracted=final[0].get_text()
    for s in ('THE CHALLENGE','OUR APPROACH','Learn risk.','Learn control.','14.5%','31.87%','SCOPE & NEXT STEP'):
        assert s in extracted,s
    assert '\ufffd' not in extracted and '\u25a1' not in extracted
    final.close()
    body_words=sum(len(re.sub('<[^>]+>',' ',v).split()) for v in COPY.values())
    manifest=dict(version='A0 portrait poster v2 - narrative',page_mm=[841,1189],body_words=body_words,
                  body_font_pt=[25,28],sources={k:dict(path=str(p.relative_to(ROOT)),sha256=hashes[k]) for k,p in sources.items()},
                  diagrams=1,data_figures=4,no_data_or_model_changes=True,
                  pipeline_source_unchanged=True,layout=placements,text_boxes=boxes,
                  script_sha256=sha(__file__),pdf_path=str(pdf.relative_to(ROOT)),pdf_sha256=sha(pdf),
                  pipeline_note='Same preserved artwork; existing feedback-arrow semantic review remains pending.',
                  body_plot_overlap_check='pass')
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (out/'content.json').write_text(json.dumps(COPY,indent=2)+'\n')
    shutil.copy2(__file__,out/Path(__file__).name)
    (out/'README.md').write_text(
        '# A0 poster 第二版：正文组织叙事\n\n'
        '针对第一版“只有 figure、没有足够文字”的反馈，增加问题、方案、特征、训练/执行流程、对照口径、结果解释与结论。'
        f'正文约 {body_words} 个英文词，字号 25–28 pt；所有说明均为正文，不使用细字脚注。'
        '同一批四张图重新缩排，图形不改数据；主流程原文件保持不变。\n\n'
        '四张图的向量内容直接复用已核验来源；MLP 仍包含完整前沿与差值小图，流向仍展示全部正常/攻击去向，'
        '散点仍为 54 点，选档仍为中档切片。第一版保留。正文原文在 content.json，坐标与来源哈希在 manifest.json。\n\n'
        '这是供人工审核的第二版视觉样张；主流程已有的反馈箭头语义待审事项未因排版而修改。'
        '没有进行新训练、数据生成或阈值选择。\n\n'
        '复现：`uv run --python 3.13 --with matplotlib --with reportlab --with pymupdf '
        'python ddos-lab/build_poster_a0_v2.py --output artifacts/poster/poster-a0-v2-reproduce --pdf output/pdf/poster-a0-v2-reproduce.pdf`\n')
    print(json.dumps(dict(pdf=str(pdf),body_words=body_words,figures=4,source_files_unchanged=True)))


if __name__=='__main__':main()
