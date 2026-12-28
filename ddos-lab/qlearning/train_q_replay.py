"""First Q-table experiment: fixed traces + frozen MLPs + an explicit queue model."""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')
import numpy as np

from qlearning.q_replay_data import build_cache, digest
from qlearning.q_replay import episode_run, ACTION_NAMES, RISK_EDGES, LOAD_EDGES, SUCCESS_EDGES


def evaluate(episodes, config, policy, q=None, *, record=False):
    output = []
    for episode in episodes:
        metrics, trace = episode_run(episode, config, policy, q, record=record)
        output.append({k: episode[k] for k in ('episode', 'split', 'protocol', 'difficulty')} |
                      {'policy': policy, **metrics, **({'trace': trace} if record else {})})
    return output


def mean_score(results):
    return float(np.mean([r['mean_reward'] for r in results]))


def pooled(results):
    attempts = sum(r['probe_attempts'] for r in results)
    attack_units = sum(r['attack_units'] for r in results)
    return {'episodes': len(results), 'probe_attempts': attempts,
            'normal_success': sum(r['probe_successes'] for r in results) / max(1, attempts),
            'normal_limited_rate': sum(r['normal_limited'] for r in results) / max(1, attempts),
            'normal_capacity_failure_rate': sum(r['normal_capacity_failed'] for r in results) / max(1, attempts),
            'attack_units_limited': 1 - sum(r['attack_admitted_units'] for r in results) / max(1, attack_units),
            'mean_reward': mean_score(results),
            'mean_queue_pressure': float(np.mean([r['mean_queue_pressure'] for r in results]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--passes', type=int, default=100)
    parser.add_argument('--seed', type=int, default=314159)
    args = parser.parse_args()
    if args.passes < 1:
        parser.error('--passes must be positive')
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    cache = args.cache or output / 'replay-inputs.json.gz'
    if cache.exists():
        with gzip.open(cache, 'rt') as stream:
            data = json.load(stream)
        assert data['source_hashes']['features.csv'] == digest(args.dataset / 'features.csv')
        for protocol in ('http', 'syn', 'udp'):
            assert data['source_hashes'][f'{protocol}/model.joblib'] == digest(
                args.models / f'{protocol}-train-mixed_full/model.joblib')
    else:
        data = build_cache(args.dataset, args.models, cache)
    specification = {
        'version': 'q-replay-v1', 'status': 'simulation only; not deployed or live-validated',
        'source_hashes': data['source_hashes'], 'cache_sha256': digest(cache),
        'seed': args.seed, 'passes': args.passes, 'alpha': .1, 'gamma': .9,
        'epsilon': 'linear 1.0 -> 0.05 across training passes', 'states': 81, 'actions': 3,
        'state': ['MLP risk', 'queued service time / 1s', 'normal probe success', 'previous action'],
        'state_bin_edges': [list(RISK_EDGES), list(LOAD_EDGES), list(SUCCESS_EDGES), None],
        'actions': list(ACTION_NAMES), 'calibration': data['calibration'],
        'reward': '2 * post_action_probe_success - post_action_queue_pressure - 0.02 * action_change',
        'reward_does_not_read': ['attack labels', 'attack plan', 'IP role', 'future arrival rates'],
        'probe_feedback': 'Aggregate outcomes of instrumented normal clients; identical admission rules',
        'calibration_source': 'normal training only; capacity = 1.25 * total normal per-second P95',
        'limiter': 'exact trailing 1s admitted-units window per IP; no reset on action changes',
        'capacity_model': 'FCFS single server, service time = units / capacity; 1s completion deadline',
        'limits': '2x / 1x / 0.5x per-IP normal training P95',
        'MLP': 'frozen mixed_full models; pre-action baseline features only',
        'time': '5s observed warm-up; decisions at t=5..15; next second arrivals are unseen at decision',
        'selection': 'highest validation mean reward every 5 passes; never test for selection',
        'shared_updates': 'simultaneous decisions, mean TD target per state/action cell, alpha=0.1',
        'unvisited_fallback': 'risk bin -> loose/medium/strict; unknown IP uses medium until observed',
        'limitations': [
            'Risk observations come from undefended captures, not counterfactual defended traffic.',
            'HTTP backpressure, TCP retries and SYN half-open slots are not simulated.',
            'Protocols have separate capacity models, including portions taken from mixed captures.',
            'Instrumented clients stand in for canaries; no claim of knowing real users on the Internet.',
            'One training seed; repeated passes do not create new independent traffic episodes.',
            'Shared global reward has imperfect per-IP credit assignment; no optimality guarantee.',
            'State includes only a coarse history; the environment need not be Markov.'],
        'code_sha256': {name: digest(Path(__file__).with_name(name)) for name in
                        ('q_replay_data.py', 'q_replay.py', 'train_q_replay.py')},
    }
    (output / 'run-spec.json').write_text(json.dumps(specification, indent=2))
    all_test, summaries, histories = [], {}, {}
    for number, protocol in enumerate(('http', 'syn', 'udp')):
        episodes = [e for e in data['episodes'] if e['protocol'] == protocol]
        splits = {s: [e for e in episodes if e['split'] == s] for s in ('train', 'validation', 'test')}
        ids = {s: {e['episode'] for e in values} for s, values in splits.items()}
        assert all(ids.values()) and not (ids['train'] & ids['validation'] or
                                         ids['train'] & ids['test'] or ids['validation'] & ids['test'])
        config = data['calibration'][protocol]
        q = np.zeros((81, 3), dtype=float)
        visits = np.zeros((81, 3), dtype=int)
        rng = np.random.default_rng(args.seed + number)
        best_q, best_visits, best_pass, best_score = q.copy(), visits.copy(), 0, -float('inf')
        history = []
        for iteration in range(1, args.passes + 1):
            epsilon = 1 - .95 * (iteration - 1) / max(1, args.passes - 1)
            training = []
            for index in rng.permutation(len(splits['train'])):
                metrics, _ = episode_run(splits['train'][index], config, 'q', q, rng=rng,
                                         epsilon=epsilon, learn=True, visits=visits)
                training.append(metrics)
            row = {'pass': iteration, 'epsilon': epsilon, 'training_reward': mean_score(training),
                   'visited_states': int((visits.sum(axis=1) > 0).sum())}
            if iteration % 5 == 0 or iteration == args.passes:
                validation = evaluate(splits['validation'], config, 'q', q)
                score = mean_score(validation)
                row['validation_reward'] = score
                if score > best_score:
                    best_score, best_pass, best_q, best_visits = score, iteration, q.copy(), visits.copy()
                print(f'{protocol} pass {iteration}/{args.passes}: validation reward={score:.4f}, '
                      f'states={row["visited_states"]}/81', flush=True)
            history.append(row)
        folder = output / protocol
        folder.mkdir()
        np.save(folder / 'qtable.npy', best_q)
        np.save(folder / 'visits.npy', best_visits)
        np.save(folder / 'qtable-final.npy', q)
        (folder / 'training-history.json').write_text(json.dumps(history, indent=2))
        with (folder / 'qtable.csv').open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['risk_bin', 'queue_bin', 'success_bin', 'previous_action',
                             'q_loose', 'q_medium', 'q_strict', 'visits_loose', 'visits_medium', 'visits_strict'])
            for state in range(81):
                digits = [state // 27, state // 9 % 3, state // 3 % 3, state % 3]
                writer.writerow(digits + best_q[state].tolist() + best_visits[state].tolist())
        policy_results = {}
        for policy in ('unlimited', 'loose', 'medium', 'strict', 'mlp_static', 'q'):
            results = evaluate(splits['test'], config, policy, best_q, record=policy in ('q', 'mlp_static'))
            all_test.extend(results)
            policy_results[policy] = pooled(results)
        # Chosen on validation, not the test winner among the three fixed actions.
        best_fixed = max(ACTION_NAMES, key=lambda name: mean_score(evaluate(splits['validation'], config, name)))
        summaries[protocol] = {'selected_pass': best_pass, 'validation_reward': best_score,
                               'best_fixed_on_validation': best_fixed,
                               'training_episodes': len(splits['train']),
                               'validation_episodes': len(splits['validation']),
                               'test_episodes': len(splits['test']),
                               'visited_states': int((best_visits.sum(axis=1) > 0).sum()),
                               'visited_cells': int((best_visits > 0).sum()),
                               'policy_results': policy_results}
        histories[protocol] = history
    (output / 'summary.json').write_text(json.dumps(summaries, indent=2))
    with gzip.open(output / 'test-results.json.gz', 'wt') as stream:
        json.dump(all_test, stream, separators=(',', ':'))
    table = ['# Q-learning 首轮回放训练', '',
             '**仅为固定实测到达流量上的队列模拟，不是虚拟机在线防御结果。**', '',
             '生成器、PCAP、MLP 权重均固定。每协议一张 81×3 表，独立训练与验证选轮数。', '',
             '| 协议 | 策略 | 正常成功 | 正常被限流 | 正常容量失败 | 攻击单位被限流 |',
             '|---|---|---:|---:|---:|---:|']
    for protocol, values in summaries.items():
        for name, result in values['policy_results'].items():
            table.append(f'| {protocol.upper()} | {name} | ' + ' | '.join(
                f'{100 * result[k]:.2f}%' for k in ('normal_success', 'normal_limited_rate',
                  'normal_capacity_failure_rate', 'attack_units_limited')) + ' |')
    table += ['', '正常成功 + 正常被限流 + 正常容量失败 = 100%。攻击限流以请求/SYN数或 UDP IP字节计，'
              '不是 MLP 分类识别率。奖励不读取攻击标签；攻击字段仅用于事后评估。', '',
              '每协议实际训练/验证/测试回合为 18/6/6，训练回放100遍不等于新增1800个独立回合。'
              '三个难度共用同一张协议表。主模型为冻结的 mixed_full。', '',
              '限制和参数见 `run-spec.json`；真实 TCP/HTTP 反馈、跨协议竞争及在线 canary 仍待接入。'
              '不由本次模拟声称 Q-learning 优于真实防御系统。', '',
              f'运行耗时 {time.monotonic() - started:.1f} 秒（含本次缓存生成）。']
    (output / 'report.md').write_text('\n'.join(table) + '\n')
    (output / 'completion.json').write_text(json.dumps({'wall_seconds': time.monotonic() - started,
                                                       'tables': 3, 'source_weights_changed': False}, indent=2))
    print(json.dumps(summaries, indent=2), flush=True)


if __name__ == '__main__':
    main()
