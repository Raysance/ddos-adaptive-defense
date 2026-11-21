# 同输入的规则与 MLP 对照

这是原主模型冻结后的补充分析。

所有方法读取同样三个特征。单特征阈值和比较用的 MLP 阈值仅在验证集选择；深度为 2、叶节点至少 20 个训练样本的规则树仅用训练集拟合。另比较三组特征对的 AND / OR，共六种简单组合规则，阈值候选来自训练分位数，由验证集选择。握手完成率使用低值方向，其余指标使用高值方向。主报告的 MLP 阈值仍为 0.5。

| 协议 | 方法 | 选阈值目标 | 测试识别率 | 测试误报率 |
|---|---|---|---:|---:|
| HTTP | depth2_rules | validation_balanced_accuracy | 87.72% | 29.33% |
| HTTP | depth2_rules | validation_fpr_5pct | 43.73% | 2.40% |
| HTTP | mlp | validation_balanced_accuracy | 81.59% | 24.53% |
| HTTP | mlp | validation_fpr_5pct | 72.38% | 15.73% |
| HTTP | request_rate_high | validation_balanced_accuracy | 43.48% | 14.93% |
| HTTP | request_rate_high | validation_fpr_5pct | 30.95% | 6.40% |
| HTTP | request_rate_low | validation_balanced_accuracy | 0.00% | 0.00% |
| HTTP | request_rate_low | validation_fpr_5pct | 0.00% | 0.00% |
| HTTP | burst_excess_high | validation_balanced_accuracy | 83.12% | 26.93% |
| HTTP | burst_excess_high | validation_fpr_5pct | 70.84% | 13.60% |
| HTTP | burst_excess_low | validation_balanced_accuracy | 0.00% | 0.00% |
| HTTP | burst_excess_low | validation_fpr_5pct | 0.00% | 0.00% |
| HTTP | requests_per_connection_high | validation_balanced_accuracy | 68.80% | 29.33% |
| HTTP | requests_per_connection_high | validation_fpr_5pct | 20.46% | 6.40% |
| HTTP | requests_per_connection_low | validation_balanced_accuracy | 0.00% | 0.00% |
| HTTP | requests_per_connection_low | validation_fpr_5pct | 0.00% | 0.00% |
| HTTP | AND(request_rate,burst_excess) | validation_balanced_accuracy | 84.40% | 27.20% |
| HTTP | AND(request_rate,burst_excess) | validation_fpr_5pct | 68.03% | 12.27% |
| HTTP | OR(request_rate,burst_excess) | validation_balanced_accuracy | 76.73% | 18.93% |
| HTTP | OR(request_rate,burst_excess) | validation_fpr_5pct | 72.12% | 14.40% |
| HTTP | AND(request_rate,requests_per_connection) | validation_balanced_accuracy | 71.61% | 33.07% |
| HTTP | AND(request_rate,requests_per_connection) | validation_fpr_5pct | 29.67% | 6.13% |
| HTTP | OR(request_rate,requests_per_connection) | validation_balanced_accuracy | 65.22% | 27.47% |
| HTTP | OR(request_rate,requests_per_connection) | validation_fpr_5pct | 32.99% | 6.40% |
| HTTP | AND(burst_excess,requests_per_connection) | validation_balanced_accuracy | 84.40% | 27.20% |
| HTTP | AND(burst_excess,requests_per_connection) | validation_fpr_5pct | 68.03% | 12.27% |
| HTTP | OR(burst_excess,requests_per_connection) | validation_balanced_accuracy | 85.68% | 29.07% |
| HTTP | OR(burst_excess,requests_per_connection) | validation_fpr_5pct | 70.59% | 14.93% |
| HTTP | mlp | original_fixed_0.5 | 81.33% | 24.53% |
| SYN | depth2_rules | validation_balanced_accuracy | 97.01% | 0.00% |
| SYN | depth2_rules | validation_fpr_5pct | 97.01% | 0.00% |
| SYN | mlp | validation_balanced_accuracy | 97.83% | 0.00% |
| SYN | mlp | validation_fpr_5pct | 97.83% | 0.00% |
| SYN | syn_rate_high | validation_balanced_accuracy | 78.26% | 9.29% |
| SYN | syn_rate_high | validation_fpr_5pct | 69.29% | 3.63% |
| SYN | syn_rate_low | validation_balanced_accuracy | 0.00% | 0.00% |
| SYN | syn_rate_low | validation_fpr_5pct | 0.00% | 0.00% |
| SYN | handshake_completion_high | validation_balanced_accuracy | 0.00% | 0.00% |
| SYN | handshake_completion_high | validation_fpr_5pct | 0.00% | 0.00% |
| SYN | handshake_completion_low | validation_balanced_accuracy | 97.01% | 0.00% |
| SYN | handshake_completion_low | validation_fpr_5pct | 97.01% | 0.00% |
| SYN | syn_retransmission_ratio_high | validation_balanced_accuracy | 83.42% | 0.00% |
| SYN | syn_retransmission_ratio_high | validation_fpr_5pct | 83.42% | 0.00% |
| SYN | syn_retransmission_ratio_low | validation_balanced_accuracy | 0.00% | 0.00% |
| SYN | syn_retransmission_ratio_low | validation_fpr_5pct | 0.00% | 0.00% |
| SYN | AND(syn_rate,handshake_completion) | validation_balanced_accuracy | 89.40% | 0.00% |
| SYN | AND(syn_rate,handshake_completion) | validation_fpr_5pct | 89.40% | 0.00% |
| SYN | OR(syn_rate,handshake_completion) | validation_balanced_accuracy | 91.58% | 0.87% |
| SYN | OR(syn_rate,handshake_completion) | validation_fpr_5pct | 91.58% | 0.87% |
| SYN | AND(syn_rate,syn_retransmission_ratio) | validation_balanced_accuracy | 80.43% | 0.00% |
| SYN | AND(syn_rate,syn_retransmission_ratio) | validation_fpr_5pct | 80.43% | 0.00% |
| SYN | OR(syn_rate,syn_retransmission_ratio) | validation_balanced_accuracy | 84.24% | 0.87% |
| SYN | OR(syn_rate,syn_retransmission_ratio) | validation_fpr_5pct | 84.24% | 0.87% |
| SYN | AND(handshake_completion,syn_retransmission_ratio) | validation_balanced_accuracy | 89.40% | 0.00% |
| SYN | AND(handshake_completion,syn_retransmission_ratio) | validation_fpr_5pct | 89.40% | 0.00% |
| SYN | OR(handshake_completion,syn_retransmission_ratio) | validation_balanced_accuracy | 94.84% | 0.00% |
| SYN | OR(handshake_completion,syn_retransmission_ratio) | validation_fpr_5pct | 94.84% | 0.00% |
| SYN | mlp | original_fixed_0.5 | 97.83% | 0.00% |
| UDP | depth2_rules | validation_balanced_accuracy | 93.42% | 24.31% |
| UDP | depth2_rules | validation_fpr_5pct | 40.79% | 0.00% |
| UDP | mlp | validation_balanced_accuracy | 91.05% | 15.79% |
| UDP | mlp | validation_fpr_5pct | 79.74% | 7.52% |
| UDP | packet_rate_high | validation_balanced_accuracy | 71.58% | 16.04% |
| UDP | packet_rate_high | validation_fpr_5pct | 66.05% | 12.28% |
| UDP | packet_rate_low | validation_balanced_accuracy | 0.00% | 0.00% |
| UDP | packet_rate_low | validation_fpr_5pct | 0.00% | 0.00% |
| UDP | byte_rate_high | validation_balanced_accuracy | 69.47% | 6.77% |
| UDP | byte_rate_high | validation_fpr_5pct | 58.68% | 2.01% |
| UDP | byte_rate_low | validation_balanced_accuracy | 0.00% | 0.00% |
| UDP | byte_rate_low | validation_fpr_5pct | 0.00% | 0.00% |
| UDP | burst_excess_high | validation_balanced_accuracy | 70.53% | 13.03% |
| UDP | burst_excess_high | validation_fpr_5pct | 53.16% | 4.76% |
| UDP | burst_excess_low | validation_balanced_accuracy | 0.00% | 0.00% |
| UDP | burst_excess_low | validation_fpr_5pct | 0.00% | 0.00% |
| UDP | AND(packet_rate,byte_rate) | validation_balanced_accuracy | 62.63% | 4.26% |
| UDP | AND(packet_rate,byte_rate) | validation_fpr_5pct | 61.58% | 3.51% |
| UDP | OR(packet_rate,byte_rate) | validation_balanced_accuracy | 78.16% | 14.04% |
| UDP | OR(packet_rate,byte_rate) | validation_fpr_5pct | 67.11% | 9.27% |
| UDP | AND(packet_rate,burst_excess) | validation_balanced_accuracy | 71.58% | 16.04% |
| UDP | AND(packet_rate,burst_excess) | validation_fpr_5pct | 66.05% | 12.28% |
| UDP | OR(packet_rate,burst_excess) | validation_balanced_accuracy | 82.37% | 17.79% |
| UDP | OR(packet_rate,burst_excess) | validation_fpr_5pct | 75.53% | 13.53% |
| UDP | AND(byte_rate,burst_excess) | validation_balanced_accuracy | 77.89% | 11.78% |
| UDP | AND(byte_rate,burst_excess) | validation_fpr_5pct | 58.68% | 2.01% |
| UDP | OR(byte_rate,burst_excess) | validation_balanced_accuracy | 86.05% | 9.02% |
| UDP | OR(byte_rate,burst_excess) | validation_fpr_5pct | 75.26% | 3.26% |
| UDP | mlp | original_fixed_0.5 | 88.16% | 12.53% |

5% 误报约束只约束验证集。测试集可能偏离，不能称为测试误报率完全相同的比较。各行均保留，不根据测试表现只挑对 MLP 有利的规则。

## HTTP 的组合规则

```text
|--- burst_excess <= 0.3345
|   |--- request_rate <= 25.7000
|   |   |--- class: 0
|   |--- request_rate >  25.7000
|   |   |--- class: 1
|--- burst_excess >  0.3345
|   |--- burst_excess <= 1.5228
|   |   |--- class: 1
|   |--- burst_excess >  1.5228
|   |   |--- class: 1
```

## SYN 的组合规则

```text
|--- handshake_completion <= 0.9706
|   |--- class: 1
|--- handshake_completion >  0.9706
|   |--- syn_rate <= 5.7000
|   |   |--- class: 0
|   |--- syn_rate >  5.7000
|   |   |--- class: 0
```

## UDP 的组合规则

```text
|--- byte_rate <= 2954.1001
|   |--- burst_excess <= 0.6155
|   |   |--- class: 0
|   |--- burst_excess >  0.6155
|   |   |--- class: 1
|--- byte_rate >  2954.1001
|   |--- byte_rate <= 7827.3999
|   |   |--- class: 1
|   |--- byte_rate >  7827.3999
|   |   |--- class: 1
```
