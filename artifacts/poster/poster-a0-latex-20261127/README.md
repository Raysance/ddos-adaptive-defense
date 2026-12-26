# DDoS Mitigation and Intelligent Defense

A0 竖版第十三版，2026 年 12 月 26 日。按 841 × 1189 mm、100% 比例打印。双栏布局、三块正文、主流程和四张数据图沿用第十二版。作者顺序与校徽位置保持不变。

![整页预览](poster-preview.png)

## 修改与编译

在工程目录运行 `make`。也可在 Overleaf 选择 `main.tex` 为主文件，编译器选 XeLaTeX。正文和文献链接在第一遍即可显示，第二遍稳定 PDF 的页面信息。使用标准 TeX Live 包，正文采用 Latin Modern Sans，数学采用 Latin Modern Math。排版参考 [TURTLE, NeurIPS 2024](https://github.com/kjanjua26/turtle-neurips-poster)。

| 文件 | 用途 |
|---|---|
| `main.tex` | 页面、字体、页眉与模块边界。编译时检查三个正文框的实际高度。 |
| `content.tex` | 正文、原生表格和三条可点击的行内文献。 |
| `references.bib` | 可直接用于报告的完整 BibTeX 书目。海报的短引文写在正文里，编译海报无需另跑 BibTeX。 |
| `equations.tex`、`math-notes.md` | 公式与实际实现的对应关系。 |
| `figures/` | 流程图、四张矢量数据图、透明校徽及其 SVG。 |
| `content-audit.json`、`manifest.json` | 各指标复算结果、图源哈希、链接和印刷检查。 |
| `poster.pdf`、`poster-preview.png` | 可打印文档与预览。 |

## 研究依据

海报在研究动机中引用 Canopy 的真实流量案例，在风险估计处加入本组的小型 TabM 对照结果，在 Q 策略处区分大流检测器调参与逐 IP 配额决策。论文和实验的边界见打包随附的 `audit-notes.md`，仓库中的完整核对记录在 `docs/poster-content-audit-20261226.md`。

图 A 比较 16 秒留出实验中的单速率规则和 MLP。图 B 和 C 在同一批 180 秒记录上比较两套控制策略，前 5 秒用于形成特征。人工组和 Q 组共享同一套 MLP。图 D 固定上一档为 Moderate。正常完成率和攻击放行率分开统计。

## 文字与印刷

主标题 76 bp，副标题 34 bp，作者和课程 30 bp。模块标题 36 bp，二级标题 32 bp，三部分正文分别为 29、32、26 bp。公式 34 bp。数据图最小文字约 20 pt。流程图宽 401 mm，原始尺寸 1774 × 887，约 112 ppi，是唯一的位图。实际纸张效果仍需以打样为准。

数据与模型、四张数据图、校徽、公式均未修改。仓库保留历版成品。本版的 PDF 和可编辑工程分别位于 `output/pdf/poster-a0-latex-v13-20261226.pdf` 与 `output/latex/poster-a0-latex-v13-20261226.zip`。
