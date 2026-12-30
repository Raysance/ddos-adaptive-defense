# 项目报告与实验结果

[项目报告](docs/项目报告.pdf) 的第 2 页记录隔离网络中的基础防御，第 3 至 4 页说明 MLP 与 Q 表，第 5 至 7 页给出对照实验，最后一页为操作手册。

| 记录 | 文件 |
| --- | --- |
| 黑名单触发与到期 | [抓包和终端日志](evidence/blacklist/) |
| 混合流量的选档与规则读回 | [逐秒记录](evidence/mixed-link.txt) |
| 分类与限流结果 | [窗口分类](results/mlp.csv)、[策略汇总](results/policies.csv)、[逐回合计数](results/episodes.csv) |
| 资源测量和复训 | [进程开销](evidence/process.jsonl)、[权重核对](evidence/retrained.json) |

在仓库根目录执行下列命令，使用 Python 3.11 以上版本并安装 NumPy。输出文件必须是新路径。

~~~sh
python3 -B submission/build.py --output output/submission/course.zip
~~~

使用仓库内的报告默认生成公开版。可以用 --report 指定另一份已编译的 PDF。若需重编报告，进入 submission/paper 目录运行两次 xelatex main.tex。图来自仓库内的海报矢量文件。
