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
      line('M61 ' + y(v) + 'H514', '#d8e5e8');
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
  const run = trainRuns[S.p];
  $('view').innerHTML =
    '<div class="trainGrid">' +
    '<section><div class="hrow"><h3>MLP 验证损失</h3><b class="blue" id="lossNow"></b></div>' +
    '<div class="hrow trainMeta"><span id="epochNow"></span><span id="selectionM" class="blue"></span></div>' +
    '<div id="lossChart" class="chart"></div><div class="meter"><span>验证集平衡准确率</span><b id="balNow"></b></div></section>' +
    '<section><div class="hrow"><h3>Q 表验证集正常完成率</h3><b class="teal" id="successNow"></b></div>' +
    '<div class="hrow trainMeta"><span id="passNow"></span><span id="selectionQ" class="teal"></span></div>' +
    '<div id="qChart" class="chart"></div><div class="meter"><span>当前轮平均奖励</span><b id="rewNow"></b><div id="trainHeat" class="miniheat" role="img" aria-label="上一档为适中时的 Q 表" title="上一档为适中时的 Q 表"></div></div></section></div>' +
    '<div class="trainstatus"><button class="primary" id="trainBtn">' +
    icon('training') +
    '重新训练 ' +
    S.p.toUpperCase() +
    '</button><div class="trainTrack"><div class="hrow"><b id="trainLabel"></b><span id="duration"></span></div><div class="prog"><div id="progress"></div></div></div><span id="trainNote"></span></div>';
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
    track.style.setProperty('--at', (100 * (value - 1)) / (total - 1) + '%');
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
    text('trainNote', '拖动进度条，逐轮回看训练过程。');
  }
  track.style.setProperty('--at', '100%');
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
  text('trainNote', '拖动进度条，逐轮回看训练过程。');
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
      color: colors.blue,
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
  if ($('progress'))
    $('progress').style.width = (run ? (epoch / m.mloss.length + pass / 80) * 50 : 100) + '%';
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
  text('trainNote', run?.error || '三档难度混合训练，随机种子固定。');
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
  let worker;
  try {
    worker = new Worker(url);
  } catch {
    run.running = false;
    run.error = '浏览器阻止了本地训练，请用 Chrome 或 Edge 打开。';
    paintTrain(run);
    return;
  } finally {
    URL.revokeObjectURL(url);
  }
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
