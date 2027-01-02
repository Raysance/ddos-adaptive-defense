# 无监督异常检测 v1（K-Means 与 AutoEncoder）

2027-01-02 在 WSL Ubuntu 22.04 上以仓库内 `ddos-lab/.venv`（Python 3.13.13、scikit-learn 1.7.2）运行归档。
方法、特征与运行命令见 [方法说明](../../../docs/anomaly-detection.md)；本目录只存放一次完整运行的结果，未重训、未调参。

## 数据与设置

- 训练数据集：`artifacts/datasets/mlp-v4-20261121/features.csv`（仅 `split == train` 的特征用于拟合，不读取 `label`）。
- 留出测试：同一数据集 `split == test`；额外留出集 `artifacts/datasets/q-holdout180-20261126/features.csv`（全部 111,768 个窗口）。
- 12 个模型：协议 {http, syn, udp} × regime {`mixed` 全训练集, `easy` 仅简单档 difficulty 1} × 方法 {`kmeans`, `autoencoder`}。
- 训练总耗时 6.98 秒，评估耗时 5.02 秒（run.json）。

## 主结果（主测试集，regime=mixed，全部测试窗口）

| 协议 | 方法 | 攻击识别率 | 正常误报率 | ROC-AUC | 按流量加权识别率 |
| --- | --- | ---: | ---: | ---: | ---: |
| HTTP | K-Means | 77.49% | 29.33% | 0.823 | 96.41% |
| HTTP | AutoEncoder | 12.02% | 0.00% | 0.699 | 30.53% |
| HTTP | P95 规则 / 监督 MLP | 20.72% / 81.33% | 0.27% / 24.53% | 0.784 / 0.883 | 55.56% / 95.29% |
| SYN | K-Means | 81.79% | 0.00% | 0.975 | 97.73% |
| SYN | AutoEncoder | 16.03% | 0.00% | 0.847 | 22.24% |
| SYN | P95 规则 / 监督 MLP | 73.10% / 97.83% | 7.69% / 0.00% | 0.941 / 0.990 | 95.89% / 99.50% |
| UDP | K-Means | 87.37% | 20.30% | 0.921 | 95.63% |
| UDP | AutoEncoder | 2.37% | 12.28% | 0.671 | 5.37% |
| UDP | P95 规则 / 监督 MLP | 52.37% / 88.16% | 0.50% / 12.53% | 0.905 / 0.949 | 75.98% / 95.91% |

K-Means 能以无标签方式把高频攻击与正常背景分开，SYN 误报为 0；HTTP/UDP 误报明显高于监督 MLP。
AutoEncoder（3-8-2-8-3，训练重构误差 95% 分位阈值）在该设置下识别率仅 2%–16%，作为未达预期的对照保留。
`easy`（仅简单档）训练在困难档测试时 K-Means 识别率降至 46.88%–59.92%；在 111,768 窗口留出集上 K-Means 识别率为 66.82% / 72.90% / 92.42%（HTTP/SYN/UDP）。
完整跨难度、未知攻击、留出集与轮廓系数表见 `report/report.md`。

## 文件

| 路径 | 内容 |
| --- | --- |
| `models/` | 12 个冻结模型：`<protocol>-<method>-<regime>/{model.joblib,config.json}` 及 `run.json` |
| `evaluation/` | `evaluation.json`（96 条指标）、`summary.csv`、`predictions.csv`、`run.json` |
| `report/` | `report.md` 与 `figures/` 下 6 组异常分数分布图（PNG/PDF） |
| `environment.json` | 运行时版本、数据哈希与命令记录 |
| `SHA256SUMS` | 本目录除自身外全部文件的校验值 |

## 边界

合成隔离网络流量；每协议主测试集只有 2 个独立场景块，窗口相互重叠；K-Means 的异常簇按“速率特征标准化均值更高”的预设规则选出；AutoEncoder 的训练分数含攻击窗口；「未知攻击」只是难度外推近似；结果未接入在线防御，不代表实时拦截效果。
