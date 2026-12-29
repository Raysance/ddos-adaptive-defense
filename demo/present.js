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
        pressure: env.load,
        previous: env.prev[source],
        tier: actions[source],
        rate: completed / attempts,
      };
    }
  });
}

// Count outcomes on the same set of normal packets. A packet belongs to
// exactly one group: quota rejection, on-time completion, or capacity failure.
function compareOutcomes({ totals, manual }) {
  const [total, completed, blocked, late] = totals[1];
  for (const [n, ok, limited, timeout] of [...totals, manual]) {
    if (n !== total || n !== ok + limited + timeout || n <= 0) throw Error('正常包统计口径不一致');
  }
  return {
    total,
    saved: manual[2] - blocked,
    extraLate: late - manual[3],
    gain: completed - manual[1],
  };
}

const data = JSON.parse(document.getElementById('data').textContent);
const rows = packetComparison(data);
const comparison = compareOutcomes(data);
const el = (id) => document.getElementById(id);
const buttons = [...document.querySelectorAll('#choices button')];
const reduce = matchMedia('(prefers-reduced-motion: reduce)');
const ease = (t) => {
  const u = Math.min(1, Math.max(0, t));
  return u * u * (3 - 2 * u);
};
const number = (n) => n.toLocaleString('en-US');
const percent = (n) => ((100 * n) / comparison.total).toFixed(2) + '%';
const tiers = ['宽松', '适中', '严格'];
let current = 0,
  frame = 0,
  cycle = 0;
el('capacity').textContent = '模拟容量 ' + number(data.model.cal.capacity) + ' B/s';
el('sample').textContent = data.rounds + ' 轮回放，' + number(comparison.total) + ' 个正常包';
el('manual').textContent = '人工按风险分档的完成率为 ' + percent(data.manual[1]) + '。';
el('cost').textContent = 'Q 表少拦 ' + number(comparison.saved) + ' 个，多超时 ' + number(comparison.extraLate) + ' 个，';
el('gain').textContent = '净多完成 ' + number(comparison.gain) + ' 个。';
el('risk').textContent = 'MLP 风险 ' + rows[0].risk.toFixed(2);

function show(index, automatic = false) {
  clearTimeout(cycle);
  cancelAnimationFrame(frame);
  current = index;
  const row = rows[index];
  const { size, remaining, allowed, served, duration, wait } = row;
  const status = served ? '按时处理' : allowed ? '排队超时' : '被拦下';
  const reason = served
    ? '人工分档会拦下它。Q 表从' + tiers[row.previous] + '调到' + tiers[row.tier] + '，这个包在 ' + Math.round(duration * 1000) + ' 毫秒内处理完。'
    : allowed
      ? '放宽限额后，队列接近满载。排队加处理预计需要 ' + duration.toFixed(2) + ' 秒。'
      : 'MLP 把这个正常来源判为高风险。调严后，服务器还有余力，剩余额度却不够放行。';
  document.querySelector('main').style.setProperty('--accent', served ? 'var(--teal)' : allowed ? 'var(--late)' : 'var(--rust)');
  buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(i === index)));
  el('result').textContent = status;
  el('reason').textContent = reason;
  el('bytes').textContent = size + ' B';
  el('pressure').textContent = '队列压力 ' + Math.round(row.pressure * 100) + '%';
  el('remaining').textContent = tiers[row.tier] + ' · 余 ' + number(remaining) + ' B';
  el('wait').textContent = allowed ? (served ? '排队 ' : '预计排队 ') + Math.round(wait * 1000) + ' ms' : '未入队';
  el('scene').setAttribute(
    'aria-label',
    el('risk').textContent +
      '，' + el('pressure').textContent + '，上一档' + tiers[row.previous] + '，实际' + tiers[row.tier] + '档。' +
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
  el('queue').setAttribute('fill', allowed && !served ? '#6b65be' : '#7797a4');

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
  const [total, completed, limited, late] = data.totals[i];
  button.querySelector('strong').textContent = percent(completed);
  button.append(el('breakdown').content.cloneNode(true));
  const [left, right] = button.querySelectorAll('.track i');
  left.style.width = (limited * 100) / total + '%';
  right.style.width = (late * 100) / total + '%';
  button.querySelector('.limited').textContent = '限流 ' + percent(limited);
  button.querySelector('.late').textContent = '超时 ' + percent(late);
  button.setAttribute('aria-label', button.querySelector('.score').firstChild.textContent +
    '，按时完成 ' + percent(completed) + '，限流 ' + percent(limited) + '，超时 ' + percent(late));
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
