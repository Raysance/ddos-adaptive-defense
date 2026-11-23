# 第九题实验环境

对应方案：基于 Q-learning 的自适应防御策略优化。

最新离线训练入口是 `train_q_v4.py`，检查点导出为 `finalize_q_v4.py`，测试为 `evaluate_q_final.py`。每协议48×3原始Q值与带显式单调约束的动作表分开保存；部署查 `policy.npy`。见[2026-11-23方法](../docs/q-final-20261123.md)和[冻结后新流量结果](../artifacts/qlearning/q-final-20261123/report.md)。Windows入口 `train-q-v4-windows.ps1` 尚未在Windows实测；它仅做CPU回放训练，不发流量。

最新分类实验为 2026-11-21 的 v4 正式批次，见 [配置与重现](../docs/generator-v4.md)和[结果与结论](../artifacts/mlp/mlp-v4-20261121/README.md)。当前规则基线使用[正常训练 P95 单阈值](../docs/naive-baseline.md)，见[补充比较结果](../artifacts/mlp/naive-baseline-v4-20261121/report.md)；原[调优规则对照](../artifacts/mlp/mlp-v4-20261121/rule-comparison/report.md)保留作历史记录。

`plot_mlp_diagnostics.py` 可直接重绘现有预测的风险分布与跨难度热力图，结果见[图表归档](../artifacts/mlp/mlp-diagnostics-v4-20261121/report.md)。使用 `dataset --models 模型目录 --output 新输出目录 --font 中文字体路径`，无需启动网络或重新训练。

2026-11-19 已完成独立正常流量与三档攻击的首批采集和 MLP 训练。新的分类实验入口、重现步骤见 [MLP 实验说明](../docs/mlp-experiment.md)，结果见 [实验报告](../artifacts/mlp/mlp-v1-20261119/report.md)。以下命令是原有防御环境的入口。

这套环境可以运行内部测试流量、切换三档防御、抓包和提取特征。新版 `train_q_replay.py` 已另行提供[固定流量的 Q 表回放训练](../docs/q-replay-v1.md)，它使用队列模拟，尚未接入下文旧网络骨架。下文三档阈值仍是待实机校准的起点；环境检查或回放训练不代表已经证明强化学习优于真实固定规则防御。

Windows 可运行 `./train-q-windows.ps1`，复用归档回放缓存和冻结 MLP，不需要发网络流量或使用 GPU。该入口随代码提供，当前实测环境是 Ubuntu ARM64，尚未在 Windows 机器上执行验证。

基础回放对照现使用 `compare_global_quota.py`：HTTP、SYN、UDP 各一个由所有来源共享的1秒滑动总额度，不按 IP 分配。该命令只评估已有流量与冻结策略，不训练 Q；原 MLP 固定每IP限额仍保留为补充对照。[设置与 Q 改进讨论](../docs/global-quota-and-q-review.md)。

新版分类数据采集采用独立的 `d9m-*` 网络与 `build_mlp_dataset.py`，详见 [v3 生成器说明](../docs/generator-v3.md)。下文 `d9-*`、`traffic.py` 和三档防御是最初的环境骨架，不代表新版生成器或已训练的 Q-learning 闭环。

## 从 Mac 使用

```bash
cd '/Users/raysance/Documents/ChatGPT/计算机网络/ddos-lab'
./lab status            # 查看网络、当前档位和 HTTP 健康状态
./lab check             # 约 15 秒的有限流量检查，会短暂切换档位并恢复
./lab profile strict    # loose / medium / strict
./lab collect           # 把虚拟机 results/ 复制回当前目录
./lab down              # 关闭实验服务和网络，保留代码与结果
./lab up                # 重新启动，默认 medium
./lab shell             # 进入 Ubuntu
```

虚拟机关机后，先执行 `multipass start ubuntu`，再 `./lab up`。不用时可先 `./lab down`，再 `multipass stop ubuntu`，释放 Mac 内存。实验网络没有设置开机自启。

代码有两份：Mac 当前目录、Ubuntu 的 `/home/ubuntu/ddos-lab`。修改 Mac 文件后执行 `./lab sync`；它不覆盖 VM 中的 `.venv/`、`run/`、`results/`。修改服务代码或 `profiles.json` 后需要 `./lab down`、`./lab up`。`up` 在已经运行时只检查状态，不重建网络。

## 配置和拓扑

- Multipass VM `ubuntu`，Ubuntu 26.04 LTS / ARM64，2 vCPU、3 GiB 内存、25 GiB 虚拟磁盘。
- 根文件系统约 24 GiB，剩余空间以 `df -h /` 为准。
- 无桌面；Python 虚拟环境使用 Ubuntu 提供的 ARM64 科学计算包，避免编译重型依赖。

```text
客户端 d9-client      10.99.0.10 ─┐
测试端 d9-attack      10.99.0.20 ─┤
服务器 d9-server      10.99.0.30 ─┼─ d9-switch 内部网桥
DNS 节点 d9-reflector 10.99.0.40 ─┘
```

四个节点均在独立 Linux network namespace 内，只有内部网卡，没有默认路由。网桥也在独立 namespace 中，没有连接 VM 的外网接口。VM 本身仍能联网下载依赖。Mininet / Open vSwitch 也已安装，日常实验使用这套固定拓扑。

服务器入口是 `http://10.99.0.30:80`，Nginx 转发到同一节点内的 `127.0.0.1:8080`。`/health` 返回简单结果；`/work` 带固定 CPU 工作量，便于后续校准。GET/POST 都可用。没有缓存、客户端白名单或绕过防御的探测通道。

DNS 节点仅回答本地 `lab.test` 的 TXT 查询，固定返回约 800 字节响应，不向外部递归查询。UDP 接收端口为服务器的 9999。

## 已安装什么

- 网络：iproute2、iptables、nftables、Mininet、Open vSwitch、hping3、iperf3。
- 服务与抓包：Nginx、Redis、tcpdump、TShark（Wireshark 命令行版）。
- Python：NumPy、SciPy、pandas、matplotlib、Scikit-learn、Scapy、requests、psutil、pytest。
- 具体版本见 `results/apt-versions.tsv` 和 `results/python-versions.txt`。

Nginx 仅由实验脚本在服务器 namespace 中启动；VM 默认 Nginx、Redis、iperf3 常驻服务已禁用。Redis 已安装备用，当前数据写 JSON/CSV。未装 Elastic Stack、Snort、PyTorch；本方案环境暂不依赖它们，3 GB 内存下先使用轻量工具。若课程要求逐项使用技术栈清单，需要另行补齐相应组件。

## 三档防御

| 档位 | SYN 总速率 | UDP 总流量 | HTTP 总请求速率 |
|---|---:|---:|---:|
| loose | 1000 包/秒 | 512 KiB/秒 | 200 次/秒 |
| medium | 400 包/秒 | 256 KiB/秒 | 80 次/秒 |
| strict | 100 包/秒 | 64 KiB/秒 | 20 次/秒 |

这些是初始参数，带突发额度，不能直接当成测量结果。具体 burst 值在 `profiles.json`。HTTP 限速以请求为单位，超限返回 429；不是只限制 TCP 连接。三档共用 iptables 单源 SYN 限速（50 包/秒，burst 100）、nftables 非法协议过滤和黑名单。所有规则仅影响 `d9-server`。

Nginx 在这里负责 HTTP 请求级限速。它不是 CDN 扩展的完成证明，也没有开启缓存。

```bash
# 在 Mac 临时封禁/解封实验 IP，默认封禁 60 秒
./lab block 10.99.0.20
./lab unblock 10.99.0.20
```

当前提供的是黑名单执行接口，按统计阈值自动封禁的监控逻辑仍需在项目开发中实现。

## 在 Ubuntu 内运行一个小实验

```bash
cd /home/ubuntu/ddos-lab

# 正常流量：5 秒、每秒 2 次请求
sudo ip netns exec d9-client .venv/bin/python traffic.py normal --seconds 5 --rate 2

# 三类测试，每次均有时长和速率上限；目标固定为内部节点
sudo ip netns exec d9-attack .venv/bin/python traffic.py http --seconds 5 --rate 100
sudo ip netns exec d9-attack .venv/bin/python traffic.py syn --seconds 5 --rate 200
sudo ip netns exec d9-attack .venv/bin/python traffic.py udp --seconds 5 --rate 20
```

HTTP 生成器是顺序请求，实际吞吐会受响应耗时影响；输出的 `actual_rate` 才是实测速率。它适合验证链路。正式 HTTP Flood 实验仍需校准并发生成器。单次测试最多 30 秒、1000 次/秒；需要更长实验时由实验调度器分段控制。

在 Ubuntu 的两个终端中，一个抓包、另一个发流量：

```bash
cd /home/ubuntu/ddos-lab
sudo ip netns exec d9-server timeout -s INT 15 tcpdump -i eth0 -U -s 0 -w results/sample.pcap
# timeout 到时退出码 124 属于预期。
.venv/bin/python pcap_features.py results/sample.pcap --csv results/sample.csv
tshark -r - -c 10 < results/sample.pcap
```

Ubuntu 26.04 的 TShark 安全配置限制直接读取 home 下的文件，示例通过标准输入读取，保持原安全配置。PCAP 也可用 `./lab collect` 取回后在 Wireshark 中打开。

特征只统计目的地址为 `10.99.0.30` 的 IPv4 入站包，每个自然秒统计 PPS、协议数量、平均帧长、源 IP 熵和 SYN/ACK 比。无 ACK 时比值留空；第一秒和最后一秒可能不是完整采样窗口，正式统计应处理边界。tcpdump 能看到防火墙丢弃前的包，因此这些特征描述到达流量，不等于业务成功流量。

## 接下来项目要做什么

1. 校准 `/work` 开销、正常流量和三个防御档位，让服务器承受可控压力。
2. 补齐每 5 秒的状态采样和奖励计算。服务器进程 CPU 要与流量生成端分开统计，不能用整个 VM 的 CPU 直接代替源站 CPU。
3. 用 `qtable.py` 接入状态与动作。状态为 PPS、服务器 CPU、正常探测成功率各三档，加当前防御档位，共 81 状态、3 动作。`results/qtable-untrained.npy` 是零初始化表。
4. 训练后冻结 Q 表，和校准过的固定策略、人工自适应规则做同条件对照；保留训练/测试流量划分、重复实验和完整原始记录。
5. 补齐自动黑名单、实验调度、统计图和最终报告。

2 vCPU / 3 GB 可做课程规模的功能与策略对照；发包、服务、抓包仍共享同一台机器。实验结论只覆盖这套有限资源环境。

## 重装与文件说明

在新的 Ubuntu ARM64 虚拟机中复制本目录，再执行 `bash bootstrap.sh`。安装脚本会禁用默认 Nginx、Redis、iperf3 服务，应在专用实验 VM 内使用。

| 文件 | 用途 |
|---|---|
| `lab` | Mac 端入口 |
| `labctl.py` | 网络、服务、档位、黑名单管理 |
| `services.py` | 后端 HTTP、本地 DNS、UDP 接收服务 |
| `traffic.py` | 有限流量生成 |
| `smoke.py` | 集成功能检查、生成 PCAP 和 JSON 报告 |
| `pcap_features.py` | PCAP 特征导出 |
| `qtable.py` | Q 表状态编号与更新基础代码 |
| `run/` | 运行日志和临时配置 |
| `results/` | 版本清单、抓包、特征和检查报告 |

配置依据：[Nginx 请求限速](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html)、[nftables 速率规则](https://wiki.nftables.org/wiki-nftables/index.php/Rate_limiting_matchings)、[Mininet 安装说明](https://mininet.org/download/)。
