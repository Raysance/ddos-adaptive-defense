# Q-learning 归档

- [v4 冻结输入清单](frozen-inputs-v4-20261121.json)：固定生成器、原数据和15个已有 MLP 权重，Q 训练只使用其中三个 `mixed_full` 主模型。
- [首轮回放训练](q-replay-v1-20261121/report.md)：三张81×3 Q 表、访问计数、回放输入、训练过程及留出测试结果。**这是队列模型模拟，不是虚拟机在线防御结果。**
- [每协议共享总限额对照](global-quota-v1-20261121/report.md)：基础组改为全部 IP 共用协议额度，Q 表和原 MLP 固定每IP策略保持冻结，未重训。

训练方法、容量假设和限制见[实验说明](../../docs/q-replay-v1.md)。旧 `qtable-untrained.npy` 仍只是初始化骨架，不作为训练产物。

基础组实现与尚未实施的 Q 改进建议见[讨论记录](../../docs/global-quota-and-q-review.md)。
