"""Small official TabM adapter; the feature whitelist is identical to the frozen MLP."""
import json
from pathlib import Path

import joblib
import numpy as np
import torch
from tabm import TabM

from mlp_common import FEATURES


ARCHITECTURE = dict(n_num_features=3, d_out=1, n_blocks=2, d_block=64,
                    dropout=0.0, k=32, arch_type='tabm', activation='ReLU',
                    start_scaling_init='random-signs')


def matrix(rows, features):
    return np.array([[float(r[f]) if r[f] else np.nan for f in features] for r in rows])


@torch.inference_mode()
def predict_tensor(model, x, batch_size=512):
    model.eval()
    # Classification ensembles average probabilities, not logits.
    return np.concatenate([model(batch).squeeze(-1).sigmoid().mean(dim=1).cpu().numpy()
                           for batch in x.split(batch_size)])


class TabMRisk:
    def __init__(self, folder):
        folder = Path(folder)
        self.config = json.loads((folder / 'config.json').read_text())
        self.features = self.config['features']
        assert self.features == FEATURES[self.config['protocol']]
        self.preprocessing = joblib.load(folder / 'preprocessing.joblib')
        self.model = TabM.make(**self.config['architecture'])
        self.model.load_state_dict(torch.load(folder / 'weights.pt', map_location='cpu', weights_only=True))
        self.model.eval()

    def predict(self, rows):
        x = self.preprocessing.transform(matrix(rows, self.features))
        return predict_tensor(self.model, torch.as_tensor(x, dtype=torch.float32))
