# Q-learning 归档

- [请求流向与配对结果Figure](q-flows-20261127/q-flow-comparison.pdf)：当前绘图入口，基于用户选定的Plotly Sankey与Seaborn联合分布参考；三个协议的正常请求结局及全部54个协议回合配对比较。[来源、图注与统计口径](q-flows-20261127/README.md)、源码、Node锁文件、数据与PDF/PNG/SVG均归档。只整理冻结结果，无训练或调参。
- 设计过程版本：[SciencePlots官方样式版](q-scienceplots-20261127/README.md)、[LaTeX四联图初版](q-paper-20261127/README.md)、[早期四页说明版](q-poster-20261126/README.md)，仅作版本记录。
- [180秒持续运行测试](q180-20261126/evaluation/report.md)：冻结原MLP和Q，36个新回合；含每10秒、按分钟和难度的结果。HTTP/UDP整体有收益，SYN和UDP困难档收益有限。
- [32秒回合与重训对照](q32-20261126/evaluation/report.md)：原模型直接用于长回合，以及独立32秒数据重训；含每秒结果、前后段比较、原始Q及部署动作。新模型未超过原模型，完整结果保留。
- [2026-11-23最终Q表与完整测试](q-final-20261123/report.md)：主版本及两种子敏感性、24回合新流量测试、强对照、实际动作热力图；每协议48×3。
- 过程版本：[v2成对回放](q-v2-20261123/README.md)、[v3差分奖励失败尝试](q-v3-20261123/README.md)、[v4消除固定状态切档循环](q-v4-20261123/README.md)。顶层候选的第0遍零表不能当已训练模型，正式入口是上一项。
- [v4 冻结输入清单](frozen-inputs-v4-20261121.json)：固定生成器、原数据和15个已有 MLP 权重，Q 训练只使用其中三个 `mixed_full` 主模型。
- [首轮回放训练](q-replay-v1-20261121/report.md)：三张81×3 Q 表、访问计数、回放输入、训练过程及留出测试结果。**这是队列模型模拟，不是虚拟机在线防御结果。**
- [每协议共享总限额对照](global-quota-v1-20261121/report.md)：基础组改为全部 IP 共用协议额度，Q 表和原 MLP 固定每IP策略保持冻结，未重训。

训练方法、容量假设和限制见[实验说明](../../docs/q-replay-v1.md)。旧 `qtable-untrained.npy` 仍只是初始化骨架，不作为训练产物。

基础组实现与早期 Q 改进建议见[讨论记录](../../docs/global-quota-and-q-review.md)，已实施版本见[最新方法](../../docs/q-final-20261123.md)。
