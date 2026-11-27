# A0 LaTeX poster

采用已认可的中等复杂度流程图，正文与四张数据图沿用上一版的内容和实验口径。

![整体预览](poster-preview.png)

## 编辑与编译

- `main.tex`：A0 竖版布局、字号、配色和图的位置。
- `content.tex`：可直接修改的英文正文。
- `figures/`：流程 PNG 和四张原始矢量 PDF。
- `fonts/`：DejaVu Sans 字体与许可，随工程携带。
- `poster.pdf`：已编译的完整海报。

在本目录执行 `make`，使用 XeLaTeX 编译两遍，输出 `poster.pdf`。也可将整个工程压缩包导入 Overleaf，选择 XeLaTeX，以 `main.tex` 为主文件。正文高度超出预留区域时，编译会报告对应文字块。

## 图形格式

正文是 LaTeX 排版的嵌入字体，分隔线和图例线条由 TikZ 绘制。四张数据图直接用 `includegraphics` 引入原始 PDF，没有重新截图；其曲线、色块和图中文字保留矢量形式。整个海报只有流程图是 PNG 位图。

流程图原始分辨率为 1774 × 887，版面宽度 475 mm，对应约 95 ppi；本版原样使用已认可的图片。图内文字也属于这张位图，不能通过修改 TeX 单独编辑。四张数据图的内容需修改对应绘图源码后再导出 PDF，LaTeX 负责它们的布局。

`manifest.json` 记录图源、校验值和 PDF 格式检查。模型、数据、阈值和图上数值均未改变。历史 poster 与流程图版本保留。
