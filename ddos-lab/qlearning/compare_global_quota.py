"""Evaluate a shared-quota baseline against frozen policies; no training or tuning."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from qlearning.global_quota import global_episode
from qlearning.train_q_replay import evaluate, pooled


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='Archived q-replay-v1 run')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source, output = args.run, args.output
    output.mkdir(parents=True, exist_ok=False)
    original = json.loads((source / 'run-spec.json').read_text())
    cache = source / 'replay-inputs.json.gz'
    assert sha(cache) == original['cache_sha256']
    with gzip.open(cache, 'rt') as stream:
        data = json.load(stream)
    old_summary = json.loads((source / 'summary.json').read_text())
    with gzip.open(source / 'test-results.json.gz', 'rt') as stream:
        old_results = json.load(stream)
    before = {str(p.relative_to(source)): sha(p) for p in source.rglob('*') if p.is_file()}
    spec = {
        'version': 'global-quota-v1', 'scope': 'queue replay only; no live network deployment',
        'training': False, 'baseline': 'one shared 1s admitted-units window per protocol',
        'quota_rule': 'floor(original server capacity); no validation/test tuning',
        'MLP_in_baseline': False, 'per_IP_quota_in_baseline': False,
        'overflow': 'reject the next event if it exceeds remaining shared quota; all IPs compete equally',
        'source_run': source.name, 'source_cache_sha256': sha(cache),
        'source_weights_sha256': {p: sha(source / p / 'qtable.npy') for p in ('http', 'syn', 'udp')},
        'capacities_and_quotas': {p: {'server_capacity': c['capacity'],
                                     'shared_quota': math.floor(c['capacity']), 'unit': c['unit']}
                                 for p, c in data['calibration'].items()},
        'comparison': ['global_quota', 'mlp_static', 'q'],
        'interpretation': 'Global vs Q changes both allocation granularity and controller. '
                          'Keep MLP fixed per-IP response to isolate the value of Q learning.',
        'data_use': 'Post-hoc baseline added after viewing v1 results; existing test set reused, not fresh validation.',
        'code_sha256': {n: sha(Path(__file__).with_name(n)) for n in
                       ('global_quota.py', 'compare_global_quota.py', 'q_replay.py', 'train_q_replay.py')},
    }
    (output / 'run-spec.json').write_text(json.dumps(spec, indent=2))
    summaries, detailed = {}, []
    for protocol in ('http', 'syn', 'udp'):
        episodes = [e for e in data['episodes'] if e['protocol'] == protocol and e['split'] == 'test']
        config = data['calibration'][protocol]
        q = np.load(source / protocol / 'qtable.npy', allow_pickle=False)
        results = []
        for e in episodes:
            metrics, trace = global_episode(e, config, record=True)
            assert metrics['probe_attempts'] == (metrics['probe_successes'] + metrics['normal_limited']
                                                  + metrics['normal_capacity_failed'])
            results.append({k: e[k] for k in ('episode', 'split', 'protocol', 'difficulty')} |
                           {'policy': 'global_quota', **metrics, 'trace': trace})
        summaries[protocol] = {'global_quota': pooled(results)}
        detailed.extend(results)
        for policy in ('mlp_static', 'q'):
            results = evaluate(episodes, config, policy, q, record=True)
            expected = [r for r in old_results if r['protocol'] == protocol and r['policy'] == policy]
            assert results == expected, 'Frozen policy behavior changed'
            summary = pooled(results)
            assert summary == old_summary[protocol]['policy_results'][policy]
            summaries[protocol][policy] = summary
            detailed.extend(results)
    assert before == {str(p.relative_to(source)): sha(p) for p in source.rglob('*') if p.is_file()}
    (output / 'summary.json').write_text(json.dumps(summaries, indent=2))
    with gzip.open(output / 'test-results.json.gz', 'wt') as stream:
        json.dump(detailed, stream, separators=(',', ':'))
    (output / 'verification.json').write_text(json.dumps({
        'original_run_files_unchanged': len(before), 'training_performed': False,
        'original_mlp_and_q_test_replays_match_exactly': True,
        'normal_success_plus_limit_failure_plus_capacity_failure_equal_attempts': True,
        'shared_quota_test_episodes': 18}, indent=2))
    lines = ['# 每协议共享总限额：基础对照', '',
             '本次仅增加并评估基础对照，未修改或重训 MLP/Q。结果仍为队列回放模拟。', '',
             'HTTP 所有 IP 共用最近1秒98个请求额度；SYN 共用60个包；UDP 共用22,715字节。'
             '额度由原模拟处理容量向下取整得到，容量分别仍为98.75、60、22,715单位/秒。'
             '超额事件拒绝，换 IP 不获得新额度，已放行事件满1秒后释放额度，没有整秒清零。', '',
             '| 协议 | 策略 | 正常成功 | 正常被限流 | 正常容量失败 | 攻击单位被限流 |',
             '|---|---|---:|---:|---:|---:|']
    names = {'global_quota': '协议共享总限额', 'mlp_static': 'MLP固定每IP限额（补充）', 'q': '原Q每IP限额（未重训）'}
    for protocol, policies in summaries.items():
        for name, r in policies.items():
            lines.append(f'| {protocol.upper()} | {names[name]} | ' + ' | '.join(
                f'{100*r[key]:.2f}%' for key in ('normal_success', 'normal_limited_rate',
                                                 'normal_capacity_failure_rate', 'attack_units_limited')) + ' |')
    lines += ['', '共享额度基线不使用风险分数，不按 IP 单独分配额度，也不访问正常客户端身份来放行。'
              '正常客户端标识仅供统计反馈和结果评估。', '',
              '共享总限额与Q每IP限额同时改变了分配粒度和控制方法，差值不能单独归因于强化学习。'
              '原MLP固定每IP限额仍作补充对照，原Q三协议均未超过该对照的正常成功率。', '',
              '这是查看首轮结果后新增的补充实验，使用原测试回合；阈值未根据测试表现调节。'
              '短回合、冻结未防御风险观测、各协议独立容量等限制沿用原实验。']
    (output / 'report.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps(summaries, indent=2))


if __name__ == '__main__':
    main()
