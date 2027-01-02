# DDoS 防御下的正常业务可用性

同一批流量、同一个 MLP，比较人工分档和 Q 表选档。主要指标是正常请求在一秒内完成的比例。

[离线演示](demo/index.html) · [A0 海报](output/pdf/poster-a0-latex-v15-20261226.pdf) · [海报源文件](output/latex/poster-a0-latex-v15-20261226.zip) · [完整实验结果](artifacts/qlearning/q180-20261126/evaluation/report.md)

双击 `demo/index.html`，切换三个限流选项，查看同一个正常 UDP 包能否在一秒内完成。按钮上的完成率来自 18 轮回放。多协议回放、训练和详细对照保留在[实验版](demo/lab.html)。

## 从哪里开始

参阅[项目报告与操作手册](submission/docs/项目报告.pdf)和[实验复核说明](submission/README.md)。[自动黑名单记录](submission/evidence/blacklist/run.txt)来自隔离的 Linux 网络命名空间，[七组对照结果](submission/results/policies.csv)来自同一批记录的离线回放。

| 任务 | 入口 |
| --- | --- |
| 基础防火墙、黑名单与实机检查 | [实验环境](ddos-lab/README.md) · [labctl.py](ddos-lab/labctl.py) |
| MLP 风险评分、规则对照 | [mlp/](ddos-lab/mlp/) · [分类结果](artifacts/mlp/mlp-v4-20261121/report.md) |
| Q 表训练与策略导出 | [qlearning/](ddos-lab/qlearning/) · [训练方法](docs/q-final-20261123.md) |
| 无监督异常检测 | [anomaly/](ddos-lab/anomaly/) · [方法](docs/anomaly-detection.md) · [结果](artifacts/anomaly/anomaly-v1-20270102/report/report.md) |
| Nginx CDN 集成 | [cdn.py](ddos-lab/cdn.py) · [说明](docs/cdn-integration.md) |
| 复现海报结果 | [离线评估](ddos-lab/README.md#离线复现) · [评估代码](ddos-lab/evaluation/) · [测试](ddos-lab/tests/) |
| 修改演示或海报 | [Demo 源码](demo/) · [绘图](ddos-lab/figures/) · [LaTeX](artifacts/poster/poster-a0-latex-20261127/) |

**实机检查和算法评估分开。** `d9-*` 验证基础防火墙，`traffic.py` 仍由 `smoke.py` 调用。正式实验使用独立采集的记录，在模拟队列中比较策略。网页回放不会修改防火墙。

## 实验数据

[分类与回放数据](artifacts/datasets/)包含训练及测试窗口、回放输入和四份抓包样本。[MLP 结果](artifacts/mlp/)与 [Q 表结果](artifacts/qlearning/)分别保存。新实验写入 `ddos-lab/results/`。完整采集日志、早期数据集和海报草稿另行归档。
