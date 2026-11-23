# 最终 Q 表与评估

详细结果见 [report.md](report.md)。使用各协议的 `policy.npy` 查动作，`qtable.npy` 保存原始学习值；不要绕过约束逐行argmax。

结果为显式队列模拟，非在线防火墙。MLP和生成器未改，失败迭代与强对照均保留。
