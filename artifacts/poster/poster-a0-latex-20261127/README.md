# A0 LaTeX poster：纵向三部分版

当前为第六版。三个一级部分从上到下排列、均横跨版面：Part 1 研究问题与数学建模，Part 2 方法，Part 3 实验结果。Part 1 内部以两栏区分状态与决策、学习目标，研究问题为 36 pt，公式为 38–44 pt，说明文字为 28–29 pt。Part 2 将流程图放大到 490 mm 宽，侧边以 31–33 pt 简述训练、执行和评估。结果区保留 A–D 四张图，缩放时保持原比例和完整坐标。

本次 PDF 在 `output/pdf/poster-a0-latex-v6-20261127.pdf`，工程压缩包在 `output/latex/poster-a0-latex-v6-20261127.zip`。此前 PDF、ZIP 和 Git 提交均保留。已认可的流程图、四张数据图、模型与实验结果没有修改；公式用于表述现有实现和学习目标，不新增理论或最优性声明。

![整体预览](poster-preview.png)

## 编辑与编译

- `main.tex`：A0 竖版布局、字号、配色和图的位置。
- `content.tex`：可直接修改的英文正文。
- `equations.tex`：可编辑的数学公式；符号定义和代码出处见 `math-notes.md`。
- `figures/`：流程 PNG 和四张原始矢量 PDF。
- `fonts/`：DejaVu Sans 字体与许可，随工程携带。
- `poster.pdf`：已编译的完整海报。

在本目录执行 `make`，使用 XeLaTeX 编译两遍，输出 `poster.pdf`。也可将整个工程压缩包导入 Overleaf，选择 XeLaTeX，以 `main.tex` 为主文件。需要标准的 `amsmath`、`unicode-math` 包和 Latin Modern Math 字体，数学字体嵌入最终 PDF。正文高度超出预留区域时，编译会报告对应文字块。

## 图形格式

正文是 LaTeX 排版的嵌入字体，分隔线和图例线条由 TikZ 绘制。四张数据图直接用 `includegraphics` 引入原始 PDF，没有重新截图；其曲线、色块和图中文字保留矢量形式。整个海报只有流程图是 PNG 位图。

流程图原始分辨率为 1774 × 887，版面宽度 490 mm，对应约 92 ppi；本版原样使用已认可的图片。图内文字也属于这张位图，不能通过修改 TeX 单独编辑。四张数据图的内容需修改对应绘图源码后再导出 PDF，LaTeX 负责它们的布局。

`manifest.json` 记录图源、校验值和 PDF 格式检查。模型、数据、阈值和图上数值均未改变。历史 poster 与流程图版本保留。
