'use strict';
const D = JSON.parse(document.getElementById('data').textContent);
const $ = (id) => document.getElementById(id);
const colors = {
  ink: '#192341',
  sub: '#65718c',
  violet: '#5b50df',
  pale: '#edebff',
  teal: '#00a58a',
  coral: '#ef795d',
  gray: '#98a4bb',
};
const iconPaths = {
  training: '<path d="M3 4v17h18M6 15l5-6 4 3 6-8M16 4h5v5"/>',
  full: '<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5"/>',
  pause: '<path d="M8 5v14M16 5v14" stroke-width="4"/>',
  play: '<path d="M6 4l13 8-13 8Z" fill="currentColor"/>',
  reset: '<path d="M3 11a9 9 0 1 1 2 7M3 4v7h7"/>',
  next: '<path d="M6 6l8 6-8 6zM18 5v14"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  back: '<path d="M20 12H4m6 6-6-6 6-6"/>',
  link: '<path d="M8 8h8v8M5 19 16 8"/>',
  close: '<path d="M5 5l14 14M5 19 19 5"/>',
};
const icon = (k) =>
  '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  iconPaths[k] +
  '</svg>';
const pages = [
  ['replay', '双路回放'],
  ['mlp', 'MLP 识别'],
  ['q', 'Q 表选档'],
  ['training', '模型训练'],
  ['results', '实验结果'],
];
const titles = {
  replay: '限流策略对照',
  mlp: '流量识别',
  q: '单 IP 限额',
  training: '训练与验证',
  results: '54 组配对实验',
};
const fmt = (n) => n.toLocaleString('en-US', { maximumFractionDigits: 2 });
const pct = (v, d = 1) => (Number.isFinite(v) ? (v * 100).toFixed(d) + '%' : '—');
const delta = (x, d = 2) => (Number.isFinite(x) ? (x > 0 ? '+' : '') + (100 * x).toFixed(d) : '—');
const time = (t) => String(Math.floor(t / 60)).padStart(2, '0') + ':' + String(t % 60).padStart(2, '0');
const text = (id, v) => {
  if ($(id)) $(id).textContent = v;
};
const dot = (color, diamond = false) =>
  '<i class="dot ' + (diamond ? 'diamond' : '') + '" style="--c:' + color + '"></i>';
const pairKey =
  '<div class="key"><span>' +
  dot(colors.teal) +
  '正常流量</span><span>' +
  dot(colors.coral, true) +
  '攻击流量</span></div>';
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
  play: !matchMedia('(prefers-reduced-motion:reduce)').matches,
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
$('nav').innerHTML = pages.map(([k, n]) => '<button data-page="' + k + '">' + n + '</button>').join('');
$('full').innerHTML = icon('full');
function renderBar() {
  document.querySelectorAll('nav button').forEach((b) => {
    b.classList.toggle('selected', b.dataset.page === S.page);
    b.setAttribute('aria-current', b.dataset.page === S.page ? 'page' : 'false');
  });
  let controls = segment(
    ['http', 'syn', 'udp'].map((p) => [p, p.toUpperCase()]),
    S.p,
    'proto',
  );
  if (['mlp', 'q', 'replay'].includes(S.page)) {
    controls +=
      '<i></i>' +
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
      );
  }
  $('bar').innerHTML =
    '<div class="headline"><h1>' + titles[S.page] + '</h1><div class="ctrl">' + controls + '</div></div>';
  text(
    'source',
    S.page === 'training'
      ? '16 秒训练回合 · 训练集与验证集分离'
      : S.page === 'results'
        ? '36 次网络运行 · 每协议 18 组配对'
        : '隔离网络采集 · 180 秒离线回放 · 每秒决策',
  );
}
function gotoPage(page) {
  if (page === 'mlp' || page === 'q' || page === 'training' || page === 'results') S.play = false;
  S.what = null;
  S.page = page;
  show();
}
async function show() {
  const id = ++loading;
  renderBar();
  $('tip').hidden = true;
  $('error').hidden = true;
  $('view').classList.remove('enter');
  $('timeline').innerHTML = '';
  if (S.page === 'results') renderResults();
  else if (S.page === 'training') renderTraining();
  else {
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
  }
  void $('view').offsetWidth;
  $('view').classList.add('enter');
}
function network(x, y, w, h) {
  let edges = '',
    dots = '';
  const counts = [3, 5, 4, 1],
    cols = counts.map((n, i) =>
      Array.from({ length: n }, (_, j) => [x + (w * i) / 3, y + h * 0.5 + ((j - (n - 1) * 0.5) * h) / 4]),
    );
  for (let i = 0; i < 4; i++)
    for (const [j, [cx, cy]] of cols[i].entries()) {
      if (i)
        for (const [px, py] of cols[i - 1])
          edges += line('M' + px + ' ' + py + ' L' + cx + ' ' + cy, '#b4aff5', 1.25);
      dots += circle(
        cx,
        cy,
        i === 3 ? 6 : 4.8,
        (i + j) % 3 === 1 ? '#b4adff' : '#675de1',
        'stroke="white" stroke-width="1.5"',
      );
    }
  return edges + dots;
}
function renderReplay() {
  const c = colors,
    laneY = [96, 254];
  let content = '';
  const route = (d, id, types = [c.teal, c.coral], count = 10) => {
    let s = line(d, '#e1e6f1', 10) + line(d, 'white', 7) + line(d, '#c3cbdf', 1, 'stroke-dasharray="3 6"');
    for (let j = 0; j < count; j++) {
      const type = types[j % types.length],
        motion =
          '<animateMotion dur="' +
          count / 5.5 +
          's" begin="-' +
          (j / 5.5).toFixed(3) +
          's" repeatCount="indefinite" path="' +
          d +
          '"/>';
      const bead =
        type === c.teal ? circle(0, 0, 4, type) : '<path d="M0 -5L5 0L0 5L-5 0Z" fill="' + type + '"/>';
      s +=
        '<g class="bead" data-lane="' +
        id +
        '" data-bad="' +
        (type === c.coral ? 1 : 0) +
        '">' +
        bead +
        motion +
        '</g>';
    }
    return s;
  };
  for (const [x, s] of [
    [90, '入口流量'],
    [310, '风险识别'],
    [596, '限流策略'],
    [868, '模拟队列'],
    [1085, '正常完成率 ↑'],
    [1247, '攻击放行率 ↓'],
  ])
    content += tx(x, 25, s, 15, c.sub, 550, 'middle');
  content += line('M990 44V321', '#e1e5f0') + line('M1008 174H1318', '#e5e9f1');
  for (let i = 0; i < 2; i++) {
    const y = laneY[i],
      a = i === 0 ? 'base' : 'q',
      color = i ? c.violet : '#667696',
      normal = !i;
    content += route(
      'M153 ' + y + ' C206 ' + y + ' 180 ' + (i ? 200 : 150) + ' 244 ' + (i ? 200 : 150),
      'in' + i,
      [i ? c.coral : c.teal],
      6,
    );
    content += route(
      'M376 175 C440 175 414 ' + y + ' 490 ' + y,
      'fork' + i,
      [c.teal, c.coral, c.teal, c.coral],
      8,
    );
    content += route('M702 ' + y + ' H798', a, [c.teal, c.coral, c.teal, c.teal], 6);
    content += route('M935 ' + y + ' H979', 'out' + a, [c.teal], 3);
    content += rect(21, y - 42, 132, 84, '#fff', 5, normal ? '#bde6dc' : '#f6d3c8', '');
    content += normal
      ? circle(43, y - 15, 5, c.teal)
      : '<path d="M43 233l6 6-6 6-6-6Z" fill="' + c.coral + '"/>';
    content += tx(56, y - 10, normal ? '正常访问' : '攻击流量', 15, normal ? '#087968' : '#c65c3c', 600);
    content +=
      tx(37, y + 22, '', 23, c.ink, 650, 'start', 'id="rate' + i + '"') +
      tx(87, y + 65, units[S.p], 13, c.sub, 500, 'middle');
    content += rect(490, y - 48, 212, 96, i ? '#f1efff' : '#f8f9fe', 6, i ? '#c3bdff' : '#dbe1ef', '');
    if (i) {
      for (let r = 0; r < 4; r++)
        for (let j = 0; j < 4; j++)
          content += rect(
            509 + 12 * j,
            y - 23 + 12 * r,
            10,
            10,
            ['#8ed6c6', '#a49cf2', '#6356d6'][model().policy[(3 - r) * 12 + j * 3 + 1]],
            2,
          );
    } else {
      for (let r = 0; r < 3; r++)
        content +=
          rect(509, y - 22 + 17 * r, 46, 10, '#e2e7f2', 3) +
          rect(509, y - 22 + 17 * r, [46, 30, 16][r], 10, '#8899bc', 3);
    }
    content +=
      tx(569, y - 5, i ? 'Q 动态选档' : '人工分档', 19, i ? '#4d41bf' : c.ink, 650) +
      tx(569, y + 20, i ? '风险、压力、上一档' : '按风险设定目标档', 12.6, c.sub);
    content += tx(596, y + 72, '', 14, color, 550, 'middle', 'id="limit' + i + '"');
    content += rect(798, y - 42, 137, 84, '#fff', 5, '#dae0ef', '');
    for (let j = 0; j < 12; j++)
      content += rect(813 + j * 9, y - 24, 6.5, 21, '#e3e9f3', 2, 'none', 'id="g' + i + '-' + j + '"');
    content += tx(866, y + 23, '', 15, c.ink, 600, 'middle', 'id="load' + i + '"');
    content += tx(866, y + 65, '', 14, c.sub, 500, 'middle', 'id="fail' + i + '"');
    for (let j = 0; j < 2; j++) {
      const x = j ? 1247 : 1085,
        fg = i ? (j ? c.ink : '#008774') : c.ink;
      content += tx(x, y + 5, '', 34, fg, 650, 'middle', 'id="metric' + i + j + '" class="num"');
      content +=
        rect(x - 62, y + 23, 124, 6, '#e9edf5', 3) +
        rect(x - 62, y + 23, 0, 6, j ? '#ea8c73' : i ? c.teal : '#9c9cdb', 3, 'none', 'id="fill' + i + j + '"');
    }
  }
  content +=
    rect(244, 96, 132, 158, '#fff', 6, '#c9c6fb', '') +
    network(263, 120, 94, 59) +
    tx(310, 211, 'MLP', 20, c.violet, 700, 'middle') +
    tx(310, 235, '', 14, c.sub, 500, 'middle', 'id="sources"');
  content +=
    '<g class="point" role="button" tabindex="0" aria-label="查看 MLP 风险识别" data-page="mlp">' +
    rect(244, 96, 132, 158, 'transparent', 16) +
    '</g><g class="point" role="button" tabindex="0" aria-label="查看 Q 表" data-page="q">' +
    rect(490, 206, 212, 96, 'transparent', 14) +
    '</g>';
  $('view').innerHTML =
    '<div class="panel board"><div class="hrow"><div class="key"><span class="badge" id="runstate"></span><span id="sceneId"></span></div>' +
    pairKey +
    '</div><div id="flow">' +
    (narrow.matches ? compactFlow() : svg(1330, 345, content, 'id="circuit"')) +
    '</div><div class="strip"><div id="gain"></div><button class="link" data-page="results">全部配对结果 ' +
    icon('arrow') +
    '</button></div></div>';
}
function paintReplay() {
  const a = active.base[S.k],
    b = active.q[S.k],
    step = active.ep.steps[S.k];
  text(
    'sceneId',
    S.p.toUpperCase() + '  /  容量 ' + fmt(model().cal.capacity) + ' ' + units[S.p] + '  /  前 5 秒预热',
  );
  text('sources', step.active.length + ' 个活跃 IP');
  text('rate0', fmt(b.normal));
  text('rate1', fmt(b.attack));
  for (const [i, row] of [a, b].entries()) {
    const [n, ok, limited, late, bad, passed] = row.total;
    const m = [ok / n, passed / bad];
    m.forEach((v, j) => {
      text('metric' + i + j, pct(v, 2));
      $('fill' + i + j).setAttribute('width', Number.isFinite(v) ? 124 * v : 0);
    });
    text('limit' + i, '限流 ' + fmt(limited) + ' 次');
    text('fail' + i, '超时 ' + fmt(late) + ' 次');
    text('load' + i, '压力 ' + pct(row.after, 0));
    for (let j = 0; j < 12; j++)
      $('g' + i + '-' + j).setAttribute(
        'fill',
        j < Math.round(12 * row.after) ? (j > 9 ? '#e98664' : i ? '#7163e9' : '#8b9abc') : '#e5e9f3',
      );
  }
  const diff = b.total[1] - a.total[1],
    dp = b.total[1] / b.total[0] - a.total[1] / a.total[0];
  $('gain').innerHTML =
    '累计正常访问 <b>' +
    fmt(b.total[0]) +
    '</b><i></i>人工完成 <b>' +
    fmt(a.total[1]) +
    '</b>Q 完成 <b>' +
    fmt(b.total[1]) +
    '</b><i></i><span class="' +
    (diff > 0 ? 'teal' : diff < 0 ? 'red' : '') +
    '">' +
    (diff > 0 ? '+' : '') +
    fmt(diff) +
    ' 次</span><em>' +
    delta(dp) +
    ' 个百分点</em>';
  for (const el of document.querySelectorAll('.bead')) {
    const { lane, bad } = el.dataset,
      r = lane.endsWith('q') ? b : a,
      ct = r.counts;
    let f =
      lane === 'in0'
        ? +(b.normal > 0)
        : lane === 'in1'
          ? +(b.attack > 0)
          : lane.startsWith('out')
            ? ct[1] / Math.max(1, ct[0])
            : lane.startsWith('fork')
              ? +(bad === '1' ? b.attack > 0 : b.normal > 0)
              : bad === '1'
                ? ct[5] / Math.max(1, ct[4])
                : (ct[0] - ct[2]) / Math.max(1, ct[0]);
    el.style.opacity = f === 0 ? 0 : Math.max(0.16, Math.min(1, f * 1.25));
  }
}
function renderTimeline() {
  const rows = active.q,
    max = Math.max(...rows.map((r) => r.normal + r.attack), 1);
  let body =
    '<defs>' +
    [
      ['good', '#0eae92'],
      ['bad', '#f48a6f'],
    ]
      .map(
        ([id, c]) =>
          '<linearGradient id="' +
          id +
          '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' +
          c +
          '" stop-opacity=".56"/><stop offset="1" stop-color="' +
          c +
          '" stop-opacity=".2"/></linearGradient>',
      )
      .join('') +
    '</defs>';
  const x = (i) => (i * 1300) / 175,
    y = (n) => 77 - (69 * n) / max;
  for (let j = 0; j <= 3; j++) body += line('M0 ' + (8 + j * 23) + 'H1300', '#eaf0f7');
  function area(fn, id, col) {
    const path = rows.map((r, i) => (i ? 'L' : 'M') + x(i) + ' ' + y(fn(r)) + 'H' + x(i + 1)).join(' ');
    return '<path d="' + path + 'V77H0Z" fill="url(#' + id + ')"/>' + line(path, col, 1.4);
  }
  body += area((r) => r.normal + r.attack, 'bad', '#e58a71') + area((r) => r.normal, 'good', '#0aa58b');
  body += rect(0, 0, 1300, 78, '#fff', 0, 'none', 'id="future" opacity=".54"');
  for (const t of [5, 30, 60, 90, 120, 150, 180])
    body += tx(
      x(t - 5),
      98,
      time(t),
      13,
      colors.sub,
      500,
      t === 5 ? 'start' : t === 180 ? 'end' : 'middle',
      'class="tick"',
    );
  body +=
    '<g id="cursor">' +
    line('M0 0V79', colors.violet, 2) +
    circle(0, 5, 5, colors.violet, 'stroke="white" stroke-width="2"') +
    '</g>';
  $('timeline').innerHTML =
    '<div class="panel timepanel"><div class="playrow"><div><button class="play" id="play"></button><button class="icon" id="reset" title="从第 5 秒重新播放" aria-label="重播">' +
    icon('reset') +
    '</button><button class="icon" id="step" title="下一秒" aria-label="下一秒">' +
    icon('next') +
    '</button><span id="clock" class="clock"></span><span class="sub">入口流量 · ' +
    units[S.p] +
    '</span></div><div><div id="speed"></div></div></div><div id="seek" tabindex="0" role="slider" aria-label="回放时间" aria-valuemin="6" aria-valuemax="180">' +
    svg(1300, 103, body, 'preserveAspectRatio="none"') +
    '</div></div>';
  $('speed').innerHTML = segment(
    [1, 2, 4, 8].map((v) => [v, v + '×']),
    S.speed,
    'speed',
    true,
  );
  const seek = $('seek');
  function seekTo(e) {
    const r = seek.getBoundingClientRect();
    const x = Math.max(0, Math.min(174, Math.floor(((e.clientX - r.left) / r.width) * 175)));
    setFrame(x);
  }
  seek.onpointerdown = (e) => {
    seek.setPointerCapture(e.pointerId);
    setPlay(false);
    seekTo(e);
  };
  seek.onpointermove = (e) => {
    if (seek.hasPointerCapture(e.pointerId)) seekTo(e);
    const r = seek.getBoundingClientRect(),
      ix = Math.max(0, Math.min(174, Math.floor(((e.clientX - r.left) / r.width) * 175)));
    const row = active.q[ix];
    tip(
      e,
      time(ix + 5) +
        ' – ' +
        time(ix + 6) +
        '\n正常 ' +
        fmt(row.normal) +
        '  ·  攻击 ' +
        fmt(row.attack) +
        ' ' +
        units[S.p],
    );
  };
  seek.onpointerleave = hideTip;
  seek.onkeydown = (e) => {
    if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
      e.preventDefault();
      setPlay(false);
      setFrame(S.k + (e.key === 'ArrowLeft' ? -1 : 1));
    }
  };
  $('play').onclick = () => {
    if (S.k === 174) setFrame(0);
    setPlay(!S.play);
  };
  $('step').onclick = () => {
    setPlay(false);
    setFrame(S.k + 1);
  };
  $('reset').onclick = () => {
    setFrame(0);
    setPlay(true);
  };
  setPlay(S.play);
}
function setPlay(v) {
  S.play = v;
  elapsed = 0;
  prevFrame = performance.now();
  if (!$('play')) return;
  $('play').innerHTML = icon(v ? 'pause' : 'play');
  $('play').setAttribute('aria-label', v ? '暂停' : '播放');
  text('runstate', v ? '回放中' : S.k === 174 ? '已结束' : '已暂停');
  if ($('runstate')) $('runstate').classList.toggle('still', !v);
  if ($('circuit')) {
    if (v) $('circuit').unpauseAnimations();
    else $('circuit').pauseAnimations();
  }
}
function setFrame(i) {
  S.k = Math.max(0, Math.min(174, i));
  S.what = null;
  if (S.k === 174) setPlay(false);
  else if (!S.play) text('runstate', '已暂停');
  updateFrame();
}
function updateFrame() {
  if (!$('clock')) return;
  $('clock').innerHTML = time(S.k + 6) + ' <small>/ 03:00</small>';
  $('seek').setAttribute('aria-valuenow', S.k + 6);
  const x = ((S.k + 1) * 1300) / 175;
  $('cursor').setAttribute('transform', 'translate(' + x + ',0)');
  $('future').setAttribute('x', x);
  $('future').setAttribute('width', 1300 - x);
  if (S.page === 'replay') paintReplay();
  else if (S.page === 'mlp') paintMLP();
  else if (S.page === 'q') paintQ();
}
function animate(now) {
  if (S.play && $('play') && active) {
    elapsed += Math.min(150, now - prevFrame) * S.speed;
    if (elapsed >= 1000) {
      elapsed -= 1000;
      setFrame(S.k + 1);
    }
  }
  prevFrame = now;
  requestAnimationFrame(animate);
}
function tip(e, s) {
  const n = $('tip');
  n.textContent = s;
  n.hidden = false;
  n.style.left = Math.max(6, Math.min(innerWidth - n.offsetWidth - 10, e.clientX + 12)) + 'px';
  n.style.top =
    Math.max(6, Math.min(innerHeight - n.offsetHeight - 10, e.clientY - n.offsetHeight - 10)) + 'px';
}
function hideTip() {
  $('tip').hidden = true;
}

const featureNames = {
  http: ['请求速率', '突发指数', '每连接请求数'],
  syn: ['SYN 速率', '握手完成率', '重传比例'],
  udp: ['包速率', '字节速率', '突发指数'],
};
const featureUnits = { http: [' 次/s', '', ' 次'], syn: [' 包/s', '%', '%'], udp: [' 包/s', ' B/s', ''] };
function sourceAtTime() {
  const st = active.ep.steps[S.k],
    ips = active.ep.ips,
    valid = st.active;
  let i = ips.indexOf(S.ip);
  if (!valid.includes(i)) {
    i = valid[0];
    S.ip = ips[i] ?? null;
  }
  const options = valid.map((j) => [ips[j], ips[j]]);
  if ($('srcSelect')) $('srcSelect').innerHTML = dropdown('ip', options, S.ip, '活跃来源 IP');
  if ($('ip')) $('ip').disabled = !valid.length;
  const r = active.q[S.k];
  return { i, st, score: st.risk[i], x: st.input[i], prev: r.prev[i], load: r.load, act: r.act[i], valid };
}
function ipHead() {
  return '<div class="ipbox"><span class="sub">来源 IP</span><div id="srcSelect"></div></div>';
}
function renderMLP() {
  $('view').innerHTML =
    '<div class="grid"><section class="panel board"><div class="hrow"><h2>单个来源的风险评分</h2>' +
    ipHead() +
    '</div><div id="network" class="networkwrap"></div><div id="verdict" class="networkbottom"></div><div class="inspect"><span id="label" class="sub"></span><button class="link" id="diffExample">下一处判断分歧 ' +
    icon('next') +
    '</button></div></section>' +
    '<section class="panel pad"><div class="hrow"><h2>相同误报预算下的识别率</h2><span class="sub">16 秒留出测试集</span></div><div id="roc" class="chart"></div>' +
    '<div class="budget"><span>误报上限</span><input type="range" id="budget" min="0" max="100" step=".1" aria-label="误报预算"><b class="purple" id="bp"></b><button class="icon" title="恢复 5% 预算" aria-label="恢复 5% 预算" data-budget="5">' +
    icon('reset') +
    '</button></div><div id="recall"></div></section></div>';
  $('diffExample').onclick = () => findDifference('mlp');
  $('budget').oninput = (e) => {
    S.budget = +e.target.value;
    paintROC();
  };
  paintROC(true);
}
function paintMLP() {
  const { i, x, score, st } = sourceAtTime(),
    w = model().net,
    c = colors;
  if (i == null) {
    $('network').innerHTML = '<p>此窗口没有活跃来源</p>';
    $('verdict').innerHTML = '';
    text('label', '');
    return;
  }
  const actual = active.ep.truth[S.k].includes(i);
  text('label', time(st.time - 5) + ' – ' + time(st.time) + '  /  实验标签 · ' + (actual ? '攻击' : '正常'));
  const a = zeros(32),
    b = zeros(16);
  forward(w, normalize(w, x), a, b);
  const unit = featureUnits[S.p];
  let layers = '',
    links = '',
    labels = '',
    moving = '';
  const activeMax = [Math.max(...a, 0.01), Math.max(...b, 0.01)];
  const pos = [
    Array.from({ length: 3 }, (_, j) => [173, 61 + 88 * j]),
    Array.from({ length: 32 }, (_, j) => [270 + 19 * (j % 2), 39 + 14.5 * Math.floor(j / 2)]),
    Array.from({ length: 16 }, (_, j) => [422, 39 + 14.5 * j]),
    [[563, 148]],
  ];
  for (let j = 0; j < 3; j++) {
    const v = x[j],
      y = pos[0][j][1],
      u = unit[j];
    labels +=
      rect(5, y - 32, 164, 64, 'white', 6, '#dce0ee') +
      tx(18, y - 8, featureNames[S.p][j], 14, c.sub) +
      tx(
        18,
        y + 17,
        v == null ? '缺失 · 中位数填补' : u === '%' ? pct(v, 1) : fmt(v) + u,
        v == null ? 13 : 19,
        c.ink,
        600,
      );
  }
  for (let l = 0; l < 3; l++) {
    const acts = [null, a, b][l];
    for (let [j, [px, py]] of pos[l].entries()) {
      const intensity = l ? acts[j] / activeMax[l - 1] : 1;
      const n = pos[l + 1].length;
      const ordered = pos[l + 1]
        .map((v, k) => [k, Math.abs(w['W' + l][j * n + k])])
        .sort((s, t) => t[1] - s[1])
        .slice(0, l === 0 ? 11 : l === 1 ? 3 : 1);
      for (const [k] of ordered) {
        const [ex, ey] = pos[l + 1][k],
          path = 'M' + px + ' ' + py + 'L' + ex + ' ' + ey;
        links += line(path, '#7568da', 0.7, 'opacity="' + (0.09 + intensity * 0.29) + '"');
        if (intensity > 0.25 && k === ordered[0][0] && !matchMedia('(prefers-reduced-motion: reduce)').matches)
          moving +=
            '<circle r="2.8" fill="#6860d9" opacity="0"><animateMotion begin="' +
            l * 0.52 +
            's" dur=".52s" fill="freeze" path="' +
            path +
            '"/><animate attributeName="opacity" values="0;1;1;0" dur=".52s" begin="' +
            l * 0.52 +
            's"/></circle>';
      }
      layers += circle(px, py, l ? 5.6 : 4.3, l ? '#e6e6fa' : c.violet, 'stroke="white" stroke-width="1.4"');
      if (l) layers += circle(px, py, 5.5, c.violet, 'opacity="' + Math.sqrt(intensity) + '"');
    }
  }
  const riskColor = score >= 0.5 ? '#ce5939' : '#068570';
  labels +=
    circle(563, 148, 52, 'white', 'stroke="#edf0f6" stroke-width="9"') +
    circle(
      563,
      148,
      52,
      'none',
      'stroke="' +
        riskColor +
        '" stroke-width="8" stroke-linecap="round" pathLength="1" stroke-dasharray="' +
        score +
        ' 1" transform="rotate(-90 563 148)"',
    ) +
    tx(563, 147, score.toFixed(3), 22, riskColor, 650, 'middle') +
    tx(563, 168, '风险分数', 13, c.sub, 500, 'middle');
  for (const [px, s] of [
    [86, '输入 · 3'],
    [280, 'ReLU · 32'],
    [422, 'ReLU · 16'],
    [563, 'Sigmoid · 1'],
  ])
    labels += tx(px, 294, s, 14, c.sub, 550, 'middle');
  $('network').innerHTML = svg(640, 309, links + moving + layers + labels);
  const rate = x[S.p === 'udp' ? 1 : 0],
    cutoff = model().cal.per_ip_p95;
  $('verdict').innerHTML =
    '<div class="tile"><div class="hrow"><strong>速率规则</strong><b class="' +
    (rate > cutoff ? 'red' : 'teal') +
    '">' +
    (rate > cutoff ? '告警' : '正常') +
    '</b></div><p>' +
    fmt(rate) +
    (rate > cutoff ? ' > ' : ' ≤ ') +
    fmt(cutoff) +
    ' ' +
    units[S.p] +
    '（P95）</p></div>' +
    '<div class="tile accent"><div class="hrow"><strong>MLP</strong><b class="' +
    (score >= 0.5 ? 'red' : 'teal') +
    '">' +
    (score >= 0.5 ? '告警' : '正常') +
    '</b></div><div class="hrow"><span class="sub">' +
    score.toFixed(3) +
    (score >= 0.5 ? ' ≥ ' : ' < ') +
    '0.5</span><button class="link" data-page="q">查看选档 ' +
    icon('arrow') +
    '</button></div></div>';
}
function paintROC(enter = false) {
  const pts = model().roc,
    c = colors,
    x = (f) => 45 + 461 * f,
    y = (r) => 211 - 187 * r;
  const idx = pts.findLastIndex((x) => x[0] <= S.budget / 100 + 1e-12),
    row = pts[idx];
  const px = x(S.budget / 100);
  if (enter) {
    let body = '';
    for (let j = 0; j <= 4; j++) {
      const v = j / 4;
      body +=
        line('M45 ' + y(v) + 'H506', '#e7eaf2') +
        line('M' + x(v) + ' 24V211', '#edf0f6') +
        tx(35, y(v) + 4, 25 * j, 12, c.sub, 500, 'end') +
        tx(x(v), 231, 25 * j, 12, c.sub, 500, 'middle');
    }
    body += tx(3, 13, '识别率 %', 13, c.sub) + tx(508, 252, '误报上限 %', 13, c.sub, 500, 'end');
    const path = (j) => pts.map((v, i) => (i ? 'H' + x(v[0]) + 'V' : 'M' + x(v[0]) + ' ') + y(v[j])).join(' ');
    const lower = pts
      .slice()
      .reverse()
      .map((v, i) => 'V' + y(v[1]) + 'H' + x(pts[Math.max(0, pts.length - i - 2)][0]))
      .join(' ');
    body +=
      '<path d="' +
      path(2) +
      lower +
      'Z" fill="#0eb896" opacity=".09"/>' +
      line(path(1), c.violet, 2.3, 'stroke-dasharray="5 4"') +
      line(path(2), c.teal, 3, 'class="lineDraw" pathLength="1"');
    body += '<g id="rocmarker"></g>';
    $('roc').innerHTML = svg(529, 259, body);
    $('roc').querySelector('svg').onclick = (e) => {
      const s = e.currentTarget,
        r = s.createSVGPoint();
      r.x = e.clientX;
      r.y = e.clientY;
      S.budget = Math.max(
        0,
        Math.min(100, Math.round(((r.matrixTransform(s.getScreenCTM().inverse()).x - 45) / 461) * 1000) / 10),
      );
      paintROC();
    };
  }
  $('rocmarker').innerHTML =
    line('M' + px + ' 24V211', '#8995ae', 1.25, 'stroke-dasharray="3 4"') +
    [1, 2]
      .map((j) => circle(px, y(row[j]), 5.4, j === 1 ? c.violet : c.teal, 'stroke="white" stroke-width="2"'))
      .join('');
  $('budget').value = S.budget;
  text('bp', S.budget + '%');
  $('recall').innerHTML =
    '<div class="hrow"><div class="metric"><span class="statline">' +
    dot(c.violet) +
    '单速率规则</span><b class="value purple">' +
    pct(row[1], 2) +
    '</b></div><div class="metric"><span class="statline">' +
    dot(c.teal) +
    'MLP</span><b class="value teal">' +
    pct(row[2], 2) +
    '</b></div></div>';
}
function renderQ() {
  $('view').innerHTML =
    '<div class="grid equal"><section class="panel pad"><div class="hrow"><h2>决策输入</h2>' +
    ipHead() +
    '</div><div class="qinputs">' +
    '<div class="sliderrow"><span>MLP 风险</span><input aria-label="MLP 风险" type="range" min="0" max="1" step=".001" id="risk"><b id="riskV"></b></div>' +
    '<div class="sliderrow"><span>队列压力</span><input aria-label="队列压力" type="range" min="0" max="1" step=".001" id="load"><b id="loadV"></b></div>' +
    '<div class="sliderrow"><span>上一档</span><div id="old"></div></div><div class="qhelp"><span id="mode"></span><button class="link" id="restore">' +
    icon('reset') +
    '恢复回放值</button></div>' +
    '<div id="chosen"></div><div class="qhelp" id="comparison"></div><div class="qhelp"><span id="perIp"></span><button class="link" id="diffTier">下一处选档分歧 ' +
    icon('next') +
    '</button></div></div></section>' +
    '<section class="panel pad"><div class="hrow"><h2 id="heatTitle">动作表</h2><span class="sub">4 × 4 × 3 = 48 个状态</span></div><div class="heat-layout"><div style="display:flex;flex-direction:column;align-items:center;color:var(--sub)">↑<span style="writing-mode:vertical-rl">风险分数</span></div><div id="matrix" class="heat"></div></div><div class="hrow"><span class="sub">斜纹表示训练未访问</span><b class="sub">队列压力 →</b></div></section></div>';
  for (const k of ['risk', 'load']) $(k).oninput = (e) => manualQ({ [k]: +e.target.value });
  $('diffTier').onclick = () => findDifference('q');
  $('restore').onclick = () => {
    S.what = null;
    paintQ();
  };
}
function manualQ(change) {
  const a = sourceAtTime();
  if (a.i == null) return;
  setPlay(false);
  S.what = { risk: a.score, load: a.load, old: a.prev, ...S.what, ...change };
  paintQ();
}
function paintQ() {
  const f = sourceAtTime();
  if (f.i == null) {
    text('mode', '没有活跃来源');
    return;
  }
  const { risk, load, old } = S.what || { risk: f.score, load: f.load, old: f.prev };
  const mid = stateId(risk, load, old),
    m = model(),
    a = m.policy[mid],
    unit = units[S.p];
  $('risk').value = risk;
  $('load').value = load;
  text('riskV', risk.toFixed(3));
  text('loadV', pct(load, 1));
  $('old').innerHTML = segment(
    tiers.map((n, i) => [i, n]),
    old,
    'prev',
    true,
  );
  $('mode').innerHTML = S.what
    ? '<span class="badge warn">试算 · 不计入回放</span>'
    : '<span class="statline">' + dot(colors.teal) + time(f.st.time) + ' 决策</span>';
  $('restore').disabled = !S.what;
  text('heatTitle', '上一档为「' + tiers[old] + '」');
  let cells = '';
  for (let r = 3; r >= 0; r--) {
    cells += '<span class="ax">' + ['0', '0.25', '0.50', '0.75'][r] + '+</span>';
    for (let l = 0; l < 4; l++) {
      const idx = 12 * r + 3 * l + old,
        tier = m.policy[idx];
      cells +=
        '<button class="cell a' +
        tier +
        (m.visits[idx] ? '' : ' unseen') +
        (idx === mid ? ' active' : '') +
        '" data-cell="' +
        r +
        ',' +
        l +
        '" title="风险档 ' +
        (r + 1) +
        ' · 压力档 ' +
        (l + 1) +
        ' · ' +
        fmt(m.cal.limits[tier]) +
        ' ' +
        unit +
        '">' +
        tiers[tier] +
        '</button>';
    }
  }
  $('matrix').innerHTML =
    cells +
    '<span></span>' +
    ['0+', '0.30+', '0.60+', '0.90+'].map((s) => '<span class="ax">' + s + '</span>').join('');
  $('chosen').innerHTML =
    '<div class="quotaLine"><div><span class="sub">下一秒限额</span><h2 class="purple">' +
    tiers[a] +
    '</h2></div>' +
    icon('arrow') +
    '<div><b class="big">' +
    fmt(m.cal.limits[a]) +
    '</b> ' +
    unit +
    '</div></div>';
  const b = S.what ? prior[mid] : active.base[S.k].act[f.i];
  $('comparison').innerHTML =
    '<span>' +
    (S.what ? '相同上一档下的人工限额' : '人工分档实际限额') +
    '</span><b>' +
    tiers[b] +
    ' · ' +
    fmt(m.cal.limits[b]) +
    ' ' +
    unit +
    '</b>';
  const [incoming, admitted] = active.q[S.k].lane[f.i];
  text(
    'perIp',
    S.what ? '每秒最多切换一档' : '该秒通过 / 到达  ' + fmt(admitted) + ' / ' + fmt(incoming) + ' ' + unit,
  );
}

const protoColor = { http: '#5f59dc', syn: '#df7a46', udp: '#009b82' };
function renderResults() {
  const all = D.catalog,
    group = all.filter((c) => c.p === S.p),
    win = all.filter((r) => r.q[1] > r.base[1]).length,
    tie = all.filter((r) => r.q[1] === r.base[1]).length;
  const [u, v] = ['base', 'q'].map((k) => group.reduce((a, r) => sum(a, r[k]), blank()));
  $('view').innerHTML =
    '<div class="grid summary"><section class="panel pad"><div class="hrow"><h2>' +
    S.p.toUpperCase() +
    ' · 流量去向</h2><div class="key"><span>' +
    dot(colors.violet) +
    '人工分档</span><span>' +
    dot(colors.teal) +
    'Q 策略</span></div></div>' +
    '<div id="normalS" class="sankey"></div><div id="attackS" class="sankey"></div><div class="meter"><span>正常完成率变化</span><strong class="teal">' +
    delta(v[1] / v[0] - u[1] / u[0]) +
    '</strong>个百分点</div><div class="meter"><span>攻击放行率变化</span><strong class="' +
    (v[5] > u[5] ? 'red' : 'teal') +
    '">' +
    delta(v[5] / v[4] - u[5] / u[4]) +
    '</strong>个百分点</div></section>' +
    '<section class="panel pad"><div class="hrow"><h2>正常访问失败率</h2><div class="key">' +
    Object.keys(protoColor)
      .map((p) => '<span>' + dot(protoColor[p]) + p.toUpperCase() + '</span>')
      .join('') +
    '</div></div>' +
    '<div class="scatter" id="scatter"></div><div class="hrow"><div class="metric"><b class="teal value">' +
    win +
    '</b> 改善 &nbsp; <b class="value">' +
    tie +
    '</b> 持平 &nbsp; <b class="value">' +
    (all.length - win - tie) +
    '</b> 下降</div><span class="sub">选中散点查看回合 ↗</span></div></section></div>';
  $('normalS').innerHTML = sankey(
    '正常请求',
    u.slice(1, 4).map((n) => n / u[0]),
    v.slice(1, 4).map((n) => n / v[0]),
    ['完成', '限流', '超时'],
  );
  $('attackS').innerHTML = sankey(
    '攻击流量',
    [1 - u[5] / u[4], u[5] / u[4]],
    [1 - v[5] / v[4], v[5] / v[4]],
    ['拦截', '放行'],
  );
  let body = '';
  const x = (p) => 61 + (390 * p) / 0.6,
    y = (p) => 440 - (390 * p) / 0.6;
  body += '<path d="M61 440L451 50V440Z" fill="#eaf8f5"/>';
  for (let j = 0; j <= 4; j++) {
    const a = j * 0.15;
    body +=
      line('M61 ' + y(a) + 'H451M' + x(a) + ' 50V440', '#dee4ed') +
      tx(x(a), 461, j * 15, 13, colors.sub, 500, 'middle') +
      tx(47, y(a) + 4, j * 15, 13, colors.sub, 500, 'end');
  }
  body +=
    line('M61 440L451 50', '#8892a9', 1.3, 'stroke-dasharray="5 5"') +
    tx(257, 488, '人工分档 · 失败率 (%)', 15, colors.sub, 500, 'middle') +
    tx(15, 245, 'Q 策略 · 失败率 (%)', 15, colors.sub, 500, 'middle', 'transform="rotate(-90 15 245)"') +
    tx(291, 409, 'Q 策略失败更少', 15, '#008773', 600) +
    tx(286, 193, '持平', 13, colors.sub, 500, 'middle', 'transform="rotate(-45 286 193)"');
  const sorted = all.slice().sort((a, b) => (a.p === S.p) - (b.p === S.p)),
    bins = Array.from({ length: 12 }, () => [0, 0]);
  for (const [i, r] of sorted.entries()) {
    const a = 1 - r.base[1] / r.base[0],
      b = 1 - r.q[1] / r.q[0],
      hi = r.p === S.p;
    bins[Math.min(11, Math.floor(a / 0.05))][0]++;
    bins[Math.min(11, Math.floor(b / 0.05))][1]++;
    const label =
      r.p.toUpperCase() +
      ' · ' +
      (r.mixed ? '混合' : '单协议') +
      ' · ' +
      ['', '简单', '中等', '困难'][r.d] +
      ' · 第 ' +
      r.rep +
      ' 组';
    body += circle(
      x(a),
      y(b),
      hi ? 6.1 : 4.8,
      protoColor[r.p],
      'tabindex="0" role="button" aria-label="' +
        label +
        '" data-point="' +
        r.key +
        '" data-info="' +
        label +
        '|人工 ' +
        pct(a, 2) +
        ' → Q ' +
        pct(b, 2) +
        '" class="point pop" style="--opacity:' +
        (hi ? 0.96 : 0.54) +
        ';animation-delay:' +
        i * 0.008 +
        's" stroke="#fff" stroke-width="1.2"',
    );
  }
  const peak = Math.max(...bins.flat());
  bins.forEach(([a, b], i) => {
    body +=
      rect(61 + i * 32.5, 45 - (35 * a) / peak, 31, (35 * a) / peak, '#cdcbf7', 1) +
      rect(456, 440 - (i + 1) * 32.5, (35 * b) / peak, 31, '#9bdfd0', 1);
  });
  $('scatter').innerHTML = svg(506, 498, body);
  document.querySelectorAll('[data-info]').forEach((el) => {
    el.onpointermove = (e) => tip(e, el.dataset.info.replace('|', '\n'));
    el.onpointerleave = hideTip;
    el.onfocus = () => {
      const r = el.getBoundingClientRect();
      tip({ clientX: r.x, clientY: r.y }, el.dataset.info.replace('|', '\n'));
    };
    el.onblur = hideTip;
  });
  text('source', '36 次采集 · 54 个协议回合 · 每协议 6 组独立正常访问计划');
}
function sankey(title, a, b, names) {
  const h = 62,
    top = 37,
    gap = 26,
    x0 = 91,
    x1 = 359,
    c = colors;
  let data = tx(0, 18, title, 16, c.ink, 650);
  const split = gap / (a.length - 1);
  const left = [top, top + h + gap];
  const outputY = [];
  let dy = top;
  for (let j = 0; j < a.length; j++) {
    outputY.push(dy);
    dy += h * (a[j] + b[j]) + split;
  }
  const positions = names.length === 3 ? [61, 128, 178] : [75, 161];
  for (let j = 0; j < a.length; j++) {
    const out = outputY[j],
      end = h * (a[j] + b[j]);
    data += rect(x1, out, 6, end, '#8c9aaf', 1);
    data +=
      tx(384, positions[j] - 6, names[j], 14, c.ink, 600) +
      tx(384, positions[j] + 13, pct(a[j], 2), 15, c.violet, 600) +
      tx(448, positions[j] + 13, '→', 14, c.sub) +
      tx(471, positions[j] + 13, pct(b[j], 2), 15, '#008975', 600);
  }
  for (const [i, values] of [a, b].entries()) {
    const color = i ? c.teal : c.violet;
    let start = left[i];
    data +=
      rect(x0 - 7, start, 7, h, color, 1) +
      tx(72, start + 36, i ? 'Q 策略' : '人工分档', 15, c.ink, 550, 'end');
    values.forEach((v, j) => {
      const ht = h * v,
        dy = outputY[j] + (i ? a[j] * h : 0),
        curve = (from, to) => 'M' + x0 + ' ' + from + ' C205 ' + from + ' 245 ' + to + ' ' + x1 + ' ' + to;
      const d =
        curve(start, dy) +
        'v' +
        ht +
        ' C245 ' +
        (dy + ht) +
        ' 205 ' +
        (start + ht) +
        ' ' +
        x0 +
        ' ' +
        (start + ht) +
        'Z';
      data +=
        '<path d="' +
        d +
        '" fill="' +
        color +
        '" fill-opacity=".29"><animate attributeName="fill-opacity" from=".04" to=".29" dur=".75s"/></path>';
      if (ht > 1.5)
        data +=
          '<path d="' +
          curve(start + ht / 2, dy + ht / 2) +
          '" fill="none" stroke="' +
          color +
          '" stroke-width="' +
          Math.min(2, ht / 2) +
          '" stroke-linecap="round" opacity=".68" stroke-dasharray="3 13"><animate attributeName="stroke-dashoffset" from="16" to="0" dur="1.2s" repeatCount="indefinite"/></path>';
      start += ht;
    });
  }
  return svg(546, 205, data);
}
function plotSeries(points, options) {
  const { color, point, maxX, percent, fixed } = options;
  const vals = points.map((p) => p[1]),
    low = fixed?.[0] ?? Math.min(...vals),
    high = fixed?.[1] ?? Math.max(...vals);
  const pad = (high - low || 0.05) * 0.12;
  const min = Math.max(0, low - pad),
    max = Math.min(percent ? 1 : Infinity, high + pad);
  const x = (p) => 61 + (p / maxX) * 453,
    y = (v) => 204 - ((v - min) / (max - min || 1)) * 168;
  let s = '';
  for (let j = 0; j < 4; j++) {
    const v = min + ((max - min) * j) / 3;
    s +=
      tx(50, y(v) + 5, percent ? pct(v, 1) : v.toFixed(3), 13, colors.sub, 500, 'end') +
      line('M61 ' + y(v) + 'H514', '#e5e9f3');
  }
  for (let j = 0; j <= 4; j++) {
    const n = Math.round((j * maxX) / 4);
    s += tx(x(n), 227, n, 13, colors.sub, 500, 'middle');
  }
  const path = points.map(([p, v], i) => (i ? 'L' : 'M') + x(p) + ' ' + y(v)).join(' ');
  if (path) {
    const last = points.at(-1);
    s += '<path d="' + path + 'V204H' + x(points[0][0]) + 'Z" fill="' + color + '" opacity=".055"/>';
    s += line(path, color, 2.6);
    if (points.length < 24)
      for (const [p, v] of points) s += circle(x(p), y(v), 3.5, color, 'stroke="white" stroke-width="1.2"');
    const val = points.find((p) => p[0] === point);
    if (val)
      s +=
        line('M' + x(point) + ' 33V204', color, 1, 'stroke-dasharray="3 4"') +
        circle(x(point), y(val[1]), 5.7, color, 'stroke="white" stroke-width="2"') +
        tx(x(point), 22, '第 ' + point + ' 轮', 13, color, 600, point > maxX * 0.8 ? 'end' : 'middle');
    s += circle(x(last[0]), y(last[1]), 3.8, color);
  }
  return svg(533, 238, s);
}
function renderTraining() {
  const m = model(),
    run = trainRuns[S.p];
  $('view').innerHTML =
    '<div class="grid equal trainGrid">' +
    '<section class="panel pad"><div class="hrow"><h2>MLP · 验证损失</h2><span class="sub">3 → 32 → 16 → 1</span></div><div class="statline"><b class="big purple" id="lossNow"></b><span id="epochNow" class="sub"></span></div><div class="chart" id="lossChart"></div><div class="meter"><span>验证集平衡准确率</span><strong id="balNow"></strong></div><div class="trainstrip"><div><div class="hrow"><span>训练窗口</span><b>' +
    fmt(m.n) +
    '</b></div><div class="hrow"><span>验证窗口</span><b>' +
    fmt(m.nv) +
    '</b></div></div><div id="selectionM"></div></div></section>' +
    '<section class="panel pad"><div class="hrow"><h2>Q 表 · 验证集正常完成率</h2><span class="sub">每 5 轮验证</span></div><div class="statline"><b class="big teal" id="successNow"></b><span id="passNow" class="sub"></span></div><div class="chart" id="qChart"></div><div class="meter"><span>当前轮平均奖励</span><strong id="rewNow"></strong></div><div class="trainstrip"><div><h3 id="selectionQ"></h3><p class="sub">动作表 · 上一档为适中</p></div><div id="trainHeat" class="miniheat"></div></div></section></div>' +
    '<div class="panel trainstatus"><div style="flex:1"><div class="hrow"><h3 id="trainLabel"></h3><b class="sub" id="duration"></b></div><div class="prog"><div id="progress"></div></div><p id="trainNote"></p></div><button class="solid" id="trainBtn">' +
    icon('training') +
    '重新训练 ' +
    S.p.toUpperCase() +
    '</button></div>';
  $('trainBtn').onclick = () => startTraining(S.p);
  paintTrain(run);
  if (run && !run.running && !run.error) trainingScrubber(run);
}
function trainingScrubber(run) {
  const panel = document.querySelector('.trainstatus .prog');
  if (!panel) return;
  const total = run.ml.length + run.rewards.length;
  panel.outerHTML =
    '<div class="scrub"><button class="icon" title="回看训练" aria-label="播放训练记录" id="playTrain">' +
    icon('play') +
    '</button><input type="range" aria-label="逐轮查看训练记录" min="1" max="' +
    total +
    '" value="' +
    total +
    '" id="scrubTrain"></div>';
  const track = $('scrubTrain'),
    btn = $('playTrain');
  let timer = null;
  function stop() {
    clearInterval(timer);
    timer = null;
    btn.innerHTML = icon('play');
  }
  function seek(value) {
    const k = Math.min(run.ml.length, value),
      pass = value - k;
    const qh = run.qh.filter((r) => r[0] <= pass);
    const partial = {
      ...run,
      ml: run.ml.slice(0, k),
      bal: run.bal.slice(0, k),
      qh,
      rewards: run.rewards.slice(0, pass),
      bestM: run.marksM[k - 1],
      bestQ: run.marksQ[pass - 1],
      policy: run.policies[pass - 1] ?? prior,
    };
    paintTrain(value === total ? run : partial);
    if (value !== total)
      text(
        'trainLabel',
        pass ? 'Q 表 · 第 ' + pass + ' / 80 轮' : 'MLP · 第 ' + k + ' / ' + run.ml.length + ' 轮',
      );
    text('trainNote', '逐轮回看本次训练 · 验证集选择检查点');
  }
  track.oninput = () => {
    stop();
    seek(+track.value);
  };
  btn.onclick = () => {
    if (timer) {
      stop();
      return;
    }
    if (+track.value >= total) track.value = 1;
    btn.innerHTML = icon('pause');
    timer = setInterval(() => {
      if (!track.isConnected) {
        stop();
        return;
      }
      track.value = +track.value + 1;
      seek(+track.value);
      if (+track.value === total) stop();
    }, 70);
  };
  text('trainNote', '逐轮回看本次训练 · 验证集选择检查点');
}
function paintTrain(run) {
  const m = model(),
    ml = run?.ml ?? m.mloss,
    qh = run?.qh ?? m.qhist,
    rewards = run?.rewards ?? m.qreward;
  const epoch = ml.length,
    pass = rewards.length,
    selectedM = run ? run.bestM : m.epoch,
    selectedQ = run ? run.bestQ : m.best;
  const live = run?.running;
  text('lossNow', epoch ? ml.at(-1).toFixed(4) : '—');
  text('epochNow', '第 ' + epoch + ' 轮');
  text('successNow', pct(qh.at(-1)[1], 2));
  text('passNow', '第 ' + qh.at(-1)[0] + ' 轮验证');
  text('rewNow', pass ? rewards.at(-1).toFixed(3) : '—');
  text('balNow', pct((run?.bal ?? m.mbal).at(-1), 2));
  text('selectionM', selectedM ? '选中第 ' + selectedM + ' 轮' : '等待验证');
  text('selectionQ', selectedQ ? '选中第 ' + selectedQ + ' 轮' : '初始策略');
  $('lossChart').innerHTML = plotSeries(
    ml.map((v, i) => [i + 1, v]),
    {
      color: colors.violet,
      point: selectedM,
      maxX: m.mloss.length,
      fixed: [Math.min(...m.mloss), Math.max(...m.mloss)],
    },
  );
  $('qChart').innerHTML = plotSeries(qh, {
    color: colors.teal,
    point: selectedQ,
    maxX: 80,
    percent: true,
    fixed: [Math.min(...m.qhist.map((x) => x[1])), Math.max(...m.qhist.map((x) => x[1]))],
  });
  const pol = run?.policy ?? m.policy;
  $('trainHeat').innerHTML = Array.from(
    { length: 16 },
    (_, j) => '<span class="a' + pol[(3 - Math.floor(j / 4)) * 12 + 3 * (j % 4) + 1] + '"></span>',
  ).join('');
  if ($('progress')) $('progress').style.width = (run ? (epoch / m.mloss.length + pass / 80) * 50 : 100) + '%';
  $('trainBtn').disabled = !!live;
  text(
    'trainLabel',
    run?.error
      ? '计算中断'
      : live
        ? run.stage === 'q'
          ? '冻结 MLP · 训练 Q 表'
          : '训练 MLP'
        : run
          ? '训练完成 · ' + (run.match ? '已复现原策略' : '结果与归档有差异')
          : '已归档的训练记录',
  );
  text('duration', run?.ms ? '本次计算 ' + (run.ms / 1000).toFixed(2) + ' 秒' : S.p.toUpperCase());
  text('trainNote', run?.error || '固定随机种子 · 三档难度混合训练 · 仅用验证集选择模型与策略');
}
async function startTraining(p) {
  if (trainRuns[p]?.running) return;
  const m = D.models[p],
    run = (trainRuns[p] = {
      running: true,
      stage: 'mlp',
      ml: [],
      bal: [],
      qh: [m.qhist[0]],
      rewards: [],
      policy: prior,
      marksM: [],
      marksQ: [],
      policies: [],
    });
  renderTraining();
  const workerBody = $('engine').textContent + '\n' + workerTask.toString() + '\nself.onmessage=workerTask;';
  const url = URL.createObjectURL(new Blob([workerBody], { type: 'text/javascript' }));
  const worker = new Worker(url);
  URL.revokeObjectURL(url);
  const refresh = () => {
    if (S.page === 'training' && S.p === p && (run.running || run.error)) paintTrain(run);
  };
  let pending = false;
  const draw = () => {
    if (!pending) {
      pending = true;
      requestAnimationFrame(() => {
        pending = false;
        refresh();
      });
    }
  };
  worker.onmessage = (e) => {
    const r = e.data;
    run.stage = r.stage;
    if (r.stage === 'mlp') {
      run.ml.push(r.loss);
      run.bal.push(r.score);
      run.bestM = r.best;
      run.marksM.push(r.best);
    }
    if (r.stage === 'q') {
      run.rewards.push(r.reward);
      if (r.success != null) run.qh.push([r.pass, r.success]);
      run.policy = r.policy;
      run.bestQ = r.best;
      run.policies.push(r.policy);
      run.marksQ.push(r.best);
    }
    if (r.stage === 'finish') {
      run.running = false;
      run.ms = r.ms;
      run.policy = r.policy;
      run.match = r.match;
      worker.terminate();
      if (S.page === 'training' && S.p === p) renderTraining();
      return;
    }
    draw();
  };
  worker.onerror = (e) => {
    run.running = false;
    run.error = e.message;
    worker.terminate();
    refresh();
  };
  worker.postMessage({ data: D.training[p], model: m });
}
async function workerTask(e) {
  const { model, data } = e.data,
    packed = await unpack(data);
  const start = performance.now(),
    report = (row) => postMessage(row);
  const best = fitMLP(packed, model, report);
  const final = fitQ(packed, model, report, best.weights);
  const match =
    best.epoch === model.epoch &&
    final.pass === model.best &&
    final.policy.every((v, i) => v === model.policy[i]) &&
    Object.keys(best.weights).every((k) =>
      best.weights[k].every((v, i) => Math.abs(v - model.net[k][i]) < 1e-7),
    );
  postMessage({ stage: 'finish', ms: performance.now() - start, match, policy: final.policy });
}

// Walk in time and source order. The label and which policy wins never affect selection.
function findDifference(kind) {
  setPlay(false);
  const ip = active.ep.ips.indexOf(S.ip),
    isQ = kind === 'q';
  for (let offset = 0; offset <= 175; offset++) {
    const k = (S.k + offset) % 175,
      step = active.ep.steps[k];
    for (const j of step.active) {
      if ((offset === 0 && j <= ip) || (offset === 175 && j > ip)) continue;
      const differs = isQ
        ? active.base[k].act[j] !== active.q[k].act[j]
        : step.risk[j] >= 0.5 !== step.input[j][S.p === 'udp' ? 1 : 0] > model().cal.per_ip_p95;
      if (differs) {
        S.ip = active.ep.ips[j];
        setFrame(k);
        return;
      }
    }
  }
  const btn = $(isQ ? 'diffTier' : 'diffExample');
  btn.textContent = '本回合无分歧';
  btn.disabled = true;
}

const narrow = matchMedia('(max-width: 920px)');
narrow.addEventListener('change', () => {
  if (active && S.page === 'replay') show();
});
function compactFlow() {
  const c = colors;
  let s = '';
  for (let i = 0; i < 2; i++) {
    const x = 85 + i * 185,
      t = i ? c.coral : c.teal;
    const d = 'M' + x + ' 53V62Q' + x + ' 74 ' + (x + (i ? -12 : 12)) + ' 74H179V88';
    s +=
      tx(x, 16, i ? '攻击流量' : '正常访问', 13, t, 600, 'middle') +
      tx(x, 40, '', 19, c.ink, 650, 'middle', 'id="rate' + i + '"') +
      tx(x + 45, 40, units[S.p], 10, c.sub, 500, 'start') +
      line(d, '#dbe0ee', 3);
    for (let j = 0; j < 4; j++)
      s +=
        '<circle r="3" fill="' +
        t +
        '"><animateMotion dur="1.6s" begin="-' +
        0.4 * j +
        's" repeatCount="indefinite" path="' +
        d +
        '"/></circle>';
  }
  s +=
    rect(66, 90, 226, 42, '#fff', 5, '#c9c6fb') +
    network(80, 98, 48, 24) +
    tx(141, 116, 'MLP', 16, c.violet, 650) +
    tx(201, 115, '', 12, c.sub, 500, 'start', 'id="sources"') +
    '<g data-page="mlp">' +
    rect(66, 90, 226, 42, 'transparent') +
    '</g>';
  for (let i = 0; i < 2; i++) {
    const x = 85 + i * 185,
      col = i ? c.violet : c.sub;
    const d = 'M179 132V147H' + x + 'V161';
    s += line(d, '#d9deeb', 2.5);
    for (let j = 0; j < 5; j++)
      s +=
        '<circle r="2.8" fill="' +
        (j % 2 ? c.teal : c.coral) +
        '"><animateMotion dur="2s" begin="-' +
        0.4 * j +
        's" repeatCount="indefinite" path="' +
        d +
        '"/></circle>';
    s +=
      rect(x - 79, 162, 158, 234, i ? '#f6f5ff' : '#f9fafc', 6, '#e3e6ef') +
      tx(x, 184, i ? 'Q 动态选档' : '人工分档', 15, col, 650, 'middle') +
      tx(x, 206, '', 11, c.sub, 500, 'middle', 'id="limit' + i + '"');
    for (let j = 0; j < 12; j++)
      s += rect(x - 59 + j * 10, 216, 8, 12, '#e4e8ef', 1, 'none', 'id="g' + i + '-' + j + '"');
    s +=
      tx(x - 67, 247, '', 11, c.sub, 500, 'start', 'id="load' + i + '"') +
      tx(x + 67, 247, '', 11, c.sub, 500, 'end', 'id="fail' + i + '"');
    for (let j = 0; j < 2; j++) {
      const y = 268 + j * 65;
      s +=
        tx(x, y, j ? '攻击放行率 ↓' : '正常完成率 ↑', 12, c.sub, 500, 'middle') +
        tx(x, y + 25, '', 23, !j && i ? c.teal : c.ink, 650, 'middle', 'id="metric' + i + j + '" class="num"') +
        rect(x - 62, y + 36, 124, 5, '#e7eaf4', 2) +
        rect(x - 62, y + 36, 0, 5, j ? c.coral : i ? c.teal : '#918dde', 2, 'none', 'id="fill' + i + j + '"');
    }
    if (i) s += '<g data-page="q">' + rect(x - 79, 162, 158, 48, 'transparent') + '</g>';
  }
  return svg(358, 405, s, 'id="circuit"');
}
