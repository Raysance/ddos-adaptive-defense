# A0 LaTeX poster：紧凑分栏版

当前为第八版。用户指出上一版只接近字体，内容密度仍不足。本版按所选 NeurIPS 2024 TURTLE 参考重新分栏：Part 1 用三列组织研究问题、决策模型与学习目标；Part 2 流程图旁明确列出 MLP 输入、网络结构与 Q 训练/执行过程；Part 3 取消每张结果图的重复外框，MLP 曲线占一整行，结论紧贴图。保留 A0 竖版和三个一级部分，字体、白底与浅紫分区沿用上一版。

本次 PDF 在 `output/pdf/poster-a0-latex-v8-20261127.pdf`，工程压缩包在 `output/latex/poster-a0-latex-v8-20261127.zip`。之前已交付的 v7 PDF、ZIP 和 Git 提交保留。本版是内容密度与版面候选，供用户审阅。

![整体预览](poster-preview.png)

## 参考与字体

- 用户选择的 B：[TURTLE, NeurIPS 2024](https://github.com/kjanjua26/turtle-neurips-poster)。参考其字体层级与浅色标题条，没有引入它的研究内容、机构标志或作者信息。
- 参考的 `main.tex` 使用 `ae` 与 `sfdefault`，对应 Computer Modern Sans 家族。本版使用其 OpenType 延续 Latin Modern Sans，以适配 XeLaTeX；不是逐字形复刻。
- 正文采用 Regular，标题和重点采用 Bold；数学公式保持 Latin Modern Math。字体嵌入 PDF。四张数据图内部沿用原有字体，流程图内文字仍属于已认可的位图。

## 排版与编辑

- `main.tex`：布局、字号、配色和图的位置。主标题 80 bp，一级标题 40 bp，二级标题 30 bp；主要正文 25–29 bp，公式 34–38 bp。
- `content.tex`：英文正文。Part 1 增加威胁、检测与控制的分工、正常客户端反馈和实验设定；Part 2 简述相同到达轨迹下比较候选动作，再冻结策略评估。所有描述来自现有代码和文档。
- `equations.tex`：五个可编辑数学公式；代码出处与符号定义见 `math-notes.md`。
- `figures/`：已认可的流程 PNG 和四张原始矢量 PDF，文件校验值均保持不变。
- `fonts/`：历史 DejaVu 字体；当前正文不再调用它们。
- `poster.pdf`：已编译的完整海报。

在本目录执行 `make`，使用 XeLaTeX 编译两遍。也可将工程压缩包导入 Overleaf，选择 XeLaTeX，以 `main.tex` 为主文件。依赖标准的 `fontspec`、`tikz`、`ragged2e`、`amsmath`、`unicode-math`，以及 TeX Live 的 `lm` 和 `lm-math` 字体包。正文高度超过预留区域时，编译会报错。

## 格式与检查

A0 单页，841 × 1189 mm。正文、公式、分隔线与四张数据图保持矢量；只有流程图是位图。流程图原分辨率 1774 × 887，当前宽 440 mm，约 102 ppi。本次不重新生成该图。

已检查完整预览、公式间距、模块边界、字体嵌入、全部 30 个流向百分比及五张图源的 SHA-256；无文字越界或缺字。编译有少量不影响显示的 ragged-right 行宽提示，已目视检查。数据、模型、阈值、实验结论均未修改。`manifest.json` 记录字体、图源和检查结果。
