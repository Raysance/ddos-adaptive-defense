# 180 秒持续测试

36 个回合均用于测试，覆盖四个场景、三档难度，每组重复三次。每种协议有 18 组配对回放。

- `features.csv` 含 111,768 个特征窗口。`replay-inputs.json.gz` 保存冻结模型的分数和到达记录。
- `manifest.json` 保留回合划分、正常样本种子、阶段时间和预先选定的分析项目。逐事件计划、完整抓包和采集日志另存于完整归档。
- `audit.json` 记录采集质量，`pcap-uncompressed-sha256.json` 记录原始抓包校验值，`SHA256SUMS` 校验此目录当前随库提供的文件。

[实验方案](../../../docs/q-long180-plan.md) · [运行方法](../../../ddos-lab/README.md#离线复现) · [评估结果](../../qlearning/q180-20261126/evaluation/report.md)
