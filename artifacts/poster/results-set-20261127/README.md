# 四张 poster 数据图

1. **01-mlp-tradeoff**：三协议各自比较 MLP 与单速率规则。直接复制已确认的拆分版；两种方法均为阈值扫描前沿，不是新选部署门槛。UDP 极低误报区间例外保留。
2. **02-traffic-outcomes**：正常流量有完成、限流拒绝、容量失败三个结局；攻击工作量有被限流和通过限流器两个结局。三个协议分别展示，两组使用相同流量、MLP 风险、容量和额度。
3. **03-paired-scatter**：独立展示原散点图。横轴为不使用 Q（人工选档）的正常失败率，纵轴为使用 Q 的正常失败率，越低于对角线越好。原 54 个点、边缘直方图及坐标范围均未改变。
4. **04-q-policy**：固定上一档为适中，展示三个协议的选档区域。每个区域直接写出档位，并给出一个经数据核验、训练已访问的 HTTP 例子：风险 0.85、压力 0.75 时选择严格档，即 15 请求/秒。它解释机制，不单独证明收益。

## 口径

“不使用 Q”沿用原图的人工风险策略 `risk_prior`，不是没有防御，也不是 naive 共享总额度。两组共用同一个 MLP。正常、攻击分别归一化到每 1,000 次尝试/工作单位；不能把两类宽度作为实际流量配比。HTTP 攻击工作单位是请求，SYN 是包，UDP 是 IP 字节；没有把 UDP 字节冒充包数。两组是配对回放，不是两批独立用户。

HTTP 的 Q 策略提高正常成功率，同时攻击通过限流器的比例由 23.12% 增至 31.87%，图中保留这项代价。SYN 和 UDP 攻击通过比例分别约 7.05%→6.98%、22.72%→22.69%。通过限流器不等于攻击成功，也不等于被服务器完成处理。

所有结果来自已有 180 秒抓包后的队列回放，不是新增在线防火墙实验。54 个协议回合来自 36 个网络回合，每协议仅 6 个独立正常计划块。Q 的单调方向包含人工约束；热力图斜线表示训练未访问状态，另两种上一档见原完整九宫格。

## 文件与复现

每张图都有 PNG、PDF、SVG。`data/` 保存原始分子/分母、归一化数值、配对坐标和展示状态；`manifest.json` 保留来源哈希。未改流量、训练数据、模型或 Q 表。Sankey 使用原项目的 Plotly.js 同款 @plotly/d3-sankey 引擎；散点复用已确认的 Seaborn 图形。

从项目根目录运行（输出目录须不存在）：

```bash
npm ci --prefix ddos-lab/figure-renderer
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib uv run --python 3.13 --with numpy --with matplotlib --with seaborn --with cairosvg python ddos-lab/prepare_poster_results.py --output artifacts/poster/results-set-reproduce
```
