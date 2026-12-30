"""Assemble the offline source, data and frozen weights from a clean file list."""
import gzip
import json
from pathlib import Path
import pickle
import shutil
import sys
import numpy as np

from defense import LAB, ROOT

HERE = Path(__file__).resolve().parent
ART = ROOT / 'artifacts'
SHORT = ART / 'datasets/mlp-v4-20261121'
LONG = ART / 'datasets/q-holdout180-20261126'
MLP = ART / 'mlp/mlp-v4-20261121'
Q = ART / 'qlearning/q-final-20261123'
CACHE = ART / 'qlearning/q-replay-v1-20261121'
PROTOCOLS = ('http', 'syn', 'udp')
CASE = 'mixed-switching-d2-r04'


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def copy_files(src, dest, names):
    for name in names.split():
        copy(src / name, dest / name)


def model_files(out):
    copy_files(LAB / 'mlp', out / 'mlp', '__init__.py train_mlp.py naive_rules.py')
    copy_files(LAB / 'qlearning', out / 'qlearning',
               '__init__.py train_q_v4.py finalize_q_v4.py q_policy_v4.py q_policy_v2.py q_replay.py global_quota.py')
    copy_files(HERE / 'tools', out, 'evaluate.py mixed_replay.py check_training.py measure.py')
    copy_files(HERE / 'results', out / 'results', 'mlp.csv episodes.csv policies.csv')
    schema = read(SHORT / 'feature-schema.json')
    (out / 'mlp_common.py').write_text(
        '"""Observation schema used by the offline classifier."""\n'
        'SERVER = "10.99.0.30"\nHTTP_PORT = 8081\nUDP_PORT = 9998\n'
        f'FEATURE_VERSION = {schema["version"]!r}\nFEATURES = {schema["features"]!r}\n', encoding='utf8')
    (out / 'requirements.txt').write_text(
        'numpy==2.3.5\nscikit-learn==1.7.2\njoblib==1.5.2\nscapy>=2.5,<3\n', encoding='utf8')
    data = out / 'data'
    copy_files(SHORT, data / 'mlp', 'features.csv feature-schema.json sample-counts.json feature-label-isolation-check.json')
    manifest = read(SHORT / 'manifest.json')
    save(data / 'mlp/manifest.json', dict(preview_only=manifest['preview_only'], episodes=[
        {k: row[k] for k in ('episode','split','difficulty','normal_seed')} for row in manifest['episodes']]))
    copy(CACHE / 'replay-inputs.json.gz', data / 'train/replay-inputs.json.gz')
    save(data / 'train/run-spec.json', {'cache_sha256': read(CACHE / 'run-spec.json')['cache_sha256']})
    copy_files(LONG, data / 'long', 'features.csv replay-inputs.json.gz')
    copy(ART / 'qlearning/q180-20261126/evaluation/episode-results.json.gz', data / 'long/episode-results.json.gz')
    copy(ART / 'qlearning/q180-20261126/evaluation/summary.json', data / 'long/summary.json')
    copy(ART / 'qlearning/q-balance-20261229/per-episode.csv', data / 'long/balance.csv')
    copy(ART / 'mlp/dual-frontier-v4-20261121/budget-comparison.csv', data / 'mlp/frontier.csv')
    for p in PROTOCOLS:
        f = MLP / f'{p}-train-mixed_full'
        dest = out / 'models/mlp' / p
        copy_files(f, dest, 'config.json weights.npz training-history.json')
        with np.load(f / 'weights.npz', allow_pickle=False) as net:
            # A plain dict of scalars and lists, independent of a Python estimator version.
            weights = {key: net[key].tolist() for key in net.files}
            (dest / 'weights.pkl').write_bytes(pickle.dumps(weights, protocol=4))
        copy_files(Q / p, out / 'models/q' / p, 'policy.npy qtable.npy visits.npy qtable.csv')
        copy(ART / 'qlearning/q-v4-20261123' / p / 'training-history.json',
             out / 'models/q' / p / 'training-history.json')
    copy(Q / 'selection.json', out / 'models/q/selection.json')
    copy(ART / 'poster/input-sensitivity-20261226/results.csv', out / 'results/sensitivity.csv')
    copy_files(ART / 'poster/results-set-20261127/data', out / 'results',
               'paired-coordinates.csv q-policy-states.csv traffic-outcomes-counts.csv')
    copy(ART / 'mlp/tabm-comparison-20261127/selection.json', out / 'results/model-comparison.json')
    # The original study predates the move to the qlearning package. Repoint its
    # local paths, verifying the historic digests before that import relocation.
    src = (ART / 'poster/input-sensitivity-20261226/check_frozen_inputs.py').read_text()
    src = src.replace('root = Path.cwd()', 'root = Path(__file__).resolve().parent')
    src = src.replace('Run from the repository root', 'Run from the model folder')
    src = src.replace('sys.path.insert(0, str(root / "ddos-lab"))', '')
    src = src.replace('from q_policy_', 'from qlearning.q_policy_')
    src = src.replace('qroot = root / "artifacts/qlearning"', 'qroot = root / "data"')
    src = src.replace('q-replay-v1-20261121/replay-inputs.json.gz', 'train/replay-inputs.json.gz')
    src = src.replace('qroot / "q-final-20261123"', 'root / "models/q"')
    src = src.replace('sha(root / "ddos-lab" / script)',
        'hashlib.sha256((root / "qlearning" / script).read_bytes().replace(b"from qlearning.", b"from ")).hexdigest()')
    src = src.replace('q180-20261126/evaluation', 'long')
    src = src.replace('root / "artifacts/datasets/q-holdout180-20261126/', 'qroot / "long/')
    (out / 'sensitivity.py').write_text(src, encoding='utf8')


def sample_files(model, evidence):
    """Produce an unlabeled capture and the observation-only feature path."""
    source = SHORT / 'episodes' / CASE
    obs = evidence / 'mixed'
    obs.mkdir(exist_ok=True, parents=True)
    info = read(source / 'plan.json')
    save(obs / 'capture.json', {k: info[k] for k in ('episode','protocols','start','duration')})
    copy(source / 'resources.jsonl', obs / 'resources.jsonl')
    # Same held-out difficulty and repetition for every protocol.
    for p in PROTOCOLS:
        trace = SHORT / 'episodes' / CASE.replace('mixed-', p + '-', 1) / 'traffic.pcap.gz'
        with gzip.open(trace) as src, (evidence / f'{p}.pcap').open('wb') as dst:
            shutil.copyfileobj(src, dst)
    with (obs / 'http-ingress.jsonl').open('w', encoding='utf8') as dest:
        for line in (source / 'http-ingress.jsonl').read_text().splitlines():
            r = json.loads(line)
            print(json.dumps({k:r[k] for k in ('time','ip','connection','method')}),file=dest)
    with gzip.open(source / 'traffic.pcap.gz') as src, (obs / 'traffic.pcap').open('wb') as dst:
        shutil.copyfileobj(src, dst)
    text = (LAB / 'extract_mlp_features.py').read_text()
    a = text.index('    plan = json.loads(')
    b = text.index('    http = defaultdict(list)', a)
    text = text[:a] + """    meta = json.loads((folder / 'capture.json').read_text())
    start, duration = meta['start'], meta['duration']
""" + text[b:]
    text = text.replace('t, repeated, key in raw_syn_keys','t, repeated')
    text = text[:text.index("    with (folder / 'timeline.csv')")] + text[text.index("    rows = []\n    for end"):]
    text = text[:text.index("                row = {'episode'")] + """                row = dict(episode=meta['episode'], protocol=protocol, ip=ip, window_end=end)
""" + text[text.index("                if protocol == 'http':"):]
    text = text[:text.index('                    # A completed cover')] + text[text.index('                    # Only SYNs'):]
    text = text[:text.index('def main():')].replace("plan['protocols']", "meta['protocols']").replace(
        "plan['episode']", "meta['episode']")
    text = text[text.index("from collections import"):].replace('import csv\n','')
    text = '"""Extract features without accessing labels or simulation plans."""\n' + text
    text += (HERE / 'tools/sample_main.txt').read_text(encoding='utf8')
    (model / 'extract_sample.py').write_text(text, encoding='utf8')


if __name__ == '__main__':
    target = Path(sys.argv[1])
    model_files(target)
    sample_files(target, target.parent / '04_实验证据')
