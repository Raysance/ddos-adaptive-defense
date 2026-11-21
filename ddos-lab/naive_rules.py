"""One normal-training P95 threshold per protocol, without validation tuning."""
import math

RULE_FEATURES = {
    'http': ('request_rate', 'requests/s'),
    'syn': ('syn_rate', 'SYN/s'),
    'udp': ('byte_rate', 'IP bytes/s'),
}


def calibrate_normal_p95(rows, protocol):
    feature, unit = RULE_FEATURES[protocol]
    values = sorted(float(r[feature]) for r in rows
                    if r['protocol'] == protocol and r['split'] == 'train' and int(r['label']) == 0)
    if not values or any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError(f'{protocol}: expected finite nonnegative normal-training rates')
    rank = math.ceil(.95 * len(values))
    return dict(protocol=protocol, feature=feature, unit=unit, threshold=values[rank - 1],
                operator='>', calibration='normal_training_p95_nearest_rank', quantile=.95,
                normal_training_samples=len(values), rank=rank)


def predict_rule(rows, rule):
    values = [float(r[rule['feature']]) for r in rows]
    if any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError('Expected finite nonnegative rates for rule evaluation')
    return [int(v > rule['threshold']) for v in values]
