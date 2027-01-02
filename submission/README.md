# 项目报告与实验结果

[项目报告](docs/项目报告.pdf) 的第 2 至 3 页记录基础防御、抓包与 Nginx CDN 集成，第 4 至 6 页说明 MLP、无监督异常检测与 Q 表，第 7 至 9 页给出对照实验、资源开销与结果，第 10 页是策略分析与防御联动，第 11 至 12 页是操作手册。

| 记录 | 文件 |
| --- | --- |
| 入站包速率、协议分布与源地址熵 | [四份抓包的逐秒统计](evidence/captures.csv) |
| 三协议、三档离线攻击样本 | [生成脚本](tools/generate_attack_samples.py)、[来源与输出校验](evidence/derived/manifest.json) |
| 端口和 DNS 响应核对 | [Snort 3 规则](tools/observe.rules)、[预检抓包的离线记录](evidence/monitor/snort-alerts.txt) |
| 黑名单触发与到期 | [抓包与终端日志](evidence/blacklist/) |
| 实时监控与规则核验 | [正常请求](evidence/monitor/live.jsonl)、[历史混合流量](evidence/monitor/capture.jsonl)、[规则读回](evidence/mixed-link.txt) |
| 分类与限流结果 | [窗口分类](results/mlp.csv)、[策略汇总](results/policies.csv)、[逐回合计数](results/episodes.csv) |
| 人工分档与队列恢复 | [验证集选阈和测试集排空时间](results/validation.csv) |
| 虚拟机实测与临时阻断 | [健康请求和恢复记录](evidence/server.json)、[终端截图](evidence/server.png) |
| 回放开销与复训 | [终端截图](evidence/resources.png)、[逐次测量](evidence/process.jsonl)、[权重核对](evidence/retrained.json) |
| Nginx CDN 缓存、分发与源站隐藏 | [检查报告](evidence/cdn/cdn-check-20270102T100715Z/report.json)、[抓包、日志与配置](evidence/cdn/) |
| 无监督异常检测（K-Means / AutoEncoder） | [模型、评估与报告](../artifacts/anomaly/anomaly-v1-20270102/README.md)、[评估汇总](../artifacts/anomaly/anomaly-v1-20270102/evaluation/summary.csv) |

在仓库根目录使用 Python 3.11 以上版本和 NumPy 生成压缩包。请选择新的输出路径。

~~~sh
python3 -B submission/build.py --output output/submission/course.zip
~~~

默认采用仓库中的报告。可以用 `--report` 指定另一份已编译的 PDF。若需重编报告，进入 `submission/paper`，运行两次 `xelatex main.tex`。插图取自海报矢量文件与实测终端截图。

解压后，`02_基础防御` 包含隔离网络流量采集代码、防火墙配置、自检和抓包统计。`03_模型与评估` 包含监督与无监督训练、评估、实时监控和权重（`anomaly/` 为无监督异常检测代码与 `anomaly-v1-20270102` 归档）。`04_实验证据` 保存抓包、日志和资源测量。最早的环境预检单列在 `preflight-20261112`，训练后的模型以 `03_模型与评估/models` 为准。

离线攻击样本生成器只处理包内已有 PCAP。重新运行时输出到新目录，派生样本不参与报告中的 MLP 或 Q 表训练与测试。

压缩包中的 `monitor/kibana-traffic.json` 由 [Vega-Lite 模板](tools/kibana.json)和逐秒统计生成，可粘贴至 [Kibana Vega 面板](https://www.elastic.co/docs/explore-analyze/visualize/custom-visualizations-with-vega)。数据直接嵌在配置里。Snort 3 只读取已有抓包，使用说明见报告附录与[离线读取文档](https://docs.snort.org/start/inspection)。
