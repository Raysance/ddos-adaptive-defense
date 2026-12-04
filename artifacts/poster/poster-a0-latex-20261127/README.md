# A0 LaTeX poster：纵向双栏学术版

当前为第十版（2026-12-04），供人工审阅。按用户要求扩大 Method：左栏增宽，Part 1 压缩为研究问题与核心公式，状态空间和策略约束归入 Method。右栏保留全部四类结果。沿用 B 参考字体、白底、浅紫标题条和三个一级部分。

与第九版相比，Method 外框由 381 × 646 mm 增至 421 × 766 mm，面积增加约 31%；流程图宽度由 361 mm 增至 401 mm；方法正文字号由 28 bp 增至 32 bp。保持连续正文和有来源的表格，已有数据图、实验数值与模型不变。

本次 PDF 在 `output/pdf/poster-a0-latex-v10-20261204.pdf`，工程压缩包在 `output/latex/poster-a0-latex-v10-20261204.zip`。历史 PDF、ZIP 和 Git 提交保留。

![整体预览](poster-preview.png)

## 参考与字体

- 用户选择的 B：[TURTLE, NeurIPS 2024](https://github.com/kjanjua26/turtle-neurips-poster)。参考其学术分栏、字体层级与浅色标题条，没有引入其研究内容、机构标志或作者信息；并非原模板的逐项复制。
- 参考源码使用 `ae` 与 `sfdefault`，对应 Computer Modern Sans。本版使用其 OpenType 延续 Latin Modern Sans，以适配 XeLaTeX。
- 正文为 Regular，标题和重点为 Bold，数学为 Latin Modern Math；字体全部嵌入 PDF。四张数据图保留原有字体，流程图保留已认可的位图。

## 排版与编辑

- `main.tex`：A0 竖版 841 × 1189 mm，双栏宽度 421/372 mm，栏间 12 mm。主标题 80 bp，一级标题 36 bp，二级标题 32 bp；三部分正文分别 29、32、26 bp，公式 34 bp。
- `content.tex`：可编辑英文正文和三张原生表格。内容连续排版，超过预留高度会触发编译错误。
- `equations.tex`：五个数学关系；符号和实现出处见 `math-notes.md`。正文排版中将风险、状态、限额关系对齐展示。
- `figures/`：认可的流程 PNG 和四张原始矢量 PDF，文件 SHA-256 均未改动。
- `fonts/`：历史 DejaVu 字体；当前正文不调用它们。
- `poster.pdf`：编译结果；`poster-preview.png`：同一 PDF 的预览。

在本目录执行 `make`，使用 XeLaTeX 编译两遍；或将 ZIP 导入 Overleaf，以 `main.tex` 为主文件、选择 XeLaTeX。依赖标准 TeX Live 的 `fontspec`、`tikz`、`ragged2e`、`amsmath`、`unicode-math`、`booktabs`、`tabularx`、`array`、`lm` 和 `lm-math`。

## 内容依据

- 5% 误报预算下识别率：`artifacts/mlp/mlp-figure-20261127/README.md` 与其 `data/all-budgets.csv`，是已有测试前沿的描述性读数，不是新部署阈值。
- 模型与特征：`ddos-lab/train_mlp.py`、`ddos-lab/mlp_common.py`。
- 容量、限额和 Q 训练：`artifacts/qlearning/q-final-20261123/selection.json`、`docs/q-final-20261123.md`。
- 180 秒评估、样本量与范围：`artifacts/qlearning/q180-20261126/evaluation/report.md`、`artifacts/qlearning/q-flows-20261127/README.md`。

本版保留 UDP 极低误报区间规则占优、HTTP 攻击通过比例上升、SYN 收益较小、样本非完全独立以及离线队列回放等原有实验边界。

## 格式与核验

正文、公式、表格、边框和四张数据图均为矢量；只有流程图是位图，原分辨率 1774 × 887，宽 401 mm，约 112 ppi。完整页和细节预览已检查；无越界、重叠或缺字。检查了全部 30 个流向百分比、五个图源哈希、字体嵌入与 A0 单页尺寸。少量 ragged-right 行宽提示不影响显示。

数据、生成器、模型、阈值和实验结果均未修改。`manifest.json` 记录来源、布局和核验结果。
