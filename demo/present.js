'use strict';

// Replay the same recorded prefix under all three policies. Each branch keeps
// its own previous tier, one-second quota history and simulated queue.
function packetComparison({ clip, model, totals }) {
  const ep = decodeEpisode(clip, model.net);
  const last = ep.steps.at(-1);
  const [arrival, source, size, normal, attack] = last.events.at(-1);
  if (!normal || attack) throw Error('所选记录不是正常 UDP 包');
  return [1, 0, -1].map((offset, index) => {
    let env = initial(ep.n);
    for (const step of ep.steps) {
      const actions = decide(step, env, model.policy);
      for (const i of step.active) {
        const target = Math.max(0, Math.min(2, actions[i] + offset));
        actions[i] = env.prev[i] + Math.sign(target - env.prev[i]);
      }
      if (step !== last) {
        env = advance(env, step, actions, model.cal);
        continue;
      }
      // The final arrival is the displayed packet. Measure work still queued
      // immediately before it arrives, not the pressure sampled at decision time.
      const prefix = { ...step, events: step.events.slice(0, -1) };
      const ahead = advance(env, prefix, actions, model.cal);
      const wait = Math.max(0, ahead.free - arrival);
      const duration = wait + size / model.cal.capacity;
      let hit;
      advance(env, step, actions, model.cal, false, (i, when, bytes, used, allowed, served) => {
        if (when === arrival && i === source && bytes === size) {
          hit = { remaining: model.cal.limits[actions[i]] - used, allowed, served };
        }
      });
      if (!hit || hit.served !== (hit.allowed && duration <= 1)) throw Error('回放结果不一致');
      const [attempts, completed] = totals[index];
      return {
        ...hit,
        size,
        wait,
        duration,
        risk: step.risk[source],
        tier: actions[source],
        rate: completed / attempts,
      };
    }
  });
}

const data = JSON.parse(document.getElementById('data').textContent);
const rows = packetComparison(data);
const el = (id) => document.getElementById(id);
const buttons = [...document.querySelectorAll('#choices button')];
const reduce = matchMedia('(prefers-reduced-motion: reduce)');
const ease = (t) => {
  const u = Math.min(1, Math.max(0, t));
  return u * u * (3 - 2 * u);
};
const number = (n) => n.toLocaleString('en-US');
let current = 0,
  frame = 0,
  cycle = 0;
el('manual').textContent = '人工分档 ' + ((100 * data.manual[1]) / data.manual[0]).toFixed(2) + '%';
el('risk').textContent = 'MLP 风险 ' + rows[0].risk.toFixed(2);

function show(index, automatic = false) {
  clearTimeout(cycle);
  cancelAnimationFrame(frame);
  current = index;
  const row = rows[index];
  const { size, remaining, allowed, served, duration, wait } = row;
  const status = served ? '按时送达' : allowed ? '排队超时' : '被拦下';
  const reason = served
    ? '同样的风险评分，人工分档会拦下它。Q 表选了适中档，' + Math.round(duration * 1000) + ' 毫秒后送达。'
    : allowed
      ? '放宽限额后，更多流量进入队列。预计耗时 ' + duration.toFixed(2) + ' 秒，超过 1 秒期限。'
      : '这个正常用户被评为高风险。调严后，剩余额度不够放行。';
  document.querySelector('main').style.setProperty('--accent', served ? 'var(--teal)' : 'var(--rust)');
  buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(i === index)));
  el('result').textContent = status;
  el('reason').textContent = reason;
  el('bytes').textContent = size + ' B';
  el('remaining').textContent = '可用 ' + number(remaining) + ' B';
  el('scene').setAttribute(
    'aria-label',
    el('risk').textContent +
      '，Q 表结合队列压力选档。' +
      size +
      ' 字节的正常包，剩余额度 ' +
      remaining +
      ' 字节，' +
      status,
  );
  el('glyph').setAttribute('d', served ? 'M-7 0l5 5 10-11' : 'M-5-5L5 5M-5 5L5-5');
  el('receipt').setAttribute(
    'transform',
    served ? 'translate(763 39)' : allowed ? 'translate(431 76)' : 'translate(307 76)',
  );
  el('gate').style.color = allowed ? '#007477' : '#be4c1c';
  el('route').setAttribute('stroke', allowed ? '#007477' : '#557180');
  el('queue').setAttribute('fill', allowed && !served ? '#d96c38' : '#7797a4');

  // Distances are illustrative. Queue fill shows the fraction of the one-second
  // deadline already needed for work ahead of this packet.
  const begin = performance.now();
  function paint(now) {
    const t = reduce.matches ? 4 : (now - begin) / 1000;
    const gate = allowed ? ease((t - 0.61) / 0.44) : 0;
    const enter = allowed ? ease((t - 1.04) / 0.72) : 0;
    const exit = served ? ease((t - 2.34) / 0.7) : 0;
    const drain = served ? ease((t - 1.8) / 0.58) : 0;
    const x = 171 + 65 * ease((t - 0.16) / 0.74) + 132 * enter + 263 * exit;
    const passed = served && t >= 2.29;
    const resultAt = served ? 3 : allowed ? 1.74 : 0.91;
    el('arm').setAttribute('transform', 'rotate(' + gate * 87 + ' 307 113)');
    el('packet').setAttribute('transform', 'translate(' + x + ' 76)');
    el('packet').setAttribute('opacity', served ? 1 - ease((t - 1.72) / 0.17) + ease((t - 2.78) / 0.25) : 1);
    el('route').setAttribute('d', 'M109 76H' + x);
    el('queue').setAttribute('width', 120 * wait * (1 - drain));
    el('queue').setAttribute('x', 557 - 120 * wait * (1 - drain));
    el('lights').setAttribute('fill', passed ? '#007477' : '#79959e');
    el('receipt').setAttribute('opacity', ease((t - resultAt) / 0.15));
    if (t < resultAt + 0.2) frame = requestAnimationFrame(paint);
    else if (automatic && !reduce.matches) cycle = setTimeout(() => show((index + 1) % 3, true), 3500);
  }
  paint(begin);
}

buttons.forEach((button, i) => {
  button.querySelector('strong').textContent = (rows[i].rate * 100).toFixed(2) + '%';
  button.onclick = () => show(i);
});
document.addEventListener('keydown', (e) => {
  if (e.altKey || e.ctrlKey || e.metaKey || e.repeat) return;
  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || (e.key === ' ' && !e.target.closest('button'))) {
    e.preventDefault();
    show((current + (e.key === 'ArrowLeft' ? 2 : 1)) % 3);
    if (e.target.closest('button')) buttons[current].focus();
  } else if (e.key.toLowerCase() === 'f') {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen?.().catch(() => {});
  }
});
reduce.addEventListener('change', () => show(current));
show(0, true);
