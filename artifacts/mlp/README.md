# MLP 归档

每个实验版本保存三类流量的分类器、预处理参数、输入特征说明、训练配置及独立测试结果。与 `artifacts/datasets/` 使用相同版本号关联。只归档已完成的结果，不在这里运行生成程序。

- [MLP 紧凑版 Figure](mlp-figure-compact-20261127/README.md)：保留三个分类流向图，下方将三协议共六条阈值曲线合在一个坐标系；完整保留原数据与坐标范围，另有单独的合并曲线 PDF/SVG。
- [MLP 原三行版 Figure](mlp-figure-20261127/README.md)：分类流向、风险分数分布和完整阈值前沿，保留作为排版历史版本。
- [mlp32-20261126](mlp32-20261126/README.md)：36个32秒训练回合、12个验证回合重训的三个主模型；与原模型共用24个独立32秒测试回合，结果见[长回合对照](../qlearning/q32-20261126/evaluation/report.md)。
- [mlp-v1-20261119](mlp-v1-20261119/report.md)：早期生成器的首批结果。
- [mlp-v3-20261121](mlp-v3-20261121/report.md)：固定 v3 生成器重训结果，附探索性的[规则对照](mlp-v3-20261121/rule-comparison/report.md)。
- [mlp-v4-20261121](mlp-v4-20261121/README.md)：UDP 按字节预算重采集；3 个主模型、12 个等量对照模型，附测试前确定的单阈值、六种 AND/OR 规则和浅层规则树比较。
- [naive-baseline-v4-20261121](naive-baseline-v4-20261121/report.md)：复用 v4 数据及权重的朴素单阈值补充对照，只用正常训练窗口的 P95 校准，不使用验证集选阈值；不是重新生成的数据或新模型。
- [threshold-frontier-v4-20261121](threshold-frontier-v4-20261121/report.md)：固定 MLP 0.5，只扫描规则阈值；包含完整阈值计数、固定分位示例、帕累托前沿和 PNG/PDF 图。测试曲线匹配点仅作描述，不作为部署参数。
- [dual-frontier-v4-20261121](dual-frontier-v4-20261121/report.md)：同时扫描规则流量阈值和冻结 MLP 的风险分阈值；保存完整曲线、误报预算逐项比较、交叉区间与统一坐标的 PNG/PDF 图，保留原 P95 与 MLP 0.5 操作点。
- [mlp-diagnostics-v4-20261121](mlp-diagnostics-v4-20261121/report.md)：全量主模型的风险分数分布，以及四组等量训练对照的跨难度热力图；保存 PNG/PDF、分箱计数、每格指标与输入校验值，不重训或改数据。
