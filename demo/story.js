// A single observed UDP event, evaluated under two complete, independent histories.
// Keep this separate from the one-step counterfactual controls in inspect.js.
function storyData(pair, model, ip) {
  const k = 1,
    index = 5,
    i = pair.ep.ips.indexOf(ip),
    step = pair.ep.steps[k];
  const arrivals = step.events.filter((e) => e[1] === i);
  const [when, , size, normal, attack] = arrivals[index];
  if (!normal || attack || !arrivals.every((e) => e[3] && !e[4])) throw Error('所选片段与正常访问记录不符');
  const lanes = [pair.base, pair.q].map((series, j) => {
    const row = series[k],
      events = [];
    const actual = advance(
      row.snapshot,
      step,
      row.act,
      model.cal,
      false,
      (src, t, bytes, used, allowed, served) => {
        if (src === i) events.push({ t, bytes, used, allowed, served });
      },
    );
    const hit = events[index];
    if (hit.t !== when || hit.bytes !== size || actual.counts.some((n, z) => n !== row.counts[z]))
      throw Error('逐包记录与本秒统计不一致');
    const limit = model.cal.limits[row.act[i]];
    return {
      label: j ? 'Q-learning' : '人工分档',
      color: j ? colors.teal : colors.blue,
      prev: tiers[row.prev[i]],
      load: row.load,
      tier: tiers[row.act[i]],
      limit,
      remaining: limit - hit.used,
      hit,
      events,
      done: events.filter((e) => e.served).length,
      totals: series.map((r) => r.total),
    };
  });
  return { ip, k, index, size, when, score: step.risk[i], input: step.input[i], lanes };
}

const story = (() => {
  const visible = () => $('stage').dataset.mode === 'story';
  const featured = clips.find((c) => c.p === 'udp');
  let data,
    learned = false,
    frame = 0,
    request = 0;
  const { ink, sub, teal, coral } = colors;
  const label = (x, y, value, size = 19, color = ink, weight = 600) =>
    tx(x, y, value, size, color, weight, 'middle');

  // The packet is the same size and follows the same route in both replays.
  function draw() {
    const client = `<g stroke="${ink}" stroke-width="3" fill="none" stroke-linejoin="round">
      <rect x="51" y="72" width="80" height="55" rx="6" fill="#f1f7f8"/>
      <circle cx="91" cy="92" r="8"/><path d="M76 116a15 15 0 0 1 30 0"/>
      <path d="M43 128h96l-7 7H50z" fill="#dbe7eb"/></g>`;
    const server = [65, 93, 121]
      .map(
        (y) =>
          rect(742, y, 70, 23, '#f1f7f8', 5, ink, 'stroke-width="2.6"') +
          circle(755, y + 11.5, 3.5, ink) +
          line('M785 ' + (y + 11.5) + 'h15', ink, 2.6),
      )
      .join('');
    const packet =
      rect(-57, -22, 114, 44, ink, 11) +
      '<path d="M-42 -8h23V8h-23z M-42 -8l11.5 9 11.5-9" stroke="white" stroke-width="1.7" fill="none" stroke-linejoin="round"/>' +
      label(17, 6, fmt(data.size) + ' B', 18, 'white');
    $('packetScene').innerHTML = svg(
      868,
      206,
      line('M143 104H728', '#d6e2e6', 4) +
        line('M143 104H143', ink, 3, 'id="route"') +
        client +
        server +
        label(91, 184, '正常用户') +
        label(777, 184, '服务器') +
        '<g id="gate"></g><g id="packet">' +
        packet +
        '</g><g id="receipt"></g>',
      'xmlns="http://www.w3.org/2000/svg"',
    );
  }

  function select(useQ, automatic = false) {
    if (!data || !visible()) return;
    cancelAnimationFrame(frame);
    learned = useQ;
    const lane = data.lanes[Number(useQ)];
    const { allowed, served } = lane.hit;
    const tone = served ? teal : coral;
    $('manualPolicy').setAttribute('aria-pressed', String(!useQ));
    $('learnedPolicy').setAttribute('aria-pressed', String(useQ));
    const status = served ? '成功送达' : allowed ? '超时了' : '被拦下了';
    text('storyResult', status);
    $('storyResult').style.color = tone;
    text(
      'storyReason',
      useQ
        ? 'Q-learning 还考虑服务器负载，这次给了用户更多额度。'
        : '人工规则只按风险分档，留给用户的额度不够。',
    );
    const quota = '可用额度 ' + fmt(lane.remaining) + ' B';
    $('packetScene').setAttribute('aria-label', fmt(data.size) + ' B 的正常数据包，' + quota + '，' + status);
    $('gate').innerHTML =
      '<g id="arm">' +
      rect(427, 60, 14, 84, tone, 6) +
      '<path d="M428 84l12 -7m-12 28 12 -7m-12 28 12 -7" stroke="white" stroke-width="4"/></g>' +
      circle(434, 144, 9, ink) +
      circle(434, 144, 3.5, 'white') +
      label(434, 184, quota, 19, ink);
    $('receipt').innerHTML =
      circle(allowed ? 807 : 434, allowed ? 68 : 104, 17, tone, 'stroke="white" stroke-width="3"') +
      line(
        served ? 'M800 68l5 5 10-11' : allowed ? 'M801 62l12 12m0-12l-12 12' : 'M428 98l12 12m0-12l-12 12',
        'white',
        3,
      );
    // Nobody needs to operate the screen. A manual choice stays put.
    let start = performance.now();
    const clamp = (x) => Math.min(1, Math.max(0, x));
    const ease = (x) => {
      const u = clamp(x);
      return u * u * (3 - 2 * u);
    };
    function paint(now) {
      if (!visible()) return;
      if ($('balancePanel').open) {
        $('balancePanel').addEventListener('close', () => {
          if (!visible()) return;
          start += performance.now() - now;
          frame = requestAnimationFrame(paint);
        }, { once: true });
        return;
      }
      const t = motion.matches ? 3 : (now - start) / 1000;
      const x = 204 + 152 * ease((t - 0.3) / 1.05) + (allowed ? 323 * ease((t - 1.5) / 1.15) : 0);
      $('arm').setAttribute(
        'transform',
        'rotate(' + (allowed ? 85 * ease((t - 1.05) / 0.55) : 0) + ' 434 144)',
      );
      $('packet').setAttribute('transform', 'translate(' + x + ' 104)');
      $('route').setAttribute('d', 'M143 104H' + x);
      $('route').setAttribute('stroke', allowed ? teal : ink);
      $('receipt').setAttribute('opacity', clamp((t - (allowed ? 2.58 : 1.35)) * 6));
      if (motion.matches) return;
      if (automatic && t >= 6) select(!useQ, true);
      else if (automatic || t < 3) frame = requestAnimationFrame(paint);
    }
    paint(start);
  }
  $('manualPolicy').onclick = () => select(false);
  $('learnedPolicy').onclick = () => select(true);
  async function open() {
    const ticket = ++request;
    ++loading;
    setPlay(false);
    hideTip();
    settingsOpen(false);
    $('stage').dataset.mode = 'story';
    $('storyBack').hidden = true;
    active = null;
    $('view').replaceChildren();
    $('timeline').replaceChildren();
    if (location.hash && location.hash !== '#balance') {
      try {
        history.replaceState(null, '', location.href.split('#')[0]);
      } catch {
        location.hash = '';
      }
    }
    if (narrow.matches) window.scrollTo(0, 0);
    if (!data) {
      const c = D.catalog.find((c) => c.p === 'udp' && c.mixed && c.d === 2 && c.rep === 1);
      const m = D.models.udp;
      const ep = decodeEpisode(await unpack(D.traces[c.key]), m.net);
      if (ticket !== request) return;
      const pair = paired(ep, m, c);
      cache.set(c.key, pair);
      data = storyData(pair, m, featured.ip);
      draw();
    }
    for (const id of ['explore', 'manualPolicy', 'learnedPolicy']) $(id).disabled = false;
    select(false, true);
  }
  function explore(mode = 'replay') {
    if (!data) return;
    ++request;
    cancelAnimationFrame(frame);
    $('stage').dataset.mode = mode;
    $('storyBack').hidden = false;
    Object.assign(S, { p: 'udp', d: 2, mixed: 1, rep: 1, ip: data.ip, k: data.k, page: mode, play: false });
    clearTrial();
    show();
    if (narrow.matches) window.scrollTo(0, 0);
  }
  $('storyBack').onclick = open;
  $('explore').innerHTML = '实验详情 ' + icon('expand');
  $('explore').onclick = () => explore();
  return { open, explore, visible, toggle: () => select(!learned) };
})();
