# Q-learning 与限流评估

- [最终 Q 表](q-final-20261123/)按协议保存，`policy.npy` 为实际选档结果。[训练记录](q-v4-20261123/)用于复核模型选择。
- [180 秒完整评估](q180-20261126/evaluation/report.md)及[收紧与放宽对照](q-balance-20261229/)使用相同的测试记录和服务容量。
- [32 秒对照](q32-20261126/evaluation/report.md)保留报告、汇总和图表。原始回合与中间检查点另存于完整归档。
- [训练输入](q-replay-v1-20261121/replay-inputs.json.gz)供[训练和导出](../../docs/q-final-20261123.md#复现)使用。缓存目录中的早期 Q 表只用于对照。

服务队列按记录离线回放。Linux 防火墙的实测数据见[基础防御记录](../../submission/evidence/blacklist/)。
