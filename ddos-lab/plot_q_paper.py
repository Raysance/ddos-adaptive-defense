"""Build one vector research figure with XeLaTeX/PGFPlots from frozen results."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import subprocess
import zipfile
import pymupdf

from plot_q_poster import PROTOCOLS, MANUAL, Q, collect, csv_out, sha


PREAMBLE = r"""\documentclass[border=5pt]{standalone}
\usepackage{fontspec}
\IfFontExistsTF{Arial}{\setmainfont{Arial}}{\setmainfont{TeX Gyre Heros}}
\usepackage{pgfplots}
\usepgfplotslibrary{groupplots}
\usetikzlibrary{calc}
\pgfplotsset{compat=1.18}
\definecolor{Ink}{HTML}{26323D}
\definecolor{Muted}{HTML}{7A8691}
\definecolor{Rule}{HTML}{A8B3BC}
\definecolor{Blue}{HTML}{327AA5}
\definecolor{Green}{HTML}{42877F}
\definecolor{Orange}{HTML}{CB7D32}
\definecolor{Cost}{HTML}{9C6370}
\definecolor{Pale}{HTML}{F7F8FA}
\pgfplotsset{
  every axis/.append style={
    scale only axis, width=7.35cm, height=4.25cm,
    font=\fontsize{8}{9}\selectfont,
    tick label style={font=\fontsize{7.5}{8.5}\selectfont},
    label style={font=\fontsize{8}{9}\selectfont},
    axis lines*=left, axis line style={draw=Ink,line width=.45pt},
    xticklabel={\pgfmathprintnumber[assume math mode=true]{\tick}},
    yticklabel={\pgfmathprintnumber[assume math mode=true]{\tick}},
    tick style={draw=Ink,line width=.4pt}, tick align=outside,
    major tick length=2.5pt, minor tick num=0,
    scaled ticks=false, enlarge x limits=false, enlarge y limits=false,
    clip=false, grid=none, unbounded coords=jump,
    legend style={draw=none,fill=none,font=\fontsize{7.3}{8.5}\selectfont,
      /tikz/every even column/.append style={column sep=6pt}},
    legend cell align=left
  }
}
\begin{document}
\color{Ink}
\begin{tikzpicture}
\begin{groupplot}[group style={group size=2 by 2,horizontal sep=2.1cm,vertical sep=2.25cm}]
%%PANEL_A%%
%%PANEL_B%%
%%PANEL_C%%
%%PANEL_D%%
\end{groupplot}
\node[anchor=west,font=\fontsize{9}{10}\selectfont,inner sep=0pt]
  at ($(group c1r1.north west)+(-.44cm,.72cm)$) {\textbf{a}\hspace{6pt} Normal failure reduction};
\node[anchor=west,font=\fontsize{9}{10}\selectfont,inner sep=0pt]
  at ($(group c2r1.north west)+(-.44cm,.72cm)$) {\textbf{b}\hspace{6pt} Gain decomposition};
\node[anchor=west,font=\fontsize{9}{10}\selectfont,inner sep=0pt]
  at ($(group c1r2.north west)+(-.44cm,.72cm)$) {\textbf{c}\hspace{6pt} Cumulative service gain};
\node[anchor=west,font=\fontsize{9}{10}\selectfont,inner sep=0pt]
  at ($(group c2r2.north west)+(-.44cm,.72cm)$) {\textbf{d}\hspace{6pt} All paired episodes};
\begin{scope}[shift={($(group c2r2.south west)+(.9cm,-.7cm)$)}]
  \shade[left color=Blue,right color=Pale] (0,0) rectangle (2.7,.14);
  \shade[left color=Pale,right color=Orange] (2.7,0) rectangle (5.4,.14);
  \foreach \x/\v in {0/−20,1.35/−10,2.7/0,4.05/10,5.4/20} {
    \draw[Ink,line width=.4pt] (\x,0) -- (\x,-.06);
    \node[anchor=north,font=\fontsize{7}{8}\selectfont,inner sep=1pt] at (\x,-.09) {\v};
  }
  \node[anchor=north,font=\fontsize{7.5}{8.5}\selectfont,inner sep=0pt]
    at (2.7,-.47) {Success gain vs. manual (percentage points)};
\end{scope}
\end{tikzpicture}
\end{document}
"""


def block_statistics(paired):
    blocks = defaultdict(lambda: [0, 0, 0])
    for row in paired:
        v = blocks[(row['protocol'], row['normal_seed_block'])]
        v[0] += row['normal_attempts']
        v[1] += row['normal_attempts']-row['manual_successes']
        v[2] += row['normal_attempts']-row['q_successes']
    result = []
    for (p, block), (n, a, b) in blocks.items():
        assert a > 0
        result.append(dict(protocol=p, normal_seed_block=block, normal_attempts=n,
                           manual_failures=a, q_failures=b,
                           relative_failure_reduction_pct=100*(a-b)/a))
    assert len(result) == 18
    return result


def panel_a(totals, blocks):
    out = [r"""\nextgroupplot[
      xmin=0,xmax=45,ymin=-.5,ymax=2.75,
      xtick={0,10,20,30,40},ytick={0,1,2},yticklabels={UDP,SYN,HTTP},
      xlabel={Relative reduction vs. manual (\%)},
      ytick style={draw=none},
      legend style={at={(0,1.02)},anchor=south west},legend columns=2]
      \addlegendimage{only marks,mark=o,mark size=1.8pt,draw=Muted}
      \addlegendentry{Normal-plan block}
      \addlegendimage{only marks,mark=diamond*,mark size=2.5pt,Orange}
      \addlegendentry{Pooled}
    """]
    for i, t in enumerate(totals):
        y = 2-i
        gain = t['relative_failure_reduction_pct']
        out += [rf'\draw[Rule,line width=.7pt] (axis cs:0,{y}) -- (axis cs:{gain:.10f},{y});']
        group = [b for b in blocks if b['protocol'] == t['protocol']]
        assert len(group) == 6
        # Fixed offsets expose all six blocks; no random jitter or significance test.
        offsets = (-.23, -.14, -.05, .05, .14, .23)
        points = ' '.join(f'({b["relative_failure_reduction_pct"]:.10f},{y+j:.3f})' for b, j in zip(group, offsets))
        out += [r'\addplot[only marks,mark=o,mark size=1.9pt,draw=Muted,mark options={fill=white,line width=.65pt}] coordinates {'+points+'};',
                rf'\addplot[only marks,mark=diamond*,mark size=3pt,Orange] coordinates {{({gain:.10f},{y})}};',
                rf'\node[anchor=east,font=\fontsize{{8}}{{9}}\selectfont,inner sep=0pt] at (axis cs:44.5,{y}) {{{gain:.1f}\%}};']
    return '\n'.join(out)


def panel_b(totals):
    out = [r"""\nextgroupplot[
      xmin=-.7,xmax=10.7,ymin=0,ymax=100,
      xtick={1,5,9},xticklabels={HTTP,SYN,UDP},ytick={0,25,50,75,100},
      ylabel={Net gain / 1,000 normal attempts},
      legend style={at={(0,1.02)},anchor=south west},legend columns=3]
      \addlegendimage{area legend,fill=Blue,draw=none}\addlegendentry{Quota}
      \addlegendimage{area legend,fill=Cost,draw=none}\addlegendentry{Capacity}
      \addlegendimage{area legend,fill=Orange,draw=none}\addlegendentry{Net}
    """]
    for i, t in enumerate(totals):
        quota = t['quota_failure_reduction_per_1000']
        cap = t['capacity_failure_reduction_per_1000']
        net = t['extra_successes_per_1000']
        assert abs(quota+cap-net) < 1e-8
        x = 4*i
        bars = [(x, 0, quota, 'Blue', quota),
                (x+1, min(quota, net), max(quota, net), 'Cost', cap),
                (x+2, 0, net, 'Orange', net)]
        for xx, low, high, col, value in bars:
            out += [rf'\fill[{col}] (axis cs:{xx-.30:.2f},{low:.10f}) rectangle (axis cs:{xx+.30:.2f},{high:.10f});']
            if abs(high-low) < 1e-9:
                out += [rf'\draw[{col},line width=1pt] (axis cs:{xx-.30:.2f},{low:.10f}) -- (axis cs:{xx+.30:.2f},{low:.10f});']
            out += [rf'\node[anchor=south,inner sep=1pt,font=\fontsize{{7}}{{8}}\selectfont] at (axis cs:{xx},{high+2.0:.10f}) {{{value:+.1f}}};']
        out += [rf'\draw[Rule,densely dashed,line width=.4pt] (axis cs:{x+.3},{quota:.10f}) -- (axis cs:{x+.7},{quota:.10f});',
                rf'\draw[Rule,densely dashed,line width=.4pt] (axis cs:{x+1.3},{net:.10f}) -- (axis cs:{x+1.7},{net:.10f});']
    return '\n'.join(out)


def panel_c(totals):
    out = [r"""\nextgroupplot[
      xmin=0,xmax=195,ymin=-2,ymax=100,
      xtick={0,30,60,90,120,150,180},ytick={0,25,50,75,100},
      xlabel={Elapsed time (s)},ylabel={Cumulative gain / 1,000 normal attempts},
      legend style={at={(0,1.02)},anchor=south west},legend columns=3]
      \draw[Rule,line width=.35pt] (axis cs:0,0) -- (axis cs:195,0);
    """]
    for t, color, dash, mark in zip(totals, ('Blue', 'Green', 'Orange'), ('solid', 'dashed', 'densely dotted'), ('o', 'square', 'triangle')):
        p = t['protocol']
        out += [rf'\addplot[color={color},line width=1.1pt,{dash},mark={mark},mark size=1.6pt,mark repeat=30,mark phase=26,mark options={{solid,fill=white}}] table[x=window_end,y=cumulative_extra_per_1000_full_run,col sep=comma] {{data/cumulative-{p}.csv}};',
                rf'\addlegendentry{{{p.upper()}}}',
                rf'\node[anchor=west,inner sep=1.5pt,font=\fontsize{{7.5}}{{8.5}}\selectfont] at (axis cs:181,{t["extra_successes_per_1000"]:.10f}) {{{t["extra_successes_per_1000"]:.1f}}};']
    return '\n'.join(out)


def panel_d(paired):
    assert max(abs(r['gain_pp']) for r in paired) <= 20
    out = [r"""\nextgroupplot[
      xmin=.5,xmax=9.5,ymin=.5,ymax=6.5,y dir=reverse,
      axis lines=none,tick style={draw=none},xtick=\empty,ytick=\empty]
    """]
    for r in paired:
        pidx = PROTOCOLS.index(r['protocol'])
        x = pidx*3+r['difficulty']
        y = (0 if r['profile'] == r['protocol'] else 3)+r['repetition']
        v = r['gain_pp']
        # Same diverging, zero-centred scale for every cell; no clipping.
        color = f'Orange!{100*v/20:.8f}!Pale' if v >= 0 else f'Blue!{-100*v/20:.8f}!Pale'
        fg = 'white' if abs(v) >= 13 else 'Ink'
        label = f'{v:.1f}' if v >= .05 else ('<0.1' if v > 1e-9 else '0')
        out += [rf'\fill[{color}] (axis cs:{x-.48:.2f},{y-.48:.2f}) rectangle (axis cs:{x+.48:.2f},{y+.48:.2f});',
                rf'\node[text={fg},font=\fontsize{{6.8}}{{7.5}}\selectfont,inner sep=0pt] at (axis cs:{x},{y}) {{{label}}};']
    for x, label in ((2,'HTTP'),(5,'SYN'),(8,'UDP')):
        out += [rf'\node[anchor=south,font=\fontsize{{7.5}}{{8.5}}\selectfont,inner sep=0pt] at (axis cs:{x},.23) {{{label}}};']
    for y, label in enumerate(('Single 1','Single 2','Single 3','Mixed 1','Mixed 2','Mixed 3'),1):
        out += [rf'\node[anchor=east,font=\fontsize{{7}}{{8}}\selectfont,inner sep=0pt] at (axis cs:.36,{y}) {{{label}}};']
    for x in range(1,10):
        out += [rf'\node[anchor=north,font=\fontsize{{7}}{{8}}\selectfont,inner sep=0pt] at (axis cs:{x},6.65) {{D{(x-1)%3+1}}};']
    out += [r'\draw[white,line width=2pt] (axis cs:3.5,.5) -- (axis cs:3.5,6.5);',
            r'\draw[white,line width=2pt] (axis cs:6.5,.5) -- (axis cs:6.5,6.5);',
            r'\draw[white,line width=2pt] (axis cs:.5,3.5) -- (axis cs:9.5,3.5);']
    return '\n'.join(out)


CAPTION = """Figure 1. Service outcomes of frozen MLP + Q-learning versus MLP + manual risk tiers on the same 180-s captured traces, evaluated by queue replay. (a) Relative reduction in normal failures, where failure includes quota rejection and capacity timeout. Hollow points are the six normal-plan blocks per protocol (each pools D1–D3); diamonds pool all attempts. They are not confidence intervals. (b) Net additional successes per 1,000 normal attempts, decomposed into fewer quota failures and fewer capacity failures. Negative capacity terms mean more capacity failures. (c) Cumulative paired success-count differences from second 5, normalized by the protocol's full-run normal-attempt total; curves aggregate 18 episode timelines without smoothing. (d) All 54 protocol episodes: Q minus manual success rate in percentage points. Single/Mixed indicate attack profile; 1–3 identify normal-plan repetitions; D1–D3 are difficulties sharing that plan. Zero-centred colour scale is fixed at −20 to +20 pp. Normal-attempt totals are 136,122 / 89,734 / 49,516 (HTTP/SYN/UDP). Manual → Q failure rates are 17.74 → 15.16%, 9.70 → 9.39%, and 24.79 → 16.91%. These descriptive, post-hoc service gains do not imply all security metrics improve: HTTP attack work admitted rises from 23.12% to 31.87%. Results use separate protocol queues, not an online firewall or shared-capacity deployment.

图1：冻结的 MLP＋Q-learning 与 MLP＋人工风险分档策略，在同一批 180 秒抓包流量上的队列回放比较。a 正常失败的相对降幅，空心点为每协议六组正常计划，菱形为按尝试数汇总的结果，并非置信区间。b 每千次正常尝试多完成的请求数，分解为限流失败减少与容量失败减少，负分量表示该类失败增加。c 从第5秒起逐秒累计的成功次数差，分母固定为该协议完整测试的正常尝试数，汇总18条回合时间线，未平滑。d 保留全部54个协议回合；数字为成功率百分点差，Single/Mixed为单协议/混合场景，1–3为正常计划重复，D1–D3共享同一正常计划。该图是已有测试的事后描述性分析；HTTP攻击工作量通过比例从23.12%升至31.87%，业务收益不能等同于所有安全指标均改善。尚未评估在线防火墙与跨协议共享资源。
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    source = args.source.resolve()
    source_hashes = {n: sha(source/n) for n in ('summary.json','episode-results.json.gz','second-results.json.gz')}
    totals, cumulative, paired, minutes = collect(source)
    assert min(r['cumulative_extra_per_1000_full_run'] for r in cumulative) >= -2
    blocks = block_statistics(paired)
    data = out/'data'; data.mkdir(exist_ok=True)
    for name, rows in (('outcomes',totals),('paired-episodes',paired),('normal-plan-blocks',blocks),('minute-gains',minutes)):
        csv_out(data/f'{name}.csv', rows)
    for p in PROTOCOLS:
        csv_out(data/f'cumulative-{p}.csv', [r for r in cumulative if r['protocol']==p])
    tex = PREAMBLE
    for token, contents in (('A',panel_a(totals,blocks)),('B',panel_b(totals)),('C',panel_c(totals)),('D',panel_d(paired))):
        tex = tex.replace(f'%%PANEL_{token}%%',contents)
    (out/'q-paper-figure.tex').write_text('\n'.join(line.rstrip() for line in tex.splitlines())+'\n')
    (out/'caption.txt').write_text(CAPTION)
    build = out/'.build'; build.mkdir(exist_ok=True)
    command = ['xelatex','-interaction=nonstopmode','-halt-on-error',f'-output-directory={build}','q-paper-figure.tex']
    result = subprocess.run(command,cwd=out,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (build/'compile.stdout').write_text(result.stdout)
    if result.returncode:
        raise RuntimeError(result.stdout[-5000:])
    shutil.copy2(build/'q-paper-figure.pdf', out/'q-paper-figure.pdf')
    subprocess.run(['pdftoppm','-singlefile','-r','600','-png',str(out/'q-paper-figure.pdf'),str(out/'q-paper-figure')],check=True)
    subprocess.run(['pdftoppm','-singlefile','-scale-to','2200','-png',str(out/'q-paper-figure.pdf'),str(out/'preview')],check=True)
    # Text remains embedded and editable in PDF; SVG uses font outlines for portability.
    with pymupdf.open(out/'q-paper-figure.pdf') as document:
        assert len(document) == 1
        (out/'q-paper-figure.svg').write_text(document[0].get_svg_image(text_as_path=True))
    manifest = dict(source_directory=str(args.source),source_sha256=source_hashes,
                    comparison=dict(baseline=MANUAL,method=Q),simulation_only=True,
                    post_hoc_descriptive_analysis=True,new_training_or_tuning=False,
                    generated_or_modified_traffic=False,significance_claim=False,
                    experiments=36,protocol_episodes=54,normal_plan_blocks_per_protocol=6,
                    all_protocols_difficulties_repetitions_retained=True,
                    rendering='XeLaTeX + PGFPlots 1.18',png_dpi=600,
                    plot_script_sha256=sha(__file__),aggregation_script_sha256=sha(Path(__file__).with_name('plot_q_poster.py')))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (out/'README.md').write_text(README)
    code = out/'code'; code.mkdir(exist_ok=True)
    for name in ('plot_q_paper.py','plot_q_poster.py'):
        shutil.copy2(Path(__file__).with_name(name),code/name)
    assert all(sha(source/n)==h for n,h in source_hashes.items())
    files = sorted(p for p in out.rglob('*') if p.is_file() and '.build' not in p.parts and p.suffix!='.zip' and p.name!='SHA256SUMS')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(out)}\n' for p in files))
    with zipfile.ZipFile(out/'Q-paper-figure.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files+[out/'SHA256SUMS']:
            archive.write(path,path.relative_to(out))
    print(json.dumps(dict(output=str(out),source_files_unchanged=True,normal_plan_blocks=len(blocks),paired_episodes=len(paired))))


README = """# Q-learning 论文式四联图

主文件为 **q-paper-figure.pdf**（单页矢量图、嵌入字体），另有600 dpi PNG、SVG及小尺寸预览。SVG字体转轮廓以避免缺字；文字可编辑版本用PDF或LaTeX源码。图内只保留面板、坐标、图例和数值；中英文图注在caption.txt。

## 数据与口径

仅整理已有180秒冻结测试，未重新生成攻击、训练模型或调整限额。主对照为MLP＋人工风险分档，不是naive共享额度组。图中保留三个协议、三个难度、单协议与混合场景、全部重复。

- a：100 × (人工失败数 − Q失败数) / 人工失败数。失败包括限流拒绝和容量超时。每协议六个正常计划分别汇总三档难度得到六个空心点，纵向偏移只为避免遮挡；菱形是全体尝试汇总，非六点简单均值。无置信区间或显著性宣称。
- b：每千次净增成功 = 每千次限流失败净减少 + 每千次容量失败净减少。浮动条是瀑布图的增量，按有符号数字读；HTTP和UDP容量失败略增加。这里是计数差分，未认定哪些具体请求被挽救。
- c：逐秒配对后累加成功数差，分母固定为该协议完整实验的正常尝试数。18条回合时间线在相对时间上汇总，未平滑；累计增加不等于瞬时效果越来越好。
- d：每格一个协议回合，Q−人工正常成功率（百分点），全部54格。色标固定为正负20且以0为中心。共享正常计划的难度不能视为额外独立重复，重叠MLP窗口也不是独立样本。

原始计数与作图数字全部见data/。manifest.json与SHA256SUMS用于核查数据来源与输出。

## 必须随图保留的解读

HTTP/SYN/UDP相对正常失败分别减少14.54% / 3.18% / 31.80%，对应成功率仅增加2.58 / 0.31 / 7.88个百分点。SYN收益小，UDP困难档收益也小；不能声称越困难优势越大。

正常业务成功增加不等于所有安全、负载指标改善：HTTP攻击工作量通过限流器比例23.12%→31.87%，平均归一化队列压力17.03%→36.47%；UDP通过比例22.72%→22.69%、队列压力31.72%→34.64%；SYN通过比例7.05%→6.98%、队列压力14.39%→14.16%。完整数值见outcomes.csv。

这是既有测试结果的事后描述性绘图，未新增独立验证。真实抓包只提供到达事件，防御效果来自队列回放模拟；未部署在线防火墙，不含动作相关TCP重传、反压以及跨协议共享容量。

## 设计参考

- [PolicyCache, NSDI 2026, Fig. 8–11](https://www.usenix.org/system/files/nsdi26-tian.pdf)：多面板、共用图例、统一字体、图注置于图外。借鉴版式，不引入该文算法或结果。
- [Mutant, NSDI 2025, Fig. 6–7](https://www.usenix.org/system/files/nsdi25-pappone.pdf)：归一化指标、配套分布视图。本文未借用其数据或统计结论。
- [Nature figure specifications](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/)：可读字体、单位、少装饰、矢量输出。
- [PGFPlots groupplots manual](https://tikz.dev/pgfplots/libs-groupplots)：LaTeX四联图的实现。

## 复现

依赖Python、numpy、matplotlib（仅复用现有统计模块）、PyMuPDF、XeLaTeX、fontspec、pgfplots，以及Poppler的pdftoppm。Arial不存在时自动选TeX Gyre Heros。

在仓库根目录运行：

```bash
uv run --python 3.13 --with numpy --with matplotlib --with pymupdf python ddos-lab/plot_q_paper.py \\
  --source artifacts/qlearning/q180-20261126/evaluation \\
  --output artifacts/qlearning/q-paper-20261127
```

只修改排版时，可在本目录直接执行 `xelatex q-paper-figure.tex`；所有绘图数据已随包提供。code/存生成与统计脚本，完整原始抓包和评估文件保留在上游归档。
"""


if __name__ == '__main__':
    main()
