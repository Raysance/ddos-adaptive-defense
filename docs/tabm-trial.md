# TabM 接入与对照约定

本轮只替换三协议的风险分类器，仍然每协议一个模型、每个 IP 使用相同权重，输出 0–1 风险分数。依据是 [TabM（ICLR 2025）](https://proceedings.iclr.cc/paper_files/paper/2025/hash/c1ba41c694834aeef91ae161711d4939-Abstract-Conference.html)，实现采用作者的 [tabm 包](https://github.com/yandex-research/tabm)，不是自行仿写网络。

## 固定条件

- 原 v4 的生成器、流量、标签、训练/验证/测试划分不变。复用已归档数据，不重新发流量。
- HTTP 输入为请求速率、超额波动、每连接请求数；SYN 为 SYN 速率、握手完成率、重传比例；UDP 为包速率、字节速率、超额波动。
- 特征中没有 IP 身份、难度、生成器状态、角色或标签。预处理只在训练集拟合，与原 MLP 一样采用中位数补全、log1p 和标准化。
- 32 个共享部分参数的成员分别计算二元交叉熵，推理平均成员概率。类别权重与原 MLP 一样按训练集平衡。
- 主种子预先定为 2718，31415 和 16180 只检查敏感性，不从三个种子挑最好成绩。
- 在测试评估之前比较两种网络规模。小型是 2 层 × 64、无 dropout；另一个采用包的默认网络规模 3 层 × 512、dropout 0.1。两者均不加数值特征嵌入。这是官方网络的本项目适配，不声称复现论文全部训练流程。
- AdamW 学习率 0.002、weight decay 0.0003；batch 256，最多 300 轮、至少 50 轮，验证指标连续 35 轮不改善则停止。按验证集 0.5 门槛下的平衡准确率选轮数，验证 log loss 打破平局。

小型第一轮验证宏平均平衡准确率为 89.61%，原 MLP 为 89.91%。在尚未评估测试结果时补充官方默认规模，随后停止增加候选。`select_tabm.py` 只按主种子、三个协议的验证平均值选择一个网络规模；完整候选结果全部保留。

## 接 Q 的条件

只有所选候选的验证宏平均平衡准确率高于原 MLP，才继续用它的分数重训 Q。这个条件是本轮实验的工作量筛选规则，并不是“分类分数改善必然带来防御改善”的理论保证。

若继续重训，保持原始到达事件、服务器容量、三档额度、Q 状态/奖励/约束和划分不变，仅替换风险分数。若验证不支持升级，原 MLP 和 Q 保持为主版本；测试集结果不用于推翻这条约定。

## 如何解读

同时报告固定 0.5 门槛的识别率、误报率和完整 ROC/AUC。两种网络输出的校准可能不同，因此不能只凭一个门槛断言一方全面更好。180 秒数据此前已查看过，本次属于固定数据上的对照实验，不能称为全新盲测。重叠的 5 秒窗口也不是独立实验重复；结果按正常场景种子分块保留，不把十万个窗口等同于十万个独立样本。

## 复现

在项目根目录运行，需要 uv 和 Python 3.12。示例目录使用新名字，已有归档不会覆盖。

```bash
cd ddos-lab
uv run --python 3.12 --with-requirements requirements-tabm.txt python -m tabm_trial.train_tabm ../artifacts/datasets/mlp-v4-20261121 --baseline ../artifacts/mlp/mlp-v4-20261121 --output ../artifacts/mlp/tabm-reproduce-compact
uv run --python 3.12 --with-requirements requirements-tabm.txt python -m tabm_trial.train_tabm ../artifacts/datasets/mlp-v4-20261121 --baseline ../artifacts/mlp/mlp-v4-20261121 --output ../artifacts/mlp/tabm-reproduce-default --architecture official-default
uv run --python 3.12 --with-requirements requirements-tabm.txt python -m tabm_trial.select_tabm --candidate ../artifacts/mlp/tabm-reproduce-compact --candidate ../artifacts/mlp/tabm-reproduce-default --output ../artifacts/mlp/tabm-reproduce-comparison/selection.json
# 将 --models 指向 selection.json 的 selected 路径
uv run --python 3.12 --with-requirements requirements-tabm.txt python -m tabm_trial.evaluate_tabm --models ../artifacts/mlp/tabm-reproduce-compact --long-dataset ../artifacts/datasets/q-holdout180-20261126 --output ../artifacts/mlp/tabm-reproduce-comparison/evaluation
```

Windows 可执行 `powershell -File ddos-lab/windows/train-tabm.ps1 -Architecture compact -Output artifacts/mlp/tabm-windows-compact`。这是同一套 CPU 训练逻辑的入口，脚本未在 Windows 实机运行验证，不宣称本轮使用了 RTX 4060。
