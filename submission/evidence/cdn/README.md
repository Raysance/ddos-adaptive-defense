# Nginx CDN 集成证据

2027-01-02 在隔离的 d9-* 网络命名空间内实测（Ubuntu 22.04 / nginx 1.18.0）。
运行顺序：`labctl.py up` → `cdn.py up` → `cdn.py check` → `smoke.py --cdn` → `cdn.py down` → `labctl.py down`。
两个目录内容一致，分别由 `cdn.py check` 与 `smoke.py --cdn` 生成：

- `cdn-check-20270102T100715Z/`
- `cdn-smoke-20270102T100723Z/`

## 拓扑

- 客户端 d9-client 10.99.0.10 只访问边缘 d9-edge 10.99.0.50:80
- 边缘 Nginx：`proxy_cache` 缓存、覆盖 `X-Forwarded-For`、边缘黑名单 nftables 集合
- 源站 d9-server 10.99.0.30:80：nftables 仅允许边缘访问 TCP 80 与 8081–8083，其余丢弃并计数
  （`inet d9_cdn_origin origin_direct`）；Nginx 将请求轮询分发到 10.99.0.30:8081–8083 三个后端

## 检查结果（两个目录的 report.json 均 passed=true）

| 检查 | 结果 |
| --- | --- |
| CDN 边缘缓存 | 同一 URL 首访 `X-Cache-Status: MISS`，二访 `HIT`；`X-CDN-Edge: 10.99.0.50` |
| 请求分发到多个后端 | 6 次绕过缓存的请求 `X-Backend-Id` 依次为 `8082, 8083, 8081, 8082, 8083, 8081`；源站日志 `upstream` 覆盖三个端口 |
| 源 IP 隐藏与转发来源校验 | 客户端直连源站 curl 超时（exit 28），`origin_direct` 丢弃计数 +1；源站日志新记录 `peer` 均为 `10.99.0.50`、`ip` 均为 `10.99.0.10`；伪造 `X-Forwarded-For: 203.0.113.9` 被边缘覆盖，未进入源站日志 |
| 边缘黑名单及恢复 | `cdn.py block 10.99.0.10` 后经边缘访问超时（exit 28）且 `blacklisted` 计数增加；解封后恢复 200 |
| 抓包证据 | `edge.pcap`（客户端↔边缘）、`origin.pcap`（边缘↔源站，含被 nftables 丢弃的直连 SYN，无响应） |

## 目录文件

- `report.json`：全部检查项与原始细节
- `nginx-edge.conf`、`nginx-origin.conf`、`profiles.json`：当次渲染/生效的配置副本
- `edge-access.jsonl`、`origin-access.jsonl`：边缘与源站访问日志（含 cache、backend、upstream、peer）
- `edge.pcap`、`origin.pcap`、`edge-packets.txt`、`origin-packets.txt`、`*tcpdump.log`：抓包及文本摘要

范围：仅验证 CDN 功能（缓存、分发、隐藏、黑名单）；单边缘节点、实验内网，不代表公网 CDN 性能。
