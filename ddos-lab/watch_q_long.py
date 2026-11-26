"""Local completion watcher for the authorized 180-second run; never tunes models."""
import json
from pathlib import Path
import subprocess
import time
from watch_q_duration import copy_directory, compress_captures, checksum, sha, run

ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / 'ddos-lab/results/q180-background-20261126'
REMOTE = '/home/ubuntu/ddos-lab/results'


def state(value):
    STATUS.mkdir(parents=True, exist_ok=True)
    (STATUS / 'status.txt').write_text(value + '\n')
    print(value, flush=True)


def main():
    probe = (f'if test -f {REMOTE}/q180-background-20261126/COMPLETE; then echo COMPLETE; '
             f'elif test -f {REMOTE}/q180-background-20261126/FAILED; then echo FAILED; '
             'elif ! systemctl is-active --quiet ddos180-finish-20261126; then echo FAILED; '
             f'else cat {REMOTE}/q180-background-20261126/stage.txt; fi')
    previous = None
    while True:
        try:
            current = run(['multipass', 'exec', 'ubuntu', '--', 'bash', '-c', probe], timeout=30).stdout.strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            time.sleep(15); continue
        if current != previous: state(current); previous = current
        if current == 'COMPLETE': break
        if current == 'FAILED': raise RuntimeError('Long-run pipeline failed; all partial evidence preserved in VM')
        time.sleep(15)
    state('archiving_completed_long_test')
    dataset = ROOT / 'artifacts/datasets/q-holdout180-20261126'
    q = ROOT / 'artifacts/qlearning/q180-20261126'
    copy_directory(REMOTE + '/q-holdout180-20261126', dataset)
    copy_directory(REMOTE + '/q180-evaluation-20261126', q / 'evaluation')
    copy_directory(REMOTE + '/q180-background-20261126', q / 'background-logs')
    assert len(list((dataset / 'episodes').glob('*/complete.json'))) == 36
    audit = json.loads((dataset / 'audit.json').read_text())['summary']
    assert audit['episodes'] == 36
    compress_captures(dataset)
    frozen = json.loads((ROOT / 'artifacts/qlearning/frozen-inputs-v4-20261121.json').read_text())['sha256']
    for path, expected in frozen.items(): assert sha(ROOT / path) == expected, path
    original = ROOT / 'artifacts/qlearning/q-final-20261123'
    selection = json.loads((original / 'selection.json').read_text())
    for protocol, item in selection['protocols'].items():
        for name in ('qtable', 'policy'):
            assert sha(original / protocol / (name + '.npy')) == item[name + '_sha256']
    result = json.loads((q / 'evaluation/summary.json').read_text())
    assert result['frozen_policy_selection_sha256'] == sha(original / 'selection.json')
    assert '33 passed' in (q / 'background-logs/tests.log').read_text()
    (dataset / 'README.md').write_text('# 180秒持续运行测试数据\n\n36个完整回合，全部为冻结模型后的测试数据，无训练或模型选择。'
        '四场景×三难度×三个重复；每协议18回合、6个独立正常场景/重复块。\n\n'
        '计划、入口日志、特征、PCAP gzip、资源采样和发送跳过均保留。具体质量见audit.json，原PCAP哈希见pcap-uncompressed-sha256.json。'
        'source-snapshot/只放宽时长及累计事件数上限并隔离namespace，每秒速率等分布未改。\n\n'
        '事前方案见docs/q-long180-plan.md；结果见artifacts/qlearning/q180-20261126/evaluation/report.md。\n')
    (q / 'README.md').write_text('# 180秒持续运行测试\n\n[完整报告](evaluation/report.md)。'
        '使用已冻结的原v4 MLP与Q-v4动作表，无重训；权重存于既有版本，本版用哈希引用。'
        '四组控制器在相同抓包事件上回放，含逐秒、每10秒、按分钟、按难度与独立块统计。'
        '\n\n这是动作相关队列模拟，尚未部署在线防火墙。全部结果保留，不按测试成绩调整或选取。\n')
    state('restoring_original_two_CPU_configuration')
    run(['multipass', 'stop', 'ubuntu'], timeout=120)
    run(['multipass', 'set', 'local.ubuntu.cpus=2'], timeout=30)
    run(['multipass', 'start', 'ubuntu'], timeout=180)
    assert run(['multipass', 'get', 'local.ubuntu.cpus']).stdout.strip() == '2'
    (q / 'verification.json').write_text(json.dumps({'original_frozen_files_unchanged': len(frozen),
        'episodes': 36, 'duration_seconds': 180, 'control_seconds': 175,
        'selected_Q_hashes_verified': True, 'tests_passed': 33, 'capture_drops': audit['capture_drops'],
        'VM_capture_cpus': 4, 'VM_restored_cpus': 2, 'original_selection_sha256': sha(original / 'selection.json')}, indent=2))
    for root in (dataset, q): checksum(root)
    state('committing_long_data_and_results')
    run(['git', 'add', '--', str(dataset.relative_to(ROOT)), str(q.relative_to(ROOT))], cwd=ROOT)
    run(['git', 'commit', '-m', 'Archive all 180-second frozen-model captures and sustained-control results'], cwd=ROOT)
    try:
        run(['git', 'push', 'origin', 'main'], cwd=ROOT, timeout=180)
        state('complete_and_pushed_to_GitHub')
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        state('complete_locally_GitHub_push_pending_network')
    (STATUS / 'report-path.txt').write_text(str(q / 'evaluation/report.md') + '\n')


if __name__ == '__main__':
    try: main()
    except Exception as error:
        state('FAILED: ' + str(error))
        raise
