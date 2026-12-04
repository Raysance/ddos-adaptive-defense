# A0 LaTeX poster：纵向双栏学术版

当前为第十一版（2026-12-04），按 A0 实际打印字号修正数据图。保留第十版的双栏、加大的 Method 和原流程图；将 MLP、流向与 Q 热力图重新排字，四类数据图内标注最低约 20 pt。结果区精简重复说明并微调图高，使大字号仍能完整放入。

Method 外框仍为 421 × 766 mm，流程图宽 401 mm、方法正文 32 bp。正文和模型描述未改；所有曲线坐标、30 个流向百分比、54 个配对点、直方图分箱及 Q 状态切片保持不变。[打印数据图及复现](../print-figures-20261204/README.md)单独归档。

本次 PDF 在 `output/pdf/poster-a0-latex-v11-20261204.pdf`，工程压缩包在 `output/latex/poster-a0-latex-v11-20261204.zip`。历史 PDF、ZIP 和 Git 提交保留。

![整体预览](poster-preview.png)

## 参考与字体

- 用户选择的 B：[TURTLE, NeurIPS 2024](https://github.com/kjanjua26/turtle-neurips-poster)。参考其学术分栏、字体层级与浅色标题条，没有引入其研究内容、机构标志或作者信息；并非原模板的逐项复制。
- 参考源码使用 `ae` 与 `sfdefault`，对应 Computer Modern Sans。本版使用其 OpenType 延续 Latin Modern Sans，以适配 XeLaTeX。
- 正文为 Regular，标题和重点为 Bold，数学为 Latin Modern Math；字体全部嵌入 PDF。数据图沿用原有字体家族，按实际印刷尺寸放大标注；流程图保留已认可的位图。

## 排版与编辑

- `main.tex`：A0 竖版 841 × 1189 mm，双栏宽度 421/372 mm，栏间 12 mm。主标题 80 bp，一级标题 36 bp，二级标题 32 bp；三部分正文分别 29、32、26 bp，公式 34 bp。
- `content.tex`：可编辑英文正文和三张原生表格。内容连续排版，超过预留高度会触发编译错误。
- `equations.tex`：五个数学关系；符号和实现出处见 `math-notes.md`。正文排版中将风险、状态、限额关系对齐展示。
- `figures/`：认可的流程 PNG 和四张矢量 PDF；其中 MLP、流向和热力图来自打印字号版，散点和流程图源文件不变。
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

A0 841 × 1189 mm，按 100% 原尺寸打印。正文为 26–32 bp，数据图标注为：MLP 20–26 pt、流向 23.28–26.61 pt、散点 20.26–23.63 pt、热力图 20–26 pt。数据图最小字号直接从最终 PDF 中核对，并保存于 `manifest.json`，不依据预览缩放估计。

正文、公式、表格、边框和四张数据图均为矢量。只有流程图是位图，原分辨率 1774 × 887，宽 401 mm，约 112 ppi；本轮不更改这张已认可的图，其内部文字不属于矢量字号审计范围。屏幕检查通过不等于已经完成实体打样。

完整页和放大细节已经检查，无越界、文字碰撞或缺字。检查了全部 30 个流向百分比、输入数据哈希、曲线坐标、Q 切片、字体嵌入与 A0 单页尺寸。少量 ragged-right 行宽提示不影响显示。数据、生成器、模型、阈值和实验结果均未修改。
