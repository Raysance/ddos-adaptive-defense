# 环境检查归档

检查时间：2026-11-12 01:33（Asia/Shanghai）；原报告使用 UTC 时间 `20261111T173327Z`。

这是历史检查记录，2026-11-18 整理入库，未重新运行压测。10 项检查均通过，具体见 [report.json](report.json)。

- 验证内容：隔离网络、内部连通性、HTTP GET/POST、黑名单及恢复、协议过滤、SYN 与本地 UDP 反射、三档切换与 HTTP 限速、抓包与特征、Python/Q 表基础、VM 主网络未变。
- `traffic.pcap` 为内部检查期间的抓包，`features.csv` 和 `features.json` 为服务器入站特征；`syn.json`、`udp.json` 是有限流量生成记录。
- `apt-versions.tsv` 和 `python-versions.txt` 为环境搭建时导出的依赖清单。
- `tcpdump.log` 为本次抓包统计。

记录只证明环境和基础功能可用。MLP 尚未实现，Q 表尚未训练，防御阈值尚未校准；这些结果不能作为算法性能对照。报告里的 `/home/ubuntu/ddos-lab/results/` 是检查时的虚拟机路径。
