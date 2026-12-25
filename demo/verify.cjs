// Compare the JavaScript port to the independently archived Python results.
const fs = require('node:fs'),
  assert = require('node:assert/strict'),
  zlib = require('node:zlib');
const source = (name) => fs.readFileSync(__dirname + '/' + name, 'utf8').replaceAll('\r\n', '\n');
const engine = source('engine.js');
const api = Function(engine + '\nreturn {unpack,decodeEpisode,paired,fitMLP,fitQ,forward,normalize}')();
const html = fs.readFileSync(__dirname + '/../output/demo/ddos-lab.html', 'utf8');
assert(
  fs.readFileSync(__dirname + '/index.html', 'utf8') === html,
  'Both HTML entry points must contain the complete standalone demo. Run python demo/build.py.',
);
assert.doesNotMatch(html, /@@[A-Z]+@@/);
assert(html.includes('<style>' + source('style.css') + '</style>'));
const app = ['app.js', 'replay.js', 'results.js', 'training.js', 'start.js'].map(source).join('\n');
assert(html.includes('<script>' + app + '</script>'));
assert(html.includes('<script id="engine">' + engine + '</script>'));
const D = JSON.parse(html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const root = __dirname + '/../artifacts/';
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
    let total = 0;
    const t3 = performance.now();
    for (const cat of D.catalog.filter((c) => c.p === p)) {
      const ep = api.decodeEpisode(await api.unpack(D.traces[cat.key]), model.net);
      const pair = api.paired(ep, model, cat);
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
    console.log(
      'verified',
      total,
      'one-second results. Replay time, 18 pairs (ms)',
      (performance.now() - t3).toFixed(0),
    );
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
