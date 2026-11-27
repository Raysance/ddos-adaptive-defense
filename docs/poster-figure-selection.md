# Poster 数据图选用记录

更新于 2026-11-27。这里的 figure 指数据表现图，主流程图单独保留，不计入数量。

| 编号 | 当前选用 | 用途 |
|---|---|---|
| 1 | [MLP 按协议分开的前沿](../artifacts/mlp/mlp-frontiers-separated-20261127/mlp-frontiers-separated.pdf) | HTTP/SYN/UDP 各一个独立面板，每个仅比较 MLP 与单速率规则两条线；不混画六曲线，不放混淆计数 Sankey |
| 2 | [Q 请求流向与配对比较](../artifacts/qlearning/q-flows-20261127/q-flow-comparison.pdf) | 保持已认可版本，展示正常服务结果和逐回合配对变化 |
| 3 | [简化 Q 策略区域图](../artifacts/qlearning/q-policy-simple-20261127/q-policy-simple.pdf) | 将九张带数字的矩阵改为三个颜色区域面板，均固定上一档为适中 |

原第 4 张 180 秒时序图不再列入主图，保留为备查数据，不删除原始结果。完整 Q 九宫格同样保留备查。

用户看过六曲线版本后要求三协议分开，当前第 1 张已统一为绿色实线 MLP、紫色虚线规则，去掉星形/圆点操作点标记以降低理解成本；原操作门槛与数据未改。三个协议还分别提供独立 PNG/PDF/SVG。旧六曲线版仍保存。

第 3 张只改变展示方式。每个协议精确显示 48 个状态中的 16 个，没有跨上一档取平均，没有合并风险/压力分箱。斜线表示训练未访问的状态，颜色表示部署策略输出，显式单调性约束仍需在图注说明。只展示中档切片，不能据此声称上一档状态不重要。

第 1 张保留原始坐标、全部曲线和交叉。MLP 对照是三个指定的单速率规则，不能写成对所有固定策略都占优；UDP 在约 0.75% 以下误报预算时规则占优。图注可写“在多数误报预算下取得更好的检测权衡”，同时保留例外说明。

复现本次展示变更，不重训或生成流量。输出目录须使用新名字：

```bash
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib uv run --python 3.13 --with numpy --with matplotlib --with seaborn --with cairosvg python ddos-lab/simplify_poster_figures.py --mlp-output artifacts/mlp/mlp-frontier-reproduce --q-output artifacts/qlearning/q-policy-simple-reproduce
```

SVG/PDF 用于排版；PNG 用于预览。两个新目录均有来源哈希、图注/说明及脚本副本，Q 目录另有逐状态 CSV。
