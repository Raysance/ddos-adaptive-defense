# Nginx CDN 集成：边缘缓存、请求分发与源站隐藏

2026-12-30 归档补充。对应题目扩展功能“CDN 集成（配置 Nginx 反向代理实现请求分发与源 IP 隐藏）”。
所有节点仍在隔离的内部网络命名空间中，无默认路由，仅限本机实验。

## 拓扑

```
             d9-client 10.99.0.10（只访问边缘）
                    │
                    ▼
   d9-edge 10.99.0.50:80   Nginx：proxy_cache、X-Forwarded-For 覆盖、边缘黑名单
                    │  仅允许 edge → origin 的 TCP 80 / 8081-8083
                    ▼
   d9-server 10.99.0.30:80 Nginx：limit_req 三档限速、upstream 轮询
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
  10.99.0.30:8081  :8082      :8083   三个本地 HTTP 后端
```

- 原有 `labctl.py` 的 `up()` 路径保持不变（单节点 Nginx，供基础自检、黑名单取证与 live_guard 使用）。
- CDN 作为可选的叠加模式：在基础实验网络已启动后运行 `cdn.py up`。
- `d9-server` 上的 nftables 表 `inet d9_cdn_origin` 丢弃除边缘 `10.99.0.50` 之外任何来源访问 TCP 80 与 8081–8083 的流量（`origin_direct` 计数器记录这些丢弃），客户端无法直连或绕过 CDN 访问源站。
- `d9-edge` 上的 nftables 表 `inet d9_cdn` 提供边缘黑名单集合（60 秒超时），因为源站看到的 L3 源地址始终是边缘；`auto_block.py` 在边缘命名空间读取边缘访问日志（真实客户端 IP），达到阈值后写入该集合。

## 配置文件

| 文件 | 说明 |
|---|---|
| `ddos-lab/cdn/nginx-edge.conf` | 边缘 Nginx 模板：`proxy_cache_path`、`X-Cache-Status`、`X-CDN-Edge`、覆盖 `X-Forwarded-For`，上游 `d9_origin` 仅指向源站 80 |
| `ddos-lab/cdn/nginx-origin.conf` | 源站 Nginx 模板：`upstream d9_backends` 轮询三个后端、保留 `limit_req` 分区与 `active-limit.conf`、访问日志记录 `ip=$http_x_forwarded_for` 与 `peer=$remote_addr` |

`cdn.py up` 将模板渲染到 `run/cdn-edge.conf` 与 `run/nginx.conf`（先把原 `run/nginx.conf` 备份为 `run/cdn-origin-base.conf`），因此 `labctl.py profile` 切换档位仍对源站限速生效；`cdn.py down` 恢复原配置。

## 运行

Ubuntu 实验虚拟机内（需要 sudo，基础网络已 `labctl.py up`）：

```bash
cd ddos-lab
sudo .venv/bin/python cdn.py up          # 创建 d9-edge、启动 3 后端、切换源站配置
sudo .venv/bin/python cdn.py status      # 边缘健康 + 直连源站应失败
sudo .venv/bin/python cdn.py check       # 功能核验，写入 results/cdn-check-<UTC>/
sudo .venv/bin/python cdn.py block 10.99.0.10
sudo .venv/bin/python cdn.py unblock 10.99.0.10
sudo .venv/bin/python smoke.py --cdn     # 与 smoke.py 相同报告格式，写入 results/cdn-smoke-<UTC>/
sudo .venv/bin/python cdn.py down        # 删除 d9-edge，恢复源站 Nginx 配置
```

Mac 端入口：`./lab cdn-up`、`./lab cdn-status`、`./lab cdn-check`、`./lab cdn-block IP`、`./lab cdn-unblock IP`、`./lab cdn-down`。

注意顺序：**先 `cdn.py down`，再 `labctl.py down`**（基础 `down` 只删除自身拥有的命名空间）。

## 功能核验项（`cdn.py check` / `smoke.py --cdn`）

1. **边缘缓存**：同一新 URL 第一次为 `MISS`/`EXPIRED`，第二次 `X-Cache-Status: HIT`；响应头 `X-CDN-Edge` 为 `10.99.0.50`。
2. **请求分发**：6 次带 `Cache-Control: no-cache` 的请求，响应头 `X-Backend-Id` 出现至少 2 个不同后端端口；源站访问日志 `upstream` 字段同样出现多个后端。
3. **源 IP 隐藏**：客户端直连 `http://10.99.0.30/health` 超时，`origin_direct` 丢弃计数增加；源站访问日志所有新记录的 `peer` 均为边缘地址、`ip` 为真实客户端地址；客户端伪造的 `X-Forwarded-For` 被边缘覆盖，不进入源站日志。
4. **边缘黑名单及恢复**：`cdn.py block 10.99.0.10` 后经边缘访问超时且 `blacklisted` 计数增加，解封后恢复 200。
5. **抓包证据**：`edge.pcap`（客户端↔边缘）与 `origin.pcap`（边缘↔源站，可看到被防火墙丢弃的直连 SYN 但无响应）、`*-packets.txt`、日志副本与渲染后的配置文件；`report.json` 汇总全部检查。

证据目录已归档到 `submission/evidence/cdn/`（`cdn-check-20270102T100715Z/`、`cdn-smoke-20270102T100723Z/`），项目报告第 3 页已加入“Nginx CDN 集成”小节及核验表。

## 边界

- 缓存只针对 200 响应、有效期 10 秒；实验只验证 GET `/health`。
- 边缘节点只有一个命名空间，未模拟多地域 CDN；源站与边缘仍在同一台虚拟机的网桥上。
- 边缘不做 TLS、不做逐客户端限速；三档 `limit_req` 仍在源站按站点生效，边缘黑名单由 `auto_block` 以 1000 次/60 秒阈值触发。
- 上述数字与链路均为隔离实验环境，不代表公网 CDN 性能或防护效果。
