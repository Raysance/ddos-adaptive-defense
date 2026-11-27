# Poster 公式与实现对应

公式是现有代码的简写，没有新增算法或理论保证。图中省略 IP 与协议下标；HTTP、SYN、UDP 仍使用各自的 MLP 和共享 Q 策略表。

1. `r_t = sigmoid(f_theta(x_tilde))`：`x_tilde` 是经过训练集统计量填补、log1p 与标准化的最近 5 秒特征；`f_theta` 表示 MLP 的 sigmoid 前输出。`r_t` 为风险分数，不宣称已经概率校准。对应 `ddos-lab/train_mlp.py` 与冻结模型的 `config.json`。
2. `s_t = (b_r(r_t), b_rho(rho_t), a_(t-1))`：风险边界 0.25/0.5/0.75，队列压力边界 0.3/0.6/0.9，上一档为三个动作之一。共 4×4×3=48 个状态。`rho_t` 为模拟队列剩余处理时间除以完成期限，不是 CPU 占用。对应 `q_policy_v2.py` 的 `encode`、`ReplayV2.observation`。
3. `ell_t = L(pi(s_t))`：`pi` 是从原始 Q 值提取的受约束动作表，`L` 将动作映射到对应协议额度。每秒查询一次，执行最近 1 秒滑动限额。对应 `q_policy_v4.py` 的 `extract_policy`、`q_policy_v2.py` 的 `choose` 与配置 `limits`。不是逐行直接对原始 Q 值取 argmax；单调性和每步最多变一档来自显式约束。
4. `R_t = (S_t - F_t - 0.02 K_t) / c_train`：`S_t/F_t` 是该协议在该步到达批次中正常访问的成功/失败总数，`K_t` 为活跃来源的切档次数，`c_train` 是训练正常流量得到的固定参考速率。奖励是协议层面的反馈，不是每个 IP 单独的真实标签奖励。对应 `q_policy_v2.py` 的 `step_outcomes`：`2*successes-attempts` 等于 `successes-failures`。
5. `max_(pi in C) E_pi[sum_(t>=0) 0.9^t R_t]`：表示学习希望提高长期折扣正常服务收益，0.9 对应 `train_pass` 的 continuation 折扣。`C` 为带单调方向和每步最多变一档约束的策略集合。这是问题的优化目标，代码通过近似 Q 更新和受约束动作表提取来追求它，不是声称已经求得此期望目标的全局最优解。有限抓包结束为截断，程序在下一状态可观测时仍做 bootstrap。

正常客户端身份仅用于回放奖励与评估，没有作为 MLP/Q 的输入。公式没有声称该压缩状态是完整马尔可夫状态，也没有宣称收敛或全局最优。
