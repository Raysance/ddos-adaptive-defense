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
  if (v && (S.what || S.tier != null)) {
    clearTrial();
    updateFrame();
  }
  $('play').innerHTML = icon(v ? 'pause' : 'play');
  $('play').setAttribute('aria-label', v ? '暂停' : '播放');
  $('play').title = v ? '暂停 · 空格' : '播放 · 空格';
  if ($('circuit')?.getCurrentTime) {
    if ($('circuit').getCurrentTime() === 0) $('circuit').setCurrentTime(0.001);
    if (v) $('circuit').unpauseAnimations();
    else $('circuit').pauseAnimations();
  }
}
function setFrame(i) {
  S.k = Math.max(0, Math.min(174, i));
  clearTrial();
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
  runToken++;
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

// Each ribbon uses the same volume scale before and after each policy. The
// markers distinguish the two traffic classes and indicate direction only.
function renderReplay() {
  const c = colors;
  const route = (d, lane, bad, n = 4) => {
    const type = bad ? c.coral : c.teal;
    let out =
      line(d, '#e6eeef', 1.6) +
      line(d, type, 1, `class="ribbon" opacity=".48" data-lane="${lane}" data-bad="${+bad}"`);
    for (let i = 0; i < n; i++) {
      const glyph = bad ? `<path d="M0 -4.7L4.7 0 0 4.7 -4.7 0Z" fill="${type}"/>` : circle(0, 0, 4.15, type);
      out += `<g class="bead" data-lane="${lane}" data-bad="${+bad}" stroke="white" stroke-width="1.05">
        ${glyph}<animateMotion dur="${n * 0.55}s" begin="-${i * 0.55 + (bad ? 0.32 : 0.02)}s" repeatCount="indefinite" path="${d}"/></g>`;
    }
    return out;
  };
  const peak = Math.max(1, ...active.q.map((r) => Math.max(r.attack, r.normal)));
  active.scale = 11 / peak;
  let edges = '',
    nodes = '';
  const arrow = (x, y) => line(`M${x} ${y}l8 -8m-7 0h7v7`, c.teal, 1.5);
  const dotStroke = 'stroke="white" stroke-width="2.2"';
  for (let i = 0; i < 2; i++) {
    const y = i ? 173 : 57,
      co = i ? c.coral : c.teal,
      ink = i ? c.teal : c.blue;
    edges += route(`M107 ${y}C154 ${y} 158 115 218 115`, 'in', !!i);
    for (const bad of [false, true]) {
      const dy = bad ? 5.2 : -5.2;
      edges += route(`M218 ${115 + dy}C278 ${115 + dy} 278 ${y + dy} 350 ${y + dy}`, 'in', bad, 3);
      edges += route(`M350 ${y + dy}H490`, i ? 'q' : 'base', bad, 3);
    }
    nodes +=
      tx(0, y - 7, i ? '攻击流量' : '正常访问', 15.5, co, 630) +
      tx(0, y + 19, '', 21, c.ink, 660, 'start', `id="rate${i}"`) +
      (i
        ? rect(97.5, y - 9.5, 19, 19, co, 1, 'white', `transform="rotate(45 107 ${y})" stroke-width="2"`)
        : circle(107, y, 10, co, dotStroke));
    let control =
      tx(i ? 343 : 350, y - 33, i ? 'Q 表选档' : '人工分档', 16, ink, 680, 'middle') +
      circle(350, y, 21, ink, 'stroke="white" stroke-width="3"') +
      tx(350, y + 41, '', 13.2, c.sub, 530, 'middle', `id="limit${i}"`);
    if (i) {
      for (let a = 0; a < 3; a++)
        for (let b = 0; b < 3; b++)
          control += rect(
            340 + b * 7,
            y - 10 + a * 7,
            5.8,
            5.8,
            'white',
            0.7,
            'none',
            `opacity="${0.48 + 0.13 * (a + b)}"`,
          );
      nodes += `<g data-view="q" role="button" tabindex="0" aria-label="Q 表选档，换一个限额重放这一秒" class="portal">${circle(350, y, 26, '#e5f3f1', 'class="halo"')}${control}${arrow(382, y - 34)}${rect(289, y - 52, 122, 102, 'transparent')}</g>`;
    } else {
      for (let n = 0; n < 3; n++) control += rect(340, y - 10 + 8 * n, 20 - 5 * n, 4, 'white', 1);
      nodes += control;
    }
    nodes +=
      tx(490, y - 33, '', 14, c.sub, 560, 'middle', `id="load${i}"`) +
      tx(490, y + 41, '', 13.2, c.sub, 530, 'middle', `id="fail${i}"`) +
      rect(456, y - 14, 68, 28, 'white', 3, '#aec7d0');
    for (let j = 0; j < 12; j++)
      nodes += rect(460 + j * 5.1, y - 10, 3.7, 20, '#e1edef', 0.9, 'none', `id="g${i}-${j}"`);
  }
  const cols = [[103, 115, 127], [97, 109, 121, 133], [115]];
  let links = '',
    units = '';
  for (let l = 0; l < 3; l++)
    for (const y of cols[l]) {
      const x = 200 + 18 * l;
      if (l) for (const py of cols[l - 1]) links += line(`M${x - 18} ${py}L${x} ${y}`, '#6bb3ae', 1.25);
      units += circle(x, y, l === 2 ? 5 : 3.9, c.teal, 'stroke="white" stroke-width="1"');
    }
  nodes += `<g data-view="mlp" role="button" tabindex="0" aria-label="MLP 评分，比较速率规则与模型判断" class="portal">
    ${circle(218, 115, 39, '#e4f4f1', 'class="halo"')}${circle(218, 115, 33, 'white', 'stroke="#087b7c" stroke-width="2.6"')}
    ${links}${units}${tx(211, 66, 'MLP 评分', 16, c.teal, 680, 'middle')}${arrow(251, 65)}
    ${tx(218, 174, '', 13.3, c.sub, 550, 'middle', 'id="sources"')}${rect(157, 46, 122, 136, 'transparent')}</g>`;
  $('view').innerHTML = `<div class="replayRow">
    <div id="flow">${svg(540, 229, '<defs><clipPath id="routes"><rect x="99" y="41" width="401" height="151"/></clipPath></defs><g clip-path="url(#routes)">' + edges + '</g>' + nodes, 'id="circuit" aria-label="相同入口和 MLP 评分，分别用人工分档与 Q 表分配限额"')}</div>
    <div class="compare">
      <div class="metricTitles"><b>累计正常完成率 ↑</b><b>累计攻击放行率 ↓</b></div>
      ${[0, 1].map((i) => `<div class="metricRow">${[0, 1].map((j) => `<div><strong id="metric${i}${j}" class="${j ? '' : i ? 'teal' : 'blue'}"></strong><div class="gauge"><i id="fill${i}${j}" style="background:${j ? c.coral : i ? c.teal : c.blue}"></i></div></div>`).join('')}</div>`).join('')}
    </div>
    </div>
    <div class="replayNote"><div id="gain"></div></div>`;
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
    text('limit' + i, '正常限流 ' + fmt(limited) + ' 次');
    text('fail' + i, '正常超时 ' + fmt(late) + ' 次');
    text('load' + i, '队列 ' + pct(row.after, 0));
    for (let j = 0; j < 12; j++)
      $('g' + i + '-' + j).setAttribute(
        'fill',
        j < Math.round(12 * row.after) ? (j > 9 ? colors.coral : i ? colors.teal : colors.blue) : '#e1edef',
      );
  }
  const diff = b.total[1] - a.total[1],
    dPass = b.total[5] - a.total[5];
  const normal = diff
    ? `Q 比人工<b class="${diff > 0 ? 'teal' : 'red'}">${diff > 0 ? '多' : '少'}完成 ${fmt(Math.abs(diff))} 次</b>正常访问`
    : '两种策略完成的正常访问一样多';
  const attack = !b.total[4]
    ? '尚无攻击流量'
    : dPass
      ? `攻击放行率<b class="${dPass > 0 ? 'red' : 'teal'}">${dPass > 0 ? '高' : '低'} ${((100 * Math.abs(dPass)) / b.total[4]).toFixed(2)} 个百分点</b>`
      : '攻击放行率相同';
  $('gain').innerHTML = `<span>${normal}</span><span>${attack}</span>`;
  for (const ribbon of document.querySelectorAll('.ribbon')) {
    const { lane, bad } = ribbon.dataset,
      row = lane === 'q' ? b : a;
    const value =
      lane === 'in' ? (bad === '1' ? b.attack : b.normal) : bad === '1' ? row.counts[5] : row.normalAdmitted;
    ribbon.style.strokeWidth = String(value * active.scale);
  }
  for (const el of document.querySelectorAll('.bead')) {
    const { lane, bad } = el.dataset,
      row = lane === 'q' ? b : a;
    const before = bad === '1' ? b.attack : b.normal;
    const after = lane === 'in' ? before : bad === '1' ? row.counts[5] : row.normalAdmitted;
    el.style.opacity = after === 0 ? 0 : 0.25 + (0.75 * after) / before;
  }
}
