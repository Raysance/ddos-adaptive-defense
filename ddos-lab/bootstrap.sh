#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
sudo env DEBIAN_FRONTEND=noninteractive apt-get update
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  python3-venv python3-numpy python3-scipy python3-pandas python3-matplotlib \
  python3-sklearn python3-scapy python3-requests python3-psutil python3-pytest \
  iproute2 iptables nftables tcpdump tshark hping3 iperf3 mininet \
  openvswitch-switch nginx redis-server curl jq git
# 本项目通过独立配置启动服务，不需要 VM 默认 Web/Redis/iperf 服务。
sudo systemctl disable --now nginx redis-server iperf3
python3 -m venv --system-site-packages .venv
mkdir -p results
dpkg-query -W > results/apt-versions.tsv
.venv/bin/python -m pip freeze --all > results/python-versions.txt
.venv/bin/python qtable.py
echo '依赖已就绪。启动: sudo .venv/bin/python labctl.py up'
