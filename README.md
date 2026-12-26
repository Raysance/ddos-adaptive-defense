# 动态 DDoS 场景下的服务保障

计算机网络大作业第九题。我们研究：攻击方式和正常访问需求变化时，如何保持正常服务。

计划完成两个扩展：MLP 识别攻击，以及 Q-learning 根据服务反馈选择防御力度。iptables、nftables 和 HTTP 请求限速负责执行。三者组成一套检测、决策和执行流程，效果由对照实验检验。

## 当前进度

[打开离线演示](output/demo/ddos-lab.html) · [演示与复现说明](demo/README.md)。下载单个 HTML 即可打开。在同一段回放里，可以固定速率试改一个 MLP 输入，再给一个 IP 换档，逐包核对这一秒谁被限流。场景菜单内置三个可复现的片段，右上角可以本地重训。

当前为 [A0 竖版海报第十五版](output/pdf/poster-a0-latex-v15-20261226.pdf)。目标是固定容量下提高正常业务的一秒内完成率。本版优化了第一部分的公式排版，方法与实验沿用[第十四版](output/pdf/poster-a0-latex-v14-20261226.pdf)。[整页预览](artifacts/poster/poster-a0-latex-20261127/poster-preview.png) · [LaTeX 工程](output/latex/poster-a0-latex-v15-20261226.zip) · [数据核对](docs/poster-content-audit-v14-20261226.md) · [输入敏感性分析](artifacts/poster/input-sensitivity-20261226/README.md)。

[矢量流程图](artifacts/poster/poster-a0-latex-20261127/figures/pipeline.pdf)分开呈现离线训练和记录回放。MLP 评估来源风险，Q 表结合队列压力和当前限额选档。保留[第十三版](output/pdf/poster-a0-latex-v13-20261226.pdf)和[原流程图](artifacts/poster/pipeline-balanced-20261127/README.md)供回溯。

已制作 [A0 竖版 poster 第二稿](output/pdf/poster-a0-v2-20261127.pdf)：补齐问题、方法、实验口径、结果解释与结论，以 25–28 pt 正文串起主流程和四张数据图。[整体预览](artifacts/poster/poster-a0-v2-20261127/poster-preview.png)与[来源/复现记录](artifacts/poster/poster-a0-v2-20261127/README.md)已归档，供人工审核。数据、模型和独立原图未改；[第一稿](output/pdf/poster-a0-v1-20261127.pdf)保留备查。

Poster 数据图确定为[四张](artifacts/poster/results-set-20261127/README.md)：[MLP 识别/误报权衡](artifacts/poster/results-set-20261127/01-mlp-tradeoff.pdf)、[Q 正常与攻击流量去向](artifacts/poster/results-set-20261127/02-traffic-outcomes.pdf)、[独立配对散点图](artifacts/poster/results-set-20261127/03-paired-scatter.pdf)、[Q 选档区域图优化候选](artifacts/poster/results-set-20261127/04-q-policy.pdf)。MLP 保持按协议拆分；Q 对照沿用相同 MLP + 人工风险分档。流向图补充攻击通过的代价，热力图固定上一档为适中并标出未访问状态，所有数据与模型不变。主流程另算，180 秒时序图留作备查。见[选图记录](docs/poster-figure-selection.md)。

2026-11-27 完成 [TabM（ICLR 2025）固定特征对照](artifacts/mlp/tabm-comparison-20261127/report.md)：两种网络规模、每种三个协议和三个随机种子，共 18 个模型。验证平均平衡准确率为原 MLP 89.91%、小型 TabM 89.61%、默认规模 89.24%；小型候选在 180 秒测试中增加少量 HTTP/UDP 识别率，同时误报上升，ROC 没有稳定优势。因此保留原 MLP/Q，不继续接入。权重、完整预测、曲线和 18 个模型的隔离检查均已归档，生成器与测试数据未改。

此前的 MLP [两行紧凑版](artifacts/mlp/mlp-figure-compact-20261127/mlp-figure.pdf)和[独立合并曲线](artifacts/mlp/mlp-frontier-only-20261127/mlp-frontier.pdf)保留备查。当前 poster 使用上方按协议拆分的版本，统一颜色表示方法，数据不变。

2026-11-27 补充 [MLP 专用 Figure](artifacts/mlp/mlp-figure-20261127/mlp-figure.pdf)：以三协议为列，分别展示原 0.5 门槛下的分类流向、风险分数分布及完整阈值权衡。顶部比较同样 ≤5% 误报预算下的识别率，MLP 为 52.94% / 97.83% / 73.16%，单速率规则为 28.64% / 69.29% / 66.84%；这是此前已归档测试前沿的读数，不是新部署阈值。复用冻结 v4 数据与三个主模型，保留 HTTP 的高误报及 UDP 极低误报区间的交叉；[数据、图注和复现代码](artifacts/mlp/mlp-figure-20261127/README.md)一并归档。

2026-11-27 整理[请求流向与配对结果Figure](artifacts/qlearning/q-flows-20261127/q-flow-comparison.pdf)：采用用户选定的Plotly Sankey与Seaborn联合分布参考，直接复用Plotly.js的布局引擎和Seaborn绘图组件。前三个面板展示人工/Q两次回放中正常请求的结局，第四个面板保留全部54个协议回合的配对比较。复用冻结测试，未改数据或模型；[图注、来源、数据和复现文件](artifacts/qlearning/q-flows-20261127/README.md)完整归档。

2026-11-26 完成[180秒持续运行测试](artifacts/qlearning/q180-20261126/evaluation/report.md)：36个全新测试回合，111,768个重叠特征窗口；冻结原16秒训练的MLP与Q，未重训或调参。HTTP/SYN/UDP正常成功率为 **84.84% / 90.61% / 83.09%**，固定MLP为79.67% / 90.34% / 75.28%，人工风险策略为82.26% / 90.30% / 75.21%。Q相对人工策略的增益为2.58 / 0.31 / 7.88个百分点；SYN额外收益很小，UDP收益主要来自简单、中等档，困难档为67.14%对人工策略65.87%，不能声称越困难优势越大或Q不可替代。

最后一分钟Q的成功率为85.27% / 91.09% / 81.86%，仍高于同段固定MLP；UDP较第一分钟下降2.93个百分点，完整变化见[每10秒曲线](artifacts/qlearning/q180-20261126/evaluation/figures/timeline180.png)。本轮仍为抓包后的队列回放模拟，未部署在线防火墙；每协议仅6个独立正常场景/重复块。原始流量、全部结果及[预先指定的困难混合示例](artifacts/qlearning/q180-20261126/evaluation/figures/prespecified-example180.png)均保留。33项检查通过，抓包丢包0，发送调度跳过记录完整保留；VM已恢复2核/3GB/25GB。

2026-11-26 完成[32秒回合测试及重训对照](artifacts/qlearning/q32-20261126/evaluation/report.md)：独立采集24个测试回合，以及36个训练、12个验证回合。原16秒训练模型直接处理32秒流量，HTTP/SYN/UDP正常成功率为 **83.32% / 91.45% / 90.59%**，naive共享额度为57.61% / 27.72% / 52.46%；重新训练MLP和Q后为82.08% / 91.40% / 89.59%，没有进一步改善。Q相对固定MLP的收益主要在HTTP、UDP，SYN基本持平。

后半段不重置队列和限额，原方案在第16–32秒的成功率为86.65% / 91.36% / 86.86%。UDP比前段下降，但仍高于同段naive和固定MLP；不能只用总均值忽略变化。[整体图](artifacts/qlearning/q32-20261126/evaluation/figures/success32.png)与[前后段图](artifacts/qlearning/q32-20261126/evaluation/figures/early-late.png)均用完整坐标。生成器分布、模型结构、服务器容量和额度保持原设定，原模型未替换；运行副本只放宽到32秒并分离并行namespace。本轮仍是队列回放模拟，29项检查通过，原始流量、新模型及Q表全部归档。采集曾临时使用4核、每路固定2核，完成后已恢复2核/3GB/25GB。

2026-11-23 完成[Q 表迭代与新种子独立测试](artifacts/qlearning/q-final-20261123/report.md)。生成器、MLP、容量、额度数值均未改变；调整奖励、成对回放训练和动作约束，每协议48×3原始Q值及独立部署动作表。下表为冻结策略后新采集24回合的**队列模拟正常访问成功率**，不是在线防火墙成绩：

| 协议 | naive共享额度 | MLP固定每IP限额 | 新Q每IP限额 |
|---|---:|---:|---:|
| HTTP | 57.47% | 77.54% | 84.86% |
| SYN | 34.18% | 93.07% | 93.41% |
| UDP | 46.01% | 78.53% | 86.95% |

HTTP、UDP在本次新流量上超过固定MLP对照；SYN增益很小，而且另一个训练种子只有75.00%，稳定性仍不足。风险先验、旧Q和所有种子结果均保留，不能把相对naive的全部提升归因于Q学习。表格方向一致性由显式约束保证，原始Q值未手工修改。见[动作表图](artifacts/qlearning/q-final-20261123/figures/action-tables.png)、[方法和复现](docs/q-final-20261123.md)以及[新测试数据](artifacts/datasets/q-holdout-20261123/README.md)。

2026-11-21 完成 v4 的 60 轮隔离网络采集，共 13,193 个源 IP 窗口。UDP 改为先确定字节预算，再分配包速率和包大小；HTTP/SYN 生成规则和三个 MLP 的输入、结构保持不变。

| 主模型 | 攻击识别率 | 正常误报率 |
|---|---:|---:|
| HTTP | 81.33% | 24.53% |
| SYN | 97.83% | 0.00% |
| UDP | 88.16% | 12.53% |

当前默认对照改为[正常训练 P95 的朴素单阈值](docs/naive-baseline.md)：HTTP 请求速率 >30 次/秒、SYN >11 包/秒、UDP 入站 IP 字节速率 >6150 字节/秒。在同一 v4 测试集上，规则识别率依次为 20.72%、73.10%、52.37%，误报率为 0.27%、7.69%、0.50%。MLP 的识别率都更高，SYN 的误报也更低；HTTP、UDP 则有更高误报，不能称为各项全面更优。见[本次完整结果](artifacts/mlp/naive-baseline-v4-20261121/report.md)。本次没有修改生成器、重采数据或重训 MLP。

进一步[扫描全部单指标规则阈值](artifacts/mlp/threshold-frontier-v4-20261121/report.md)，保持 MLP 判定阈值为 0.5：规则要达到至少 MLP 的识别率，HTTP/SYN/UDP 最低误报分别为 39.20% / 37.16% / 32.58%，MLP 为 24.53% / 0% / 12.53%。[帕累托图](artifacts/mlp/threshold-frontier-v4-20261121/threshold-tradeoff.png)展示规则前沿与 MLP 固定点；结论仅限当前测试集上的三个指定单指标规则。

最新补充为[两种方法都扫描阈值](artifacts/mlp/dual-frontier-v4-20261121/report.md)：HTTP、SYN 的 MLP 前沿全程不劣于对应单指标规则；UDP 在误报预算低于约 0.75% 时规则更优，其后 MLP 领先，末端重合。[双前沿图](artifacts/mlp/dual-frontier-v4-20261121/dual-frontiers.png)使用统一坐标、没有局部放大；数据和模型权重不变，P95 仍是正式朴素基线，未另选部署阈值。

同版结果另绘制了[风险分数分布](artifacts/mlp/mlp-diagnostics-v4-20261121/risk-distributions.png)和[跨难度热力图](artifacts/mlp/mlp-diagnostics-v4-20261121/cross-difficulty-heatmap.png)。前者使用三个全量主模型，后者使用每模型 288 个训练窗口的四组等量对照；均复用现有预测，细节与统计表见[图表说明](artifacts/mlp/mlp-diagnostics-v4-20261121/report.md)。

历史调优对照仍保留：MLP 没有全面超过验证集选出的最佳组合规则，见 [v4 原结果与结论](artifacts/mlp/mlp-v4-20261121/README.md)、[全部调优规则](artifacts/mlp/mlp-v4-20261121/rule-comparison/report.md)和[历史对比图](artifacts/mlp/mlp-v4-20261121/rule-comparison/poster-comparison.png)。原配置见 [v4 生成器说明](docs/generator-v4.md)。

全部回合完成且未重试，抓包内核丢包为 0；发送端仍跳过 10.41% 攻击计划事件和 9.85% 正常计划事件，计划与实际流量存在偏差。已复核 15 个模型权重、逐样本预测及数据划分，并用同一份抓包验证修改离线标签不会改变三个 MLP 的输入。分类结果仍是合成分布下的短回合留出实验，未运行在线 MLP 拦截。

生成器和 MLP 现已按[输入清单](artifacts/qlearning/frozen-inputs-v4-20261121.json)冻结。新增[三张 Q 表的回放训练](artifacts/qlearning/q-replay-v1-20261121/report.md)：使用原始到达时间、冻结风险分数和显式队列容量模型，学习每 IP 的三档限额。[方法与限制](docs/q-replay-v1.md)说明容量、奖励及数据边界；它不是虚拟机在线防御成绩，仍需接入真实限流和正常探测验证。首轮三个协议的 Q 策略均未超过 MLP 固定三档对照，完整失败结果同样保留。

按后续讨论，基础对照改成[每协议共享总限额](artifacts/qlearning/global-quota-v1-20261121/report.md)：HTTP 98请求、SYN 60包、UDP 22,715 IP字节，均由该协议所有来源共用最近1秒额度。Q 组仍按 IP 分配，原 MLP 固定每IP限额保留作补充对照。该次只改基础对照；奖励、状态及选档约束的后续迭代见上方2026-11-23结果，原[讨论记录](docs/global-quota-and-q-review.md)作为历史保留。

历史版本保留：[v1 首批实验](artifacts/mlp/mlp-v1-20261119/report.md)、[v2 功能预览](docs/generator-v2.md)、[v3 固定配置实验](docs/mlp-v3-experiment.md)。不同版本使用不同种子及配置，不能把跨版本成绩变化直接归因于某一项修改。

| 内容 | 状态 |
|---|---|
| Ubuntu ARM64：2 vCPU、3 GiB 内存、25 GiB 磁盘 | 已配置，2026-11-12 验证 |
| 客户端、测试端、服务器、本地 DNS 四节点隔离网络 | 已实现并验证 |
| HTTP、SYN、本地 UDP 反射测试流量 | 已采集三档攻击及独立正常访问，含混合场景 |
| 单源 SYN 限速、协议过滤、临时黑名单 | 已实现并验证；自动封禁监控待补 |
| 宽松、适中、严格三档配置 | 能切换，阈值尚未校准 |
| 抓包与 PPS、协议、源 IP 熵等特征提取 | 已实现并验证 |
| Q 表训练 | 最新每协议48×3原始Q值及带约束动作表；新种子回放已测，尚未在线验证 |
| MLP 分类器、训练数据、模型评估 | v4 完成；PCAP、数据、15 个模型与逐样本预测已归档 |
| 三级场景、训练调度、完整对照和统计图 | MLP 四组等量对照已完成，完整防御对照待实现 |

## 实验主线

1. **来源较少、明显的攻击**：使用随机脉冲，验证基本防御能否恢复服务。
2. **多源且容易混淆的流量**：检验 MLP 能否区分攻击和正常访问高峰。
3. **攻击和正常需求随时间变化**：检验反馈选档能否改善正常访问和恢复。

各档都运行完整对照，不预设某个算法必胜。计划比较固定规则、MLP 配预设响应、MLP 配人工自适应、MLP 配 Q-learning。具体设计见 [实验思路](docs/experiment-design.md)。

## 文件入口

- [MLP 实验说明](docs/mlp-experiment.md)：独立正常访问、三档攻击、数据划分与四组模型比较。
- [v4 生成器与实验](docs/generator-v4.md)：最新 UDP 字节预算、规则比较、模块信息边界与运行命令。
- [v3 生成器](docs/generator-v3.md)：v4 沿用的时间切换、跨 IP 分配与正常流量混合；[v3 实验](docs/mlp-v3-experiment.md)保留作历史记录。
- [数据归档](artifacts/datasets/) / [MLP 归档](artifacts/mlp/) / [Q 表归档](artifacts/qlearning/)：正式项目产物按版本保存。

- [环境与运行说明](ddos-lab/README.md)：安装、启动、停止、抓包和流量脚本。
- [实验代码](ddos-lab/)：网络管理、服务、流量生成、检查与 Q 表基础代码。
- [Q-learning 扩展 proposal](第九题_强化学习防御策略优化_Proposal.docx)：已有提案，早于新增 MLP 和三级场景的讨论，尚未据此改写。
- [环境检查记录](evidence/2026-11-12-environment-check/)：10 项检查通过的报告、PCAP、特征和依赖版本。它只证明环境与功能可用，不证明防御算法的效果。

## 快速开始

已有本项目 Multipass VM 的 Mac：

```bash
cd ddos-lab
multipass start ubuntu
./lab status
# VM 重启后实验网络不存在时：
./lab up
./lab check
./lab collect
```

新 Ubuntu 专用实验 VM：将 `ddos-lab` 目录放到 `/home/ubuntu/ddos-lab` 后执行：

```bash
cd /home/ubuntu/ddos-lab
bash bootstrap.sh
sudo .venv/bin/python labctl.py up
sudo .venv/bin/python smoke.py
```

实验仅使用隔离内部网络。当前默认目标为 `10.99.0.0/24` 中的实验节点，没有公网目标参数。虚拟机镜像、Python 环境和实时运行输出不存入 Git；依赖可由安装脚本重建，检查完成后可用 `./lab down` 停止实验。
