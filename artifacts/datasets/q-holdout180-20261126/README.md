# 180秒持续运行测试数据

36个完整回合，全部为冻结模型后的测试数据，无训练或模型选择。四场景×三难度×三个重复；每协议18回合、6个独立正常场景/重复块。

计划、入口日志、特征、PCAP gzip、资源采样和发送跳过均保留。具体质量见audit.json，原PCAP哈希见pcap-uncompressed-sha256.json。source-snapshot/只放宽时长及累计事件数上限并隔离namespace，每秒速率等分布未改。

事前方案见docs/q-long180-plan.md；结果见artifacts/qlearning/q180-20261126/evaluation/report.md。
