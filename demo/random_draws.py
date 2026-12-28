"""Export only the seeded random draws used by the original NumPy training loop."""

import gzip
import json
import sys
import time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ddos-lab"))
from qlearning.q_policy_v4 import extract_policy, prior_table, train_pass
from qlearning.train_q_v4 import digest


class Draws:
    def __init__(self, seed):
        self.generator = np.random.default_rng(seed)
        self.steps = []

    def permutation(self, n):
        order = self.generator.permutation(n)
        self.steps.append([order.tolist(), []])
        return order

    def choice(self, choices):
        index = int(self.generator.choice(len(choices)))
        self.steps[-1][1].append(index)
        return choices[index]

    def random(self):
        u = self.generator.random()
        self.steps[-1][1].append(float(u))
        return u


def main():
    qa = ROOT / "artifacts/qlearning"
    final = qa / "q-final-20261123"
    run = qa / "q-v4-20261123"
    spec = json.loads((final / "selection.json").read_text())
    source = qa / "q-replay-v1-20261121/replay-inputs.json.gz"
    assert digest(source) == spec["source_cache_sha256"]
    with gzip.open(source) as fd:
        episodes = json.load(fd)["episodes"]
    results = {}
    for i, p in enumerate(("http", "syn", "udp")):
        train = [e for e in episodes if e["protocol"] == p and e["split"] == "train"]
        ref = spec["protocols"][p]["reference_rate"]
        rng = Draws(spec["seed"] + i)
        policy = prior_table()
        q = np.zeros((48, 3))
        visits = np.zeros((48, 3), dtype=int)
        start = time.monotonic()
        for k in range(80):
            train_pass(
                train,
                spec["calibration"][p],
                q,
                policy,
                visits,
                ref,
                rng,
                1 - 0.95 * k / 79,
            )
            policy = extract_policy(q)
            if k + 1 == spec["protocols"][p]["selected_pass"]:
                assert np.allclose(
                    q, np.load(final / p / "qtable.npy"), atol=1e-11, rtol=0
                )
                assert np.array_equal(policy, np.load(final / p / "policy.npy"))
        assert np.allclose(q, np.load(run / p / "qtable-final.npy"), atol=1e-11, rtol=0)
        results[p] = rng.steps
        print(
            p,
            "80 training passes (no validation), seconds:",
            round(time.monotonic() - start, 2),
            flush=True,
        )
    data = json.dumps(results, separators=(",", ":")).encode()
    (ROOT / "demo/draws.json.gz").write_bytes(gzip.compress(data, mtime=0))


if __name__ == "__main__":
    main()
