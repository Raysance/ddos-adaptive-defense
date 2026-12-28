"""Print-sized poster charts from frozen evidence; no fitting or new evaluation."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import cairosvg
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Rectangle
import numpy as np
import pymupdf
import seaborn as sns

from figures.plot_mlp_frontiers_separate import panel
from qlearning.q_policy_v4 import assert_policy

ROOT = Path(__file__).resolve().parents[2]
GREEN = '#00A982'
PURPLE = '#636EFA'
INK = '#263238'
WIDTH_MM = 352


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(fig, stem):
    # Do not use bbox_inches='tight': exact physical dimensions preserve pt sizes.
    for ext in ('pdf', 'png', 'svg'):
        fig.savefig(stem.with_suffix('.' + ext), dpi=180, facecolor='white')
    svg = stem.with_suffix('.svg')
    svg.write_text('\n'.join(line.rstrip() for line in svg.read_text().splitlines()) + '\n')
    plt.close(fig)


def mlp(source, out):
    rows = list(csv.DictReader(source.open()))
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_MM / 25.4, 108 / 25.4), sharey=True)
    fig.subplots_adjust(left=.092, right=.974, bottom=.23, top=.855, wspace=.19)
    audit = []
    for p, ax in zip(('http', 'syn', 'udp'), axes):
        audit.append(panel(ax, p, rows))
        ax.legend_.remove()
        ax.set(xlabel='', ylabel='', xticks=[0, 50, 100], yticks=[0, 50, 100])
        ax.set_title(p.upper(), loc='left', fontsize=26, weight='bold', pad=13)
        ax.tick_params(labelsize=20, length=4, pad=6)
        ax.grid(False, axis='x')
        for line in ax.lines:
            line.set_linewidth(3)
        chosen = [r for r in rows if r['protocol'] == p]
        x = np.array([float(r['fpr_budget']) * 100 for r in chosen])
        gain = np.array([(float(r['mlp_recall']) - float(r['rule_recall'])) * 100 for r in chosen])
        inset = ax.inset_axes([.46, .13, .50, .39])
        inset.step(x, gain, where='post', color='#009B78', lw=1.8)
        inset.fill_between(x, 0, gain, where=gain >= 0, step='post', color=GREEN, alpha=.13, lw=0)
        inset.fill_between(x, 0, gain, where=gain < 0, step='post', color='#D96B57', alpha=.35, lw=0)
        inset.axhline(0, color='#A4AFB5', lw=.8)
        inset.set(xlim=(0, 100), ylim=(-10, 60), xticks=[0, 100], yticks=[0, 50])
        inset.set_title('Gain (pp)', fontsize=20, loc='left', color='#536670', pad=7)
        inset.tick_params(labelsize=20, length=2, pad=4)
        inset.grid(False)
        sns.despine(ax=inset)
        for side in ('left', 'bottom'):
            inset.spines[side].set_color('#B5C0C6')
            inset.spines[side].set_linewidth(.7)
        np.testing.assert_array_equal(inset.lines[0].get_xdata(), x)
        np.testing.assert_array_equal(inset.lines[0].get_ydata(), gain)
    fig.text(.008, .54, 'Attacks detected (%)', fontsize=24, va='center', rotation=90, color=INK)
    fig.text(.53, .025, 'Allowed false positives (%)', fontsize=24, ha='center', color=INK)
    save(fig, out / 'mlp')
    return audit


def policy(source, out):
    spec = json.loads((source / 'selection.json').read_text())
    colors = ['#D7E7F3', '#76A8CC', '#E6A251']
    ex = [0, .3, .6, .9, 1]
    ey = [0, .25, .5, .75, 1]
    anchors = {'http': {1: (.35, .42), 2: (.80, .875)},
               'syn': {0: (.43, .125), 1: (.43, .50), 2: (.50, .875)},
               'udp': {0: (.49, .125), 1: (.64, .50), 2: (.50, .875)}}
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_MM / 25.4, 90 / 25.4), sharex=True, sharey=True)
    fig.subplots_adjust(left=.092, right=.974, bottom=.245, top=.825, wspace=.19)
    audit = []
    for p, ax in zip(('http', 'syn', 'udp'), axes):
        path = source / p / 'policy.npy'
        assert sha(path) == spec['protocols'][p]['policy_sha256']
        full = np.load(path, allow_pickle=False)
        assert_policy(full)
        values = full.reshape(4, 4, 3)[:, :, 1]
        visits = np.load(source / p / 'visits.npy', allow_pickle=False).sum(axis=1).reshape(4, 4, 3)[:, :, 1]
        mesh = ax.pcolormesh(ex, ey, values, cmap=ListedColormap(colors),
                            norm=BoundaryNorm([-.5, .5, 1.5, 2.5], 3), shading='flat', edgecolors='face')
        np.testing.assert_array_equal(mesh.get_array().reshape(4, 4), values)
        for r in range(4):
            for c in range(4):
                if visits[r, c] == 0:
                    ax.add_patch(Rectangle((ex[c], ey[r]), ex[c + 1] - ex[c], ey[r + 1] - ey[r],
                                           facecolor='none', edgecolor='#82919B', lw=0, hatch='//', alpha=.6))
        for a, (x, y) in anchors[p].items():
            r = int(np.searchsorted(ey[1:-1], y, side='right'))
            c = int(np.searchsorted(ex[1:-1], x, side='right'))
            assert values[r, c] == a
            ax.text(x, y, ['Loose', 'Moderate', 'Strict'][a], fontsize=20, ha='center', va='center',
                    weight='bold', color='#243E50')
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, .5, 1], yticks=[0, .5, 1])
        ax.set_title(p.upper(), fontsize=26, loc='left', weight='bold', pad=13)
        ax.tick_params(labelsize=20, length=0, pad=7)
        sns.despine(ax=ax)
        for side in ('left', 'bottom'):
            ax.spines[side].set_color('#A7B6C1')
            ax.spines[side].set_linewidth(.8)
        audit.append(dict(protocol=p, policy_sha256=sha(path), states=16, visited=int((visits > 0).sum())))
    fig.text(.008, .54, 'MLP risk', fontsize=24, va='center', rotation=90, color=INK)
    fig.text(.53, .025, 'Queue pressure', fontsize=24, ha='center', color=INK)
    save(fig, out / 'policy')
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    sources = {
        'frontiers': ROOT / 'artifacts/mlp/dual-frontier-v4-20261121/budget-comparison.csv',
        'flows': ROOT / 'artifacts/poster/results-set-20261127/data/flow-layout.json',
        'flow_counts': ROOT / 'artifacts/poster/results-set-20261127/data/traffic-outcomes-counts.csv',
        'scatter': ROOT / 'artifacts/poster/poster-a0-v1-20261127/components/scatter.pdf',
        'paired_coordinates': ROOT / 'artifacts/poster/results-set-20261127/data/paired-coordinates.csv',
        'policy': ROOT / 'artifacts/qlearning/q-final-20261123/selection.json',
    }
    hashes = {k: sha(p) for k, p in sources.items()}
    sns.set_theme(style='white', font='DejaVu Sans')
    plt.rcParams.update({'pdf.fonttype': 42, 'svg.fonttype': 'path', 'hatch.linewidth': .6})
    audits = {'mlp': mlp(sources['frontiers'], out), 'policy': policy(sources['policy'].parent, out)}
    renderer = ROOT / 'ddos-lab/figures/figure-renderer/render_poster_flows_print.cjs'
    subprocess.run(['node', str(renderer), str(sources['flows']), str(out / 'flows.svg')], check=True)
    cairosvg.svg2pdf(url=str(out / 'flows.svg'), write_to=str(out / 'flows.pdf'))
    cairosvg.svg2png(url=str(out / 'flows.svg'), write_to=str(out / 'flows.png'), output_width=2400)
    shutil.copy2(sources['scatter'], out / 'scatter.pdf')
    width_by_name = {'mlp': WIDTH_MM, 'flows': WIDTH_MM, 'scatter': 270, 'policy': WIDTH_MM}
    typography = {}
    for name, width in width_by_name.items():
        d = pymupdf.open(out / (name + '.pdf'))
        page = d[0]
        assert not page.get_images()
        scale = width * 72 / 25.4 / page.rect.width
        sizes = [s['size'] * scale for b in page.get_text('dict')['blocks']
                 for l in b.get('lines', []) for s in l['spans'] if s['text'].strip()]
        assert min(sizes) >= 19.9, (name, min(sizes))
        typography[name] = dict(width_mm=width, height_mm=page.rect.height * scale * 25.4 / 72,
                                min_print_pt=min(sizes), max_print_pt=max(sizes), raster_images=0)
    expected = [f'{v/10:.2f}%' for p in json.loads(sources['flows'].read_text())['protocols']
                for kind in ('normal', 'attack') for key in ('manual', 'q') for v in p[kind][key]]
    flow_text = pymupdf.open(out / 'flows.pdf')[0].get_text()
    assert len(expected) == 30 and all(v in flow_text for v in expected)
    assert hashes == {k: sha(p) for k, p in sources.items()}
    data_dir = out / 'data'
    data_dir.mkdir(exist_ok=True)
    for k in ('frontiers', 'flows', 'flow_counts', 'paired_coordinates'):
        shutil.copy2(sources[k], data_dir / sources[k].name)
    manifest = dict(sources={k: dict(path=str(p.relative_to(ROOT)), sha256=hashes[k]) for k, p in sources.items()},
                    figures=typography, audits=audits, all_30_flow_percentages_retained=True,
                    no_data_or_model_changes=True, original_curve_ranges_and_points=True,
                    original_scatter_coordinates_and_bins=True, policy_previous_tier='Moderate',
                    outputs={n: sha(out / n) for n in ('mlp.pdf', 'flows.pdf', 'scatter.pdf', 'policy.pdf')},
                    script_sha256=sha(__file__), renderer_sha256=sha(renderer))
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(typography, indent=2))


if __name__ == '__main__':
    main()
