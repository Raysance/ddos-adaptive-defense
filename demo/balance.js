// The counters are pooled from independent queue replays. Moving the time cursor
// always selects a real one-second boundary across all policies and protocols.
const balance = (() => {
  const panel = $('balancePanel'),
    seek = $('balanceSeek');
  const { counts, start, end, scales } = D.balance;
  const baseline = 'scale_1.0';
  const variants = [
    ['one_stricter', '调严一档'],
    [baseline, '当前 Q'],
    ['one_looser', '调松一档'],
  ];
  const factorKey = (n) => 'scale_' + (Number.isInteger(n) ? n.toFixed(1) : n);
  const rate = ([n, ok]) => ok / n;
  const cells = [];
  let selected,
    factor = 1,
    scaling = false,
    timer = null,
    resume = false;
  const currentCounts = (p, key) => counts[p][key][Number(seek.value) - start - 1];

  function selectCell(cell) {
    if (selected === cell) return;
    if (selected) selected.button.setAttribute('aria-pressed', 'false');
    selected = cell;
    cell.button.setAttribute('aria-pressed', 'true');
    showDetail();
  }

  function makeGrid() {
    const grid = $('balanceGrid');
    grid.innerHTML = '<span></span>' + protocols.map(([, p]) => `<b>${p}</b>`).join('');
    for (const [key, label] of variants) {
      const head = document.createElement('strong');
      head.textContent = label;
      if (key === baseline) head.className = 'teal';
      grid.append(head);
      for (const [p] of protocols) {
        const button = document.createElement('button');
        button.className = 'outcomeBar' + (key === baseline ? ' original' : '');
        button.setAttribute('aria-pressed', 'false');
        button.innerHTML = '<i></i><b></b><i></i>';
        const cell = { p, key, label, button };
        button.onclick = button.onfocus = () => selectCell(cell);
        cells.push(cell);
        grid.append(button);
      }
    }
  }

  function showDetail() {
    const { p, key, label } = selected;
    const [n, ok, blocked, late] = currentCounts(p, key);
    const delta = ok - currentCounts(p, baseline)[1];
    const comparison =
      key === baseline
        ? `共 ${fmt(n)} 次正常访问`
        : delta
          ? `比当前 Q ${delta > 0 ? '多' : '少'}完成 ${fmt(Math.abs(delta))} 次`
          : '与当前 Q 完成数相同';
    $('balanceDetail').innerHTML =
      `<div><strong>${p.toUpperCase()} · ${label}</strong><span>${comparison}</span></div>` +
      [
        ['被限流', blocked],
        ['1 秒内完成', ok],
        ['容量不足', late],
      ]
        .map(
          ([name, num]) =>
            `<div><span>${name}</span><strong>${fmt(num)}<small>${pct(num / n, 2)}</small></strong></div>`,
        )
        .join('');
  }

  function drawGrid() {
    for (const { p, key, label, button } of cells) {
      const [n, ok, blocked, late] = currentCounts(p, key);
      button.firstElementChild.style.width = (100 * blocked) / n + '%';
      button.lastElementChild.style.width = (100 * late) / n + '%';
      button.children[1].textContent = pct(ok / n, 2);
      button.setAttribute(
        'aria-label',
        `${p.toUpperCase()} ${label}，正常访问 ${n} 次，1 秒内完成 ${pct(ok / n, 2)}，被限流 ${pct(blocked / n, 2)}，容量不足 ${pct(late / n, 2)}`,
      );
    }
    showDetail();
  }

  // All plots use the same linear axes and eight measured settings. No smoothing
  // or continuous estimate between the measured settings.
  function plot(p) {
    const values = scales.map((k) => rate(currentCounts(p, factorKey(k))));
    const x = (k) => 38 + (204 * (k - 0.5)) / 1.5;
    const y = (rate) => 12 + (1 - rate) * 285;
    let g = '';
    for (const v of [60, 80, 100]) {
      g += line('M38 ' + y(v / 100) + 'H242', colors.grid);
      g += tx(31, y(v / 100) + 4, v + '%', 11.4, colors.sub, 500, 'end');
    }
    for (const v of [0.5, 1, 1.5, 2])
      g += tx(x(v), 145, v + '×', 12, v === 1 ? colors.ink : colors.sub, v === 1 ? 680 : 500, 'middle');
    g += line(`M${x(1)} 12V126`, colors.blue, 1.3, 'stroke-dasharray="3 4"');
    g += line(scales.map((k, i) => `${i ? 'L' : 'M'}${x(k)} ${y(values[i])}`).join(' '), colors.teal, 2.5);
    scales.forEach((k, i) => {
      const active = k === factor;
      if (active) g += circle(x(k), y(values[i]), 9, '#00747728');
      g += circle(
        x(k),
        y(values[i]),
        active ? 5 : 3.1,
        active ? colors.ink : colors.teal,
        'stroke="#fff" stroke-width="1.2"',
      );
      const left = i ? (x(k) + x(scales[i - 1])) / 2 : x(k) - 6;
      const right = i < scales.length - 1 ? (x(k) + x(scales[i + 1])) / 2 : x(k) + 6;
      g += rect(left, 0, right - left, 130, 'transparent', 0, 'none', `data-factor="${k}"`);
    });
    const value = values[scales.indexOf(factor)];
    const diff = (value - values[scales.indexOf(1)]) * 100;
    const change = !diff
      ? '与原限额相同'
      : `比原限额${diff > 0 ? '高' : '低'} ${Math.abs(diff).toFixed(2)} 个百分点`;
    return `<div><div class="hrow"><b>${p.toUpperCase()}</b><strong>${pct(value, 2)}</strong></div>
      ${svg(260, 154, g, `role="img" aria-label="${p.toUpperCase()} 在限额 ${factor} 倍时完成率 ${pct(value, 2)}"`)}
      <span>${change}</span></div>`;
  }

  function drawPlots() {
    $('factorPlots').innerHTML = protocols.map(([p]) => plot(p)).join('');
    for (const button of $('factorControls').children)
      button.setAttribute('aria-pressed', Number(button.dataset.factor) === factor);
  }

  function update() {
    const second = Number(seek.value);
    text('balanceClock', time(second) + ' / ' + time(end));
    seek.setAttribute('aria-valuetext', `累计至第 ${second} 秒`);
    seek.style.setProperty('--at', (100 * (second - start - 1)) / (end - start - 1) + '%');
    $('balanceEnd').disabled = second === end;
    if (scaling) drawPlots();
    else drawGrid();
  }

  function switchMode(scalesOn) {
    scaling = scalesOn;
    $('biasView').hidden = $('balanceLegend').hidden = scaling;
    $('factorView').hidden = $('factorNote').hidden = !scaling;
    for (const [id, on] of [
      ['factorMode', scaling],
      ['biasMode', !scaling],
    ]) {
      $(id).classList.toggle('on', on);
      $(id).setAttribute('aria-pressed', String(on));
    }
    text(
      'balanceContext',
      scaling ? '按同一倍数调整各档限额，服务器容量不变' : '各协议回放 18 回合 · 流量与模拟容量固定',
    );
    update();
  }

  function playing(on) {
    clearInterval(timer);
    timer = null;
    if (on) {
      if (Number(seek.value) === end) {
        seek.value = start + 1;
        update();
      }
      timer = setInterval(
        () => {
          seek.stepUp();
          update();
          if (Number(seek.value) === end) playing(false);
        },
        1000 / Number($('balanceSpeed').value),
      );
    }
    $('balancePlay').innerHTML = icon(on ? 'pause' : 'play');
    const label = on ? '暂停对照回放' : '播放对照回放';
    $('balancePlay').setAttribute('aria-label', label);
    $('balancePlay').title = label + ' · 空格';
  }

  function open() {
    if (panel.open || $('labPanel').open || $('training').open) return;
    resume = S.play;
    setPlay(false);
    settingsOpen(false);
    hideTip();
    if (!cells.length) {
      makeGrid();
      selectCell(cells.find((c) => c.key === baseline && c.p === (story.visible() ? 'udp' : S.p)));
    }
    playing(false);
    update();
    panel.showModal();
  }

  seek.min = start + 1;
  seek.max = end;
  seek.value = end;
  seek.oninput = () => {
    playing(false);
    update();
  };
  $('balanceEnd').onclick = () => {
    seek.value = end;
    seek.oninput();
  };
  $('balancePlay').onclick = () => playing(timer === null);
  $('balanceSpeed').onchange = () => {
    if (timer !== null) playing(true);
  };
  $('balanceOpen').onclick = open;
  $('balanceClose').innerHTML = icon('close');
  $('balanceClose').onclick = () => panel.close();
  $('biasMode').onclick = () => switchMode(false);
  $('factorMode').onclick = () => switchMode(true);
  $('factorControls').innerHTML = scales
    .map((k) => `<button data-factor="${k}" aria-pressed="${k === 1}">${k}×</button>`)
    .join('');
  $('factorView').onclick = (e) => {
    const hit = e.target.closest('[data-factor]');
    if (!hit) return;
    factor = Number(hit.dataset.factor);
    drawPlots();
  };
  panel.onkeydown = (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target.matches('select')) return;
    if (e.key.toLowerCase() === 'f') $('full').click();
    if (e.key === ' ' && !e.target.closest('button')) {
      e.preventDefault();
      playing(timer === null);
    } else if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) {
      e.preventDefault();
      const jump =
        e.key === 'Home'
          ? start + 1
          : e.key === 'End'
            ? end
            : Number(seek.value) + (e.key === 'ArrowRight' ? 1 : -1);
      seek.value = Math.max(start + 1, Math.min(end, jump));
      seek.oninput();
    }
  };
  panel.onpointerdown = (e) => {
    const r = panel.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) panel.close();
  };
  panel.onclose = () => {
    playing(false);
    if (resume) setPlay(true);
    if (location.hash === '#balance') {
      try {
        history.replaceState(null, '', location.href.split('#')[0]);
      } catch {
        location.hash = '';
      }
    }
  };
  return { open };
})();
