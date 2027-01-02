"""Assemble the course hand-in from a fixed list of project assets."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

from defense import export
from prepare import HERE, ROOT, copy, copy_files, model_files, sample_files

TITLE = '第九题_DDoS智能防御系统'
BASE = ROOT / 'evidence/2026-11-12-environment-check'
RECORD = HERE / 'evidence'


def kibana_panel(evidence):
    """Embed the measured bins so the Vega panel needs no external index."""
    spec = json.loads((HERE / 'tools/kibana.json').read_text(encoding='utf8'))
    with (evidence / 'captures.csv').open(encoding='utf8') as stream:
        rows = [dict(sample='Mixed' if r['sample']=='mixed' else r['sample'].upper(),
                     second=int(r['second']), pps=int(r['pps']), tcp=int(r['tcp_packets']),
                     udp=int(r['udp_packets']), entropy=float(r['src_ip_entropy_bits']))
                for r in csv.DictReader(stream)]
    spec['data'] = {'values': rows}
    (evidence / 'monitor/kibana-traffic.json').write_text(
        json.dumps(spec, indent=2) + '\n', encoding='utf8')


def assemble(folder, paper):
    folder.mkdir(parents=True)
    copy(paper, folder / '01_项目报告.pdf')
    export(folder / '02_基础防御')
    copy(HERE / 'tools/verify_captures.py', folder / '02_基础防御/verify_captures.py')
    copy(HERE / 'tools/generate_attack_samples.py',
         folder / '02_基础防御/generate_attack_samples.py')
    copy(HERE / 'tools/observe.rules', folder / '02_基础防御/config/observe.rules')
    copy_files(ROOT / 'ddos-lab', folder / '02_基础防御/attack_lab',
               'build_mlp_dataset.py attack_generator.py normal_client.py '
               'mlp_common.py mlp_services.py traffic_profiles.py')
    model = folder / '03_模型与评估'
    model_files(model)
    anomaly = ROOT / 'artifacts/anomaly/anomaly-v1-20270102'
    for path in sorted(anomaly.rglob('*')):
        if path.is_file():
            copy(path, model / 'anomaly/anomaly-v1-20270102' / path.relative_to(anomaly))
    evidence = folder / '04_实验证据'
    sample_files(model, evidence)
    derived = RECORD / 'derived'
    manifest = json.loads((derived / 'manifest.json').read_text(encoding='utf8'))
    expected = {(protocol, level) for protocol in ('http', 'syn', 'udp')
                for level in ('easy', 'medium', 'hard')}
    actual = [(item['protocol'], item['level']) for item in manifest['samples']]
    if (manifest['format'] != 'derived_offline_pcap' or
            manifest['network_packets_sent'] != 0 or
            len(actual) != 9 or set(actual) != expected):
        raise ValueError('Derived sample manifest is incomplete')
    for item in manifest['samples']:
        if item['source'] != item['protocol'] + '.pcap' or item['output'] != (
                item['protocol'] + '-' + item['level'] + '.pcap'):
            raise ValueError('Unexpected derived sample path')
        if sha256((evidence / item['source']).read_bytes()).hexdigest() != item['source_sha256']:
            raise ValueError('Source capture changed for derived sample')
        if sha256((derived / item['output']).read_bytes()).hexdigest() != item['output_sha256']:
            raise ValueError('Derived sample changed')
        copy(derived / item['output'], evidence / 'derived' / item['output'])
    copy(derived / 'manifest.json', evidence / 'derived/manifest.json')
    # Keep the dated, original network preflight distinct from the final training run.
    copy_files(BASE, evidence / 'preflight-20261112',
               'report.json traffic.pcap features.csv tcpdump.log syn.json udp.json')
    copy_files(RECORD, evidence, 'retrained.json captures.csv')
    copy_files(RECORD, evidence / 'resources', 'process.jsonl resources.png server.json server.png')
    copy_files(RECORD / 'monitor', evidence / 'monitor',
               'health.txt lab.txt live.jsonl capture.jsonl versions.tsv snort-alerts.txt')
    kibana_panel(evidence)
    copy(RECORD / 'mixed-link.txt', evidence / 'monitor/mixed-link.txt')
    fixed = ('access.jsonl auto-block.log iptables-save.txt nftables-live.txt '
             'run.txt versions.tsv')
    for stage in ('before', 'blocked', 'restored'):
        fixed += ' ' + stage + '.pcap'
    copy_files(RECORD / 'blacklist', evidence / 'blacklist', fixed)
    cdn = RECORD / 'cdn'
    for path in sorted(cdn.rglob('*')):
        if path.is_file():
            copy(path, evidence / 'cdn' / path.relative_to(cdn))
    for path in folder.rglob('*.py'):
        compile(path.read_text(encoding='utf8'), str(path.relative_to(folder)), 'exec')


def package(target, paper):
    target = Path(target).resolve()
    target.parent.mkdir(exist_ok=True, parents=True)
    if target.exists():
        raise FileExistsError(f'Choose a new ZIP filename: {target}')
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        folder = Path(work) / TITLE
        assemble(folder, paper)
        tmp = Path(work) / 'bundle.zip'
        with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for path in sorted(folder.rglob('*')):
                if path.is_file():
                    z.write(path, path.relative_to(folder.parent).as_posix())
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise ValueError('ZIP CRC failed')
            print(len(z.namelist()), 'files')
        shutil.move(tmp, target)
    print(target, target.stat().st_size, 'bytes')


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Please run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=HERE / 'docs/项目报告.pdf')
    parser.add_argument('--output', type=Path, default=ROOT / 'output/submission' / (TITLE + '.zip'))
    args = parser.parse_args()
    package(args.output, args.report)
