$('trainOpen').innerHTML = icon('training') + '<span>模型训练</span>';
$('trainOpen').setAttribute('aria-label', '模型训练');
$('trainOpen').onclick = openTraining;
$('closeTrain').innerHTML = icon('close');
$('closeTrain').onclick = () => $('training').close();
$('training').onclose = () => {
  $('trainView').replaceChildren();
  if (resumeAfterTraining) setPlay(true);
};
$('training').onpointerdown = (e) => {
  const r = $('training').getBoundingClientRect();
  if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
    $('training').close();
};
$('full').innerHTML = icon('full');
$('full').onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (document.webkitFullscreenElement) document.webkitExitFullscreen();
    else if (document.documentElement.requestFullscreen) await document.documentElement.requestFullscreen();
    else if (document.documentElement.webkitRequestFullscreen)
      document.documentElement.webkitRequestFullscreen();
    else throw Error('fullscreen');
  } catch {
    tip({ clientX: innerWidth - 220, clientY: 80 }, '请使用浏览器的全屏功能');
    setTimeout(hideTip, 2000);
  }
};
$('settings').onclick = () => settingsOpen($('options').hidden);
document.addEventListener('pointerdown', (e) => {
  if (!e.target.closest('#experiment')) settingsOpen(false);
});
document.addEventListener('focusin', (e) => {
  if (!e.target.closest('#experiment')) settingsOpen(false);
});
document.addEventListener('click', (e) => {
  const target = e.target.closest(
    '[data-view],[data-proto],[data-speed],[data-tier],[data-mixed],[data-d],[data-rep],[data-clip]',
  );
  if (!target) return;
  const d = target.dataset;
  if (d.clip !== undefined) openClip(+d.clip);
  if (d.view) openView(d.view);
  if (d.proto) chooseExperiment('p', d.proto);
  for (const [k] of choices)
    if (d[k] !== undefined) {
      chooseExperiment(k, +d[k]);
      settingsOpen(false);
      $('settings').focus({ preventScroll: true });
    }
  if (d.speed) {
    S.speed = +d.speed;
    document.querySelectorAll('[data-speed]').forEach((b) => {
      b.classList.toggle('on', b === target);
      b.setAttribute('aria-pressed', b === target);
    });
  }
  if (d.tier != null) selectTier(+d.tier);
});
document.addEventListener('change', (e) => {
  if (e.target.id === 'ip') {
    setPlay(false);
    S.ip = e.target.value;
    clearTrial();
    updateFrame();
  }
});
document.addEventListener('keydown', (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
  if ($('training').open || $('labPanel').open || $('balancePanel').open) return;
  if ($('stage').dataset.mode === 'story') {
    if (e.key.toLowerCase() === 'f') $('full').click();
    if (e.key === ' ' && !e.target.closest('button')) {
      e.preventDefault();
      story.toggle();
    }
    return;
  }
  if (e.key === 'Escape') {
    if (!$('options').hidden) {
      settingsOpen(false);
      $('settings').focus();
    } else if (S.page !== 'replay') openView('replay');
    return;
  }
  if (e.target.matches('input,select,textarea')) return;
  if (!active) return;
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft' || e.key === 'Home' || e.key === 'End') {
    e.preventDefault();
    setPlay(false);
    setFrame(e.key === 'Home' ? 0 : e.key === 'End' ? 174 : S.k + (e.key === 'ArrowRight' ? 1 : -1));
    return;
  }
  if (e.key.toLowerCase() === 'f') $('full').click();
  if (e.key === ' ' || e.key === 'Enter') {
    if (e.target.closest('button,a')) return;
    if (e.target.matches('[data-view]')) {
      e.preventDefault();
      e.target.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    } else if (e.key === ' ') {
      e.preventDefault();
      $('play').click();
    }
  }
});
const savedView = () => (Object.hasOwn(labels, location.hash.slice(1)) ? location.hash.slice(1) : 'replay');
window.addEventListener('hashchange', (event) => {
  if (location.hash === '#balance') return balance.open();
  // A local file may clear #replay asynchronously while the panel is opening.
  if ($('balancePanel').open) {
    if (!event.oldURL.endsWith('#balance')) return;
    $('balancePanel').close();
  }
  if (story.visible()) {
    if (savedView() !== 'replay') story.explore(savedView());
  } else openView(savedView());
});
window.addEventListener('resize', fit);
fit();
S.page = savedView();
S.play = false;
if (S.page === 'replay' && location.hash !== '#replay') story.open();
else {
  $('stage').dataset.mode = S.page;
  $('storyBack').hidden = false;
  show();
}
if (location.hash === '#balance') balance.open();
requestAnimationFrame(animate);
