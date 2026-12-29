"""Replay the archived test arrivals with shifted actions and scaled per-IP quotas.

Run from the repository root with python -B demo/balance_data.py. No training or
packet transmission. The standalone page uses the saved counts, not this module.
"""

import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ddos-lab"))
from qlearning.q_policy_v2 import ReplayV2, assert_policy, choose

ART = ROOT / "artifacts"
MODELS = ART / "qlearning/q-final-20261123"
INPUT = ART / "datasets/q-holdout180-20261126/replay-inputs.json.gz"
REFERENCE = ART / "qlearning/q180-20261126/evaluation"
DEST = ART / "qlearning/q-balance-20261229"
SCALES = (0.5, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 2.0)
FIELDS = ("probe_attempts", "probe_successes", "normal_limited", "normal_capacity_failed")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    with gzip.open(path, "rt") as source:
        return json.load(source)


def variants(policy, cal):
    # Action 0 is loose, 2 is strict. Every transition stays within one step
    # of this branch's previous action. Unscored IPs keep the default middle tier.
    old = np.arange(len(policy)) % 3
    for name, delta in [("one_stricter", 1), ("one_looser", -1)]:
        shifted = np.clip(
            policy.astype(int) + delta, np.maximum(0, old - 1), np.minimum(2, old + 1)
        )
        assert_policy(shifted)
        yield name, shifted, cal
    for factor in SCALES:
        yield f"scale_{factor}", policy, {**cal, "limits": [v * factor for v in cal["limits"]]}


def main():
    traces = load(INPUT)
    selection = json.loads((MODELS / "selection.json").read_text())
    assert traces["calibration"] == selection["calibration"]
    assert traces["frozen_selection_sha256"] == digest(MODELS / "selection.json")
    assert digest(INPUT) == json.loads((REFERENCE / "summary.json").read_text())["cache_sha256"]
    original = {
        (r["protocol"], r["episode"]): r
        for r in load(REFERENCE / "episode-results.json.gz")
        if r["policy"] == "q_frozen"
    }
    data = dict(
        source=digest(INPUT),
        selection=traces["frozen_selection_sha256"],
        scales=SCALES,
        start=5,
        end=180,
        counts={},
    )
    rows = []
    for p in ("http", "syn", "udp"):
        path = MODELS / p / "policy.npy"
        assert digest(path) == selection["protocols"][p]["policy_sha256"]
        policy = np.load(path, allow_pickle=False)
        sample = [e for e in traces["episodes"] if e["protocol"] == p]
        assert len(sample) == 18 and all(
            e["split"] == "test" and e["duration"] == 180 for e in sample
        )
        data["counts"][p] = {}
        for key, table, config in variants(policy, traces["calibration"][p]):
            # Count the same normal arrivals across all 18 episodes before dividing.
            totals = np.zeros((175, 4), dtype=np.int64)
            for e in sample:
                ref = original[p, e["episode"]]
                env = ReplayV2(e, config)
                for k in range(len(totals)):
                    assert env.time == k + 5
                    env.step(choose(env, table)[3])
                    totals[k] += [env.stats[name] for name in FIELDS]
                n, completed, limited, failed = [env.stats[name] for name in FIELDS]
                assert n == ref["probe_attempts"] == completed + limited + failed
                if key == "scale_1.0":
                    assert all(ref[name] == value for name, value in env.stats.items())
                rows.append([p, key, e["episode"], n, completed, limited, failed])
            data["counts"][p][key] = totals.tolist()
            print(p, key, totals[-1].tolist(), flush=True)
    DEST.mkdir(parents=True, exist_ok=True)
    with (DEST / "per-episode.csv").open("w", newline="") as f:
        write = csv.writer(f, lineterminator="\n")
        write.writerow(
            ["protocol", "scenario", "episode", "n", "completed", "limited", "queue_failed"]
        )
        write.writerows(rows)
    raw = json.dumps(data, separators=(",", ":")).encode()
    (DEST / "by-second.json.gz").write_bytes(gzip.compress(raw, mtime=0))


if __name__ == "__main__":
    main()
