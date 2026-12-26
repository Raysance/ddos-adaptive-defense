// Browser-side inference and queue replay. The training worker shares these functions.
'use strict';
async function unpack(encoded) {
  const bytes = Uint8Array.from(atob(encoded), (c) => c.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
}
const zeros = (n) => new Float64Array(n);
const sum = (x, y) => x.map((v, i) => v + y[i]);
const blank = () => [0, 0, 0, 0, 0, 0];
function normalize(net, x) {
  return [0, 1, 2].map((i) => (Math.log1p(x[i] ?? net.impute[i]) - net.mean[i]) / net.scale[i]);
}
function forward(w, x, a, b) {
  for (let j = 0; j < 32; j++)
    a[j] = Math.max(0, w.b0[j] + x[0] * w.W0[j] + x[1] * w.W0[32 + j] + x[2] * w.W0[64 + j]);
  for (let j = 0; j < 16; j++) {
    let y = w.b1[j];
    for (let i = 0; i < 32; i++) y += a[i] * w.W1[16 * i + j];
    b[j] = Math.max(0, y);
  }
  let y = w.b2[0];
  for (let j = 0; j < 16; j++) y += b[j] * w.W2[j];
  return 1 / (1 + Math.exp(-y));
}
function decodeEpisode(raw, net) {
  const { ips, events, windows, udp, split } = raw;
  const n = ips.length,
    a = zeros(32),
    b = zeros(16);
  const steps = windows.map((obs, k) => {
    const risk = zeros(n).fill(-1),
      input = Array(n),
      events = [];
    for (const [i, ...x] of obs) {
      input[i] = x;
      risk[i] = forward(net, normalize(net, x), a, b);
    }
    return { time: k + 5, input, risk, events, active: Array.from(risk.keys()).filter((i) => risk[i] >= 0) };
  });
  let ticks = 0;
  for (let j = 0; j < events.length; ) {
    ticks += events[j++];
    const code = events[j++],
      t = ticks / 4194304;
    steps[Math.floor(t) - 5].events.push([
      t,
      code & 63,
      udp ? events[j++] : 1,
      !!(code & 64),
      !!(code & 128),
    ]);
  }
  return { ips, n, steps, split, truth: raw.truth };
}
const riskBin = (r) => (r >= 0.25) + (r >= 0.5) + (r >= 0.75);
const loadBin = (l) => (l >= 0.3) + (l >= 0.6) + (l >= 0.9);
const stateId = (r, l, old) => 12 * riskBin(r) + 3 * loadBin(l) + old;
const prior = Array.from({ length: 48 }, (_, s) =>
  Math.max((s % 3) - 1, Math.min((s % 3) + 1, [0, 1, 1, 2][Math.floor(s / 12)])),
);
function initial(n) {
  return { free: 5, load: 0, prev: new Uint8Array(n).fill(1), history: Array.from({ length: n }, () => []) };
}
function decide(step, env, policy) {
  const actions = new Uint8Array(env.prev.length).fill(1);
  for (const i of step.active) actions[i] = policy[stateId(step.risk[i], env.load, env.prev[i])];
  return actions;
}
// Each snapshot holds only admitted events still in the one-second rolling window.
function advance(env, step, actions, cal, inspect = false, observe = null) {
  const counts = blank(),
    history = env.history.map((x) => x.slice()),
    n = history.length;
  const used = zeros(n),
    head = new Int32Array(n);
  const lane = inspect ? Array.from({ length: n }, () => [0, 0, 0]) : null;
  let free = env.free,
    switches = 0,
    normal = 0,
    normalAdmitted = 0,
    attack = 0;
  for (const i of step.active) switches += +(actions[i] !== env.prev[i]);
  for (let i = 0; i < n; i++) for (let j = 1; j < history[i].length; j += 2) used[i] += history[i][j];
  for (const event of step.events) {
    const [when, i, units, probe, bad] = event,
      h = history[i];
    let j = head[i];
    while (j < h.length && h[j] <= when - 1 + 1e-12) {
      used[i] -= h[j + 1];
      j += 2;
    }
    head[i] = j;
    const allowed = used[i] + units <= cal.limits[actions[i]] + 1e-9;
    const before = used[i];
    let served = false;
    if (allowed) {
      used[i] += units;
      h.push(when, units);
      const finish = Math.max(when, free) + units / cal.capacity;
      if (finish <= when + 1) {
        free = finish;
        served = true;
      }
    }
    if (observe) observe(i, when, units, before, allowed, served);
    if (probe) {
      counts[0]++;
      counts[served ? 1 : allowed ? 3 : 2]++;
      normal += units;
      if (allowed) normalAdmitted += units;
    }
    if (bad) {
      counts[4] += units;
      if (allowed) counts[5] += units;
      attack += units;
    }
    if (inspect) {
      lane[i][0] += units;
      if (allowed) lane[i][1] += units;
      if (served) lane[i][2] += units;
    }
  }
  for (let i = 0; i < n; i++) {
    const h = history[i];
    let j = head[i];
    while (j < h.length && h[j] <= step.time + 1e-12) j += 2;
    if (j) history[i] = h.slice(j);
  }
  return {
    counts,
    normal,
    normalAdmitted,
    attack,
    switches,
    lane,
    free,
    prev: actions,
    history,
    load: Math.max(0, Math.min(1, free - step.time - 1)),
  };
}
function replay(ep, model, policy) {
  let env = initial(ep.n),
    total = blank();
  const series = [];
  for (const step of ep.steps.slice(0, -1)) {
    const act = decide(step, env, policy);
    const next = advance(env, step, act, model.cal, true);
    total = sum(total, next.counts);
    // advance clones the rolling counters. Retain the immutable pre-decision
    // state so the inspector can change exactly one action for one second.
    series.push({
      snapshot: { free: env.free, prev: env.prev, history: env.history, load: env.load },
      act,
      prev: env.prev,
      load: env.load,
      after: next.load,
      counts: next.counts,
      total,
      lane: next.lane,
      normal: next.normal,
      normalAdmitted: next.normalAdmitted,
      attack: next.attack,
    });
    env = next;
  }
  return series;
}
function paired(ep, model, cat) {
  const base = replay(ep, model, prior),
    q = replay(ep, model, model.policy);
  for (const [rows, key] of [
    [base, 'base'],
    [q, 'q'],
  ]) {
    if (rows.at(-1).total.some((v, i) => v !== cat[key][i]))
      throw Error('回放结果与归档不一致 ' + cat.key + ' ' + key);
  }
  return { ep, base, q };
}

// Three dense layers, class-balanced binary cross-entropy, Adam. Fixed NumPy initialization and shuffle.
function fitMLP(data, model, report) {
  const w = data.init,
    keys = Object.keys(w),
    g = {},
    m = {},
    v = {};
  for (const key of keys) {
    w[key] = Float64Array.from(w[key]);
    g[key] = zeros(w[key].length);
    m[key] = zeros(w[key].length);
    v[key] = zeros(w[key].length);
  }
  const prepare = (r) => [normalize(model.net, r), r[3]];
  const train = data.train.map(prepare),
    val = data.val.map(prepare),
    n = train.length;
  const positives = train.reduce((t, r) => t + r[1], 0),
    weights = [n / 2 / (n - positives), n / 2 / positives];
  const a = zeros(32),
    b = zeros(16),
    da = zeros(32),
    db = zeros(16);
  let best = null,
    t = 0;
  for (let epoch = 1; epoch <= 300; epoch++) {
    const order = data.orders[+(epoch !== 1)];
    for (let k = 0; k < n; k += 64) {
      let sw = 0;
      for (const key of keys) g[key].fill(0);
      for (let o = k; o < Math.min(k + 64, n); o++) {
        const [x, y] = train[order[o]],
          weight = weights[y];
        const dy = (forward(w, x, a, b) - y) * weight;
        sw += weight;
        g.b2[0] += dy;
        for (let j = 0; j < 16; j++) {
          g.W2[j] += dy * b[j];
          db[j] = b[j] > 0 ? w.W2[j] * dy : 0;
          g.b1[j] += db[j];
        }
        for (let i = 0; i < 32; i++) {
          if (a[i] <= 0) continue;
          let z = 0;
          for (let j = 0; j < 16; j++) {
            const ix = i * 16 + j;
            z += w.W1[ix] * db[j];
            g.W1[ix] += a[i] * db[j];
          }
          da[i] = z;
          g.b0[i] += z;
          for (let j = 0; j < 3; j++) g.W0[j * 32 + i] += x[j] * z;
        }
      }
      t++;
      const lr = (0.003 * Math.sqrt(1 - 0.999 ** t)) / (1 - 0.9 ** t);
      for (const key of keys) {
        const reg = key[0] === 'W' ? 0.01 : 0,
          ww = w[key],
          mm = m[key],
          vv = v[key],
          gg = g[key];
        for (let j = 0; j < ww.length; j++) {
          const z = (gg[j] + reg * ww[j]) / sw;
          mm[j] = 0.9 * mm[j] + (1 - 0.9) * z;
          vv[j] = 0.999 * vv[j] + (1 - 0.999) * z * z;
          ww[j] -= (lr * mm[j]) / (Math.sqrt(vv[j]) + 1e-8);
        }
      }
    }
    let loss = 0,
      tn = 0,
      tp = 0,
      p = 0;
    for (const [x, y] of val) {
      const r = forward(w, x, a, b);
      loss -= Math.log(Math.max(Number.EPSILON, y ? r : 1 - r));
      p += y;
      if (y) tp += +(r >= 0.5);
      else tn += +(r < 0.5);
    }
    const score = 0.5 * (tp / p + tn / (val.length - p));
    loss /= val.length;
    if (!best || score > best.score || (score === best.score && loss < best.loss)) {
      best = { score, epoch, loss, weights: Object.fromEntries(keys.map((k) => [k, w[k].slice()])) };
    }
    report({ stage: 'mlp', epoch, loss, score, best: best.epoch });
    if (epoch >= 50 && epoch - best.epoch >= 35) break;
  }
  return best;
}

// Dynamic programming over monotone action tables, matching q_policy_v4.py.
function lattice() {
  const triples = [],
    slices = [];
  for (let a = 0; a <= 1; a++)
    for (let b = a; b <= 2; b++) for (let c = Math.max(b, 1); c <= 2; c++) triples.push([a, b, c]);
  function extend(x) {
    if (x.length === 12) {
      slices.push(x);
      return;
    }
    for (const t of triples)
      if (!x.length || t.every((u, j) => u >= x[x.length - 3 + j])) extend(x.concat(t));
  }
  extend([]);
  const pred = slices.map((x) =>
    slices.map((y, i) => (y.every((u, j) => u <= x[j]) ? i : -1)).filter((i) => i >= 0),
  );
  return { slices, pred };
}
function extract(q, grid) {
  const { slices, pred } = grid;
  let prev;
  for (let r = 0; r < 4; r++) {
    const curr = [];
    for (let i = 0; i < slices.length; i++) {
      let s = 0,
        tie = 0,
        path = [];
      const slice = slices[i];
      if (r) {
        let best = null;
        for (const j of pred[i]) {
          const row = prev[j];
          if (!best || row.s > best.s || (row.s === best.s && row.tie > best.tie)) best = row;
        }
        ({ s, tie, path } = best);
      }
      let local = 0;
      for (let j = 0; j < 12; j++) {
        const idx = r * 12 + j;
        local += q[idx * 3 + slice[j]];
        tie -= Math.abs(slice[j] - prior[idx]);
      }
      curr.push({ s: s + local, tie, path: path.concat(slice) });
    }
    prev = curr;
  }
  return prev.reduce((a, b) => (b.s > a.s || (b.s === a.s && b.tie > a.tie) ? b : a)).path;
}
function validatePolicy(val, policy, cal) {
  let n = 0,
    ok = 0,
    switches = 0,
    decisions = 0;
  for (const ep of val) {
    let env = initial(ep.n);
    for (const step of ep.steps.slice(0, -1)) {
      env = advance(env, step, decide(step, env, policy), cal);
      n += env.counts[0];
      ok += env.counts[1];
      switches += env.switches;
      decisions += step.active.length;
    }
  }
  return { success: ok / n, rate: switches / decisions };
}
function fitQ(data, model, report, weights) {
  const grid = lattice(),
    cal = model.cal;
  const trained = { ...model.net, ...weights };
  const eps = data.episodes.map((e) => decodeEpisode(e, trained));
  const train = eps.filter((e) => e.split === 'train'),
    val = eps.filter((e) => e.split === 'validation');
  let policy = prior,
    best = null;
  const q = zeros(144),
    visits = zeros(144);
  for (let pass = 1; pass <= 80; pass++) {
    const [order, draws] = data.draws[pass - 1];
    let k = 0,
      rewards = 0,
      steps = 0;
    for (const ix of order) {
      const ep = train[ix];
      let env = initial(ep.n);
      for (let j = 0; j < ep.steps.length - 1; j++) {
        const step = ep.steps[j],
          actions = decide(step, env, policy);
        const reward = (branch) =>
          (2 * branch.counts[1] - branch.counts[0] - 0.02 * branch.switches) / model.reference;
        if (!step.active.length) {
          env = advance(env, step, actions, cal);
        } else {
          const i = step.active[draws[k++]],
            old = env.prev[i],
            s = stateId(step.risk[i], env.load, old);
          const low = Math.max(0, old - 1),
            high = Math.min(2, old + 1);
          const behavior = draws[k++] < 1 - (0.95 * (pass - 1)) / 79 ? low + draws[k++] : actions[i];
          const targets = [],
            next = ep.steps[j + 1];
          let chosen;
          for (let a = low; a <= high; a++) {
            const act = actions.slice();
            act[i] = a;
            const branch = advance(env, step, act, cal);
            let continuation = 0;
            if (next.risk[i] >= 0) {
              const s2 = stateId(next.risk[i], branch.load, a);
              continuation = -Infinity;
              for (let h = Math.max(0, a - 1); h <= Math.min(2, a + 1); h++)
                continuation = Math.max(continuation, q[3 * s2 + h]);
            }
            targets[a] = reward(branch) + 0.9 * continuation;
            if (a === behavior) chosen = branch;
          }
          for (let a = low; a <= high; a++) {
            const id = 3 * s + a;
            q[id] += Math.min(0.2, 1 / Math.sqrt(++visits[id])) * (targets[a] - q[id]);
          }
          env = chosen;
        }
        rewards += reward(env);
        steps++;
      }
    }
    if (k !== draws.length) throw Error('随机序列与训练回合不符');
    policy = extract(q, grid);
    const metrics = pass % 5 === 0 ? validatePolicy(val, policy, cal) : null;
    if (
      metrics &&
      (!best ||
        metrics.success > best.success ||
        (metrics.success === best.success && metrics.rate < best.rate))
    ) {
      best = { ...metrics, pass, policy, q: q.slice() };
    }
    report({
      stage: 'q',
      pass,
      reward: rewards / steps,
      policy,
      success: metrics?.success,
      best: best?.pass,
    });
  }
  return best;
}
