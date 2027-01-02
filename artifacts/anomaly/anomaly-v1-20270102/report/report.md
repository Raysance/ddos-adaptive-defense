# 无监督异常检测实验报告

本报告由 `ddos-lab/anomaly/report_anomaly.py` 根据冻结模型在留出测试集上的评估结果生成，数值来自 `evaluation.json`，未手工填写。

**方法边界。** K-Means 与 AutoEncoder 在拟合阶段只读取 `split == train` 的特征列，不读取 `label`；标签只在模型冻结后的评估阶段用于计算识别率、误报率和 ROC-AUC。「未知攻击」用 regime=`easy`（只用简单档训练）在困难档测试来近似，并非真实互联网新攻击。

## 1. 数据与划分

- 主数据集：`../artifacts/datasets/mlp-v4-20261121`（仅 `split == test` 参与报告指标）
- 额外留出数据集：../artifacts/datasets/q-holdout180-20261126
- 特征窗口：5 秒窗口、1 秒步长；每协议 3 个输入特征。

### 特征及物理含义


| 协议 | 特征 | 物理含义与计算方式 |
|---|---|---|
| HTTP | `request_rate` | 5 秒窗口内 HTTP 请求数除以 5（请求/秒）；反映访问频率 |
| HTTP | `burst_excess` | 0.1 秒分桶计数的样本方差/均值 − 1，下界 0；衡量到达的突发集中程度 |
| HTTP | `requests_per_connection` | 窗口请求数 / 不同 TCP 连接数；连接复用程度 |
| SYN | `syn_rate` | 5 秒窗口内 SYN 包数（含重传）除以 5（包/秒）；反映半连接请求频率 |
| SYN | `handshake_completion` | 已收到 SYN+ACK 且可观察满 1 秒的连接中，1 秒内完成握手的比例 |
| SYN | `syn_retransmission_ratio` | 重复 SYN 占全部初始 SYN 报文的比例 |
| UDP | `packet_rate` | 5 秒窗口内入站 UDP 包数除以 5（包/秒） |
| UDP | `byte_rate` | 5 秒窗口内入站 IP 层字节数除以 5（字节/秒）；同时受包长和包频影响 |
| UDP | `burst_excess` | 0.1 秒分桶计数的样本方差/均值 − 1，下界 0；衡量突发程度 |

## 2. 主结果（主数据集测试集，混合训练 regime=mixed）

主表列出各协议的全部测试窗口（复杂度 all）。

| 协议 | 方法 | 窗口数 | 攻击识别率 | 正常误报率 | ROC-AUC | F1 | 按流量加权识别率 |
|---|---|---|---|---|---|---|---|
| HTTP | K-Means (k=2) | 766 | 77.49% | 29.33% | 0.823 | 75.37% | 96.41% |
| HTTP | AutoEncoder 3-8-2-8-3 | 766 | 12.02% | 0.00% | 0.699 | 21.46% | 30.53% |
| HTTP | P95 单速率规则（对照） | 766 | 20.72% | 0.27% | 0.784 | 34.25% | 55.56% |
| HTTP | 监督 MLP（对照） | 766 | 81.33% | 24.53% | 0.883 | 79.40% | 95.29% |
| SYN | K-Means (k=2) | 1057 | 81.79% | 0.00% | 0.975 | 89.99% | 97.73% |
| SYN | AutoEncoder 3-8-2-8-3 | 1057 | 16.03% | 0.00% | 0.847 | 27.63% | 22.24% |
| SYN | P95 单速率规则（对照） | 1057 | 73.10% | 7.69% | 0.941 | 77.97% | 95.89% |
| SYN | 监督 MLP（对照） | 1057 | 97.83% | 0.00% | 0.990 | 98.90% | 99.50% |
| UDP | K-Means (k=2) | 779 | 87.37% | 20.30% | 0.921 | 83.73% | 95.63% |
| UDP | AutoEncoder 3-8-2-8-3 | 779 | 2.37% | 12.28% | 0.671 | 4.11% | 5.37% |
| UDP | P95 单速率规则（对照） | 779 | 52.37% | 0.50% | 0.905 | 68.50% | 75.98% |
| UDP | 监督 MLP（对照） | 779 | 88.16% | 12.53% | 0.949 | 87.58% | 95.91% |

攻击识别率 = 攻击窗口中被判为异常的占比；正常误报率 = 正常窗口中被判为异常的占比。「按流量加权识别率」按 `tail_attack_units`（HTTP 请求、SYN 包、UDP IP 字节）加权，是事后覆盖率而不是实时拦截率。

## 3. 未知攻击模拟（easy 训练 → 困难档测试）

regime=`easy` 只用训练集简单档（difficulty 1）拟合；下表均为测试集 difficulty 3。

| 协议 | 方法 | easy 训练→困难档 识别率 | easy 训练→困难档 误报率 | easy 训练→困难档 ROC-AUC | mixed 训练→困难档 识别率 | mixed 训练→困难档 误报率 |
|---|---|---|---|---|---|---|
| HTTP | K-Means (k=2) | 59.92% | 21.09% | 0.821 | 74.09% | 31.25% |
| HTTP | AutoEncoder 3-8-2-8-3 | 25.51% | 0.78% | 0.788 | 5.26% | 0.00% |
| SYN | K-Means (k=2) | 46.88% | 0.00% | 0.961 | 71.88% | 0.00% |
| SYN | AutoEncoder 3-8-2-8-3 | 27.68% | 0.38% | 0.908 | 12.50% | 0.00% |
| UDP | K-Means (k=2) | 55.08% | 5.15% | 0.873 | 79.66% | 19.85% |
| UDP | AutoEncoder 3-8-2-8-3 | 23.73% | 3.68% | 0.670 | 1.27% | 15.44% |

## 4. 跨难度明细（regime=mixed，主数据集测试集）


| 协议 | 方法 | 测试难度 | 窗口数 | 攻击识别率 | 正常误报率 | ROC-AUC |
|---|---|---|---|---|---|---|
| HTTP | K-Means (k=2) | 1 | 174 | 100.00% | 30.16% | 0.996 |
| HTTP | K-Means (k=2) | 2 | 217 | 75.00% | 26.45% | 0.791 |
| HTTP | K-Means (k=2) | 3 | 375 | 74.09% | 31.25% | 0.797 |
| HTTP | K-Means (k=2) | all | 766 | 77.49% | 29.33% | 0.823 |
| HTTP | AutoEncoder 3-8-2-8-3 | 1 | 174 | 35.42% | 0.00% | 0.819 |
| HTTP | AutoEncoder 3-8-2-8-3 | 2 | 217 | 17.71% | 0.00% | 0.726 |
| HTTP | AutoEncoder 3-8-2-8-3 | 3 | 375 | 5.26% | 0.00% | 0.668 |
| HTTP | AutoEncoder 3-8-2-8-3 | all | 766 | 12.02% | 0.00% | 0.699 |
| SYN | K-Means (k=2) | 1 | 253 | 100.00% | 0.00% | 1.000 |
| SYN | K-Means (k=2) | 2 | 315 | 95.83% | 0.00% | 0.999 |
| SYN | K-Means (k=2) | 3 | 489 | 71.88% | 0.00% | 0.959 |
| SYN | K-Means (k=2) | all | 1057 | 81.79% | 0.00% | 0.975 |
| SYN | AutoEncoder 3-8-2-8-3 | 1 | 253 | 39.58% | 0.00% | 0.927 |
| SYN | AutoEncoder 3-8-2-8-3 | 2 | 315 | 12.50% | 0.00% | 0.840 |
| SYN | AutoEncoder 3-8-2-8-3 | 3 | 489 | 12.50% | 0.00% | 0.835 |
| SYN | AutoEncoder 3-8-2-8-3 | all | 1057 | 16.03% | 0.00% | 0.847 |
| UDP | K-Means (k=2) | 1 | 179 | 100.00% | 19.85% | 1.000 |
| UDP | K-Means (k=2) | 2 | 228 | 100.00% | 21.21% | 0.978 |
| UDP | K-Means (k=2) | 3 | 372 | 79.66% | 19.85% | 0.882 |
| UDP | K-Means (k=2) | all | 779 | 87.37% | 20.30% | 0.921 |
| UDP | AutoEncoder 3-8-2-8-3 | 1 | 179 | 12.50% | 10.69% | 0.691 |
| UDP | AutoEncoder 3-8-2-8-3 | 2 | 228 | 0.00% | 10.61% | 0.642 |
| UDP | AutoEncoder 3-8-2-8-3 | 3 | 372 | 1.27% | 15.44% | 0.690 |
| UDP | AutoEncoder 3-8-2-8-3 | all | 779 | 2.37% | 12.28% | 0.671 |

## 5. 额外留出数据集（全部窗口，模型未重训）


| 协议 | 方法 | 窗口数 | 攻击识别率 | 正常误报率 | ROC-AUC | 按流量加权识别率 |
|---|---|---|---|---|---|---|
| HTTP | K-Means (k=2) | 33532 | 66.82% | 31.52% | 0.756 | 98.09% |
| HTTP | AutoEncoder 3-8-2-8-3 | 33532 | 16.37% | 2.45% | 0.631 | 34.06% |
| SYN | K-Means (k=2) | 44199 | 72.90% | 0.00% | 0.960 | 97.46% |
| SYN | AutoEncoder 3-8-2-8-3 | 44199 | 28.11% | 0.10% | 0.863 | 16.82% |
| UDP | K-Means (k=2) | 34037 | 92.42% | 19.64% | 0.946 | 98.52% |
| UDP | AutoEncoder 3-8-2-8-3 | 34037 | 39.66% | 4.12% | 0.675 | 43.04% |

## 6. 无标签分离统计（K-Means，主数据集测试集）

轮廓系数只使用特征与簇分配，不使用标签；它衡量簇内紧密度与簇间分离度。

| 协议 | regime | 判为正常的窗口 | 判为异常的窗口 | 轮廓系数(抽样) |
|---|---|---|---|---|
| HTTP | easy | 425 | 341 | 0.464 |
| HTTP | mixed | 353 | 413 | 0.484 |
| SYN | easy | 817 | 240 | 0.637 |
| SYN | mixed | 756 | 301 | 0.664 |
| UDP | easy | 497 | 282 | 0.462 |
| UDP | mixed | 366 | 413 | 0.468 |

## 7. 复现命令

```bash
cd ddos-lab
python -m anomaly.train_anomaly ../artifacts/datasets/mlp-v4-20261121 \
  --output results/anomaly-v1
python -m anomaly.evaluate_anomaly results/anomaly-v1 \
  --dataset ../artifacts/datasets/mlp-v4-20261121 \
  --holdout ../artifacts/datasets/q-holdout180-20261126 \
  --mlp-predictions ../artifacts/mlp/mlp-v4-20261121/predictions.csv \
  --output results/anomaly-v1-eval
python -m anomaly.report_anomaly results/anomaly-v1-eval --output results/anomaly-v1-report
```

## 8. 局限

- 合成隔离网络流量，不是真实互联网攻击分布。
- 每个协议测试集只有 2 个独立场景块，相邻窗口重叠，不能当作大量独立样本。
- K-Means 的异常簇在训练集上按“速率特征标准化均值更高”的预设规则选出，没有用测试标签调簇；AutoEncoder 阈值取训练重构误差的 95% 分位，训练集同时含正常与攻击窗口，因此阈值不是仅由正常流量校准。
- 交叉难度（easy→困难档）只是“未知攻击”的近似；特征尺度变化未被显式建模。
- 识别结果未接入在线限流/封禁，不能当作实时防御效果。

## 9. 异常分数分布图

- `figures/http-autoencoder-scores.png`
- `figures/http-autoencoder-scores.pdf`
- `figures/http-kmeans-scores.png`
- `figures/http-kmeans-scores.pdf`
- `figures/syn-autoencoder-scores.png`
- `figures/syn-autoencoder-scores.pdf`
- `figures/syn-kmeans-scores.png`
- `figures/syn-kmeans-scores.pdf`
- `figures/udp-autoencoder-scores.png`
- `figures/udp-autoencoder-scores.pdf`
- `figures/udp-kmeans-scores.png`
- `figures/udp-kmeans-scores.pdf`
