# 实验代码

| 工作 | 负责的文件 |
| --- | --- |
| Ubuntu 基础环境 | 根目录 `lab`、`labctl.py`、`profiles.json`。环境自检仍用 `traffic.py` 和 `qtable.py`。 |
| 数据与特征 | 根目录保留两套环境的原始文件路径。`d9m-*` 是独立采集环境。[数据索引](../artifacts/datasets/) |
| 风险识别 | [mlp/train_mlp.py](mlp/train_mlp.py) 按协议训练。主模型用三档混合训练集 `mixed_full`。[TabM](tabm_trial/) 只用于对照。 |
| 限额决策 | [训练](qlearning/train_q_v4.py) → [导出](qlearning/finalize_q_v4.py)。V4 复用 `q_policy_v2.py` 的状态定义与训练逻辑。最终动作表是每个协议的 `policy.npy`。 |
| 离线评估 | [evaluate_q_long.py](evaluation/evaluate_q_long.py) 对应海报的 180 秒回合。`evaluate_q_duration.py` 负责 32 秒对照。 |
| 无监督异常检测 | [anomaly/](anomaly/)（K-Means 与 AutoEncoder，无标签拟合）。说明见 [方法](../docs/anomaly-detection.md)。 |
| Nginx CDN 集成 | [cdn.py](cdn.py)、[cdn/](cdn/)（边缘缓存、后端分发、源站隐藏）。说明见 [方法](../docs/cdn-integration.md)。 |

## 离线复现

在仓库根目录开始。使用 Python 3.11–3.13，无需 Ubuntu 或网络流量。输出目录须为新目录。

```bash
cd ddos-lab
python -m pip install -r requirements-mlp.txt
python -m evaluation.evaluate_q_long \
  --cache ../artifacts/datasets/q-holdout180-20261126/replay-inputs.json.gz \
  --dataset ../artifacts/datasets/q-holdout180-20261126 \
  --q ../artifacts/qlearning/q-final-20261123 \
  --output results/replay-180
```

[原始报告](../artifacts/qlearning/q180-20261126/evaluation/report.md)中，人工分档是 `risk_prior`，Q 表是 `q_frozen`。两者共用冻结的 MLP，各自维护限额和队列。训练输入沿用了 `q-replay-v1` 的缓存，最终模型是 [q-final](../artifacts/qlearning/q-final-20261123/)。

需要重训时，在本目录运行 `python -m mlp.train_mlp ../artifacts/datasets/mlp-v4-20261121 --output results/mlp-new`。[Q 表训练](../docs/q-final-20261123.md#复现)单独执行。[Windows 入口](windows/)使用同一套离线代码。

### 无监督异常检测

与 MLP 使用同一份归档特征，拟合阶段不读取标签：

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

2027-01-02 的正式运行结果、模型权重与报告已归档到 [artifacts/anomaly/anomaly-v1-20270102](../artifacts/anomaly/anomaly-v1-20270102/README.md)。

### Nginx CDN 集成（可选叠加模式）

在基础实验网络已启动（`./lab up`）后，从 Ubuntu 内以 sudo 运行：

```bash
cd /home/ubuntu/ddos-lab
sudo .venv/bin/python cdn.py up        # 创建 d9-edge，启动三个后端并切换源站 Nginx 配置
sudo .venv/bin/python cdn.py check     # 缓存、分发、源站隐藏、边缘黑名单核验
sudo .venv/bin/python cdn.py down      # 恢复基础模式（先于 labctl.py down 执行）
```

Mac 端对应 `./lab cdn-up`、`./lab cdn-status`、`./lab cdn-check`、`./lab cdn-down`。基础模式（不启用 CDN）的 `smoke.py` 流程与之前一致；CDN 模式下运行 `sudo .venv/bin/python smoke.py --cdn`。细节见 [CDN 说明](../docs/cdn-integration.md)。

## 从 Mac 使用

```bash
cd ddos-lab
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

Nginx 在这里负责 HTTP 请求级限速。基础模式没有缓存；CDN 叠加模式（`cdn.py up`，见下文）增加边缘缓存、多后端分发和源站隐藏。

```bash
# 在 Mac 临时封禁/解封实验 IP，默认封禁 60 秒
./lab block 10.99.0.20
./lab unblock 10.99.0.20
```

`auto_block.py` 读取 Nginx 新增的访问日志，按源 IP 维护 60 秒滑动窗口。累计 1,000 次时将实验网内的地址加入 nftables 黑名单，60 秒后自动移除。服务重启时跳过已有日志。可用 [三阶段记录](../submission/evidence/blacklist/run.txt) 对照封禁前、封禁中和到期恢复的状态。自检临时把触发值设为 3，默认配置保持不变。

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
| `anomaly/` | 无监督异常检测（K-Means、AutoEncoder）训练、评估与报告 |
| `cdn.py`、`cdn/` | CDN 叠加模式：边缘 Nginx 模板、源站 Nginx 模板、启停与核验 |
| `auto_block.py` | 访问日志滑动窗口监控；默认源站模式，CDN 模式在边缘命名空间运行 |
| `run/` | 运行日志和临时配置 |
| `results/` | 版本清单、抓包、特征和检查报告 |

配置依据：[Nginx 请求限速](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html)、[nftables 速率规则](https://wiki.nftables.org/wiki-nftables/index.php/Rate_limiting_matchings)、[Mininet 安装说明](https://mininet.org/download/)。
