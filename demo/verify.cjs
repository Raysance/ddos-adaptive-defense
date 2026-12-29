// Compare the JavaScript port to the independently archived Python results.
const fs = require('node:fs'),
  assert = require('node:assert/strict'),
  zlib = require('node:zlib');
const source = (name) => fs.readFileSync(__dirname + '/' + name, 'utf8').replaceAll('\r\n', '\n');
const engine = source('engine.js');
const api = Function(
  engine +
    '\n' +
    source('inspect.js') +
    '\nconst tiers = ["宽松","适中","严格"], colors = {};' +
    source('story.js').split('const story =')[0] +
    '\nreturn {storyData,unpack,decodeEpisode,paired,fitMLP,fitQ,scoreAt,knobIndex,branchAt,atPoint,qAt,initial,advance,decide}',
)();
const html = source('lab.html');
assert.doesNotMatch(html, /@@[A-Z]+@@/);
assert.doesNotMatch(
  html,
  /<nav |id="pager"|<script [^>]*src=|renderDetection\(|renderResults\(|renderFlows\(/,
);
assert(html.includes('<style>' + source('style.css') + '</style>'));
const app = [
  'app.js',
  'replay.js',
  'inspect.js',
  'training.js',
  'monitor.js',
  'story.js',
  'balance.js',
  'start.js',
]
  .map(source)
  .join('\n');
assert(html.includes('<script>' + app + '</script>'));
assert(html.includes('<script id="engine">' + engine + '</script>'));
const D = JSON.parse(html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
assert.equal(D.catalog.length, 54);
const root = __dirname + '/../artifacts/';
const balanceDir = root + 'qlearning/q-balance-20261229/';
const balanceArchive = JSON.parse(zlib.gunzipSync(fs.readFileSync(balanceDir + 'by-second.json.gz')));
assert.deepEqual(D.balance, balanceArchive);
// The presentation contains one short UDP prefix, with the same weights and
// shared controller as the lab. Its three percentages describe ALL UDP rounds.
function checkPresentation() {
  const page = source('index.html');
  assert.doesNotMatch(page, /@@[A-Z]+@@|<dialog|<nav |<a |<script [^>]*src=|new Worker|fetch\(/);
  assert.equal(page.match(/<button /g).length, 3);
  assert(page.includes('<style>' + source('present.css') + '</style>'));
  assert(page.includes('<script>' + source('present.js') + '</script>'));
  const core = page.match(/<script id="engine">([\s\S]*?)<\/script>/)[1];
  assert(engine.includes(core));
  const input = JSON.parse(page.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
  assert.equal(input.key, 'udp/udp-switching-d2-r01');
  for (const name of ['net', 'cal', 'policy']) assert.deepEqual(input.model[name], D.models.udp[name]);
  const raw = JSON.parse(zlib.gunzipSync(Buffer.from(D.traces[input.key], 'base64')));
  assert.deepEqual(input.clip.windows, raw.windows.slice(0, 3));
  assert.deepEqual(input.clip.events, raw.events.slice(0, 243 * 3));
  const episode = api.decodeEpisode(raw, input.model.net);
  const last = episode.steps[2].events[69];
  assert.deepEqual(last, [32679777 / 4194304, 5, 959, true, false]);
  const manual = D.catalog.filter((c) => c.p === 'udp').map((c) => c.base);
  assert.equal(manual.length, 18);
  assert.equal(input.rounds, manual.length);
  assert.deepEqual(
    input.manual,
    [0, 1, 2, 3].map((i) => manual.reduce((total, r) => total + r[i], 0)),
  );
  assert.equal(((100 * input.manual[1]) / input.manual[0]).toFixed(2), '75.21');
  const pair = api.paired(
    episode,
    input.model,
    D.catalog.find((c) => c.key === input.key),
  );
  const manualRow = pair.base[2];
  let denied = false;
  api.advance(
    manualRow.snapshot,
    episode.steps[2],
    manualRow.act,
    input.model.cal,
    false,
    (i, when, bytes, used, allowed) => {
      if (when === last[0] && i === last[1] && bytes === last[2]) denied = !allowed;
    },
  );
  assert(denied, 'The manual risk-only baseline must reject this exact normal packet');
  const keys = ['one_stricter', 'scale_1.0', 'one_looser'];
  assert.deepEqual(
    input.totals,
    keys.map((k) => D.balance.counts.udp[k].at(-1)),
  );
  const { packetComparison, compareOutcomes } = Function(
    core + '\n' + source('present.js').split('const data = JSON.parse')[0] +
      '\nreturn {packetComparison, compareOutcomes};',
  )();
  const comparison = compareOutcomes(input);
  assert.deepEqual(comparison, { total: 49516, saved: 4001, extraLate: 97, gain: 3904 });
  assert.equal(comparison.saved - comparison.extraLate, comparison.gain);
  assert.deepEqual(
    input.totals.map((r) => r.slice(2).map((x) => (100 * x / r[0]).toFixed(2))),
    [['37.05', '0.32'], ['12.27', '4.63'], ['3.72', '28.84']],
  );
  const rows = packetComparison(input);
  assert.deepEqual(rows.map((r) => [r.previous, Math.round(100 * r.pressure)]), [[1, 21], [0, 42], [0, 88]]);
  assert.equal(rows[1].pressure, pair.q[2].load);
  assert.equal(rows[1].previous, pair.q[2].prev[last[1]]);
  assert.deepEqual(
    rows.map((r) => [r.tier, r.remaining, r.allowed, r.served]),
    [
      [2, 99, false, false],
      [1, 1805, true, true],
      [0, 5343, true, false],
    ],
  );
  assert(rows.every((r) => r.size === 959 && r.risk === rows[0].risk && r.risk >= 0.75));
  assert.equal(Math.round(rows[1].duration * 1000), 467);
  assert.equal(Math.round(rows[2].duration * 1000), 1041);
  assert.deepEqual(
    rows.map((r) => (r.rate * 100).toFixed(2)),
    ['62.62', '83.09', '67.44'],
  );
  console.log('verified one-screen replay against the complete UDP trace and all 18 episode totals');
}
checkPresentation();
const balanceCases = new Map(
  fs
    .readFileSync(balanceDir + 'per-episode.csv', 'utf8')
    .trim()
    .split(/\r?\n/)
    .slice(1)
    .map((line) => {
      const [p, scenario, episode, ...totals] = line.split(',');
      return [[p, scenario, episode].join('/'), totals.map(Number)];
    }),
);
assert.equal(balanceCases.size, 540);

// Replay each branch independently with the browser engine, then check all
// cumulative statistics used by the timeline against Python's per-second data.
function checkBalance(ep, model, cat, totals) {
  const [p, name] = cat.key.split('/');
  for (const [scenario, rows] of Object.entries(totals)) {
    const shift = scenario === 'one_stricter' ? 1 : scenario === 'one_looser' ? -1 : 0;
    const factor = shift ? 1 : Number(scenario.slice('scale_'.length));
    const cal = { ...model.cal, limits: model.cal.limits.map((v) => v * factor) };
    let env = api.initial(ep.n);
    const local = [0, 0, 0, 0];
    assert.equal(ep.steps.length - 1, rows.length);
    for (let k = 0; k < rows.length; k++) {
      const step = ep.steps[k];
      const action = api.decide(step, env, model.policy);
      if (shift) {
        for (const i of step.active) {
          const target = Math.min(2, Math.max(0, action[i] + shift));
          action[i] = env.prev[i] + Math.sign(target - env.prev[i]);
        }
      }
      env = api.advance(env, step, action, cal);
      for (let j = 0; j < local.length; j++) {
        local[j] += env.counts[j];
        rows[k][j] += local[j];
      }
    }
    assert.deepEqual(local, balanceCases.get([p, scenario, name].join('/')));
    assert.equal(local[0], cat.q[0]);
  }
}
const raw = JSON.parse(
  zlib.gunzipSync(fs.readFileSync(root + 'qlearning/q180-20261126/evaluation/second-results.json.gz')),
);
const seconds = new Map(raw.map((r) => [[r.protocol, r.episode, r.policy, r.second].join('/'), r]));
const keys = [
  'probe_attempts',
  'probe_successes',
  'normal_limited',
  'normal_capacity_failed',
  'attack_units',
  'attack_admitted_units',
];
(async () => {
  for (const p of ['udp', 'http', 'syn']) {
    const model = D.models[p],
      data = await api.unpack(D.training[p]);
    const t0 = performance.now();
    const mh = [],
      qh = [];
    const ml = api.fitMLP(data, model, (r) => mh.push(r));
    const t1 = performance.now();
    const q = api.fitQ(data, model, (r) => qh.push(r), ml.weights);
    const t2 = performance.now();
    const worst = Math.max(...mh.map((r, i) => Math.abs(r.loss - model.mloss[i])));
    console.log(
      p,
      'MLP(ms)',
      (t1 - t0).toFixed(0),
      'epoch',
      ml.epoch,
      'expected',
      model.epoch,
      'loss diff',
      worst,
      'Q(ms)',
      (t2 - t1).toFixed(0),
      'pass',
      q.pass,
      'actions matched',
      q.policy.filter((x, i) => x === model.policy[i]).length,
    );
    assert.equal(mh.length, model.mloss.length);
    assert.equal(ml.epoch, model.epoch);
    assert(worst < 1e-7);
    for (const k of Object.keys(ml.weights))
      assert(ml.weights[k].every((v, i) => Math.abs(v - model.net[k][i]) < 1e-7));
    assert.equal(q.pass, model.best);
    assert.deepEqual(q.policy, model.policy);
    const csv = fs
      .readFileSync(root + 'qlearning/q-final-20261123/' + p + '/qtable.csv', 'utf8')
      .trim()
      .split('\n')
      .slice(1);
    assert(
      csv.flatMap((r) => r.split(',').slice(3, 6).map(Number)).every((v, i) => Math.abs(v - q.q[i]) < 1e-9),
    );
    assert(qh.every((r, i) => Math.abs(r.reward - model.qreward[i]) < 1e-11));
    assert(
      qh
        .filter((r) => r.success !== undefined)
        .every((r, i) => Math.abs(r.success - model.qhist[i + 1][1]) < 1e-11),
    );
    let total = 0,
      windows = 0,
      checks = 0;
    const t3 = performance.now();
    const reference = D.balance.counts[p];
    const pool = Object.fromEntries(
      Object.keys(reference).map((key) => [key, Array.from({ length: 175 }, () => [0, 0, 0, 0])]),
    );
    assert.equal(Object.keys(pool).length, 10);
    for (const cat of D.catalog.filter((c) => c.p === p)) {
      const ep = api.decodeEpisode(await api.unpack(D.traces[cat.key]), model.net);
      checkBalance(ep, model, cat, pool);
      const pair = api.paired(ep, model, cat);
      if (cat.key === 'udp/mixed-switching-d2-r00') {
        const shot = api.storyData(pair, model, '10.99.0.60');
        assert.equal(shot.size, 600);
        assert.equal(shot.when.toFixed(3), '6.443');
        assert.equal(shot.score.toFixed(3), '0.344');
        assert.deepEqual(
          shot.lanes.map((l) => [l.hit.used, l.limit, l.hit.served, l.done, l.events.length]),
          [
            [5663, 6150, false, 12, 15],
            [5663, 12300, true, 15, 15],
          ],
        );
        assert.deepEqual(
          shot.lanes.map((l) => l.totals.at(-1).slice(0, 2)),
          [
            [3309, 2798],
            [3309, 3034],
          ],
        );
      }
      for (const [k, r] of pair.q.entries()) {
        const step = ep.steps[k],
          j = api.knobIndex(p);
        assert(step.active.length > 0);
        assert(r.normalAdmitted >= 0 && r.normalAdmitted <= r.normal);
        for (const i of step.active) {
          const x = step.input[i],
            pred = api.scoreAt(model.net, x, j, x[j] ?? model.net.impute[j]);
          assert.equal(pred, step.risk[i]);
          assert.equal(api.qAt(model, r, pred, i), r.act[i]);
          windows++;
        }
        const i = step.active[k % step.active.length],
          before = JSON.stringify(r.snapshot);
        const trial = api.branchAt(pair, k, i, model, r.act[i] === 1 ? 0 : 1);
        const original = api.branchAt(pair, k, i, model, r.act[i]);
        assert.deepEqual(original.counts, r.counts);
        assert.deepEqual(
          original.events.map((e) => e.when),
          trial.events.map((e) => e.when),
        );
        assert.equal(JSON.stringify(r.snapshot), before);
        for (const row of [original, trial]) {
          const history = r.snapshot.history[i];
          const log = [];
          for (let n = 0; n < history.length; n += 2) log.push([history[n], history[n + 1]]);
          for (const e of row.events) {
            const used = log.reduce((v, [t, size]) => v + (t > e.when - 1 + 1e-12 ? size : 0), 0);
            assert.equal(e.used, used);
            assert.equal(e.allowed, used + e.size <= model.cal.limits[row.tier] + 1e-9);
            if (e.allowed) log.push([e.when, e.size]);
          }
        }
        checks++;
      }
      for (const [policy, arr] of [
        ['risk_prior', pair.base],
        ['q_frozen', pair.q],
      ])
        arr.forEach((r, i) => {
          const expected = seconds.get([cat.key, policy, i + 5].join('/'));
          assert.deepEqual(
            r.counts,
            keys.map((k) => expected[k]),
          );
          assert(Math.abs(r.after - expected.mean_queue_pressure) < 1e-10);
          total++;
        });
    }
    assert.deepEqual(pool, reference);
    console.log('verified', p, '10 policy variants × 175 cumulative time points');
    console.log(
      'verified',
      total,
      'one-second results. Replay time, 18 pairs (ms)',
      (performance.now() - t3).toFixed(0),
    );
    console.log('verified', windows, 'unmodified feature inputs and', checks, 'isolated decisions');
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
