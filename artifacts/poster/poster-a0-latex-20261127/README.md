# DDoS Defense with Adaptive Rate Limits

A0 竖版第十五版，2026 年 12 月 26 日。实际尺寸 841 × 1189 mm，按 100% 打印。正文、公式、流程图、四张结果图和交大标识均为矢量内容。

第一部分用 41 bp 的 Latin Modern Roman 排公式，输出项采用深紫色粗斜体。说明文字使用 36 bp 的 Latin Modern Sans。三条公式和实验数据沿用第十四版。

![整页预览](poster-preview.png)

## 编译与编辑

- 本地用 XeLaTeX，在本目录执行 `make`。它先编译两张 TikZ 图，再编译两遍主文件，生成 `poster.pdf`。临时文件放在 `.build`。
- 在 Overleaf 选择 `main.tex` 为主文件、XeLaTeX 为编译器。工程已经附上编译好的全部图形，直接编译主文件即可。修改流程图或流向图后，先重新生成对应 PDF。
- 正文字体为 Latin Modern Sans，数学为 Latin Modern Math。需要 TeX Live 中的 fontspec、unicode-math、pgf、ragged2e、amsmath、booktabs、tabularx、geometry 和 hyperref 等标准包。排版参考 [TURTLE, NeurIPS 2024](https://github.com/kjanjua26/turtle-neurips-poster)。

| 文件 | 用途 |
|---|---|
| `main.tex` | A0 版面、字体、标题和分区。编译时检查三个正文框是否溢出。 |
| `content.tex` | 英文正文、表格和两处行内论文链接。 |
| `equations.tex`、`math-notes.md` | 服务可用性、查表选档和训练奖励的公式及统计口径。 |
| `figures/pipeline.tex`、`figures/flows.tex` | 可编辑的流程图和图 B。 |
| `figures/*.pdf` | 已编译的矢量图，另附交大标识的 SVG 源图。 |
| `references.bib` | 两篇论文的完整书目，编译海报无需运行 BibTeX。 |
| `content-audit.json`、`manifest.json` | 指标核算、来源哈希、PDF 预检记录。 |

## 阅读顺序

左上介绍严格限额与排队超时的权衡，明确目标为固定容量下提高正常业务的一秒内完成率。左下依次说明 MLP 识别、Q 表选档和容量校准。右栏依次展示分类、正常流量去向、逐回合比较及策略解释。

图 B 的带宽放大了各行标出的完成率区间。标签显示原始百分比，最右列是失败次数相对降幅。图 C 比较相同到达记录上的人工分档和 Q 策略。图 D 下表只固定完整策略的一项输入，基线与 B、C 不同。

交付包内有 `audit-notes.md`、`logo-source-notes.md` 和 `data/`。仓库中的数据核对记录沿用 `docs/poster-content-audit-v14-20261226.md`，离线回放检查位于 `artifacts/poster/input-sensitivity-20261226/`。
