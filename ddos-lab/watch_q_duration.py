"""Detached local completion watcher: archive verified output, restore 2 CPUs, commit.

No network connection is required for capture/training/archiving. A failed Git
push is recorded for later retry; it never deletes local results.
"""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / 'ddos-lab/results/q32-background-20261126'
REMOTE = '/home/ubuntu/ddos-lab/results'


def run(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs)


def state(text):
    STATUS.mkdir(parents=True, exist_ok=True)
    (STATUS / 'status.txt').write_text(text + '\n')
    print(text, flush=True)


def copy_directory(remote, local):
    local.mkdir(parents=True, exist_ok=False)
    producer = subprocess.Popen(['multipass', 'exec', 'ubuntu', '--', 'tar', '-C', remote, '-cf', '-', '.'],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    consumer = subprocess.run(['tar', '-xf', '-', '-C', str(local)], stdin=producer.stdout, capture_output=True)
    producer.stdout.close()
    error = producer.stderr.read()
    code = producer.wait()
    if code or consumer.returncode:
        raise RuntimeError(f'Archive copy failed: {error!r} {consumer.stderr!r}')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compress_captures(root):
    hashes = {}
    for path in root.rglob('*.pcap'):
        data = path.read_bytes()
        hashes[str(path.relative_to(root))] = hashlib.sha256(data).hexdigest()
        target = path.with_suffix('.pcap.gz')
        with target.open('wb') as stream:
            with gzip.GzipFile(filename='', mode='wb', fileobj=stream, mtime=0) as compressed:
                compressed.write(data)
        assert hashlib.sha256(gzip.decompress(target.read_bytes())).hexdigest() == hashes[str(path.relative_to(root))]
        path.unlink()
    (root / 'pcap-uncompressed-sha256.json').write_text(json.dumps(hashes, indent=2) + '\n')


def checksum(root):
    files = sorted(p for p in root.rglob('*') if p.is_file() and p.name != 'SHA256SUMS')
    assert all(p.stat().st_size < 95 * 1024**2 for p in files)
    (root / 'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(root)}\n' for p in files))


def main():
    probe = (f'if test -f {REMOTE}/q32-background-20261126/COMPLETE; then echo COMPLETE; '
             f'elif test -f {REMOTE}/q32-background-20261126/FAILED; then echo FAILED; '
             'elif ! systemctl is-active --quiet ddos32-finish-20261126; then echo FAILED; '
             f'else cat {REMOTE}/q32-background-20261126/stage.txt; fi')
    previous = None
    while True:
        try:
            current = run(['multipass', 'exec', 'ubuntu', '--', 'bash', '-c', probe], timeout=30).stdout.strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            time.sleep(15)
            continue
        if current != previous:
            state(current); previous = current
        if current == 'COMPLETE': break
        if current == 'FAILED':
            raise RuntimeError('Background pipeline failed; all partial results remain in VM. Inspect q32-service-20261126.log')
        time.sleep(15)
    state('archiving_completed_results')
    datasets = ROOT / 'artifacts/datasets'
    test = datasets / 'q-holdout32-20261126'
    train = datasets / 'mlp32-trainval-20261126'
    models = ROOT / 'artifacts/mlp/mlp32-20261126'
    q = ROOT / 'artifacts/qlearning/q32-20261126'
    copy_directory(REMOTE + '/q-holdout32-20261126', test)
    copy_directory(REMOTE + '/mlp32-trainval4cpu-20261126', train)
    copy_directory(REMOTE + '/models32-20261126', models)
    for remote, name in [('q32-train-cache-20261126', 'train-cache'), ('q32-candidate-20261126', 'candidate'),
                         ('q32-final-20261126', 'final'), ('q32-evaluation-20261126', 'evaluation'),
                         ('q32-background-20261126', 'background-logs')]:
        copy_directory(REMOTE + '/' + remote, q / name)
    for root, expected in [(test, 24), (train, 48)]:
        assert len(list((root / 'episodes').glob('*/complete.json'))) == expected
        assert json.loads((root / 'audit.json').read_text())['summary']['capture_drops'] == 0
        compress_captures(root)
        (root / 'README.md').write_text(f'# 32秒流量归档\n\n{expected}个完整回合，全部计划与日志保留。'
                                       '详细采集质量见audit.json；来源和划分见manifest.json；运行副本见source-snapshot/。'
                                       '\n\n方法见docs/q-duration32-plan.md，结果见artifacts/qlearning/q32-20261126/evaluation/report.md。'
                                       '\n\n训练/验证与测试按完整回合隔离。仅修改运行副本的时长上限和并行namespace前缀，原生成器不改。\n')
    frozen = json.loads((ROOT / 'artifacts/qlearning/frozen-inputs-v4-20261121.json').read_text())['sha256']
    for path, expected in frozen.items(): assert sha(ROOT / path) == expected, path
    selection = json.loads((q / 'final/selection.json').read_text())
    for protocol, item in selection['protocols'].items():
        for name in ('qtable', 'policy'):
            assert sha(q / 'final' / protocol / (name + '.npy')) == item[name + '_sha256']
    assert '29 passed' in (q / 'background-logs/tests.log').read_text()
    (models / 'README.md').write_text('# 32秒回合重训的三个MLP\n\n原特征与3→32→16→1结构；仅用36个训练回合拟合、12个验证回合选epoch。'
                                     '各协议config.json、权重、训练行ID及过程均保留。独立24个测试回合只用于冻结后评估。\n')
    (q / 'README.md').write_text('# 32秒实验结果\n\n见 [完整报告](evaluation/report.md)。原模型与重训模型使用同一批32秒测试事件，'
                                '服务器容量及额度不变。final/为实际训练表与部署动作，candidate/保留训练过程。'
                                '\n\n这是队列回放实验，尚未接入在线防火墙；测试不用于再选检查点。\n')
    (q / 'verification.json').write_text(json.dumps({'original_frozen_files_unchanged': len(frozen),
        'test_episodes': 24, 'train_validation_episodes': 48, 'selected_Q_hashes_verified': True,
        'tests_passed': 29, 'capture_drop_count': 0, 'VM_training_cpus': 4, 'VM_restored_cpus': 2}, indent=2))
    state('restoring_original_two_CPU_configuration')
    run(['multipass', 'stop', 'ubuntu'], timeout=120)
    run(['multipass', 'set', 'local.ubuntu.cpus=2'], timeout=30)
    run(['multipass', 'start', 'ubuntu'], timeout=180)
    assert run(['multipass', 'get', 'local.ubuntu.cpus']).stdout.strip() == '2'
    for root in (test, train, models, q): checksum(root)
    state('committing_archived_data_models_and_reports')
    paths = [str(root.relative_to(ROOT)) for root in (test, train, models, q)]
    run(['git', 'add', '--', *paths], cwd=ROOT)
    run(['git', 'commit', '-m', 'Archive 32-second frozen and retrained model evaluation with all captured data'], cwd=ROOT)
    try:
        run(['git', 'push', 'origin', 'main'], cwd=ROOT, timeout=120)
        state('complete_and_pushed_to_GitHub')
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        state('complete_locally_GitHub_push_pending_network')
    (STATUS / 'report-path.txt').write_text(str(q / 'evaluation/report.md') + '\n')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        state('FAILED: ' + str(error))
        raise
