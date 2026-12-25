// The archived ROC frontiers are step functions. Never interpolate between budgets.
function frontier(p) {
  const pts = D.models[p].roc;
  return pts[pts.findLastIndex((v) => v[0] <= S.budget / 100 + 1e-12)];
}
const rocX = (f) => 43 + 429 * f,
  rocY = (r) => 229 - 197 * r;
function renderDetection() {
  $('view').innerHTML =
    '<div class="detectGrid"><section><h3>攻击识别率 <small>（%）</small></h3><div id="roc" class="chart"></div>' +
    '<div class="budget"><label for="budget">误报上限</label><input type="range" min="0" max="100" step="0.1" id="budget"><b id="bp"></b><button class="icon" data-budget="5" title="恢复 5% 误报上限" aria-label="恢复 5% 误报上限">' +
    icon('reset') +
    '</button></div></section>' +
    '<section><div id="recall"></div><div class="hrow recallTitle"><b>三个协议的识别率</b><span>相同误报上限</span></div><div class="chart" id="protocolRecall"></div></section></div>';
  const pts = model().roc,
    x = rocX,
    y = rocY,
    c = colors;
  let body = '';
  for (let j = 0; j <= 4; j++) {
    const v = j / 4;
    body +=
      line('M43 ' + y(v) + 'H472', c.grid) +
      line('M' + x(v) + ' 32V229', '#eaf1f2') +
      tx(33, y(v) + 4.5, 25 * j, 13.5, c.sub, 520, 'end') +
      tx(x(v), 249, 25 * j, 13.5, c.sub, 520, 'middle');
  }
  body += tx(257, 270, '误报上限（%）', 14, c.sub, 500, 'middle');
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
    'Z" fill="#84cbc3" opacity=".21"/>' +
    line(path(1), c.blue, 2.2, 'stroke-dasharray="6 5"') +
    line(path(2), c.teal, 3, 'class="lineDraw" pathLength="1"') +
    '<g id="rocmarker"></g>';
  $('roc').innerHTML = svg(
    495,
    278,
    body,
    'role="img" aria-label="在相同误报率上限下，MLP 与单速率规则的识别率"',
  );
  const chart = $('roc').firstChild;
  function setFromPlot(e) {
    const pt = chart.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    S.budget = Math.max(
      0,
      Math.min(
        100,
        Math.round(((pt.matrixTransform(chart.getScreenCTM().inverse()).x - 43) / 429) * 1000) / 10,
      ),
    );
    paintROC();
  }
  chart.onpointerdown = (e) => {
    chart.setPointerCapture(e.pointerId);
    setFromPlot(e);
  };
  chart.onpointermove = (e) => {
    if (chart.hasPointerCapture(e.pointerId)) setFromPlot(e);
  };
  $('budget').oninput = (e) => {
    S.budget = +e.target.value;
    paintROC();
  };
  paintROC();
}
function paintROC() {
  const c = colors,
    x = rocX(S.budget / 100),
    row = frontier(S.p),
    diff = row[2] - row[1];
  $('rocmarker').innerHTML =
    line('M' + x + ' 31V229', '#94afbb', 1.45, 'stroke-dasharray="3 4"') +
    [1, 2]
      .map((j) => circle(x, rocY(row[j]), 5, j === 1 ? c.blue : c.teal, 'stroke="white" stroke-width="1.8"'))
      .join('');
  $('budget').value = S.budget;
  $('budget').style.setProperty('--at', S.budget + '%');
  text('bp', S.budget + '%');
  const legend = (col, label, v) =>
    '<div class="hrow ' + col + '"><span><i></i>' + label + '</span><strong>' + pct(v, 2) + '</strong></div>';
  $('recall').innerHTML =
    '<h3>' +
    S.p.toUpperCase() +
    ' <small>误报率 ≤ ' +
    S.budget +
    '%</small></h3>' +
    legend('teal', 'MLP', row[2]) +
    legend('blue', '单速率规则', row[1]) +
    '<div class="deltaLine">' +
    (diff === 0
      ? '两种方法持平'
      : 'MLP ' +
        (diff > 0 ? '高' : '低') +
        ' <b class="' +
        (diff > 0 ? 'teal' : 'red') +
        '">' +
        Math.abs(diff * 100).toFixed(2) +
        '</b> 个百分点') +
    '</div>';
  let plot = '';
  for (let j = 0; j <= 4; j++) {
    plot +=
      line('M' + (55 + 61 * j) + ' 6V99', c.grid, 1) +
      tx(55 + 61 * j, 116, 25 * j + '%', 11.5, c.sub, 500, 'middle');
  }
  for (const [k, p] of ['http', 'syn', 'udp'].entries()) {
    const [, a, b] = frontier(p),
      y = 20 + 32 * k,
      lo = 55 + 244 * a,
      hi = 55 + 244 * b;
    plot +=
      '<g data-proto="' +
      p +
      '" class="point" role="button" tabindex="0" aria-label="' +
      p.toUpperCase() +
      ' 速率规则 ' +
      pct(a, 2) +
      ' MLP ' +
      pct(b, 2) +
      '">' +
      rect(-3, y - 14, 320, 28, p === S.p ? '#e9f4f3' : 'transparent', 4, 'none', 'opacity=".77"') +
      tx(1, y + 5, p.toUpperCase(), 13, p === S.p ? c.teal : c.sub, p === S.p ? 690 : 560) +
      line('M' + lo + ' ' + y + 'H' + hi, c.teal, 2.3) +
      circle(lo, y, 5.4, 'white', 'stroke="' + c.blue + '" stroke-width="2.5"') +
      circle(hi, y, 4.7, c.teal, 'stroke="white" stroke-width="1.4"') +
      '</g>';
  }
  $('protocolRecall').innerHTML = svg(316, 121, plot);
}

function renderFlows() {
  const [u, v] = summary(S.p),
    ok = v[1] / v[0] - u[1] / u[0],
    bad = v[5] / v[4] - u[5] / u[4];
  const note = (label, change, good) =>
    '<div class="outcome"><span>' +
    label +
    '</span><b class="' +
    (good ? 'teal' : 'red') +
    '">' +
    delta(change) +
    '</b><span>个百分点</span></div>';
  $('view').innerHTML =
    '<div class="flowGrid">' +
    '<section><div class="hrow"><h3>正常访问</h3><span>' +
    fmt(u[0]) +
    ' 次</span></div><div id="normalS" class="sankey"></div>' +
    note('完成率', ok, ok >= 0) +
    '</section>' +
    '<section><div class="hrow"><h3>攻击流量</h3><span>' +
    fmt(u[4]) +
    ' ' +
    { http: '次请求', syn: '个包', udp: '字节' }[S.p] +
    '</span></div><div id="attackS" class="sankey"></div>' +
    note('放行率', bad, bad <= 0) +
    '</section></div>' +
    '<div class="conclusion">' +
    {
      http: 'HTTP 正常访问多完成 <b>' + fmt(v[1] - u[1]) + '</b> 次，同时放行了更多攻击请求。',
      syn: 'SYN 的限流次数相同，正常访问少了 <b>' + fmt(u[3] - v[3]) + '</b> 次超时。',
      udp: 'UDP 误限的正常访问减少 <b>' + fmt(u[2] - v[2]) + '</b> 次，攻击放行率基本不变。',
    }[S.p] +
    '</div>';
  $('normalS').innerHTML = sankey(
    u.slice(1, 4).map((n) => n / u[0]),
    v.slice(1, 4).map((n) => n / v[0]),
    ['完成', '限流', '超时'],
  );
  $('attackS').innerHTML = sankey(
    [1 - u[5] / u[4], u[5] / u[4]],
    [1 - v[5] / v[4], v[5] / v[4]],
    ['拦截', '放行'],
  );
}
// Common output thickness is the sum of each policy's fraction in that category.
// The labels occupy fixed rows so small fractions remain legible.
function sankey(a, b, names) {
  const c = colors,
    h = 72,
    top = 16,
    gap = 45,
    x0 = 52,
    x1 = 231,
    split = gap / (a.length - 1);
  let s = '',
    dy = top;
  const oy = [];
  for (let j = 0; j < a.length; j++) {
    oy.push(dy);
    const end = h * (a[j] + b[j]),
      label = names.length === 3 ? [29, 108, 181][j] : [48, 164][j];
    s += rect(x1, dy, 6, Math.max(end, 0.45), '#8da8b0', 0.6);
    s +=
      line('M237 ' + (dy + end / 2) + 'L254 ' + label, '#a5bcc5', 1.05) +
      tx(260, label - 4, names[j], 15, c.ink, 650) +
      tx(260, label + 17, pct(a[j], 2), 15.5, c.blue, 630) +
      tx(330, label + 17, '→', 14, c.sub, 540, 'middle') +
      tx(400, label + 17, pct(b[j], 2), 15.5, c.teal, 660, 'end');
    dy += end + split;
  }
  for (const [i, vals] of [a, b].entries()) {
    const color = i ? c.teal : c.blue;
    let start = i ? top + h + gap : top;
    s += rect(x0 - 6, start, 6, h, color, 1) + tx(38, start + 41, i ? 'Q' : '人工', 15.3, color, 650, 'end');
    vals.forEach((v, j) => {
      const ht = h * v,
        dest = oy[j] + (i ? a[j] * h : 0);
      const ribbon = (from, to) =>
        'M' + x0 + ' ' + from + 'C123 ' + from + ' 160 ' + to + ' ' + x1 + ' ' + to;
      s +=
        '<path d="' +
        ribbon(start, dest) +
        'v' +
        ht +
        'C160 ' +
        (dest + ht) +
        ' 123 ' +
        (start + ht) +
        ' ' +
        x0 +
        ' ' +
        (start + ht) +
        'Z" fill="' +
        color +
        '" fill-opacity=".29" class="ribbon"/>';
      if (ht > 1.2)
        s += line(
          ribbon(start + ht / 2, dest + ht / 2),
          color,
          Math.min(2, ht / 2),
          'stroke-dasharray="3 12" class="current"',
        );
      start += ht;
    });
  }
  return svg(401, 216, s);
}

const trialName = (r) =>
  r.p.toUpperCase() +
  ' · ' +
  (r.mixed ? '混合' : '单协议') +
  ' · ' +
  ['', '简单', '中等', '困难'][r.d] +
  ' · 第 ' +
  r.rep +
  ' 组';
const failRate = (r) => 1 - r[1] / r[0];
function openPair(key) {
  const row = D.catalog.find((t) => t.key === key);
  if (!row) return;
  Object.assign(S, { p: row.p, rep: row.rep, mixed: +row.mixed, d: row.d, k: 174, ip: null, play: false });
  gotoPage('replay');
}
function renderResults() {
  const all = D.catalog,
    group = all.filter((r) => r.p === S.p);
  const wins = (rows) => rows.filter((r) => r.q[1] > r.base[1]).length;
  const ties = (rows) => rows.filter((r) => r.q[1] === r.base[1]).length;
  const c = colors;
  const tableRow = (p) => {
    const g = all.filter((r) => r.p === p),
      w = wins(g),
      t = ties(g);
    return (
      '<button class="protocolRow ' +
      (p === S.p ? 'active' : '') +
      '" data-proto="' +
      p +
      '"><span>' +
      dot(protoColor[p]) +
      p.toUpperCase() +
      '</span><b>' +
      w +
      '</b><span>' +
      t +
      '</span><span>' +
      (g.length - w - t) +
      '</span></button>'
    );
  };
  $('view').innerHTML =
    '<div class="pairedGrid"><div class="scatter" id="scatter"></div><section>' +
    '<h3>正常访问失败率</h3><div class="wins"><b class="teal">' +
    wins(all) +
    '</b> 组下降　<b>' +
    ties(all) +
    '</b> 组持平　<b>' +
    (all.length - wins(all) - ties(all)) +
    '</b> 组上升</div>' +
    '<div class="pairedTable"><div class="protocolRow"><span>协议</span><span>下降</span><span>持平</span><span>上升</span></div>' +
    ['http', 'syn', 'udp'].map(tableRow).join('') +
    '</div><div class="pairControl"><div class="local"><button id="backPair" aria-label="上一个回合">' +
    icon('back') +
    '</button><span id="pairName"></span><button id="nextPair" aria-label="下一个回合">' +
    icon('arrow') +
    '</button></div>' +
    '<div class="hrow"><div id="pairDetail"></div><button class="link" id="openPair">查看回合 ' +
    icon('arrow') +
    '</button></div></div></section></div>';
  const x = (v) => 60 + (293 * v) / 0.6,
    y = (v) => 310 - (293 * v) / 0.6;
  let plot = '<path d="M60 310L353 17V310Z" fill="#eef7f6"/>';
  for (let j = 0; j <= 4; j++) {
    const v = j * 0.15;
    plot +=
      line('M60 ' + y(v) + 'H353M' + x(v) + ' 17V310', c.grid) +
      tx(x(v), 328, j * 15 + '%', 12.5, c.sub, 530, 'middle') +
      tx(49, y(v) + 4, j * 15 + '%', 12.5, c.sub, 530, 'end');
  }
  plot +=
    line('M60 310L353 17', '#7294a1', 1.5, 'stroke-dasharray="5 5"') +
    tx(207, 348, '人工分档', 14, c.blue, 610, 'middle') +
    tx(12, 163, 'Q 表选档', 14, c.teal, 610, 'middle', 'transform="rotate(-90 12 163)"') +
    tx(247, 276, 'Q 失败率更低', 13, c.teal, 610, 'middle') +
    tx(264, 96, '持平', 12.5, c.sub, 550, 'middle', 'transform="rotate(-45 264 96)"');
  const sorted = all.slice().sort((a, b) => (a.p === S.p) - (b.p === S.p));
  let marks = '';
  for (const [i, r] of sorted.entries()) {
    const a = failRate(r.base),
      b = failRate(r.q),
      hi = r.p === S.p;
    const label = trialName(r) + '|人工 ' + pct(a, 2) + ' → Q ' + pct(b, 2);
    if (hi && b < a)
      plot += line(
        'M' + x(a) + ' ' + y(a) + 'V' + y(b),
        protoColor[r.p],
        1.3,
        'opacity=".45" stroke-dasharray="3 3"',
      );
    marks += circle(
      x(a),
      y(b),
      hi ? 5.5 : 4,
      protoColor[r.p],
      'tabindex="0" role="button" aria-label="' +
        label.replace('|', ' ') +
        '" data-point="' +
        r.key +
        '" data-info="' +
        label +
        '" class="point trial" style="--opacity:' +
        (hi ? 0.96 : 0.42) +
        ';--drop:' +
        (y(a) - y(b)) +
        'px;animation-delay:' +
        (i % 18) * 0.017 +
        's" stroke="#fff" stroke-width="1.3"',
    );
  }
  $('scatter').innerHTML = svg(
    366,
    355,
    plot +
      marks +
      circle(0, 0, 8.5, 'none', 'id="highlight" pointer-events="none" stroke="#1e3e49" stroke-width="1.6"'),
  );
  let selected;
  function select(r) {
    selected = r;
    const id = group.indexOf(r);
    text('pairName', trialName(r));
    $('pairDetail').innerHTML =
      '<b class="blue">' +
      pct(failRate(r.base), 2) +
      '</b>　→　<b class="teal">' +
      pct(failRate(r.q), 2) +
      '</b>';
    $('highlight').setAttribute('cx', x(failRate(r.base)));
    $('highlight').setAttribute('cy', y(failRate(r.q)));
    $('backPair').onclick = () => select(group[(id + group.length - 1) % group.length]);
    $('nextPair').onclick = () => select(group[(id + 1) % group.length]);
  }
  select(current());
  $('openPair').onclick = () => openPair(selected.key);
  document.querySelectorAll('[data-info]').forEach((el) => {
    const r = all.find((t) => t.key === el.dataset.point);
    const inspect = (e) => {
      if (r.p === S.p) select(r);
      tip(e, el.dataset.info.replace('|', '\n'));
    };
    el.onpointerenter = inspect;
    el.onpointerleave = hideTip;
    el.onfocus = () => {
      const pos = el.getBoundingClientRect();
      inspect({ clientX: pos.x, clientY: pos.y });
    };
    el.onblur = hideTip;
  });
}
