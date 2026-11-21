# 朴素单阈值基线

每个协议固定只看一个指标，规则不训练分类器，也不通过验证识别率搜索阈值：

| 协议 | 指标 | v4 阈值 | 判断 |
|---|---|---:|---|
| HTTP | 5 秒内每秒请求数 | 30 次/秒 | 严格超过判攻击 |
| SYN | 5 秒内每秒 SYN 数 | 11 包/秒 | 严格超过判攻击 |
| UDP | 5 秒内每秒入站 IP 字节数 | 6150 字节/秒 | 严格超过判攻击 |

阈值是各协议正常训练窗口的 P95。将 N 个值从小到大排序，取第 `ceil(0.95 * N)` 个。阈值处并列样本仍判正常。指标和 95% 分位固定，不用攻击样本、验证集或测试指标选阈值。这是正常数据校准，不是完全免数据的人工限额；测试误报率不保证为 5%。

本次只重算离线分类比较，生成器、数据划分、特征和三份主 MLP 权重均不变。MLP 保持原 0.5 阈值。规则输出正常/攻击的窗口标签，尚未据此执行在线丢包，也不等同于带 burst 的防火墙限速。

[实测结果](../artifacts/mlp/naive-baseline-v4-20261121/report.md)：MLP 三类召回都更高；SYN 误报更低，HTTP、UDP 误报则高于朴素规则。该比较是在已查看 v4 测试结果后追加，不能当作新留出实验，也不能推断 MLP 胜过调优的多条件规则。原调优结果保留在 `mlp-v4-20261121/rule-comparison/`。

## 复现

已有 v4 数据和模型的 Ubuntu VM，无需启动网络或发流量：

```bash
cd /home/ubuntu/ddos-lab
.venv/bin/python compare_mlp_rules.py results/mlp-v4-20261121 \
  --models results/models-v4-20261121 \
  --output results/naive-baseline-v4-20261121
```

输出目录必须尚不存在。输出包含阈值、两类样本计数、混淆矩阵、召回率、误报率及输入数据/模型 SHA-256。归档只存完成的结果；运行时输出先写入 `results/`。

后续新训练的 `train_mlp.py` 也使用同一 P95 基线；`report_mlp.py` 可同时读取新结果和旧版验证集选阈值的结果，并分别标注来源。历史多条件比较入口为 `compare_tuned_rules.py`，原历史图入口 `plot_rule_comparison.py` 仍读取原 `rule-comparison/`，不会覆盖本次结果。

## 固定 MLP 的规则阈值扫描

为检查宽松规则漏报、严格规则误报的取舍，另运行 `sweep_rule_thresholds.py`。指标保持不变，示例使用固定的正常训练 P99、P95、P90、P80、P70、P60、P50、P25、P0。另枚举测试集所有不同取值对应的预测和两端点，得到完整确定性单阈值曲线。

图中橙线是各误报预算内规则能取得的最高识别率，蓝星是原 MLP 的固定操作点。这里没有扫描 MLP 阈值；0.5 是实现采用的默认二分类门槛，不是验证集择优值，也不代表风险分已经校准为真实概率。

```bash
cd /home/ubuntu/ddos-lab
.venv/bin/python sweep_rule_thresholds.py results/mlp-v4-20261121 \
  --reference results/naive-baseline-v4-20261121/results.json \
  --output results/threshold-frontier-v4-20261121
```

可用 `--font /path/to/chinese-font.ttf` 绘制中文图；不指定则输出英文。原始 P95 默认配置不变。[结果](../artifacts/mlp/threshold-frontier-v4-20261121/report.md)中“达到 MLP 识别率的最低误报”来自完整测试曲线，仅用于描述当前测试集上的可达边界，不是对未来流量有效的阈值推荐。不从两个选定档位推断全部阈值，也不外推到多条件调优规则。
