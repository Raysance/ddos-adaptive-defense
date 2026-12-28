"""Plot frozen risk distributions and matched-training cross-difficulty results."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from mlp.sweep_mlp_thresholds import align_predictions

PROTOCOLS = ('http', 'syn', 'udp')
REGIMES = ('1', '2', '3', 'mixed')
LEVELS = ('1', '2', '3')
BLUE, ORANGE = '#2676b5', '#d78a32'


def summarize(scores, labels):
    tn = sum(s < .5 and y == 0 for s, y in zip(scores, labels))
    fp = sum(s >= .5 and y == 0 for s, y in zip(scores, labels))
    fn = sum(s < .5 and y == 1 for s, y in zip(scores, labels))
    tp = sum(s >= .5 and y == 1 for s, y in zip(scores, labels))
    if not tn+fp or not tp+fn:
        raise ValueError('Both classes are needed for each plotted group')
    return dict(normal=tn+fp, attack=tp+fn, confusion_matrix=[[tn, fp], [fn, tp]],
                attack_recall=tp/(tp+fn), normal_false_positive_rate=fp/(tn+fp))


def write_csv(path, rows):
    with path.open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def draw(output, distributions, cells, training_sizes, font=None):
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.ticker import PercentFormatter

    chinese = bool(font)
    if font:
        font_manager.fontManager.addfont(font)
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=font).get_name()
    plt.rcParams.update({'axes.unicode_minus': False, 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False})
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.1))
    for ax, protocol in zip(axes, PROTOCOLS):
        result = distributions[protocol]
        for label, color, name in [('0', BLUE, '正常' if chinese else 'Normal'),
                                    ('1', ORANGE, '攻击' if chinese else 'Attack')]:
            group = result['classes'][label]
            ax.stairs(group['fractions'], result['bin_edges'], fill=True, alpha=.18, color=color)
            ax.stairs(group['fractions'], result['bin_edges'], color=color, linewidth=2,
                      label=f'{name} (n={group["samples"]})')
        ax.axvline(.5, color='#657588', linestyle='--', linewidth=1.5,
                   label='判断门槛 0.5' if chinese else 'Decision cutoff 0.5')
        ax.set(title=protocol.upper(), xlim=(0, 1), ylim=(0, 1.05),
               xticks=[0, .2, .4, .6, .8, 1], yticks=[0, .2, .4, .6, .8, 1],
               xlabel='MLP 风险分数' if chinese else 'MLP risk score',
               ylabel='该类样本占比（每个分箱）' if chinese else 'Within-class fraction per bin')
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis='y', alpha=.15)
        ax.legend(loc='upper center', fontsize=8)
    fig.suptitle('正常与攻击流量的 MLP 风险分布' if chinese else 'MLP risk distributions for normal and attack traffic',
                 fontsize=18, x=.06, ha='left', y=.99)
    fig.text(.06, .91, '三个全量主模型 · 留出测试集 · 正常与攻击各自归一化'
             if chinese else 'Three full-data primary models · held-out test set · each class normalized separately',
             fontsize=10, color='#526071')
    fig.text(.06, .04, '固定 20 个分箱，宽度 0.05，未平滑；风险分数不等于校准概率。每个样本为一个 IP 的 5 秒窗口。'
             if chinese else '20 fixed bins, width 0.05, no smoothing. Scores are not calibrated probabilities. One sample = one IP / 5-second window.',
             fontsize=9, color='#526071')
    fig.tight_layout(rect=(0, .09, 1, .86), w_pad=2)
    fig.savefig(output/'risk-distributions.png', dpi=180, facecolor='white')
    fig.savefig(output/'risk-distributions.pdf', facecolor='white')
    plt.close(fig)

    lookup = {(r['protocol'], r['training_regime'], r['test_difficulty']): r for r in cells}
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.5))
    fig.subplots_adjust(left=.105, right=.89, bottom=.17, top=.79, wspace=.23, hspace=.48)
    names = ['仅简单', '仅中等', '仅困难', '三档混合'] if chinese else ['Easy only', 'Medium only', 'Hard only', 'Mixed']
    level_names = ['简单', '中等', '困难'] if chinese else ['Easy', 'Medium', 'Hard']
    for row, (metric, title, color) in enumerate([
            ('attack_recall', '攻击识别率 ↑' if chinese else 'Attack recall ↑', BLUE),
            ('normal_false_positive_rate', '正常误报率 ↓' if chinese else 'False-positive rate ↓', ORANGE)]):
        cmap = LinearSegmentedColormap.from_list(metric, ['#f7f9fc', color])
        for col, protocol in enumerate(PROTOCOLS):
            ax = axes[row, col]
            grid = np.array([[lookup[(protocol, regime, level)][metric] for level in LEVELS] for regime in REGIMES])
            im = ax.imshow(grid, vmin=0, vmax=1, cmap=cmap, aspect='auto')
            for i in range(len(REGIMES)):
                for j in range(len(LEVELS)):
                    ax.text(j, i, f'{grid[i,j]:.1%}', ha='center', va='center', fontsize=12,
                            color='white' if row == 0 and grid[i,j] >= .65 else '#172534')
            ax.set(xticks=range(3), xticklabels=level_names,
                   yticks=range(4), yticklabels=names if col == 0 else ['']*4,
                   title=f'{protocol.upper()} · {title}')
            ax.set_xticks(np.arange(-.5, 3, 1), minor=True)
            ax.set_yticks(np.arange(-.5, 4, 1), minor=True)
            ax.grid(which='minor', color='white', linewidth=2)
            ax.tick_params(which='both', length=0)
            if col == 0:
                ax.set_ylabel('训练来源' if chinese else 'Training data', labelpad=10)
            if row == 1:
                ax.set_xlabel('测试难度' if chinese else 'Test difficulty', labelpad=8)
            for spine in ax.spines.values():
                spine.set_visible(False)
        pos = axes[row, -1].get_position()
        cax = fig.add_axes([.915, pos.y0, .012, pos.height])
        bar = fig.colorbar(im, cax=cax, ticks=[0, .25, .5, .75, 1], format=PercentFormatter(1))
        bar.outline.set_visible(False)
        bar.ax.tick_params(labelsize=8, length=0)
    fig.suptitle('不同训练难度下的跨难度表现' if chinese else 'Cross-difficulty performance by training regime',
                 fontsize=18, x=.06, ha='left', y=.98)
    size_text = ' / '.join(f'{p.upper()} {training_sizes[p]}' for p in PROTOCOLS)
    fig.text(.06, .91, ('四种训练来源共用测试集，训练类别比例均为 1:1，判断门槛均为 0.5。'
                         if chinese else 'Matched class ratio 1:1; shared test sets; cutoff fixed at 0.5 for all four training regimes.'),
             fontsize=10, color='#526071')
    fig.text(.06, .87, ('每个模型的训练窗口数：' if chinese else 'Training windows per model: ')+size_text,
             fontsize=10, color='#526071')
    fig.text(.06, .06, '“三档混合”是等量训练对照，与风险分布图的全量主模型不同；跨难度不等于真实网络泛化。'
             if chinese else 'Mixed = matched-size control, not the full-data model in the risk plot. Cross-difficulty results do not establish real-world generalization.',
             fontsize=9, color='#526071')
    fig.savefig(output/'cross-difficulty-heatmap.png', dpi=180, facecolor='white')
    fig.savefig(output/'cross-difficulty-heatmap.pdf', facecolor='white')
    plt.close(fig)


def main():
    import numpy as np
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset')
    parser.add_argument('--models', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--font')
    args = parser.parse_args()
    data, models, output = map(Path, (args.dataset, args.models, args.output))
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    with (data/'features.csv').open() as file:
        rows = list(csv.DictReader(file))
    with (models/'predictions.csv').open() as file:
        predictions = list(csv.DictReader(file))
    evaluation = json.loads((models/'evaluation.json').read_text())
    reference = {(r['protocol'], r['training_regime'], r['test_difficulty']): r for r in evaluation}
    distributions, cells, bin_rows, weights, sizes = {}, [], [], {}, {}
    data_hash = sha(data/'features.csv')
    for protocol in PROTOCOLS:
        test = [r for r in rows if r['protocol'] == protocol and r['split'] == 'test']
        training_sizes = []
        for regime in REGIMES+('mixed_full',):
            folder = models/f'{protocol}-train-{regime}'
            config = json.loads((folder/'config.json').read_text())
            if config['dataset_sha256'] != data_hash or config['threshold'] != .5:
                raise ValueError('Frozen model configuration differs from this experiment')
            weights[folder.name] = sha(folder/'model.joblib')
            if regime != 'mixed_full':
                training_sizes.append(config['training_samples'])
                if config['training_class_counts']['0'] != config['training_class_counts']['1']:
                    raise ValueError('Matched controls must have balanced training classes')
            pred = [r for r in predictions if r['protocol'] == protocol and r['training_regime'] == regime]
            scores = align_predictions(test, pred)
            labels = [int(r['label']) for r in test]
            if any(not math.isfinite(s) or not 0 <= s <= 1 for s in scores):
                raise ValueError('Invalid risk scores')
            for difficulty in ('all',)+LEVELS:
                indices = [i for i,r in enumerate(test) if difficulty == 'all' or r['difficulty'] == difficulty]
                current = summarize([scores[i] for i in indices], [labels[i] for i in indices])
                original = reference[(protocol, regime, difficulty)]
                for key, value in current.items():
                    if value != original[key]:
                        raise ValueError(f'Frozen metric mismatch: {protocol}/{regime}/{difficulty}/{key}')
                if regime != 'mixed_full' and difficulty != 'all':
                    cells.append(dict(protocol=protocol, training_regime=regime, test_difficulty=difficulty,
                                      training_samples=config['training_samples'], normal=current['normal'], attack=current['attack'],
                                      tn=current['confusion_matrix'][0][0], fp=current['confusion_matrix'][0][1],
                                      fn=current['confusion_matrix'][1][0], tp=current['confusion_matrix'][1][1],
                                      attack_recall=current['attack_recall'], normal_false_positive_rate=current['normal_false_positive_rate']))
            if regime == 'mixed_full':
                edges = np.linspace(0, 1, 21)
                classes = {}
                for label in (0, 1):
                    selected = [s for s,y in zip(scores, labels) if y == label]
                    counts, _ = np.histogram(selected, bins=edges)
                    if int(counts.sum()) != len(selected):
                        raise ValueError('Histogram does not include every test sample')
                    fractions = counts/len(selected)
                    classes[str(label)] = dict(samples=len(selected), counts=counts.tolist(), fractions=fractions.tolist())
                    for i in range(len(counts)):
                        bin_rows.append(dict(protocol=protocol, label=label, left=float(edges[i]), right=float(edges[i+1]),
                                             right_inclusive=i == len(counts)-1, count=int(counts[i]),
                                             class_samples=len(selected), fraction=float(fractions[i])))
                distributions[protocol] = dict(training_regime=regime, training_samples=config['training_samples'],
                                               bin_edges=edges.tolist(), classes=classes, metrics=summarize(scores, labels))
        if len(set(training_sizes)) != 1:
            raise ValueError('Training sample counts differ across difficulty controls')
        sizes[protocol] = training_sizes[0]
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/'risk-distribution.csv', bin_rows)
    write_csv(output/'cross-difficulty.csv', cells)
    payload = dict(distributions=distributions, heatmap_cells=cells, matched_training_sizes=sizes,
                   notes=['Only existing v4 held-out predictions are used; no new traffic, retraining or threshold changes.',
                          'Risk plot: mixed_full primary models, 20 fixed bins over [0,1], per-class normalization, no smoothing.',
                          'Heatmap: four matched-size, class-balanced controls; the mixed control is not mixed_full.',
                          'Every model/regime/difficulty metric was recomputed and matched to archived evaluation.json.',
                          'Overlapping windows and few independent episodes limit generalization claims.'],
                   input_sha256={'features.csv': data_hash, 'predictions.csv': sha(models/'predictions.csv'),
                                 'evaluation.json': sha(models/'evaluation.json'), 'models': weights},
                   source_sha256={name: sha(Path(__file__).with_name(name))
                                  for name in ('plot_mlp_diagnostics.py', 'sweep_mlp_thresholds.py')})
    (output/'results.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n')
    lines = ['# 风险分布与跨难度热力图', '',
             '只重绘现有 v4 数据与模型结果，没有重新生成流量、训练模型或改变 0.5 门槛。', '',
             '## 风险分布', '',
             '三个全量主模型的留出测试结果。正常为蓝色、攻击为橙色；横轴为风险分数，纵轴为该类样本在分箱中的占比。每类分别归一化，20 个固定分箱，宽度 0.05，不使用平滑。',
             '正常集中在左侧、攻击集中在右侧表示区分较好；正常分数 ≥0.5 对应误报，攻击分数 <0.5 对应漏报。风险分数不等于校准后的攻击概率。', '',
             '![风险分布](risk-distributions.png)', '',
             '## 跨难度表现', '',
             '行是训练来源，列是测试难度。上排蓝色显示攻击识别率，下排橙色显示正常误报率。色标统一为 0–100%，同时保留两个指标。',
             '这里使用每个模型 288 个训练窗口、类别比例 1:1 的四组对照，共用测试集；“三档混合”不是风险分布图中的全量主模型。', '',
             '![跨难度热力图](cross-difficulty-heatmap.png)', '',
             'CSV 保留分箱计数、样本数和每格指标；results.json 记录输入与模型校验值。相邻窗口重叠，结果仅描述当前模拟数据分布。', '']
    (output/'report.md').write_text('\n'.join(lines))
    draw(output, distributions, cells, sizes, args.font)
    print(json.dumps({'primary_models': {p:r['metrics'] for p,r in distributions.items()},
                      'matched_training_sizes': sizes, 'heatmap_cells': len(cells), 'histogram_rows': len(bin_rows)}, indent=2))


if __name__ == '__main__':
    main()
