// The diagram is schematic. Every counter uses the recorded events up to this second.
function renderReplay() {
  const c = colors;
  const route = (d, lane, types, n) => {
    const inbound = lane.startsWith('in');
    const stroke = inbound ? types[0] : lane === 'base' ? c.blue : lane === 'q' ? c.teal : '#86a7ae';
    let s =
      line(d, '#c2d4d9', 2.4) +
      line(
        d,
        stroke,
        inbound ? 3.2 : 2.8,
        'opacity=".7" class="lineDraw" pathLength="1" style="animation-delay:' +
          (inbound ? 0 : lane.startsWith('fork') ? 0.25 : 0.5) +
          's"',
      );
    for (let j = 0; j < n; j++) {
      const type = types[j % types.length],
        bad = type === c.coral;
      const mark = bad
        ? '<path d="M0 -5.6L5.6 0 0 5.6 -5.6 0Z" fill="' + type + '"/>'
        : circle(0, 0, 4.6, type);
      s +=
        '<g class="bead" data-lane="' +
        lane +
        '" data-bad="' +
        (bad ? 1 : 0) +
        '" stroke="#fff" stroke-width="1.4">' +
        mark +
        '<animateMotion dur="' +
        n * 0.58 +
        's" begin="-' +
        j * 0.58 +
        's" repeatCount="indefinite" path="' +
        d +
        '"/></g>';
    }
    return s;
  };
  let lanes = '',
    marks = '';
  for (let i = 0; i < 2; i++) {
    const y = i ? 153 : 55,
      type = i ? c.coral : c.teal,
      policy = i ? c.teal : c.blue;
    const id = i ? 'q' : 'base';
    lanes += route('M104 ' + y + 'L207 104', 'in' + i, [type], 3);
    lanes += route('M209 104L308 ' + y + 'H352', 'fork' + i, [c.teal, c.coral], 4);
    lanes += route('M355 ' + y + 'H496', id, [c.teal, c.coral, c.teal], 4);
    marks +=
      tx(2, y - 8, i ? '攻击流量' : '正常访问', 15.5, type, 650) +
      tx(2, y + 17, '', 20, c.ink, 650, 'start', 'id="rate' + i + '"') +
      (i
        ? '<path d="M104 43L116 55 104 67 92 55Z" transform="translate(0 98)" fill="' +
          type +
          '" stroke="white" stroke-width="2.5"/>'
        : circle(104, y, 10, type, 'stroke="white" stroke-width="2.5"'));
    marks +=
      tx(351, y - 28, i ? 'Q 表选档' : '人工分档', 16, policy, 680, 'middle') +
      tx(351, y + 38, '', 13.5, c.sub, 520, 'middle', 'id="limit' + i + '"');
    marks += circle(351, y, 21, policy, 'stroke="white" stroke-width="3"');
    if (i) {
      for (let a = 0; a < 3; a++)
        for (let b = 0; b < 3; b++) {
          marks += rect(
            341 + b * 7,
            y - 10 + a * 7,
            5.8,
            5.8,
            '#fff',
            0.8,
            'none',
            'opacity="' + (0.5 + 0.12 * (b + a)) + '"',
          );
        }
      marks +=
        '<g data-page="q" tabindex="0" role="button" aria-label="查看 Q 表" class="point">' +
        rect(298, y - 42, 105, 72, 'transparent') +
        '</g>';
    } else {
      for (let j = 0; j < 3; j++) marks += rect(341, y - 10 + 8 * j, 20 - 5 * j, 4, 'white', 1);
    }
    marks +=
      tx(494, y - 28, '', 14.5, c.sub, 550, 'middle', 'id="load' + i + '"') +
      tx(494, y + 38, '', 13.5, c.sub, 520, 'middle', 'id="fail' + i + '"');
    marks += rect(464, y - 14, 60, 28, '#fff', 3, '#a8c0c7');
    for (let j = 0; j < 12; j++)
      marks += rect(468 + j * 4.4, y - 9, 3.05, 18, '#e2eaee', 0.75, 'none', 'id="g' + i + '-' + j + '"');
  }
  marks +=
    tx(209, 58, 'MLP', 18, c.teal, 700, 'middle') +
    tx(209, 150, '', 13.5, c.sub, 550, 'middle', 'id="sources"');
  marks += circle(209, 104, 30, '#fff', 'stroke="#097c80" stroke-width="2.8"');
  const cols = [[94, 104, 114], [89, 99, 109, 119], [104]];
  let nodes = '';
  for (let k = 0; k < 3; k++)
    for (const y of cols[k]) {
      const x = 193 + 16 * k;
      if (k)
        for (const py of cols[k - 1])
          marks += line('M' + (x - 16) + ' ' + py + 'L' + x + ' ' + y, '#74b5b2', 1);
      nodes += circle(x, y, k === 2 ? 4.6 : 3.4, c.teal, 'stroke="white" stroke-width=".8"');
    }
  marks +=
    nodes +
    '<g data-page="mlp" role="button" aria-label="查看来源风险" tabindex="0" class="point">' +
    circle(209, 104, 39, 'transparent') +
    '</g>';
  $('view').innerHTML =
    '<div class="replayRow"><div id="flow">' +
    svg(541, 208, lanes + marks, 'id="circuit" aria-label="两类流量经过相同的 MLP，再分别回放两种限流策略"') +
    '</div><div class="compare"><div class="metricTitles"><b>正常完成率 ↑</b><b>攻击放行率 ↓</b></div>' +
    [0, 1]
      .map(
        (i) =>
          '<div class="metricRow">' +
          [0, 1]
            .map(
              (j) =>
                '<div><strong id="metric' +
                i +
                j +
                '" class="' +
                (j ? '' : i ? 'teal' : 'blue') +
                '"></strong><div class="gauge"><i id="fill' +
                i +
                j +
                '" style="background:' +
                (j ? c.coral : i ? c.teal : c.blue) +
                '"></i></div></div>',
            )
            .join('') +
          '</div>',
      )
      .join('') +
    '</div></div><div class="replayNote"><div id="gain"></div><button class="link" data-page="results">全部配对结果 ' +
    icon('arrow') +
    '</button></div>';
}
function paintReplay() {
  const a = active.base[S.k],
    b = active.q[S.k],
    step = active.ep.steps[S.k];
  text('sources', step.active.length + ' 个活跃 IP');
  text('rate0', fmt(b.normal));
  text('rate1', fmt(b.attack));
  for (const [i, row] of [a, b].entries()) {
    const [n, ok, limited, late, bad, passed] = row.total;
    [ok / n, passed / bad].forEach((v, j) => {
      text('metric' + i + j, pct(v, 2));
      $('fill' + i + j).style.width = Number.isFinite(v) ? v * 100 + '%' : '0%';
    });
    text('limit' + i, '限流 ' + fmt(limited) + ' 次');
    text('fail' + i, '超时 ' + fmt(late) + ' 次');
    text('load' + i, '压力 ' + pct(row.after, 0));
    for (let j = 0; j < 12; j++)
      $('g' + i + '-' + j).setAttribute(
        'fill',
        j < Math.round(12 * row.after) ? (j > 9 ? colors.coral : i ? colors.teal : colors.blue) : '#e1edef',
      );
  }
  const diff = b.total[1] - a.total[1],
    dp = diff / b.total[0];
  $('gain').innerHTML =
    '累计 <b>' +
    fmt(b.total[0]) +
    '</b> 次正常访问，人工完成 <b class="blue">' +
    fmt(a.total[1]) +
    '</b> 次，Q 完成 <b class="teal">' +
    fmt(b.total[1]) +
    '</b> 次' +
    '<strong class="' +
    (diff > 0 ? 'teal' : diff < 0 ? 'red' : 'sub') +
    '">' +
    (diff === 0 ? '完成率持平' : delta(dp) + ' 个百分点') +
    '</strong>';
  for (const el of document.querySelectorAll('.bead')) {
    const { lane, bad } = el.dataset,
      ct = (lane === 'q' ? b : a).counts;
    const f =
      lane.startsWith('in') || lane.startsWith('fork')
        ? +(bad === '1' ? b.attack > 0 : b.normal > 0)
        : bad === '1'
          ? ct[5] / Math.max(1, ct[4])
          : (ct[0] - ct[2]) / Math.max(1, ct[0]);
    el.style.opacity = f === 0 ? 0 : Math.max(0.16, Math.min(1, f * 1.25));
  }
}
function renderTimeline() {
  const rows = active.q,
    max = Math.max(1, ...rows.map((r) => r.normal + r.attack));
  const x = (i) => (i * 1300) / 175,
    y = (n) => 64 - (58 * n) / max;
  let body = '';
  for (let j = 0; j <= 2; j++) body += line('M0 ' + (6 + j * 29) + 'H1300', '#e2ecee');
  function area(fn, col, base) {
    const path = rows.map((r, i) => (i ? 'L' : 'M') + x(i) + ' ' + y(fn(r)) + 'H' + x(i + 1)).join(' ');
    const back = base
      ? rows
          .slice()
          .reverse()
          .map((r, i) => 'V' + y(base(r)) + 'H' + x(174 - i))
          .join(' ')
      : 'V64H0';
    return '<path d="' + path + back + 'Z" fill="' + col + '" fill-opacity=".24"/>' + line(path, col, 1.35);
  }
  body +=
    area(
      (r) => r.normal + r.attack,
      colors.coral,
      (r) => r.normal,
    ) + area((r) => r.normal, colors.teal);
  body += rect(0, 0, 1300, 65, '#fff', 0, 'none', 'id="future" opacity=".45"');
  body +=
    '<g id="cursor">' +
    line('M0 0V65', colors.ink, 2) +
    circle(0, 5, 5.5, colors.ink, 'stroke="white" stroke-width="2"') +
    '</g>';
  $('timeline').innerHTML =
    '<div class="playrow"><div><button class="icon" id="reset" title="从第 5 秒重新播放" aria-label="重播">' +
    icon('reset') +
    '</button><button class="icon play" id="play"></button><button class="icon" id="step" title="下一秒" aria-label="下一秒">' +
    icon('next') +
    '</button><span id="clock"></span></div><div class="key"><span>' +
    dot(colors.teal) +
    '正常</span><span>' +
    dot(colors.coral, true) +
    '攻击</span><span>入口流量（' +
    units[S.p] +
    '）</span></div><div id="speed"></div></div>' +
    '<div id="seek" tabindex="0" role="slider" aria-label="回放时间" aria-valuemin="6" aria-valuemax="180">' +
    svg(1300, 68, body, 'preserveAspectRatio="none"') +
    '</div><div class="ticks">' +
    [5, 30, 60, 90, 120, 150, 180]
      .map((t) => '<span style="left:' + ((t - 5) / 175) * 100 + '%">' + time(t) + '</span>')
      .join('') +
    '</div>';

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
  if (v && S.what && S.page === 'q') {
    S.what = null;
    paintQ();
  }
  $('play').innerHTML = icon(v ? 'pause' : 'play');
  $('play').setAttribute('aria-label', v ? '暂停' : '播放');
  $('play').title = v ? '暂停 · 空格' : '播放 · 空格';
  if ($('circuit')) {
    if (v) $('circuit').unpauseAnimations();
    else $('circuit').pauseAnimations();
  }
}
function setFrame(i) {
  S.k = Math.max(0, Math.min(174, i));
  S.what = null;
  if (S.k === 174) setPlay(false);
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
// Avoid rounding a sub-threshold value up to a different displayed state.
function stateNumber(value, bin, percent = false) {
  const factor = percent ? 100 : 1;
  for (let n = percent ? 1 : 3; n <= 7; n++) {
    const label = (value * factor).toFixed(n);
    if (bin(Number(label) / factor) === bin(value)) return label + (percent ? '%' : '');
  }
  return String(value * factor) + (percent ? '%' : '');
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
  const opts = valid.join(',');
  if (!$('ip') || $('ip').dataset.options !== opts) {
    $('srcSelect').innerHTML = dropdown('ip', options, S.ip, '活跃来源 IP');
    $('ip').dataset.options = opts;
  }
  $('ip').value = S.ip;
  $('ip').disabled = !valid.length;
  const r = active.q[S.k];
  return { i, st, score: st.risk[i], x: st.input[i], prev: r.prev[i], load: r.load, act: r.act[i], valid };
}

// A frozen source can be walked through the same dense layers one at a time.
// All activations are computed from the unmodified evaluation weights.
let layer = 3;
function renderMLP() {
  layer = 3;
  $('view').innerHTML =
    '<div class="featureRow"><div id="network"></div><div id="verdict"></div></div>' +
    '<div class="inspect"><span id="label"></span>' +
    '<div class="local layerTools"><button id="backLayer" title="上一层" aria-label="上一层">' +
    icon('back') +
    '</button><span id="layerNumber"></span><button id="nextLayer" title="下一层" aria-label="下一层">' +
    icon('arrow') +
    '</button></div>' +
    '<button class="link" id="diffExample">下一处判断分歧 ' +
    icon('next') +
    '</button></div>';
  $('diffExample').onclick = () => {
    layer = 3;
    paintMLP();
    findDifference('mlp');
  };
  $('backLayer').onclick = () => focusLayer(layer - 1);
  $('nextLayer').onclick = () => focusLayer(layer + 1);
}
function focusLayer(index) {
  if (index < 0 || index > 3) return;
  setPlay(false);
  layer = index;
  paintMLP();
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
  $('label').innerHTML =
    '窗口 <b>' +
    time(st.time - 5) +
    ' – ' +
    time(st.time) +
    '</b>　标签 <b class="' +
    (actual ? 'red' : 'teal') +
    '">' +
    (actual ? '攻击' : '正常') +
    '</b>';
  text('layerNumber', '逐层查看　' + (layer + 1) + ' / 4');
  $('backLayer').disabled = layer === 0;
  $('nextLayer').disabled = layer === 3;
  const a = zeros(32),
    b = zeros(16),
    z = normalize(w, x);
  forward(w, z, a, b);
  const unit = featureUnits[S.p],
    activeMax = [Math.max(...a, 0.01), Math.max(...b, 0.01)];
  const pos = [
    Array.from({ length: 3 }, (_, j) => [141, 34 + 63 * j]),
    Array.from({ length: 32 }, (_, j) => [232 + 12 * (j % 2), 13 + 11.1 * Math.floor(j / 2)]),
    Array.from({ length: 16 }, (_, j) => [358, 13 + 11.1 * j]),
    [[478, 96]],
  ];
  let layers = '',
    links = '',
    labels = '',
    moving = '',
    targets = '';
  for (let j = 0; j < 3; j++) {
    const v = x[j],
      y = pos[0][j][1],
      u = unit[j];
    labels +=
      tx(0, y - 5, featureNames[S.p][j], 13.8, c.sub, 500) +
      tx(
        0,
        y + 17,
        v == null ? '缺失 · 中位数填补' : u === '%' ? pct(v, 1) : fmt(v) + u,
        v == null ? 12 : 17,
        c.ink,
        650,
      );
  }
  const speed = S.play ? Math.min(0.32, 0.28 / S.speed) : 0.32;
  for (let l = 0; l < 3; l++) {
    const acts = [null, a, b][l];
    for (const [j, [px, py]] of pos[l].entries()) {
      const intensity = l ? acts[j] / activeMax[l - 1] : 1,
        n = pos[l + 1].length;
      // Keep the strongest connections per unit and always compute the full forward pass.
      const ordered = pos[l + 1]
        .map((v, k) => [k, Math.abs(w['W' + l][j * n + k])])
        .sort((s, t) => t[1] - s[1])
        .slice(0, l === 0 ? 9 : l === 1 ? 3 : 1);
      for (const [k] of ordered) {
        const [ex, ey] = pos[l + 1][k],
          d = 'M' + px + ' ' + py + 'L' + ex + ' ' + ey;
        const show = layer > l,
          hot = layer === l + 1 && layer !== 3;
        links += line(
          d,
          show ? c.teal : '#aac2cb',
          show ? 0.9 : 0.7,
          'opacity="' + (show ? 0.08 + intensity * (hot ? 0.65 : 0.36) : 0.19) + '"',
        );
        if (show && intensity > 0.18 && k === ordered[0][0] && !motion.matches && (!S.play || S.speed <= 2)) {
          const delay = layer === 3 ? l * speed : 0;
          if (layer === 3 || hot)
            moving += line(
              d,
              hot ? c.coral : c.teal,
              1.9,
              'class="pulsePath" pathLength="1" style="--time:' + speed + 's;--delay:' + delay + 's"',
            );
        }
      }
      const f = layer >= l ? Math.sqrt(intensity) : 0,
        hot = l === layer && layer < 3;
      layers += circle(
        px,
        py,
        l ? 4.7 : 7,
        l ? '#f8fbfc' : c.teal,
        'stroke="' + (f > 0 ? '#fff' : '#b8d0d4') + '" stroke-width="1.2"',
      );
      if (l) layers += circle(px, py, 4.6, hot ? c.coral : c.teal, 'opacity="' + f + '"');
    }
  }
  const riskColor = score >= 0.5 ? c.coral : c.teal,
    riskLabel = stateNumber(score, riskBin);
  labels += circle(478, 96, 43, '#fff', 'stroke="#dfebeb" stroke-width="6"');
  if (layer === 3) {
    labels +=
      circle(
        478,
        96,
        43,
        'none',
        'stroke="' +
          riskColor +
          '" stroke-width="6" stroke-linecap="round" pathLength="1" stroke-dasharray="' +
          score +
          ' 1" transform="rotate(-90 478 96)"',
      ) + tx(478, 95, riskLabel, Math.min(21, 124 / riskLabel.length), riskColor, 660, 'middle');
  } else labels += tx(478, 95, 'σ', 25, c.sub, 500, 'middle', 'class="math"');
  labels += tx(478, 115, '风险分数', 12, c.sub, 500, 'middle');
  const names = ['输入 · 3', 'ReLU · 32', 'ReLU · 16', 'Sigmoid · 1'];
  for (const [l, px] of [65, 238, 358, 478].entries()) {
    const chosen = layer === l;
    labels += tx(px, 204, names[l], 14, chosen ? c.teal : c.sub, chosen ? 700 : 520, 'middle');
    if (chosen) labels += line('M' + (px - 15) + ' 212h30', c.teal, 2);
    const left = [0, 185, 301, 423][l];
    targets +=
      '<g data-layer="' +
      l +
      '" role="button" tabindex="0" class="point layerTarget" aria-pressed="' +
      chosen +
      '" aria-label="' +
      names[l] +
      '">' +
      rect(left, 0, [174, 108, 112, 110][l], 215, 'transparent') +
      '</g>';
  }
  const focusedLayer = document.activeElement?.dataset?.layer;
  $('network').innerHTML = svg(
    532,
    215,
    links + moving + layers + labels + targets,
    'aria-label="三项输入，32 和 16 个隐藏单元，一个风险输出"',
  );
  if (focusedLayer)
    document.querySelector('[data-layer="' + focusedLayer + '"]').focus({ preventScroll: true });
  const rate = x[S.p === 'udp' ? 1 : 0],
    cutoff = model().cal.per_ip_p95;
  const decision = (name, alarm, detail) =>
    '<div><div class="hrow"><strong>' +
    name +
    '</strong><b class="' +
    (alarm ? 'red' : 'teal') +
    '">' +
    (alarm ? '告警' : '正常') +
    '</b></div><p>' +
    detail +
    '</p></div>';
  let detail;
  if (layer === 0) {
    detail =
      '<h3>输入标准化</h3><div class="formula">z = [ ln(1 + x) − μ ] / σ</div><div class="zValues">' +
      z
        .map(
          (value, j) =>
            '<div class="hrow"><span>' +
            featureNames[S.p][j] +
            '</span><b class="teal">' +
            value.toFixed(3) +
            '</b></div>',
        )
        .join('') +
      '</div>';
  } else if (layer < 3) {
    const values = layer === 1 ? a : b,
      n = values.filter((v) => v > 0).length;
    detail =
      '<h3>第 ' +
      layer +
      ' 隐藏层</h3><div class="formula">ReLU(x) = max(0, x)</div><div class="actCount"><b class="red">' +
      n +
      '</b> / ' +
      values.length +
      ' 个单元激活</div>' +
      '<p>颜色越深，激活值越大。</p>';
  } else
    detail =
      decision(
        '速率规则',
        rate > cutoff,
        fmt(rate) + (rate > cutoff ? ' > ' : ' ≤ ') + fmt(cutoff) + ' ' + units[S.p] + '（P95）',
      ) +
      decision('MLP', score >= 0.5, riskLabel + (score >= 0.5 ? ' ≥ ' : ' < ') + '0.5') +
      '<button class="link" data-page="q">查看当前 IP 的限额 ' +
      icon('arrow') +
      '</button>';
  $('verdict').innerHTML = detail;
}

function renderQ() {
  const slider = (s, k) =>
    '<div class="slider"><div class="hrow"><label for="' +
    k +
    '">' +
    s +
    '</label><b id="' +
    k +
    'V"></b></div><input type="range" min="0" max="1" step=".001" id="' +
    k +
    '"></div>';
  $('view').innerHTML =
    '<div class="qRow"><div class="controlsQ">' +
    slider('MLP 风险', 'risk') +
    slider('队列压力', 'load') +
    '<div class="hrow"><span>上一档</span><div id="old"></div></div><div class="hrow"><span id="mode"></span><button id="restore" class="icon" title="恢复回放值" aria-label="恢复回放值">' +
    icon('reset') +
    '</button></div></div>' +
    '<div class="matrixBlock"><div class="heatHeading"><b>风险 ↑</b><span>队列压力 →</span></div><div id="matrix"></div></div>' +
    '<div id="quota"><div id="chosen"></div><div id="comparison"></div></div></div>' +
    '<div class="qFoot"><span id="perIp"></span><button class="link" id="diffTier">下一处选档分歧 ' +
    icon('next') +
    '</button></div>';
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
  for (const [k, v] of [
    ['risk', risk],
    ['load', load],
  ]) {
    $(k).value = v;
    $(k).style.setProperty('--at', v * 100 + '%');
  }
  text('riskV', stateNumber(risk, riskBin));
  text('loadV', stateNumber(load, loadBin, true));
  const last = document.activeElement?.dataset;
  if ($('old').dataset.tier !== String(old)) {
    $('old').dataset.tier = old;
    $('old').innerHTML = segment(
      tiers.map((n, i) => [i, n]),
      old,
      'prev',
      true,
    );
    if (last?.prev) document.querySelector('[data-prev="' + last.prev + '"]').focus({ preventScroll: true });
  }
  $('mode').innerHTML = S.what ? '<b class="red">试算 · 不计入回放</b>' : '决策时刻　' + time(f.st.time);
  $('restore').disabled = !S.what;
  drawMatrix(m, old, mid);
  const b = S.what ? prior[mid] : active.base[S.k].act[f.i];
  function quota(name, t, color) {
    return (
      '<div class="hrow"><strong>' +
      name +
      '</strong><b class="' +
      color +
      '">' +
      tiers[t] +
      '</b></div><div class="limitNum"><strong class="' +
      color +
      '">' +
      fmt(m.cal.limits[t]) +
      '</strong> ' +
      unit +
      '</div>'
    );
  }
  $('chosen').innerHTML = quota('Q 表限额', a, 'teal');
  $('comparison').innerHTML = quota('人工限额', b, 'blue');
  const [incoming, admitted] = active.q[S.k].lane[f.i];
  const unseen = m.visits.some((n, index) => index % 3 === old && !n);
  $('perIp').innerHTML =
    (S.what
      ? '两种策略使用相同的上一档'
      : '该秒到达 <b>' + fmt(incoming) + '</b>，Q 放行 <b class="teal">' + fmt(admitted) + '</b> ' + unit) +
    (unseen ? '<span>斜纹表示训练未访问</span>' : '');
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

// Keep the matrix mounted so a drag moves the guides without replacing the focused SVG cell.
function drawMatrix(m, old, mid) {
  const parent = $('matrix'),
    col = 42,
    row = 3,
    dx = 66,
    dy = 39,
    side = 35;
  if (!parent.firstChild) {
    let s =
      '<defs><pattern id="hatch" patternUnits="userSpaceOnUse" width="7" height="7"><path d="M-1 1L1 -1 M0 7L7 0 M6 8L8 6" stroke="#fff" stroke-opacity=".55" stroke-width="1.8"/></pattern></defs>';
    for (let r = 0; r < 4; r++) {
      const top = row + dy * (3 - r);
      s += tx(
        32,
        top + 22,
        ['≥0', '≥0.25', '≥0.50', '≥0.75'][r],
        11.4,
        colors.sub,
        550,
        'end',
        'id="riskTick' + r + '"',
      );
      for (let l = 0; l < 4; l++) {
        const key = r + '-' + l,
          x = col + dx * l;
        s +=
          '<g data-cell="' +
          r +
          ',' +
          l +
          '" id="cell-' +
          key +
          '" class="point cell" tabindex="0" role="button">' +
          rect(x, top, 62, side, '#fff', 3, 'none', 'class="swatch"') +
          rect(x, top, 62, side, 'url(#hatch)', 3, 'none', 'class="hatch"') +
          tx(x + 31, top + 22, '', 14, colors.ink, 620, 'middle') +
          '</g>';
      }
    }
    for (let l = 0; l < 4; l++)
      s += tx(
        col + dx * l + 31,
        177,
        ['≥0%', '≥30%', '≥60%', '≥90%'][l],
        12.2,
        colors.sub,
        550,
        'middle',
        'id="loadTick' + l + '"',
      );
    s +=
      '<g pointer-events="none">' +
      rect(-1.4, -1.4, 64.8, 37.8, 'none', 4, '#cc531e', 'stroke-width="2.5" id="cellRing"') +
      '<path id="rowMark" fill="#cc531e" d="M0 0l4 4 -4 4Z"/><path id="colMark" fill="#cc531e" d="M0 0l4 -5 4 5Z"/></g>';
    parent.innerHTML = svg(308, 181, s, 'aria-label="按风险和队列压力选择限额"');
  }
  const pal = ['#d9eee7', '#a6c9cd', '#275c6c'],
    fg = ['#106158', '#183d4c', '#fff'];
  const rNow = Math.floor(mid / 12),
    lNow = Math.floor(mid / 3) % 4;
  for (let r = 0; r < 4; r++) {
    for (let l = 0; l < 4; l++) {
      const idx = r * 12 + l * 3 + old,
        act = m.policy[idx],
        chosen = mid === idx;
      const cell = $('cell-' + r + '-' + l);
      const desc =
        '风险档 ' +
        (r + 1) +
        ' · 压力档 ' +
        (l + 1) +
        ' · ' +
        tiers[act] +
        ' · ' +
        fmt(m.cal.limits[act]) +
        ' ' +
        units[S.p] +
        (m.visits[idx] ? '' : ' · 训练未访问');
      cell.setAttribute('aria-label', desc);
      cell.setAttribute('aria-pressed', chosen);
      cell.querySelector('.swatch').setAttribute('fill', pal[act]);
      cell.querySelector('.hatch').setAttribute('opacity', m.visits[idx] ? 0 : 1);
      const lab = cell.querySelector('text');
      lab.textContent = tiers[act];
      lab.setAttribute('fill', fg[act]);
      cell.onpointerenter = (e) => tip(e, desc);
      cell.onpointerleave = hideTip;
      cell.onpointerdown = hideTip;
    }
    $('riskTick' + r).setAttribute('fill', rNow === r ? colors.coral : colors.sub);
    $('loadTick' + r).setAttribute('fill', lNow === r ? colors.coral : colors.sub);
  }
  const x = col + dx * lNow,
    y = row + dy * (3 - rNow);
  $('cellRing').style.transform = 'translate(' + x + 'px,' + y + 'px)';
  $('rowMark').style.transform = 'translate(34px,' + (y + 13) + 'px)';
  $('colMark').style.transform = 'translate(' + (x + 27) + 'px,164px)';
}
