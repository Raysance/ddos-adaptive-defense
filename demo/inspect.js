// Experiments use one IP, one decision instant and the same frozen models.
// Labels are read for the original window's caption only, never for picking a case.
const rateIndex = (p) => (p === 'udp' ? 1 : 0);
const knobIndex = (p) => (p === 'udp' ? 2 : 1);
const sampleUnit = (p) => (p === 'http' ? '次请求' : '个包');
const unitFor = (p) => (p === 'http' ? '次' : p === 'syn' ? '包' : 'B');
function scoreAt(net, observed, j, value) {
  const x = observed.slice();
  x[j] = value;
  return forward(net, normalize(net, x), zeros(32), zeros(16));
}
function qAt(m, r, score, i) {
  return m.policy[stateId(score, r.load, r.prev[i])];
}
function atPoint(pair, k, i, m, p, kind) {
  const s = pair.ep.steps[k],
    r = pair.q[k];
  if (kind === 'mlp') {
    const rateAlarm = s.input[i][rateIndex(p)] > m.cal.per_ip_p95;
    return rateAlarm !== s.risk[i] >= 0.5;
  }
  const fallback = prior[stateId(s.risk[i], r.load, r.prev[i])];
  if (!r.lane[i][0] || r.act[i] === fallback) return false;
  // The selected alternative must change an admission, in either direction.
  // Never rank or filter these cases by success, class, or net benefit.
  const first = branchAt(pair, k, i, m, r.act[i]),
    second = branchAt(pair, k, i, m, fallback);
  return first.events.some((e, j) => e.allowed !== second.events[j].allowed);
}
// Replay one second twice. All other IPs keep their Q action, and neither branch
// writes to the initial queue, admission history or displayed time series.
function branchAt(pair, k, i, m, tier) {
  const q = pair.q[k],
    s = pair.ep.steps[k],
    act = q.act.slice(),
    events = [];
  act[i] = tier;
  const result = advance(q.snapshot, s, act, m.cal, false, (j, when, size, used, allowed, served) => {
    if (i === j) events.push({ when, size, used, allowed, served });
  });
  return { tier, counts: result.counts, events, through: events.filter((e) => e.allowed).length };
}
function initialSource(kind) {
  const st = active.ep.steps[S.k],
    valid = st.active;
  const conflict = valid.find((i) => atPoint(active, S.k, i, model(), S.p, kind));
  if (conflict != null) return conflict;
  if (kind === 'mlp')
    return valid.reduce((i, j) => (Math.abs(st.risk[i] - 0.5) <= Math.abs(st.risk[j] - 0.5) ? i : j));
  return valid.reduce((i, j) => (active.q[S.k].lane[i][0] >= active.q[S.k].lane[j][0] ? i : j));
}
function selectedSource() {
  const st = active.ep.steps[S.k],
    r = active.q[S.k],
    ips = active.ep.ips;
  let i = ips.indexOf(S.ip);
  if (!st.active.includes(i)) {
    i = initialSource(S.page);
    S.ip = ips[i];
    clearTrial();
  }
  const opts = st.active.join(',');
  if (!$('ip') || $('ip').dataset.options !== opts) {
    $('srcSelect').innerHTML = dropdown(
      'ip',
      st.active.map((j) => [ips[j], ips[j]]),
      S.ip,
      '观察的来源 IP',
    );
    $('ip').dataset.options = opts;
  }
  $('ip').value = S.ip;
  const actual = active.ep.truth[S.k].includes(i);
  $('sourceLabel').innerHTML = S.what
    ? '<span class="red">假设输入</span>'
    : actual
      ? '<span class="red">攻击样本</span>'
      : '<span class="teal">正常样本</span>';
  return { i, st, x: st.input[i], score: st.risk[i], r, actual };
}
function findDifference(kind) {
  setPlay(false);
  const ip = active.ep.ips.indexOf(S.ip),
    n = active.q.length;
  for (let offset = 0; offset <= n; offset++) {
    const k = (S.k + offset) % n;
    for (const j of active.ep.steps[k].active) {
      if ((!offset && j <= ip) || (offset === n && j >= ip)) continue;
      if (atPoint(active, k, j, model(), S.p, kind)) {
        S.ip = active.ep.ips[j];
        setFrame(k);
        return;
      }
    }
  }
}
function renderExperiment() {
  const mlp = S.page === 'mlp';
  const hasDiff = active.q.some((_, k) =>
    active.ep.steps[k].active.some((i) => atPoint(active, k, i, model(), S.p, S.page)),
  );
  $('view').innerHTML = `
   <div class="expBar">
      <h2>${mlp ? '速率不变，判断会变吗？' : '换个限额，谁会被拦？'}</h2>
      <button id="find" class="link">${mlp ? '下次判断不同' : '下次放行不同'} ${icon('next')}</button>
   </div>
   <div id="experimentBody"></div>`;
  $('find').hidden = !hasDiff;
  $('find').title = mlp
    ? '按时间找下一条速率规则与 MLP 判断不同的记录'
    : '按时间找下一次人工与 Q 限额导致不同放行结果的记录';
  $('find').onclick = () => findDifference(S.page);
  if (mlp) renderMLP();
  else renderQ();
}
function renderMLP() {
  const feature = featureNames[S.p][knobIndex(S.p)];
  $('experimentBody').innerHTML = `<div class="sensitivity">
    <div id="field">
      <div class="hrow knob">
        <label for="feature">${feature} <b id="featureVal"></b></label>
        <span id="fixed"></span>
      </div>
      <div id="chart"></div>
      <input aria-label="试算${feature}" id="feature" type="range" min="0" max="1000" step="1">
      <div class="hrow domain"><span id="minX"></span><span id="status"></span><span id="maxX"></span></div>
    </div>
    <div class="decision">
      <div class="hrow"><strong>速率规则</strong><b id="ruleVerdict"></b></div>
      <div id="ruleRate"></div>
      <div class="hrow"><strong>MLP 评分</strong><b id="mlpVerdict"></b></div>
      <div id="mlpRisk"></div>
      <button id="toQuota" class="link" data-view="q"></button>
    </div>
    </div>
    <div class="footnote"><span id="why"></span><button id="restore" class="minor">${icon('reset')} 还原实测</button></div>`;
  $('feature').oninput = (e) => tryInput(+e.target.value / 1000);
  $('restore').onclick = restoreExperiment;
  const plot = $('chart');
  const move = (e) => {
    if (!plot.hasPointerCapture(e.pointerId)) return;
    const rc = plot.getBoundingClientRect();
    tryInput(Math.max(0, Math.min(1, (((e.clientX - rc.left) / rc.width) * 510 - 40) / 455)));
  };
  plot.onpointerdown = (e) => {
    plot.setPointerCapture(e.pointerId);
    move(e);
  };
  plot.onpointermove = move;
}
function restoreExperiment() {
  clearTrial();
  updateFrame();
}
function tryInput(t) {
  if (!curve || !curve.max) return;
  setPlay(false);
  const value = t * curve.max;
  const score = scoreAt(model().net, curve.f.x, curve.j, value);
  S.what = { value, score };
  S.tier = null;
  paintPrediction(curve);
}
const displayFeature = (value) => (S.p === 'syn' ? pct(value, 1) : value.toFixed(3));
let curve = null;
function paintMLP() {
  const f = selectedSource(),
    j = knobIndex(S.p),
    m = model();
  const raw = f.x[j] ?? m.net.impute[j];
  // The x range uses the episode's rounded maximum burst excess, also
  // bounded by N−1 for the current sample. Handshake completion uses [0,1].
  const count = Math.round(f.x[0] * 5);
  if (active.burstMax === undefined && S.p !== 'syn') {
    active.burstMax = Math.max(
      0,
      ...active.ep.steps.slice(0, -1).map((s) => Math.max(0, ...s.active.map((i) => s.input[i][j] ?? 0))),
    );
  }
  const max = S.p === 'syn' ? 1 : Math.max(raw, Math.min(Math.max(0, count - 1), Math.ceil(active.burstMax)));
  const X = (t) => 40 + 455 * t,
    Y = (r) => 129 - 113 * r;
  curve = { f, raw, j, max, X, Y };
  const fxs = f.x.map((v, l) =>
    l === j
      ? ''
      : v === null
        ? '缺失'
        : featureUnits[S.p][l] === '%'
          ? pct(v, 1)
          : fmt(v) + featureUnits[S.p][l],
  );
  $('fixed').textContent =
    S.p === 'syn'
      ? `SYN ${fxs[0]} · 重传 ${fxs[2]}`
      : S.p === 'http'
        ? `${fxs[0]} · 每连接 ${fxs[2]}`
        : `${fxs[0]} · ${fxs[1]}`;
  const cut = m.cal.per_ip_p95,
    rate = f.x[rateIndex(S.p)],
    alarm = rate > cut;
  $('ruleRate').innerHTML =
    `${fmt(rate)} ${alarm ? '>' : '≤'} ${fmt(cut)} ${units[S.p]} <small>（P95）</small>`;
  verdict('ruleVerdict', alarm);
  $('minX').textContent = S.p === 'syn' ? '0%' : '0';
  $('maxX').textContent = S.p === 'syn' ? '100%' : fmt(max);
  let graph = tx(-4, 73, 'MLP 风险', 12, colors.sub, 550, 'middle', 'transform="rotate(-90 -4 73)"');
  const selectedX = X(max ? raw / max : 0);
  const pts = [];
  for (let i = 0; i <= 160; i++) {
    const t = i / 160;
    pts.push(`${i ? 'L' : 'M'}${X(t).toFixed(2)} ${Y(scoreAt(m.net, f.x, j, t * max)).toFixed(2)}`);
  }
  const trace = pts.join('');
  graph += `<defs><clipPath id="high"><rect x="35" width="465" height="${Y(0.5)}"/></clipPath></defs>`;
  graph += rect(40, 16, 455, 56.5, '#fdf5f0') + rect(40, 72.5, 455, 56.5, '#f2f8f7');
  for (const v of [0, 0.5, 1])
    graph +=
      tx(29, Y(v) + 4, v.toFixed(1), 12, colors.sub, 550, 'end') +
      line(
        `M40 ${Y(v)}h455`,
        v === 0.5 ? '#8b9fa7' : colors.grid,
        1,
        v === 0.5 ? 'stroke-dasharray="4 4"' : '',
      );
  graph += line(trace, colors.teal, 3) + line(trace, colors.coral, 3, 'clip-path="url(#high)"');
  graph += line(`M${selectedX} 16V129`, '#78909e', 1.25, 'stroke-dasharray="3 4"');
  graph += circle(selectedX, Y(f.score), 5, 'white', 'stroke="#517789" stroke-width="1.8"');
  graph += `<g id="marker"><path id="guide" stroke-width="1.6" fill="none"/><circle id="orbit" r="12" opacity=".12"/><circle id="handle" r="6.8" stroke="white" stroke-width="2.1"/></g>`;
  $('chart').innerHTML = svg(
    510,
    141,
    graph,
    `aria-label="改变${featureNames[S.p][j]}时的 MLP 风险曲线，0.5 为告警线"`,
  );
  paintPrediction(curve);
}
function verdict(id, alarm) {
  $(id).className = alarm ? 'red' : 'teal';
  text(id, alarm ? '告警' : '正常');
}
function paintPrediction({ f, raw, max, X, Y }) {
  const trial = !!S.what;
  const { value, score } = S.what || { value: raw, score: f.score };
  const isAlarm = score >= 0.5;
  const x = X(max ? value / max : 0),
    y = Y(score);
  const color = isAlarm ? colors.coral : colors.teal;
  const pos = max ? value / max : 0;
  text('featureVal', displayFeature(value));
  $('feature').value = Math.round(1000 * pos);
  $('feature').setAttribute('aria-valuetext', displayFeature(value));
  $('feature').style.setProperty('--at', 100 * pos + '%');
  $('feature').disabled = !max;
  $('marker').setAttribute('transform', `translate(${x} ${y})`);
  $('guide').setAttribute('d', `M0 0V${Y(0) - y}`);
  $('guide').setAttribute('stroke', color);
  for (const id of ['orbit', 'handle']) $(id).setAttribute('fill', color);
  text(
    'status',
    !max
      ? '本窗口仅 1 个事件，突发指数固定为 0'
      : trial
        ? `原值 ${displayFeature(raw)} · 空心点为原始判断`
        : f.x[curve.j] == null
          ? '原值缺失，采用训练集中位数'
          : '拖动曲线上的点，查看风险变化',
  );
  verdict('mlpVerdict', isAlarm);
  $('mlpRisk').innerHTML =
    `<b class="${isAlarm ? 'red' : 'teal'}">${stateNumber(score, riskBin)}</b> ${isAlarm ? '≥' : '<'} 0.5`;
  const tier = qAt(model(), f.r, score, f.i),
    original = f.r.act[f.i];
  const limit = (t) => fmt(model().cal.limits[t]);
  const shift = original === tier ? limit(tier) : limit(original) + ' → ' + limit(tier);
  $('toQuota').innerHTML = `${trial ? 'Q 限额' : '查看 Q 表限额'}　${shift} ${units[S.p]} ${icon('arrow')}`;
  const a = f.x[rateIndex(S.p)] > model().cal.per_ip_p95;
  if (trial) {
    $('sourceLabel').innerHTML = '<span class="red">假设输入</span>';
    const originalAlarm = f.score >= 0.5;
    const change = isAlarm === originalAlarm ? '判断未变' : isAlarm ? '从正常变为告警' : '从告警变为正常';
    $('why').innerHTML =
      `只改${featureNames[S.p][curve.j]}，速率规则不变。MLP ${change}，风险 <b>${stateNumber(f.score, riskBin)} → ${stateNumber(score, riskBin)}</b>。`;
  } else {
    const msg =
      a === isAlarm
        ? a === f.actual
          ? '两种方法都判断正确'
          : f.actual
            ? '两种方法都漏报'
            : '两种方法都误报'
        : (a === f.actual ? 'MLP' : '速率规则') + (f.actual ? '漏报' : '误报');
    $('why').innerHTML =
      `<b>${time(f.st.time - 5)} – ${time(f.st.time)}</b>　真实标签为${f.actual ? '攻击' : '正常'}，${msg}。`;
  }
  $('restore').disabled = !trial;
}

// Inspect the same recorded arrivals under the learned limit and one alternative.
// The two rows share a cursor. A click freezes the 1-second rolling sum just
// before that request so that a drop can be read off directly.
let inspection = null,
  runToken = 0;
function renderQ() {
  $('experimentBody').innerHTML = `
    <div id="qProbe">
      <div id="decisionControls">
        <div class="hrow"><button class="link" data-view="mlp" id="toRisk">MLP 风险 ${icon('expand')}</button><b id="riskV"></b></div>
        <div class="hrow"><span>决策时队列压力</span><b id="loadV"></b></div>
        <div id="qAction" class="hrow"></div>
        <div id="tryName"></div>
        <div id="alternatives"></div>
      </div>
      <div id="eventPane">
        <div class="hrow eventHeader"><span id="arrivals"></span><button id="again" class="minor"></button></div>
        <div id="events" role="slider" aria-label="逐次查看当前 IP 的到达事件" aria-valuemin="1" tabindex="0"></div>
        <div id="explain"></div>
      </div>
    </div>
    <div class="footnote"><span id="impact"></span><button id="restore" class="minor">${icon('reset')} 还原选档</button></div>`;
  $('again').onclick = () => {
    setPlay(false);
    animateEvents(true);
  };
  $('restore').onclick = restoreExperiment;
  const pane = $('events');
  function point(e) {
    if (!inspection || !inspection.n) return;
    const rc = pane.querySelector('svg').getBoundingClientRect();
    const t = (((e.clientX - rc.left) / rc.width) * 576 - 135) / 368;
    const ix = Math.max(0, Math.min(inspection.n - 1, Math.floor(t * inspection.n)));
    if (e.type === 'pointerdown' || pane.hasPointerCapture(e.pointerId)) {
      setPlay(false);
      runToken++;
      highlight(ix);
    }
  }
  pane.onpointerdown = (e) => {
    pane.setPointerCapture(e.pointerId);
    point(e);
  };
  pane.onpointermove = point;
  pane.onkeydown = (e) => {
    if (!inspection?.n || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
    e.preventDefault();
    setPlay(false);
    runToken++;
    const next =
      e.key === 'Home'
        ? 0
        : e.key === 'End'
          ? inspection.n - 1
          : inspection.index + (e.key === 'ArrowRight' ? 1 : -1);
    highlight(Math.max(0, Math.min(inspection.n - 1, next)));
  };
}
function selectTier(t) {
  if (!inspection || Math.abs(t - inspection.f.r.prev[inspection.f.i]) > 1) return;
  setPlay(false);
  S.tier = t;
  // A direct choice replaces a speculative classifier input, never the recording.
  S.what = null;
  paintQ();
  document.querySelector('[data-tier="' + t + '"]')?.focus({ preventScroll: true });
}
function paintQ() {
  const f = selectedSource(),
    { i, r, st, score } = f,
    m = model(),
    old = r.prev[i],
    chosen = r.act[i];
  const alt = S.tier ?? (S.what ? qAt(m, r, S.what.score, i) : prior[stateId(score, r.load, old)]);
  const base = branchAt(active, S.k, i, m, chosen),
    other = branchAt(active, S.k, i, m, alt);
  const j = base.events.findIndex((e, k) => e.allowed !== other.events[k].allowed);
  const { length: n } = base.events;
  inspection = { n, f, base, other, index: j === -1 ? n - 1 : j };
  $('toRisk').innerHTML = (S.what ? '原始风险' : 'MLP 风险') + icon('expand');
  text('riskV', stateNumber(score, riskBin));
  text('loadV', stateNumber(r.load, loadBin, true));
  $('qAction').innerHTML =
    `<span>上一档 · ${tiers[old]}</span>${icon('arrow')}<strong class="teal">Q 选${tiers[chosen]}</strong>`;
  const status = S.what
    ? '试算风险 ' + stateNumber(S.what.score, riskBin)
    : S.tier !== null
      ? '手动试选'
      : '按人工规则试选';
  $('tryName').innerHTML = `<b>${status}</b> <small>最多变一档</small>`;
  $('alternatives').innerHTML = segment(
    tiers.map((name, k) => [k, name]),
    alt,
    'tier',
    true,
  );
  for (const btn of document.querySelectorAll('[data-tier]')) {
    btn.disabled = Math.abs(old - Number(btn.dataset.tier)) > 1;
    if (btn.disabled) btn.title = '相对上一档最多变一档';
  }
  $('restore').disabled = S.tier == null && !S.what;
  const units = sampleUnit(S.p);
  $('arrivals').innerHTML = `<b>${time(st.time)} – ${time(st.time + 1)}</b>　${n} ${units}`;
  $('again').innerHTML = icon('play') + '重放这一秒';
  $('again').disabled = !n;
  if (n) {
    $('events').setAttribute('aria-valuemax', n);
    $('events').setAttribute('tabindex', '0');
    $('events').setAttribute('aria-disabled', 'false');
    $('events').innerHTML = eventGraph(inspection);
    animateEvents(false);
  } else {
    runToken++;
    $('events').innerHTML = '<p>这个 IP 在这一秒没有新流量。</p>';
    $('events').setAttribute('aria-disabled', 'true');
    $('events').setAttribute('tabindex', '-1');
    $('events').removeAttribute('aria-valuenow');
    $('events').removeAttribute('aria-valuetext');
    $('events').removeAttribute('aria-valuemax');
    text('explain', '过去 5 秒有活动，仍会计算风险和限额。');
  }
  const d = other.counts[1] - base.counts[1],
    a = other.counts[5] - base.counts[5];
  const normal = d ? `正常完成 <b>${base.counts[1]} → ${other.counts[1]} 次</b>` : '正常完成数不变';
  const attack = a
    ? `攻击放行 <b>${fmt(base.counts[5])} → ${fmt(other.counts[5])} ${unitFor(S.p)}</b>`
    : '攻击放行量不变';
  $('impact').innerHTML = !n
    ? ''
    : chosen === alt
      ? '两边选了相同的限额，这一秒的结果一致。'
      : !d && !a
        ? '限额不同，这一秒的正常完成数和攻击放行量相同。'
        : `本秒全部 IP　${normal}，${attack}。`;
}
function eventGraph({ base, other, n }) {
  const width = 368 / n,
    pX = (i) => 135 + (i + 0.5) * width;
  let body = '';
  const units = unitFor(S.p);
  for (let k = 0; k < n; k++)
    if (base.events[k].allowed !== other.events[k].allowed) {
      body += line(`M${pX(k)} 27v52`, '#d2b8a3', 1.15, 'stroke-dasharray="2 3"');
    }
  for (const [lane, branch] of [base, other].entries()) {
    const y = lane ? 79 : 27,
      ink = lane ? colors.blue : colors.teal;
    body +=
      tx(0, y - 4, lane ? '试选' : 'Q 表', 14, ink, 660) +
      tx(40, y - 4, tiers[branch.tier], 14, ink, 610) +
      tx(0, y + 14, fmt(model().cal.limits[branch.tier]) + ' ' + units + '/s', 13.5, colors.ink, 610) +
      tx(576, y - 4, branch.through + ' / ' + n, n > 99 ? 12.7 : 15, ink, 680, 'end') +
      tx(576, y + 14, '放行', 12.2, colors.sub, 500, 'end');
    body += line(`M135 ${y}h368`, '#dbe6ea', 1.2);
    for (const [k, e] of branch.events.entries()) {
      const x = pX(k),
        r = Math.min(6.4, width * 0.35);
      const col = e.allowed ? ink : colors.coral;
      if (width < 9) {
        body += rect(x - width * 0.42, y - (e.allowed ? 6 : 10), 0.84 * width, e.allowed ? 12 : 20, col, 0.5);
      } else if (e.allowed) body += circle(x, y, r, col, 'stroke="white" stroke-width=".95"');
      else
        body += line(
          `M${x - r * 0.75} ${y - r * 0.75}l${r * 1.5} ${r * 1.5}m0 -${r * 1.5}l-${r * 1.5} ${r * 1.5}`,
          col,
          2.5,
        );
    }
  }
  const half = Math.max(1, Math.min(width * 0.49, 9));
  body +=
    rect(135, 8, 368, 91, 'white', 0, 'none', 'opacity=".83" id="waitEvents"') +
    `<g pointer-events="none" id="picked">${rect(-half, 12, 2 * half, 82, 'none', half, colors.ink, 'stroke-width="1.4"')}${line('M-3 5l3 3 3-3', colors.ink, 1.8)}</g>`;
  return svg(576, 104, body, 'aria-hidden="true"');
}
function highlight(i, partial = false) {
  if (!inspection || !$('picked')) return;
  const { base, other, n, f } = inspection;
  inspection.index = i;
  const x = 135 + ((i + 0.5) * 368) / n;
  $('picked').setAttribute('transform', 'translate(' + x + ' 0)');
  $('waitEvents').setAttribute('x', 135 + ((i + 1) * 368) / n);
  $('waitEvents').setAttribute('width', partial ? ((n - 1 - i) * 368) / n : 0);
  const event = base.events[i],
    u = unitFor(S.p);
  const calc = (branch) => {
    const ev = branch.events[i],
      t = model().cal.limits[branch.tier];
    const state = ev.allowed ? (ev.served ? '完成' : '超时') : '限流';
    return `<span class="calc">${fmt(ev.used)} + ${fmt(ev.size)} ${ev.allowed ? '≤' : '>'} ${fmt(t)} ${u} <b class="${ev.served ? 'teal' : 'red'}">${state}</b></span>`;
  };
  const ms = Math.floor((event.when - f.st.time) * 1000);
  $('events').setAttribute('aria-valuenow', i + 1);
  $('events').setAttribute('aria-valuetext', `第 ${i + 1} 个事件，第 ${ms} 毫秒`);
  $('explain').innerHTML =
    `<div class="where">第 ${i + 1} ${S.p === 'http' ? '次请求' : '个包'}<br>+${ms} ms</div><div id="maths"><div><b class="teal">Q 表</b>${calc(base)}</div><div><b class="blue">试选</b>${calc(other)}</div></div><span class="usage">前 1 秒已用量<br>＋ 本次用量</span>`;
}
function animateEvents(explicit) {
  const token = ++runToken,
    { n, index } = inspection;
  if ((motion.matches && !explicit) || S.play || n < 2) {
    highlight(index);
    return;
  }
  const start = performance.now(),
    duration = explicit ? 2700 : 630;
  let prev = -1;
  function tick(t) {
    if (token !== runToken || !$('picked')) return;
    const f = Math.min(1, Math.max(0, (t - start) / duration)),
      k = Math.min(n - 1, Math.floor(n * f));
    if (k !== prev) {
      highlight(k, true);
      prev = k;
    }
    if (f < 1) requestAnimationFrame(tick);
    else highlight(index);
  }
  tick(start);
}
