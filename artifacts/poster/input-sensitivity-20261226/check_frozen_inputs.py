"""Post-hoc input sensitivity of the frozen policies on recorded arrivals.

Run from the repository root with NumPy. The only output is CSV on stdout.
The queue still changes normally when the policy sees a fixed pressure level.
"""

import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
root = Path.cwd()
sys.path.insert(0, str(root / "ddos-lab"))
from q_policy_v4 import prior_table, extract_policy, assert_policy
from q_policy_v2 import ReplayV2, choose


def read(path):
    return json.loads(path.read_text())


def gz(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


qroot = root / "artifacts/qlearning"
old = qroot / "q-replay-v1-20261121/replay-inputs.json.gz"
final = qroot / "q-final-20261123"
spec = read(final / "selection.json")
for script in ["q_policy_v2.py", "q_policy_v4.py", "q_replay.py"]:
    assert sha(root / "ddos-lab" / script) == spec["code_sha256"][script]
assert sha(old) == spec["source_cache_sha256"]
validation = [e for e in gz(old)["episodes"] if e["split"] == "validation"]
ps = ("http", "syn", "udp")
man = prior_table()
assert np.array_equal(man, extract_policy(np.zeros((48, 3))))


def score(episodes, config, policy):
    result = {}
    for e in episodes:
        env = ReplayV2(e, config)
        while env.time < e["duration"]:
            env.step(choose(env, policy)[3])
        result[e["episode"]] = env.stats
    sums = {k: sum(r[k] for r in result.values()) for k in result[episodes[0]["episode"]]}
    assert (
        sums["probe_attempts"]
        == sums["probe_successes"] + sums["normal_limited"] + sums["normal_capacity_failed"]
    )
    return dict(
        n=sums["probe_attempts"],
        ok=sums["probe_successes"],
        completion=sums["probe_successes"] / sums["probe_attempts"],
        switch=sums["changes"] / sums["decisions"],
    ), result


def selection_key(item):
    po = item["table"]
    # Same first two criteria as frozen Q selection, then ties closest to the original policy.
    return (
        -item["metrics"]["completion"],
        item["metrics"]["switch"],
        int(np.count_nonzero(po != man)),
        tuple(map(int, po)),
    )


def policies(protocol):
    """Choose the constant bin of each input using only original validation data."""
    source = final / protocol / "policy.npy"
    assert sha(source) == spec["protocols"][protocol]["policy_sha256"]
    full = np.load(source, allow_pickle=False)
    assert_policy(full)
    cases = [e for e in validation if e["protocol"] == protocol]
    assert len(cases) == 6
    grid = full.reshape(4, 4, 3)
    config = spec["calibration"][protocol]
    rows = [("q_frozen", "", "", full), ("risk_prior", "", "", man)]
    for axis, label in [(0, "risk"), (1, "pressure")]:
        candidates = []
        for level in range(4):
            # Repeat one slice of the same policy across every value of this input.
            fixed = np.repeat(grid.take([level], axis=axis), 4, axis=axis).reshape(-1)
            assert_policy(fixed)
            metrics, _ = score(cases, config, fixed)
            candidates.append(dict(metrics=metrics, table=fixed, level=level))
        best = min(candidates, key=selection_key)
        for item in candidates:
            rows.append((label, item["level"], int(item is best), item["table"]))
    return rows


def main():
    choices = {p: policies(p) for p in ps}
    report = qroot / "q180-20261126/evaluation"
    cache_file = root / "artifacts/datasets/q-holdout180-20261126/replay-inputs.json.gz"
    assert sha(cache_file) == read(report / "summary.json")["cache_sha256"]
    test = gz(cache_file)
    assert test["calibration"] == spec["calibration"]
    assert test["frozen_selection_sha256"] == sha(final / "selection.json")
    assert all(e["split"] == "test" and e["duration"] == 180 for e in test["episodes"])
    original = gz(report / "episode-results.json.gz")
    fieldnames = [
        "protocol",
        "input_or_baseline",
        "fixed_bin",
        "selected_on_validation",
        "normal_attempts",
        "normal_completed",
        "completion_pct",
        "change_vs_full_pp",
        "full_better",
        "tied",
        "full_worse",
    ]
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(fieldnames)
    for p in ps:
        cases = [e for e in test["episodes"] if e["protocol"] == p]
        assert len(cases) == 18
        scores = {}
        full = None
        for label, level, selected, policy in choices[p]:
            key = policy.tobytes()
            if key not in scores:
                scores[key] = score(cases, spec["calibration"][p], policy)
            met, episodes = scores[key]
            if label in ("risk_prior", "q_frozen"):
                ref = {
                    r["episode"]: r
                    for r in original
                    if r["protocol"] == p and r["policy"] == label
                }
                assert set(ref) == set(episodes)
                for tag, counts in episodes.items():
                    assert all(ref[tag][k] == v for k, v in counts.items())
            if label == "q_frozen":
                full = episodes
            assert full and all(
                full[k]["probe_attempts"] == v["probe_attempts"] for k, v in episodes.items()
            )
            diff = [
                v["probe_successes"] - full[k]["probe_successes"] for k, v in episodes.items()
            ]
            writer.writerow(
                [
                    p,
                    label,
                    level,
                    selected,
                    met["n"],
                    met["ok"],
                    f"{100 * met['completion']:.6f}",
                    f"{100 * sum(diff) / met['n']:.6f}",
                    sum(d < 0 for d in diff),
                    sum(d == 0 for d in diff),
                    sum(d > 0 for d in diff),
                ]
            )


if __name__ == "__main__":
    main()
