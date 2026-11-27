# A0 LaTeX poster：三部分大字版

当前为第五版，沿用三个一级部分，并扩大建模与方法区域、提高文字和公式字号。Part 1 在左上解释研究问题、风险与状态、选额、折扣奖励目标；Part 2 在右上展示主流程与简短的训练/执行说明，两者同级并排。Part 3 占据下半区，统一容纳 A–D 四张结果图及实验条件，结果图不再各自编号为 Part。一级部分使用浅绿标题条，子图使用较轻的边框与字母标签。

上方两部分高度由 350 mm 增至 460 mm，Part 1 宽度由 300 mm 增至 340 mm；公式由 28–32 pt 增至 38–44 pt，符号说明由 22–23 pt 增至 29–30 pt。Part 2 正文由 26 pt 增至 33 pt。结果区高度由 710 mm 缩至 600 mm，图的缩放保持原比例，坐标及数据不变。

本次 PDF 在 `output/pdf/poster-a0-latex-v5-20261127.pdf`，工程压缩包在 `output/latex/poster-a0-latex-v5-20261127.zip`。此前 PDF、ZIP 和 Git 提交均保留。已认可的流程图、四张数据图、模型与实验结果没有修改；公式用于表述现有实现和学习目标，不新增理论或最优性声明。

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

流程图原始分辨率为 1774 × 887，版面宽度 421 mm，对应约 107 ppi；本版原样使用已认可的图片。图内文字也属于这张位图，不能通过修改 TeX 单独编辑。四张数据图的内容需修改对应绘图源码后再导出 PDF，LaTeX 负责它们的布局。

`manifest.json` 记录图源、校验值和 PDF 格式检查。模型、数据、阈值和图上数值均未改变。历史 poster 与流程图版本保留。
