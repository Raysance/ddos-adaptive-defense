'use strict';
const D = JSON.parse(document.getElementById('data').textContent);
const $ = (id) => document.getElementById(id);

const colors = {
  ink: '#16333c',
  sub: '#557181',
  blue: '#5374a1',
  teal: '#007c7e',
  coral: '#cd521e',
  grid: '#d8e4e8',
};
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const narrow = matchMedia('(max-aspect-ratio: 1/1)');
const iconPaths = {
  close: '<path d="M5 5l14 14M5 19 19 5"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  expand: '<path d="M7 17 17 7M7 7h10v10"/>',
  training: '<path d="M3 4v17h18M6 15l5-6 4 3 6-8M16 4h5v5"/>',
  full: '<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5"/>',
  pause: '<path d="M8 5v14M16 5v14" stroke-width="4"/>',
  play: '<path d="M6 4l13 8-13 8Z" fill="currentColor"/>',
  reset: '<path d="M3 11a9 9 0 1 1 2 7M3 4v7h7"/>',
  next: '<path d="M6 6l8 6-8 6zM18 5v14"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  back: '<path d="M20 12H4m6 6-6-6 6-6"/>',
};
const icon = (k) =>
  '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  iconPaths[k] +
  '</svg>';

const fmt = (n) => n.toLocaleString('en-US', { maximumFractionDigits: 2 });
const pct = (v, d = 1) => (Number.isFinite(v) ? (v * 100).toFixed(d) + '%' : '—');
const time = (t) => String(Math.floor(t / 60)).padStart(2, '0') + ':' + String(t % 60).padStart(2, '0');
const text = (id, v) => {
  if ($(id)) $(id).textContent = v;
};
const dot = (color, diamond = false) =>
  '<i class="dot ' + (diamond ? 'diamond' : '') + '" style="--c:' + color + '"></i>';
const segment = (items, value, key, small = false) =>
  '<div class="seg ' +
  (small ? 'small' : '') +
  '">' +
  items
    .map(
      ([v, n]) =>
        '<button data-' +
        key +
        '="' +
        v +
        '" class="' +
        (v == value ? 'on' : '') +
        '" aria-pressed="' +
        (v == value) +
        '">' +
        n +
        '</button>',
    )
    .join('') +
  '</div>';
const dropdown = (id, items, value, label) =>
  '<select aria-label="' +
  label +
  '" id="' +
  id +
  '">' +
  items
    .map(([v, n]) => '<option value="' + v + '" ' + (v == value ? 'selected' : '') + '>' + n + '</option>')
    .join('') +
  '</select>';
const tx = (x, y, s, size = 14, color = colors.ink, weight = 500, anchor = 'start', extra = '') =>
  '<text x="' +
  x +
  '" y="' +
  y +
  '" font-size="' +
  size +
  '" font-weight="' +
  weight +
  '" fill="' +
  color +
  '" text-anchor="' +
  anchor +
  '" ' +
  extra +
  '>' +
  s +
  '</text>';
const rect = (x, y, w, h, fill, r = 0, stroke = 'none', extra = '') =>
  '<rect x="' +
  x +
  '" y="' +
  y +
  '" width="' +
  w +
  '" height="' +
  h +
  '" rx="' +
  r +
  '" fill="' +
  fill +
  '" stroke="' +
  stroke +
  '" ' +
  extra +
  '/>';
const line = (d, c, w = 1, extra = '') =>
  '<path d="' +
  d +
  '" fill="none" stroke="' +
  c +
  '" stroke-width="' +
  w +
  '" stroke-linecap="round" ' +
  extra +
  '/>';
const circle = (x, y, r, c, extra = '') =>
  '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="' + c + '" ' + extra + '/>';
const svg = (w, h, body, extra = '') =>
  '<svg viewBox="0 0 ' + w + ' ' + h + '" ' + extra + '>' + body + '</svg>';
const tiers = ['宽松', '适中', '严格'],
  units = { udp: 'B/s', syn: '包/s', http: '请求/s' };
const S = {
  page: 'replay',
  p: 'udp',
  d: 2,
  mixed: 1,
  rep: 1,
  k: 0,
  speed: 2,
  play: !motion.matches,
  ip: null,
  what: null,
  tier: null,
};
const current = () =>
  D.catalog.find((c) => c.p === S.p && c.d === S.d && c.mixed == S.mixed && c.rep === S.rep);
const model = () => D.models[S.p];
let active = null,
  loading = 0,
  prevFrame = 0,
  elapsed = 0;
const cache = new Map(),
  trainRuns = {};
function fail(err) {
  $('error').hidden = false;
  $('error').textContent = '加载失败 · ' + err.message + '。请使用近期版本的 Chrome、Edge 或 Safari 打开。';
  console.error(err);
}
window.addEventListener('error', (e) => fail(e.error || e));
window.addEventListener('unhandledrejection', (e) => fail(e.reason));

function fit() {
  const scale = Math.min(innerWidth / 960, innerHeight / 540);
  document.documentElement.style.setProperty('--scale', String(scale));
}
function tip(e, s) {
  const el = $('tip');
  el.textContent = s;
  el.hidden = false;
  el.style.left = Math.max(6, Math.min(innerWidth - el.offsetWidth - 10, e.clientX + 12)) + 'px';
  el.style.top =
    Math.max(6, Math.min(innerHeight - el.offsetHeight - 10, e.clientY - el.offsetHeight - 10)) + 'px';
}
function hideTip() {
  $('tip').hidden = true;
}

// The experiment and the clock belong to the same replay in all three views.
const protocols = ['http', 'syn', 'udp'].map((p) => [p, p.toUpperCase()]);
const choices = [
  [
    'mixed',
    '场景',
    [
      [1, '混合流量'],
      [0, '单协议'],
    ],
  ],
  [
    'd',
    '难度',
    [
      [1, '简单'],
      [2, '中等'],
      [3, '困难'],
    ],
  ],
  [
    'rep',
    '组别',
    [
      [1, '第 1 组'],
      [2, '第 2 组'],
      [3, '第 3 组'],
    ],
  ],
];
// Addresses only. Scores, actions and outcomes are read or computed from the
// selected mixed, medium, first-repetition trace like any other window.
const clips = [
  { p: 'syn', second: 6, ip: '10.99.0.49', view: 'mlp', label: '握手完成率与误报' },
  { p: 'udp', second: 6, ip: '10.99.0.60', view: 'q', label: '同一秒逐包对比' },
  { p: 'http', second: 5, ip: '10.99.0.86', view: 'q', label: '放宽限额的代价' },
];
function openClip(index) {
  const { p, second, ip, view } = clips[index];
  setPlay(false);
  clearTrial();
  Object.assign(S, { p, ip, k: second - 5, page: view, mixed: 1, d: 2, rep: 1 });
  show();
}
const labels = { replay: '双路回放', mlp: 'MLP 识别', q: 'Q 表选档' };
function renderBar() {
  $('protocol').innerHTML = segment(protocols, S.p, 'proto');
  $('settings').innerHTML =
    choices.map(([key, , items]) => items.find(([v]) => v === S[key])[1]).join(' · ') + icon('down');
  $('options').innerHTML =
    choices
      .map(([key, title, items]) => `<div><span>${title}</span>${segment(items, S[key], key, true)}</div>`)
      .join('') +
    `<section class="clips"><h3>回放片段</h3>${clips.map(({ p, label }, i) => `<button data-clip="${i}"><b>${p.toUpperCase()}</b>${label}${icon('arrow')}</button>`).join('')}</section>`;
}
function settingsOpen(open) {
  $('options').hidden = !open;
  $('settings').setAttribute('aria-expanded', open);
}
function recordView() {
  // Bookmarks for the retired poster panels open the replay.
  const url = location.href.split('#')[0] + (S.page === 'replay' ? '' : '#' + S.page);
  if (url !== location.href) {
    try {
      history.replaceState(null, '', url);
    } catch {
      location.hash = S.page === 'replay' ? '' : S.page;
    }
  }
}
async function show() {
  const id = ++loading,
    cat = current();
  settingsOpen(false);
  hideTip();
  active = null;
  $('error').hidden = true;
  $('timeline').replaceChildren();
  $('view').replaceChildren();
  $('context').replaceChildren();
  $('scene').setAttribute('aria-busy', 'true');
  $('trainOpen').disabled = true;
  renderBar();
  if (!cache.has(cat.key)) {
    const raw = await unpack(D.traces[cat.key]);
    if (id !== loading) return;
    cache.set(cat.key, paired(decodeEpisode(raw, model().net), model(), cat));
    if (cache.size > 4) cache.delete(cache.keys().next().value);
  }
  active = cache.get(cat.key);
  $('scene').setAttribute('aria-busy', 'false');
  $('trainOpen').disabled = false;
  renderTimeline();
  renderScene();
}
function renderScene() {
  if (!active) return;
  const main = S.page === 'replay';
  $('stage').dataset.mode = S.page;
  $('scene').setAttribute('aria-label', labels[S.page]);
  $('context').innerHTML = main
    ? `离线回放 <i></i> 模拟容量 <b>${fmt(model().cal.capacity)} ${units[S.p]}</b>`
    : `<span id="sourceLabel"></span><span id="srcSelect"></span><button class="minor" id="back" data-view="replay">${icon('back')} 返回回放</button>`;
  const view = $('view');
  view.classList.remove('enter');
  if (main) renderReplay();
  else renderExperiment();
  updateFrame();
  setPlay(S.play);
  void view.offsetWidth;
  view.classList.add('enter');
  recordView();
}
function openView(mode) {
  if (!Object.hasOwn(labels, mode) || mode === S.page || !active) return;
  setPlay(false);
  settingsOpen(false);
  hideTip();
  if (mode === 'replay') S.what = null;
  S.tier = null;
  S.page = mode;
  renderScene();
  if (narrow.matches) window.scrollTo(0, 0);
}
function clearTrial() {
  S.what = null;
  S.tier = null;
}
function chooseExperiment(key, value) {
  if (S[key] === value) return;
  S[key] = value;
  S.ip = null;
  clearTrial();
  show();
}
function openTraining() {
  if (!active || $('training').open) return;
  resumeAfterTraining = S.play;
  setPlay(false);
  settingsOpen(false);
  hideTip();
  const m = model();
  $('trainingTitle').textContent = S.p.toUpperCase() + ' · 本地训练';
  $('trainInfo').innerHTML = `训练集 <b>${fmt(m.n)}</b> 个窗口　验证集 <b>${fmt(m.nv)}</b> 个窗口`;
  renderTraining();
  $('training').showModal();
}
let resumeAfterTraining = false;
