# Poster 内容核对（2026-12-12）

核对对象为 A0 LaTeX v12。此次仅修改文字与页眉；未更改生成器、数据、MLP、Q 表、图内数值或对照组。

## 纠正与去重

- 将“freeze their risk scores”改为冻结拟合后的 MLP。风险分数仍随统计窗口变化，不是给每个 IP 固定一个分数。
- 区分实验批次：图 A 来自 v4 的 16 秒留出测试回合；图 B/C 来自新生成的 180 秒回合，沿用原 16 秒训练的冻结模型。二者不能说成同一批 180 秒测试。
- 将 IP 明确为观测到的来源 IP，不承诺追溯 SYN 伪造来源或 UDP 反射背后的攻击者。
- 奖励中的正常成功/失败是当前协议、当前到达批次的总数；正常标签用于奖励和评价，不传入策略状态。
- 将相同流量、容量、配额等对照条件集中到 Method；删除散点说明的重复条件和热力图说明的重复单调约束。
- UDP 规则占优区间保留为“about 0.75% FPR”，没有将三协议一概宣称为 MLP 全面占优。

## 核对结果

| 内容 | 实现或数据依据 | 结论 |
|---|---|---|
| 三个 MLP、3→32→16→1、ReLU/sigmoid、各协议三个输入 | `ddos-lab/train_mlp.py`、`mlp_common.py`、`artifacts/mlp/mlp-v4-20261121/*-train-mixed_full/config.json` | 一致 |
| 5 秒特征窗，1 秒决策，1 秒滑动限额 | `extract_mlp_features.py`、`q_policy_v2.py`、`q_replay.py` | 一致；特征窗口和执行限额窗口不同 |
| 每协议 4×4×3=48 状态、3 动作 | `q_policy_v2.py` | 一致；表在同协议各 IP 间共用 |
| 奖励、折扣 0.9、切换惩罚 0.02 | `q_policy_v2.py` 的 `step_outcomes`、`train_pass` | 一致；优化公式是目标，不是全局最优保证 |
| 单调方向与每步最多切换一档 | `q_policy_v4.py` | 是显式策略提取约束，不能当作自然学出的规律 |
| 配额和处理容量 | `artifacts/qlearning/q-final-20261123/selection.json` 的 `calibration` | 表中 12 个数值一致 |
| ≤5% FPR 下两方法识别率 | `artifacts/mlp/dual-frontier-v4-20261121/budget-comparison.csv` | HTTP 28.64/52.94、SYN 69.29/97.83、UDP 66.84/73.16（规则/MLP，%） |
| 流向图全部百分比及 HTTP 攻击通过率 | `artifacts/qlearning/q180-20261126/evaluation/episode-results.json.gz` | 与加总后的请求/流量计数一致；HTTP 攻击通过 23.12%→31.87% |
| 40 个协议回合改善、14 个持平 | 同一原始回合计数，与 `paired-coordinates.csv` 交叉核对 | 一致，共 54 个协议回合、36 次网络运行；每协议 6 个独立正常计划块 |
| 图 D 的状态切片 | 冻结动作表，上一档 Moderate | 保留未访问状态阴影；并非新增训练结果 |

“CPU 负载”“真实公网泛化”“优于所有规则”“同时在线防御三协议”等均没有作为结论写入海报。队列压力是离线服务队列状态，不是宿主机 CPU；攻击通过限流器也不等于攻击成功。SYN Strict 的配置值为 5.5 包/秒，整包滑动计数实际至多接纳 5 包；海报列出原配置值而未篡改参数。

此次核验不补充新的泛化或显著性证据。保留 HTTP 攻击放行增加、SYN 收益小、窗口/回合相关性及离线独立协议队列的边界说明。

## 页眉与交付

页眉用第九题的英文选题名称、方法副标题、Ruiyang Li / Xuanyin Wu（按用户指定顺序）及课程选题编号。右上角是交大校徽与中英文校名组合；从交大官网托管的矢量 PDF 提取原始路径，去除规范网格和院系副标题，未描摹重绘。来源、提取脚本和透明 SVG 见 `artifacts/poster/sjtu-identity-20261212/`。

最终 PDF 为 A0 单页；四张数据图和标识保持矢量，只有原流程图是位图。编译检查、原始数值复核和文件哈希记录在工程的 `content-audit.json` 与 `manifest.json`。
