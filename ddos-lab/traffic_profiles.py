"""Versioned, seeded workload shapes; shape is independent of the class label."""
import math
import random
from functools import lru_cache

MODES = ('steady', 'pulse')
RATE_STEP = .1
MODE_DWELL_SECONDS = (1.0, 32.0)
NORMAL_UDP_BYTE_BUDGET = (128, 8 * 1024)
ATTACK_UDP_BYTE_BUDGET = (48 * 1024, 64 * 1024)


def mode_schedule(rng, duration):
    """One alternating process; long draws can naturally cover an entire episode."""
    mode = rng.choice(MODES)
    steps = round(duration / RATE_STEP)
    start = 0
    segments = []
    while start < steps:
        dwell = math.exp(rng.uniform(*(math.log(x) for x in MODE_DWELL_SECONDS)))
        end = min(steps, start + math.ceil(dwell / RATE_STEP))
        segments.append({'start': round(start * RATE_STEP, 6),
                         'end': round(end * RATE_STEP, 6), 'mode': mode,
                         'sampled_dwell_seconds': dwell})
        start = end
        mode = 'pulse' if mode == 'steady' else 'steady'
    return segments


def switching_shape(rng, duration):
    segments = mode_schedule(rng, duration)
    segment_index = 0
    pulse_at, high, target, current, noise = 0.0, False, 1.0, 1.0, 0.0
    smoothing = rng.uniform(.08, .3)
    values = []
    for j in range(round(duration / RATE_STEP) + 1):
        t = j * RATE_STEP
        if segment_index + 1 < len(segments) and t >= segments[segment_index]['end']:
            segment_index += 1
            pulse_at = t
        mode = segments[segment_index]['mode']
        noise = .88 * noise + rng.gauss(0, .06)
        if mode == 'steady':
            target = math.exp(noise)
        elif t >= pulse_at:
            high = not high
            target = rng.uniform(1.3, 3.5) if high else rng.uniform(.05, .8)
            pulse_at = t + rng.uniform(.3, 2.5)
        current += (1 - math.exp(-RATE_STEP / smoothing)) * (target - current)
        values.append(max(.01, current))
    return values, segments


def mean_rate(actor):
    r = actor['rates']
    if actor.get('rate_interpolation') == 'linear':
        return sum((a + b) / 2 for a, b in zip(r, r[1:])) / (len(r) - 1)
    return sum(r) / len(r)


def payload_profile(rng, center=None):
    center = rng.uniform(128, 1100) if center is None else center
    width = rng.uniform(100, 500)
    low, high = max(64, round(center - width)), min(1200, round(center + width))
    return {'payload_range': [low, high], 'payload_mode': center,
            'payload_distribution': 'triangular_integer'}


@lru_cache(maxsize=4096)
def expected_udp_ip_bytes(low, high, mode):
    """Exact mean of actual IP replies under rounded triangular TXT sampling."""
    from mlp_common import dns_query, dns_response
    if low == high:
        return float(28 + len(dns_response(dns_query(0, low))))
    def cdf(x):
        if x <= low:
            return 0.0
        if x >= high:
            return 1.0
        if x <= mode:
            return (x - low) ** 2 / ((high - low) * (mode - low))
        return 1 - (high - x) ** 2 / ((high - low) * (high - mode))
    return sum((cdf(size + .5) - cdf(size - .5)) *
               (28 + len(dns_response(dns_query(0, size))))
               for size in range(low, high + 1))


def udp_cost(actor):
    return expected_udp_ip_bytes(*actor['payload_range'], actor['payload_mode'])


def scale_to_budget(group, target, cap=200, byte_budget=False):
    costs = [udp_cost(a) if byte_budget else 1 for a in group]
    def average(scale):
        return sum(mean_rate(a | {'rates': [min(cap, r * scale) for r in a['rates']]}) * cost
                   for a, cost in zip(group, costs))
    lo, hi = 0, target
    while average(hi) < target:
        hi *= 2
        if hi > 1e8:
            raise ValueError('Requested budget exceeds bounded source capacity')
    for _ in range(45):
        mid = (lo + hi) / 2
        if average(mid) < target:
            lo = mid
        else:
            hi = mid
    for a in group:
        a['rates'] = [min(cap, r * hi) for r in a['rates']]


def normal_actors(protocols, seed, duration):
    from mlp_common import POOLS
    rng = random.Random(seed)
    actors = []
    for protocol in protocols:
        ips = rng.sample(POOLS['normal_' + protocol], 6)
        low, high = NORMAL_UDP_BYTE_BUDGET if protocol == 'udp' else (.2, 20 if protocol == 'syn' else 40)
        for i, ip in enumerate(ips):
            # Stratified log-uniform sampling covers quiet and busy clients every round.
            base = math.exp(math.log(low) + (i + rng.random()) / 6 * math.log(high / low))
            values, segments = switching_shape(rng, duration)
            normalizer = mean_rate({'rates': values, 'rate_interpolation': 'linear'})
            actor = {'role': 'normal', 'protocol': protocol, 'ip': ip,
                           'rates': [min(100, base * v / normalizer) for v in values],
                           'rate_interpolation': 'linear', 'pattern': 'switching',
                           'mode_segments': segments,
                           'base_rate': base, 'seed': rng.randrange(2**31),
                           'reuse': [1, rng.randint(12, 100)], **payload_profile(rng)}
            if protocol == 'udp':
                actor['rates'] = values
                actor['target_byte_rate'] = base
                actor['expected_ip_bytes'] = udp_cost(actor)
                actor['base_rate'] = base / actor['expected_ip_bytes']
                scale_to_budget([actor], base, cap=100, byte_budget=True)
            actors.append(actor)
    return actors


def attack_actors(protocols, seed, difficulty, duration):
    from mlp_common import POOLS
    rng = random.Random(seed)
    actors = []
    for protocol in protocols:
        # Paired difficulties share total offered load: UDP IP bytes, other protocols events.
        budget_rng = random.Random(seed - difficulty * 1000000 + {'http': 101, 'syn': 202, 'udp': 303}[protocol])
        target_mean = budget_rng.uniform(*{'http': (90, 240), 'syn': (120, 300), 'udp': ATTACK_UDP_BYTE_BUDGET}[protocol])
        n = {1: 2, 2: 4, 3: 12}[difficulty]
        ips = rng.sample(POOLS['attack_' + protocol], n)
        envelope, segments = switching_shape(rng, duration)
        active = list(range(n)) if difficulty < 3 else rng.sample(range(n), 6)
        rotation_at = rng.uniform(1.5, 4.5)
        weights = [1.0] * n
        rates = [[] for _ in ips]
        for j, pressure in enumerate(envelope):
            if difficulty == 3 and j * RATE_STEP >= rotation_at:
                active = rng.sample(range(n), 6)
                rotation_at = j * RATE_STEP + rng.uniform(1.5, 4.5)
            if difficulty > 1:
                weights = [max(.05, w * math.exp(rng.gauss(0, .1))) for w in weights]
                if protocol == 'udp':
                    weights = [min(1.25, max(.75, w)) for w in weights]
            total = sum(weights[k] for k in active)
            for k in range(n):
                rates[k].append(pressure * weights[k] / total if k in active else 0.0)
        # UDP samples size first, then converts its byte budget into packet rates.
        payload = payload_profile(budget_rng)
        group = []
        for i, ip in enumerate(ips):
            group.append({'role': 'attack', 'protocol': protocol, 'ip': ip,
                          'rates': rates[i], 'rate_interpolation': 'linear', 'pattern': 'switching',
                          'mode_segments': segments,
                          'seed': rng.randrange(2**31), 'reuse': [1, rng.randint(12, 100)],
                          'complete_fraction': rng.uniform(*{1: (0, .2), 2: (.05, .5), 3: (.2, .85)}[difficulty]),
                          'repeat_fraction': rng.uniform(.01, .12), **payload})
        scale_to_budget(group, target_mean, byte_budget=protocol == 'udp')
        for a in group:
            a['episode_target_mean'] = target_mean
            a['budget_unit'] = 'victim_IP_bytes_per_second' if protocol == 'udp' else 'events_per_second'
            if protocol == 'udp':
                a['expected_ip_bytes'] = udp_cost(a)
                a['allocation_weight_bounds'] = [.75, 1.25]
        actors.extend(group)
    return actors
