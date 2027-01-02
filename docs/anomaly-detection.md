# 无监督异常检测：方法与运行说明

2026-12-30 归档补充。对应题目扩展功能“无监督异常检测（K-Means 或 AutoEncoder）”。
本模块只使用已归档的窗口特征，不重新抓包；模型对“未知攻击”的模拟和评估边界见下文。

## 目标与数据

- 数据来源：`artifacts/datasets/mlp-v4-20261121/features.csv`（60 个 16 秒回合，36/12/12 按回合划分，13,193 个 5 秒窗口）。
- 额外留出测试：`artifacts/datasets/q-holdout180-20261126/features.csv`（111,768 个窗口，全部为测试回合，未参与任何训练）。
- 每协议使用与监督 MLP 相同的 3 个输入特征（窗口 5 秒、步长 1 秒）：

| 协议 | 特征 | 物理含义 |
|---|---|---|
| HTTP | `request_rate` | 5 秒窗口内请求数除以 5（请求/秒），反映访问频率 |
| HTTP | `burst_excess` | 0.1 秒分桶计数的样本方差 / 均值 − 1，下界 0，衡量突发集中程度 |
| HTTP | `requests_per_connection` | 窗口请求数 / 不同 TCP 连接数，连接复用程度 |
| SYN | `syn_rate` | 5 秒窗口内 SYN 包数（含重传）除以 5（包/秒） |
| SYN | `handshake_completion` | 已收到 SYN+ACK 且可观察满 1 秒的连接中，1 秒内完成握手的比例 |
| SYN | `syn_retransmission_ratio` | 重复 SYN 占全部初始 SYN 报文的比例 |
| UDP | `packet_rate` | 5 秒窗口内入站 UDP 包数除以 5（包/秒） |
| UDP | `byte_rate` | 5 秒窗口内入站 IP 层字节数除以 5（字节/秒），同时受包长和包频影响 |
| UDP | `burst_excess` | 同 HTTP 的突发指数，作用于 UDP 事件序列 |

## 方法

两种无监督方法共用同一预处理：训练集中位数填补缺失值 → `log1p` → 训练集标准化。

1. **K-Means（k=2）**：按协议在 `split == train` 的全部无标签窗口上拟合。两个簇中“异常簇”的选择规则在看测试结果之前确定：取该协议**速率特征**（HTTP `request_rate`、SYN `syn_rate`、UDP `packet_rate`）标准化均值更高的簇。异常分数为样本到正常簇中心的欧氏距离，预测标签为是否落入异常簇。
2. **AutoEncoder**：`MLPRegressor` 结构 3→8→2→8→3，输入输出均为标准化特征，在训练窗口上以重构均方误差训练。异常分数为逐样本重构 MSE，阈值为训练分数 95% 分位（超参数 `--ae-quantile` 可调）。

两种方法都不读取 `label`；`train_anomaly.py` 中 `label_used_in_fit` 固定为 `false`，评估链路由 `evaluate_anomaly.py` 在模型冻结后单独完成。

### “未知攻击”模拟

训练的 `regime` 有两种：

- `mixed`：使用训练集全部难度（1/2/3）的窗口；
- `easy`：只使用训练集简单档（difficulty 1）的窗口。

评估时报告 `easy` 模型在困难档（difficulty 3）测试窗口上的识别率/误报率，作为“训练时未见过的更强攻击”的近似。这只是同一合成生成器的难度外推，不是真正的新型攻击。

## 运行

在仓库根目录执行（Python 3.11+，只需 `numpy`、`scikit-learn`、`joblib`、`matplotlib`）：

```bash
cd ddos-lab
python -m anomaly.train_anomaly ../artifacts/datasets/mlp-v4-20261121 \
  --output results/anomaly-v1
python -m anomaly.evaluate_anomaly results/anomaly-v1 \
  --dataset ../artifacts/datasets/mlp-v4-20261121 \
  --holdout ../artifacts/datasets/q-holdout180-20261126 \
  --mlp-predictions ../artifacts/mlp/mlp-v4-20261121/predictions.csv \
  --output results/anomaly-v1-eval
python -m anomaly.report_anomaly results/anomaly-v1-eval \
  --output results/anomaly-v1-report
```

输出目录必须以新路径创建。2027-01-02 的正式运行已归档到 [anomaly-v1-20270102](../artifacts/anomaly/anomaly-v1-20270102/README.md)（含 `models/`、`evaluation/`、`report/`、`SHA256SUMS`）。主测试集结果：K-Means 在 HTTP/SYN/UDP 上识别率 77.49% / 81.79% / 87.37%、正常误报率 29.33% / 0.00% / 20.30%；AutoEncoder 识别率 12.02% / 16.03% / 2.37%（详见归档报告）。

`evaluate_anomaly.py` 可选参数：

- `--holdout`：额外的留出数据集（全部窗口作为测试，不重训）或省略；
- `--mlp-predictions`：监督 MLP 的 `predictions.csv`，用于在同一测试窗口上并列对照；要求 `training_regime == "mixed_full"` 且逐行覆盖测试集，否则报错。

## 评估指标

- 攻击识别率（召回）、正常误报率、精确率、F1、平衡准确率、ROC-AUC、混淆矩阵；
- `volume_recognition`：按 `tail_attack_units`（HTTP 请求 / SYN 包 / UDP IP 字节）加权的识别覆盖率，是事后覆盖率，不是实时拦截率；
- K-Means 另报测试集轮廓系数（最多抽样 2000 窗口）与判为正常/异常的窗口数；
- 对照：`rule_p95`（正常训练 P95 单速率规则，来自 `mlp/naive_rules.py`，与原监督实验同口径）与可选监督 MLP。

## 文件

| 文件 | 作用 |
|---|---|
| `ddos-lab/anomaly/train_anomaly.py` | 拟合 K-Means / AutoEncoder，保存 `model.joblib` 与 `config.json` |
| `ddos-lab/anomaly/evaluate_anomaly.py` | 冻结模型评估、跨难度、留出集、规则/MLP 对照 |
| `ddos-lab/anomaly/report_anomaly.py` | 生成 `report.md` 与异常分数分布图 |
| `ddos-lab/tests/test_anomaly.py` | 无标签拟合、簇选择规则、阈值一致性与指标单元测试 |

## 局限（写入报告时必须保留）

- 合成隔离网络流量，不代表真实互联网攻击分布；
- 每个协议主测试集只有 2 个独立场景块，窗口相互重叠；
- K-Means 的异常簇选择依赖速率特征是单向关系；AutoEncoder 的训练分数含攻击窗口，阈值不是仅由正常流量校准；
- 交叉难度只是未知攻击的近似，特征尺度变化未被显式建模；
- 本模块未接入在线限流或自动封禁，不能当作实时防御效果。
