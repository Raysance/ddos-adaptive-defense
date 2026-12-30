# MLP 分类结果

- [最终模型及测试结果](mlp-v4-20261121/)包含 HTTP、SYN、UDP 三个主模型和等量训练对照。主模型目录名以 `-train-mixed_full` 结尾。
- [规则与 MLP 的阈值曲线](dual-frontier-v4-20261121/report.md)比较相同误报预算下的识别率。[固定速率阈值](naive-baseline-v4-20261121/report.md)采用正常训练窗口的 P95。
- [TabM 对照](tabm-comparison-20261127/report.md)保留模型选择、评估和 ROC 图。训练检查点另存于完整归档。

早期 [v1](mlp-v1-20261119/report.md) 和 [v3](mlp-v3-20261121/report.md) 仅保留结果摘要。各版本使用的样本不同。
