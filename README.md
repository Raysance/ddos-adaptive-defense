# 动态 DDoS 场景下的服务保障

计算机网络大作业第九题。我们研究：攻击方式和正常访问需求变化时，如何保持正常服务。

计划完成两个扩展：MLP 识别攻击，以及 Q-learning 根据服务反馈选择防御力度。iptables、nftables 和 HTTP 请求限速负责执行。三者组成一套检测、决策和执行流程，效果由对照实验检验。

## 当前进度

截至 2026-11-19，已完成首批 60 轮真实隔离流量采集，得到 11,349 个源 IP 窗口，训练并评估 3 个主模型及 12 个等量对照模型。完整强化学习闭环尚未完成。

主模型 HTTP/SYN/UDP 准确率分别为 89.46%/99.04%/86.83%，正常误报率分别为 6.60%/0%/22.46%。UDP 误报偏高；部分 HTTP 发送存在队列积压。当前结果只验证本地生成器分布，尚未验证跨流量规模鲁棒性或在线拦截效果，见 [首批实验报告](artifacts/mlp/mlp-v1-20261119/report.md)。

| 内容 | 状态 |
|---|---|
| Ubuntu ARM64：2 vCPU、3 GiB 内存、25 GiB 磁盘 | 已配置，2026-11-12 验证 |
| 客户端、测试端、服务器、本地 DNS 四节点隔离网络 | 已实现并验证 |
| HTTP、SYN、本地 UDP 反射测试流量 | 已采集三档攻击及独立正常访问，含混合场景 |
| 单源 SYN 限速、协议过滤、临时黑名单 | 已实现并验证；自动封禁监控待补 |
| 宽松、适中、严格三档配置 | 能切换，阈值尚未校准 |
| 抓包与 PPS、协议、源 IP 熵等特征提取 | 已实现并验证 |
| Q 表状态编号与更新 | 有基础代码，未训练 |
| MLP 分类器、训练数据、模型评估 | 首批完成；PCAP、数据、模型与逐样本预测已归档 |
| 三级场景、训练调度、完整对照和统计图 | MLP 四组等量对照已完成，完整防御对照待实现 |

## 实验主线

1. **来源较少、明显的攻击**：使用随机脉冲，验证基本防御能否恢复服务。
2. **多源且容易混淆的流量**：检验 MLP 能否区分攻击和正常访问高峰。
3. **攻击和正常需求随时间变化**：检验反馈选档能否改善正常访问和恢复。

各档都运行完整对照，不预设某个算法必胜。计划比较固定规则、MLP 配预设响应、MLP 配人工自适应、MLP 配 Q-learning。具体设计见 [实验思路](docs/experiment-design.md)。

## 文件入口

- [MLP 实验说明](docs/mlp-experiment.md)：独立正常访问、三档攻击、数据划分与四组模型比较。
- [数据归档](artifacts/datasets/) / [MLP 归档](artifacts/mlp/) / [Q 表归档](artifacts/qlearning/)：正式项目产物按版本保存。

- [环境与运行说明](ddos-lab/README.md)：安装、启动、停止、抓包和流量脚本。
- [实验代码](ddos-lab/)：网络管理、服务、流量生成、检查与 Q 表基础代码。
- [Q-learning 扩展 proposal](第九题_强化学习防御策略优化_Proposal.docx)：已有提案，早于新增 MLP 和三级场景的讨论，尚未据此改写。
- [环境检查记录](evidence/2026-11-12-environment-check/)：10 项检查通过的报告、PCAP、特征和依赖版本。它只证明环境与功能可用，不证明防御算法的效果。

## 快速开始

已有本项目 Multipass VM 的 Mac：

```bash
cd ddos-lab
multipass start ubuntu
./lab status
# VM 重启后实验网络不存在时：
./lab up
./lab check
./lab collect
```

新 Ubuntu 专用实验 VM：将 `ddos-lab` 目录放到 `/home/ubuntu/ddos-lab` 后执行：

```bash
cd /home/ubuntu/ddos-lab
bash bootstrap.sh
sudo .venv/bin/python labctl.py up
sudo .venv/bin/python smoke.py
```

实验仅使用隔离内部网络。当前默认目标为 `10.99.0.0/24` 中的实验节点，没有公网目标参数。虚拟机镜像、Python 环境和实时运行输出不存入 Git；依赖可由安装脚本重建，检查完成后可用 `./lab down` 停止实验。
