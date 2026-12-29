"""Build the standalone demo and local export bundle."""

import zipfile

from pathlib import Path
import json, csv, base64, gzip, hashlib, sys, math
from collections import defaultdict
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
A = ROOT / "artifacts"
SHORT = A / "datasets/mlp-v4-20261121"
LONG = A / "datasets/q-holdout180-20261126"
M = A / "mlp/mlp-v4-20261121"
Q = A / "qlearning/q-final-20261123"
POL = A / "qlearning/q-v4-20261123"
OLD = A / "qlearning/q-replay-v1-20261121"
RESULT = A / "qlearning/q180-20261126/evaluation"
BALANCE = A / "qlearning/q-balance-20261229/by-second.json.gz"
PROTOS = ["http", "syn", "udp"]
SCRIPTS = ["app.js", "replay.js", "inspect.js", "training.js", "monitor.js", "story.js", "balance.js", "start.js"]


def read(p):
    if p.suffix == ".gz":
        with gzip.open(p) as f:
            return json.load(f)
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def blob(x):
    return base64.b64encode(
        gzip.compress(compact(x).encode(), compresslevel=5, mtime=0)
    ).decode()


def rows(p):
    with open(p, newline="") as f:
        yield from csv.DictReader(f)


def gen():
    meta = read(Q / "selection.json")
    models = {}
    train = {}
    shortrows = defaultdict(lambda: defaultdict(list))
    fields = read(SHORT / "feature-schema.json")["features"]

    def feats(r):
        return [
            float(r[k]) if r[k] and math.isfinite(float(r[k])) else None
            for k in fields[r["protocol"]]
        ]

    trainwindows = defaultdict(lambda: defaultdict(dict))
    for r in rows(SHORT / "features.csv"):
        if r["split"] == "test":
            continue
        shortrows[r["protocol"]][r["split"]].append(feats(r) + [int(r["label"])])
        trainwindows[r["protocol"], r["episode"]][int(r["window_end"])][r["ip"]] = (
            feats(r),
            0,
        )
    draws = read(HERE / "draws.json.gz")
    assert sha(OLD / "replay-inputs.json.gz") == meta["source_cache_sha256"]
    old = read(OLD / "replay-inputs.json.gz")
    for p in PROTOS:
        d = M / (p + "-train-mixed_full")
        config = read(d / "config.json")
        assert config["dataset_sha256"] == sha(SHORT / "features.csv")
        ar = np.load(d / "weights.npz", allow_pickle=False)
        net = {k: v.ravel().tolist() for k, v in ar.items()}
        q = meta["protocols"][p]
        assert q["policy_sha256"] == sha(Q / p / "policy.npy")
        assert q["qtable_sha256"] == sha(Q / p / "qtable.npy")
        policy = np.load(Q / p / "policy.npy").tolist()
        visits = np.load(Q / p / "visits.npy").sum(axis=1).tolist()
        mh = read(d / "training-history.json")
        qh = read(POL / p / "training-history.json")
        models[p] = dict(
            net=net,
            policy=policy,
            visits=visits,
            cal=meta["calibration"][p],
            epoch=config["selected_epoch"],
            best=q["selected_pass"],
            n=config["training_samples"],
            nv=config["validation_samples"],
            mloss=[x["validation_log_loss"] for x in mh],
            mbal=[x["validation_balanced_accuracy"] for x in mh],
            qhist=[
                [x["pass"], x["validation"]["normal_success"]]
                for x in qh
                if "validation" in x
            ],
            qreward=[x["training_mean_reward"] for x in qh[1:]],
            reference=q["reference_rate"],
        )
        # scikit-learn partial_fit with an integer seed resets the shuffle RNG on later calls.
        init = {}
        rng = np.random.RandomState(config["seed"])
        for i, (ni, no) in enumerate(((3, 32), (32, 16), (16, 1))):
            b = np.sqrt(6 / (ni + no))
            init["W" + str(i)] = rng.uniform(-b, b, ni * no).tolist()
            init["b" + str(i)] = rng.uniform(-b, b, no).tolist()
        n = len(shortrows[p]["train"])
        orders = [
            rng.permutation(n).tolist(),
            np.random.RandomState(config["seed"]).permutation(n).tolist(),
        ]
        # Training and validation inputs only. No selected actions, Q scores or test events.
        train[p] = blob(
            dict(
                init=init,
                orders=orders,
                train=shortrows[p]["train"],
                val=shortrows[p]["validation"],
                draws=draws[p],
                episodes=[
                    pack(e, trainwindows[p, e["episode"]])
                    for e in old["episodes"]
                    if e["protocol"] == p and e["split"] in ["train", "validation"]
                ],
            )
        )
    extras = defaultdict(lambda: defaultdict(dict))
    for r in rows(LONG / "features.csv"):
        extras[(r["protocol"], r["episode"])][int(r["window_end"])][r["ip"]] = (
            feats(r),
            int(r["label"]),
        )
    hold = read(LONG / "replay-inputs.json.gz")
    assert (
        hold["frozen_selection_sha256"] == sha(Q / "selection.json")
        and sha(LONG / "features.csv") == hold["source_features_sha256"]
    )
    pairs = {
        (r["protocol"], r["episode"], r["policy"]): r
        for r in read(RESULT / "episode-results.json.gz")
    }
    traces = {}
    catalog = []
    for e in sorted(hold["episodes"], key=lambda e: (e["protocol"], e["episode"])):
        p, name = e["protocol"], e["episode"]
        key = p + "/" + name
        packed = pack(e, extras[p, name])
        traces[key] = blob(packed)

        def counts(method):
            r = pairs[p, name, method]
            return [
                int(r[k])
                for k in [
                    "probe_attempts",
                    "probe_successes",
                    "normal_limited",
                    "normal_capacity_failed",
                    "attack_units",
                    "attack_admitted_units",
                ]
            ]

        catalog.append(
            dict(
                key=key,
                p=p,
                d=e["difficulty"],
                mixed=name.startswith("mixed"),
                rep=int(name[-2:]) + 1,
                base=counts("risk_prior"),
                q=counts("q_frozen"),
            )
        )
    assert len(traces) == 54
    return dict(models=models, catalog=catalog, traces=traces, training=train)


def pack(e, features):
    ips = sorted(set(x[1] for x in e["events"]))
    ii = {ip: i for i, ip in enumerate(ips)}
    assert len(ips) < 64
    # Unix seconds were subtracted in float64. One tick is 2**-22 seconds, lossless here.
    ticks = 0
    flat = []
    udp = e["protocol"] == "udp"
    for t, ip, u, probe, attack in e["events"]:
        if t < 5:
            continue
        at = round(t * 4194304)
        assert at / 4194304 == t
        flat.extend([at - ticks, ii[ip] + 64 * int(probe) + 128 * int(attack)])
        if udp:
            flat.append(int(u))
        else:
            assert u == 1
        ticks = at
    windows = []
    truth = []
    for t in range(5, e["duration"] + 1):
        obs = e["scores"].get(str(t), {})
        assert obs.keys() == features[t].keys()
        windows.append([[ii[ip], *features[t][ip][0]] for ip in obs if ip in ii])
        if e["split"] == "test":
            truth.append([ii[ip] for ip in obs if ip in ii and features[t][ip][1]])
    return dict(
        ips=ips, events=flat, windows=windows, udp=udp, split=e["split"], truth=truth
    )


def balance_data(catalog):
    result = read(BALANCE)
    assert result["selection"] == sha(Q / "selection.json")
    assert result["source"] == sha(LONG / "replay-inputs.json.gz")
    for p in PROTOS:
        sample = [c["q"] for c in catalog if c["p"] == p]
        assert len(sample) == 18
        methods = result["counts"][p]
        ref = methods["scale_1.0"]
        assert ref[-1] == [sum(row[k] for row in sample) for k in range(4)]
        for series in methods.values():
            assert len(series) == len(ref) == result["end"] - result["start"]
            assert all(n == ref[i][0] == ok + limited + late
                       for i, (n, ok, limited, late) in enumerate(series))
    return result


def presentation(data):
    """Only the UDP prefix needed to replay one observed normal arrival."""
    key = "udp/udp-switching-d2-r01"
    tick = 32679777  # 7.791465997695923 s on the source capture clock.
    raw = json.loads(gzip.decompress(base64.b64decode(data["traces"][key])))
    assert raw["udp"] and raw["split"] == "test"
    events = raw["events"]
    at = 0
    for i in range(0, len(events), 3):
        at += events[i]
        if at >= tick:
            break
    assert at == tick and events[i + 1] >> 6 == 1 and events[i + 2] == 959
    # The per-IP histories use opaque indices. Do not include IP addresses.
    steps = tick // 4194304 - data["balance"]["start"] + 1
    clip = dict(ips=list(range(len(raw["ips"]))), events=events[:i + 3],
                windows=raw["windows"][:steps], udp=True)
    model = {k: data["models"]["udp"][k] for k in ("net", "cal", "policy")}
    counts = data["balance"]["counts"]["udp"]
    totals = [counts[k][-1] for k in ("one_stricter", "scale_1.0", "one_looser")]
    manual = [c["base"] for c in data["catalog"] if c["p"] == "udp"]
    reference = [sum(row[i] for row in manual) for i in range(4)]
    assert len(manual) == 18 and all(row[0] == reference[0] for row in totals)
    assert reference[0] == sum(reference[1:])
    engine = (HERE / "engine.js").read_text(encoding="utf-8")
    # Share the feature scorer, decisions and queue code with the full lab.
    engine = engine[engine.index("const zeros ="):engine.index("function replay(")]
    return render("present.html.in", {
        "STYLE": (HERE / "present.css").read_text(encoding="utf-8"),
        "ENGINE": engine,
        "APP": (HERE / "present.js").read_text(encoding="utf-8"),
        "DATA": compact(dict(key=key, clip=clip, model=model, totals=totals,
                             manual=reference, rounds=len(manual))),
    })


def render(filename, values):
    template = (HERE / filename).read_text(encoding="utf-8")
    for key, value in values.items():
        marker = "@@" + key + "@@"
        if template.count(marker) != 1:
            raise ValueError(f"Expected exactly one {marker} in {filename}")
        template = template.replace(marker, value)
    return template.encode("utf-8")


def main():
    cache = ROOT / "tmp/demo/data.json"
    cache.parent.mkdir(exist_ok=True, parents=True)
    if "--reuse" not in sys.argv or not cache.exists():
        cache.write_text(compact(gen()))
    data = read(cache)
    data["balance"] = balance_data(data["catalog"])
    lab = render("page.html.in", {
        "STYLE": (HERE / "style.css").read_text(encoding="utf-8"),
        "ENGINE": (HERE / "engine.js").read_text(encoding="utf-8"),
        "APP": "\n".join((HERE / name).read_text(encoding="utf-8") for name in SCRIPTS),
        "DATA": compact(data),
    })
    show = presentation(data)
    for dest, page in [(HERE / "index.html", show), (HERE / "lab.html", lab),
                       (ROOT / "output/demo/ddos-lab.html", show)]:
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(page)
        print(dest, round(len(page) / 1e6, 2), "MB")
    with zipfile.ZipFile(ROOT / "output/demo/DDoS-Demo-mac.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
        for item in ("index.html", "lab.html", "server.py", "启动演示.command"):
            bundle.write(HERE / item, item)


if __name__ == "__main__":
    main()
