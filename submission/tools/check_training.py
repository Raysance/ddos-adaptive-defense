"""Compare a clean retraining run with the distributed arrays."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import sklearn
import joblib

BASE = Path(__file__).resolve().parent / 'models'


def compare(mlp, final):
    report = dict(python=sys.version.split()[0], numpy=np.__version__,
                  sklearn=sklearn.__version__, joblib=joblib.__version__)
    for p in ('http', 'syn', 'udp'):
        left = np.load(mlp / f'{p}-train-mixed_full/weights.npz', allow_pickle=False)
        right = np.load(BASE / f'mlp/{p}/weights.npz', allow_pickle=False)
        if set(left.files) != set(right.files):
            raise ValueError(f'{p}: inconsistent array names')
        r = report[p] = {}
        r['mlp_arrays'] = len(left.files)
        r['mlp_exact'] = all(np.array_equal(left[k], right[k]) for k in left.files)
        r['mlp_max_abs_diff'] = max(float(np.max(abs(left[k] - right[k]))) for k in left.files
                                    if left[k].dtype.kind == 'f')
        for n in ('policy', 'qtable', 'visits'):
            a = np.load(final / p / (n + '.npy'), allow_pickle=False)
            b = np.load(BASE / 'q' / p / (n + '.npy'), allow_pickle=False)
            r[n + '_exact'] = np.array_equal(a, b)
            r[n + '_max_abs_diff'] = float(np.max(abs(a.astype(float) - b.astype(float))))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mlp', type=Path)
    parser.add_argument('final_q', type=Path)
    args = parser.parse_args()
    result = compare(args.mlp, args.final_q)
    print(json.dumps(result, indent=2))
    if not all(v for p in ('http', 'syn', 'udp') for k, v in result[p].items() if k.endswith('_exact')):
        raise SystemExit('Arrays differ. Check the environment and the maximum absolute differences.')
