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
const protoColor = { http: '#5576a4', syn: '#cd581d', udp: '#007d7c' };
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const narrow = matchMedia('(max-aspect-ratio: 1/1)');
const iconPaths = {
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

// Each entry is one chapter. The same protocol, source and time carry across the three replay views.
const pages = [
  [
    'replay',
    '双路回放',
    'Adaptive DDoS Defense',
    '同一段流量，两种策略共用 MLP。<br>限流和超时次数只统计正常访问。',
  ],
  [
    'mlp',
    'MLP 识别',
    'MLP · Risk Scoring',
    '每秒统计一个 IP 过去 5 秒的行为。<br>风险分数达到 0.5 时触发告警。',
  ],
  [
    'q',
    'Q 表选档',
    'Q-Learning · Rate Limits',
    '同一协议的所有 IP 共用一张 Q 表。<br>每个 IP 每秒最多切换一档。',
  ],
  [
    'training',
    '模型训练',
    'Model Training',
    '先训练 MLP，再固定权重训练 Q 表。<br>用验证集选轮次，测试集不参与训练。',
  ],
  [
    'detection',
    '识别效果',
    'Detection Trade-off',
    '两种方法分别扫描阈值。<br>比较相同误报上限下的最高识别率。',
  ],
  [
    'flows',
    '流量去向',
    'Traffic Outcomes',
    '每个协议汇总 18 组配对结果。<br>正常访问和攻击流量分别计为 100%。',
  ],
  [
    'results',
    '配对实验',
    'Paired Trials',
    '每个点代表同一段流量的两次回放。<br>点在对角线下方，表示 Q 减少了失败。',
  ],
];
const tracePages = ['replay', 'mlp', 'q'];
const fmt = (n) => n.toLocaleString('en-US', { maximumFractionDigits: 2 });
const pct = (v, d = 1) => (Number.isFinite(v) ? (v * 100).toFixed(d) + '%' : '—');
const delta = (x, d = 2) => (Number.isFinite(x) ? (x > 0 ? '+' : '') + (100 * x).toFixed(d) : '—');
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
  budget: 5,
  what: null,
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

const pageIndex = () => pages.findIndex((p) => p[0] === S.page);
const summary = (p) => {
  const rows = D.catalog.filter((r) => r.p === p);
  return ['base', 'q'].map((k) => rows.reduce((v, r) => sum(v, r[k]), blank()));
};
const pageTitle = 'Adaptive DDoS Defense';
function renderBar() {
  const index = pageIndex(),
    entry = pages[index];
  $('stage').dataset.page = S.page;
  $('page').value = index + 1;
  $('prev').disabled = index === 0;
  $('next').disabled = index === pages.length - 1;
  document.title = index === 0 ? pageTitle : entry[1] + ' · ' + pageTitle;
  document.querySelectorAll('nav button').forEach((b) => {
    const on = b.dataset.page === S.page;
    b.classList.toggle('selected', on);
    if (on) b.setAttribute('aria-current', 'page');
    else b.removeAttribute('aria-current');
    if (on && narrow.matches) $('nav').scrollLeft = b.offsetLeft - ($('nav').clientWidth - b.offsetWidth) / 2;
  });
  $('title').textContent = entry[2];
  $('context').innerHTML = entry[3];
  const tabs = segment(
    ['http', 'syn', 'udp'].map((p) => [p, p.toUpperCase()]),
    S.p,
    'proto',
  );
  const timeView = tracePages.includes(S.page);
  const scenarios = timeView
    ? '<div class="settings">' +
      dropdown(
        'scenario',
        [
          [1, '混合场景'],
          [0, '单协议'],
        ],
        S.mixed,
        '流量场景',
      ) +
      dropdown(
        'diff',
        [
          [1, '简单'],
          [2, '中等'],
          [3, '困难'],
        ],
        S.d,
        '难度',
      ) +
      dropdown(
        'rep',
        [
          [1, '第 1 组'],
          [2, '第 2 组'],
          [3, '第 3 组'],
        ],
        S.rep,
        '重复组',
      ) +
      '</div>'
    : '';
  let caption = '';
  const m = model();
  switch (S.page) {
    case 'replay':
      caption = '离线回放 · 模拟容量 <b>' + fmt(m.cal.capacity) + ' ' + units[S.p] + '</b>';
      break;
    case 'mlp':
    case 'q':
      caption = '<label for="ip">来源 IP</label><div id="srcSelect"></div>';
      break;
    case 'training':
      caption = '训练集 <b>' + fmt(m.n) + '</b> 个窗口 · 验证集 <b>' + fmt(m.nv) + '</b> 个窗口';
      break;
    case 'detection':
      caption = '独立测试集 · 每个回合 16 秒';
      break;
    case 'flows':
      caption = '<span>' + dot(colors.blue) + '人工分档</span><span>' + dot(colors.teal) + 'Q 选档</span>';
      break;
    case 'results':
      caption = '36 次采集 · 54 组配对 · 每次 180 秒';
      break;
  }
  $('bar').innerHTML = tabs + scenarios + '<div class="contextItem">' + caption + '</div>';
}
function gotoPage(page, record = true) {
  if (!pages.some((p) => p[0] === page) || S.page === page) return;
  if (page !== 'replay') S.play = false;
  S.what = null;
  S.page = page;
  if (record) {
    try {
      history.replaceState(null, '', '#' + page);
    } catch {
      location.hash = page;
    }
  }
  window.scrollTo(0, 0);
  show();
}
function turn(delta) {
  const next = pages[pageIndex() + delta];
  if (next) gotoPage(next[0]);
}
async function show() {
  const id = ++loading;
  renderBar();
  hideTip();
  $('error').hidden = true;
  $('view').classList.remove('enter');
  $('timeline').replaceChildren();
  $('view').replaceChildren();

  if (tracePages.includes(S.page)) {
    const cat = current();
    if (!cache.has(cat.key)) {
      const raw = await unpack(D.traces[cat.key]);
      if (id !== loading) return;
      const ep = decodeEpisode(raw, model().net);
      cache.set(cat.key, paired(ep, model(), cat));
      if (cache.size > 5) cache.delete(cache.keys().next().value);
    }
    active = cache.get(cat.key);
    if (S.page === 'replay') renderReplay();
    else if (S.page === 'mlp') renderMLP();
    else renderQ();
    renderTimeline();
    updateFrame();
  } else if (S.page === 'results') renderResults();
  else if (S.page === 'flows') renderFlows();
  else if (S.page === 'detection') renderDetection();
  else renderTraining();
  void $('view').offsetWidth;
  $('view').classList.add('enter');
}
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
