"""Write a factual report from frozen evaluation JSON; no model changes."""
import argparse
import json
from pathlib import Path


def percent(value):
    return f'{100 * value:.2f}%'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('final', type=Path)
    p.add_argument('--dataset', type=Path, required=True)
    a = p.parse_args()
    spec = json.loads((a.final / 'selection.json').read_text())
    audit = json.loads((a.dataset / 'audit.json').read_text())['summary']
    names = {'global_quota': 'naive共享额度', 'q_old': '旧Q', 'mlp_static': 'MLP固定限额',
             'untrained_prior': '未训练风险先验', 'q_new': '新Q'}
    lines = ['# Q 表迭代结果 · 2026-11-23', '',
             '生成器、MLP、服务器容量及额度数值保持冻结。新Q使用风险4档、队列4档、上一额度3档，'
             '每协议48×3原始Q值，并单独保存带约束的实际动作表。', '',
             '**下列是队列回放模拟成绩，不是实时防火墙成绩。**正常成功率指模型中已注册正常客户端事件在1秒内被处理的比例。'
             'HTTP按请求、SYN按包、UDP按入站IP字节计工作量。', '']
    results = {}
    for label, title in [('new_seed_test', '冻结后新种子测试（主结果）'), ('reused_test', '历史留出集复评')]:
        data = json.loads((a.final / label / 'summary.json').read_text())
        results[label] = data
        lines += [f'## {title}', '', '| 协议 | ' + ' | '.join(names.values()) + ' | 正常尝试数 |',
                  '|---|' + '---:|' * 6]
        for protocol, policies in data['summary'].items():
            lines.append('| ' + protocol.upper() + ' | ' + ' | '.join(percent(policies[n]['normal_success']) for n in names) +
                         f' | {policies["q_new"]["normal_attempts"]:,} |')
        lines += ['', f'![正常访问成功率](figures/{label}-success.png)', '']
    fresh = results['new_seed_test']
    lines += ['## 新流量上的失败来源', '',
              '| 协议 | 新Q正常成功 | 新Q限额拒绝正常 | 新Q容量不足 | 新Q限制攻击单位 |',
              '|---|---:|---:|---:|---:|']
    for protocol, policies in fresh['summary'].items():
        r = policies['q_new']
        lines.append('| ' + protocol.upper() + ' | ' + ' | '.join(percent(r[k]) for k in
                     ('normal_success', 'normal_limited', 'normal_capacity_failed', 'attack_limited')) + ' |')
    lines += ['', '前三列比例之和为100%。最后一列是限额丢弃的攻击请求/包/字节比例，不是MLP分类召回率。', '',
              '## 训练种子敏感性与状态覆盖', '',
              '主种子314159预先固定；另外两种子固定相同训练遍数，未根据测试重选。', '',
              '| 协议 | 主种子成功率 | 种子271828 | 种子161803 | 训练访问行数 | 测试落在未训练行的决策 |',
              '|---|---:|---:|---:|---:|---:|']
    for protocol, policies in fresh['summary'].items():
        pa = fresh['policy_audit'][protocol]
        lines.append('| ' + protocol.upper() + ' | ' + ' | '.join(percent(policies[n]['normal_success']) for n in
                     ('q_new', 'q_seed_271828', 'q_seed_161803')) +
                     f' | {pa["visited_training_states"]}/48 | {pa["decisions_in_unvisited_state"]}/{pa["test_decisions"]} |')
    lines += ['', '未训练/并列状态受预设风险规则和全表单调约束影响，不能将这些行称为充分学会。'
              '同风险/负载下的档位不反复切换是约束的保证，不是独立的学习效果证据。', '',
              '## 学习贡献应怎样解释', '']
    for protocol, policies in fresh['summary'].items():
        q = policies['q_new']['normal_success']
        lines.append(f'- {protocol.upper()}：相对naive {100*(q-policies["global_quota"]["normal_success"]):+.2f}个百分点；'
                     f'相对旧Q {100*(q-policies["q_old"]["normal_success"]):+.2f}；'
                     f'相对MLP固定 {100*(q-policies["mlp_static"]["normal_success"]):+.2f}；'
                     f'相对未训练先验 {100*(q-policies["untrained_prior"]["normal_success"]):+.2f}。')
    lines += ['', 'naive和新Q同时改变了按IP分配能力和控制方法，不能把全部差值归给Q-learning。'
              '强对照和未训练先验必须一起看；若新Q未超过它们，就不宣称学习有额外优势。', '',
              '## 表格及训练过程', '', '![实际动作表](figures/action-tables.png)', '',
              '风险升高、队列升高不放宽；上一档更严格不会导致下一档反而更宽松；每次最多变一档。'
              '`qtable.npy`是未改写的原始学习值，`policy.npy`是部署动作，CSV同时提供两者。'
              '约束提取算法通过独立整数规划检验，不能跳过它直接逐行argmax。', '',
              '![验证历史](figures/validation-history.png)', '',
              'HTTP/SYN取第5遍，UDP取第80遍。训练并非越久越好；HTTP验证结果未超过未训练先验，'
              '仍独立报告其真实训练表。v2与v3的失败/不稳定尝试分别归档，没有删去。', '',
              '## 数据质量与局限', '',
              f'新数据全部{audit["episodes"]}回合一次采集，每回合16秒，共{audit["window_samples"]:,}个重叠特征窗口；'
              f'抓包内核丢包{audit["capture_drops"]}。'
              f'攻击端跳过{audit["attack_deadline_misses"]:,}个计划事件，正常端跳过{audit["normal_deadline_misses"]:,}个；'
              '这些生成端偏差保留在audit和原始日志中，结果使用实际到达量。', '',
              '每协议新测试12回合，但三个难度复用正常计划，只有4个独立场景/重复块。'
              '逐块配对差值记录在summary.json，不把请求数或重叠窗口数当独立实验量。'
              '新测试是同一合成生成器的新种子，不证明对真实互联网的泛化。', '',
              '每回合先形成5秒特征，空队列开始回放11秒；观察分数来自未防御的冻结流量，'
              '尚无动作引起的TCP重传/HTTP反压，协议间没有共享CPU或半连接队列。'
              '真实探测反馈要等待完成/超时，当前模型按到达批次确定结果。', '',
              '## 文件与复现', '',
              '- `http/`、`syn/`、`udp/`：最终原始Q值、部署动作表、训练访问次数与可读CSV。',
              '- `selection.json`：验证选择、容量、种子、权重及代码哈希；采集前已冻结。',
              '- `seed-*`：固定检查点的训练种子敏感性表。',
              '- `new_seed_test/`、`reused_test/`：完整逐秒动作、逐回合统计、摘要和配对块差值。',
              '- `figures/`：完整坐标的PNG/PDF图。',
              '- 新抓包与缓存：`artifacts/datasets/q-holdout-20261123/`。',
              '- 方法与运行命令：`docs/q-final-20261123.md`。', '']
    (a.final / 'report.md').write_text('\n'.join(lines))
    (a.final / 'README.md').write_text('# 最终 Q 表与评估\n\n详细结果见 [report.md](report.md)。使用各协议的 `policy.npy` 查动作，'
                                     '`qtable.npy` 保存原始学习值；不要绕过约束逐行argmax。\n\n'
                                     '结果为显式队列模拟，非在线防火墙。MLP和生成器未改，失败迭代与强对照均保留。\n')


if __name__ == '__main__':
    main()
