$('nav').innerHTML = pages.map(([k, n]) => '<button data-page="' + k + '">' + n + '</button>').join('');
$('prev').innerHTML = icon('back');
$('next').innerHTML = icon('arrow');
$('full').innerHTML = icon('full');
$('total').textContent = pages.length;
$('page').max = pages.length;
$('prev').onclick = () => turn(-1);
$('next').onclick = () => turn(1);
$('page').onfocus = (e) => e.target.select();
$('page').onchange = (e) => {
  const item = pages[e.target.valueAsNumber - 1];
  if (item) gotoPage(item[0]);
  e.target.value = pageIndex() + 1;
};
$('page').onkeydown = (e) => {
  if (e.key === 'Enter') e.target.blur();
};
document.addEventListener('click', (e) => {
  const target = e.target.closest(
    '[data-layer],[data-page],[data-proto],[data-speed],[data-prev],[data-point],[data-cell],[data-budget]',
  );
  if (!target) return;
  const d = target.dataset;
  if (d.page) gotoPage(d.page);
  if (d.layer) focusLayer(+d.layer);
  if (d.proto && d.proto !== S.p) {
    S.p = d.proto;
    S.ip = null;
    S.what = null;
    show();
  }
  if (d.speed) {
    S.speed = +d.speed;
    document.querySelectorAll('[data-speed]').forEach((b) => {
      b.classList.toggle('on', b === target);
      b.setAttribute('aria-pressed', b === target);
    });
  }
  if (d.prev) manualQ({ old: +d.prev });
  if (d.cell) {
    const [r, l] = d.cell.split(',').map(Number);
    manualQ({ risk: [0.125, 0.375, 0.625, 0.875][r], load: [0.15, 0.45, 0.75, 0.95][l] });
  }
  if (d.point) openPair(d.point);
  if (d.budget) {
    S.budget = +d.budget;
    paintROC();
  }
});
document.addEventListener('change', (e) => {
  const t = e.target;
  if (['scenario', 'diff', 'rep'].includes(t.id)) {
    S[{ scenario: 'mixed', diff: 'd', rep: 'rep' }[t.id]] = +t.value;
    S.ip = null;
    S.what = null;
    show();
  }
  if (t.id === 'ip') {
    S.ip = t.value;
    S.what = null;
    setPlay(false);
    updateFrame();
  }
});
$('full').onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (document.webkitFullscreenElement) document.webkitExitFullscreen();
    else if (document.documentElement.requestFullscreen) await document.documentElement.requestFullscreen();
    else if (document.documentElement.webkitRequestFullscreen)
      document.documentElement.webkitRequestFullscreen();
    else throw Error('fullscreen');
  } catch {
    tip({ clientX: innerWidth - 220, clientY: innerHeight - 52 }, '请使用浏览器的全屏功能');
    setTimeout(hideTip, 2500);
  }
};
document.addEventListener('keydown', (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || e.target.matches('input,select,textarea'))
    return;
  if (e.key === 'ArrowRight' || e.key === 'PageDown') {
    e.preventDefault();
    turn(1);
    return;
  }
  if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
    e.preventDefault();
    turn(-1);
    return;
  }
  if (e.key === 'Home' || e.key === 'End') {
    e.preventDefault();
    gotoPage(e.key === 'Home' ? 'replay' : 'results');
    return;
  }
  if (e.key.toLowerCase() === 'f') $('full').click();
  if (e.key === ' ' || e.key === 'Enter') {
    if (e.target.closest('button,a')) return;
    if (e.target.matches('[data-layer],[data-proto],[data-point],[data-cell],[data-page]')) {
      e.preventDefault();
      e.target.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    } else if (e.key === ' ' && $('play')) {
      e.preventDefault();
      $('play').click();
    } else if (e.key === ' ' && $('playTrain')) {
      e.preventDefault();
      $('playTrain').click();
    }
  }
});
let touchStart = null;
$('viewport').addEventListener(
  'touchstart',
  (e) => {
    touchStart =
      e.touches.length !== 1 || e.target.closest('input,select,button,[role="slider"],[role="button"],#roc')
        ? null
        : e.touches[0];
  },
  { passive: true },
);
$('viewport').addEventListener(
  'touchend',
  (e) => {
    if (!touchStart || !e.changedTouches.length) return;
    const t = e.changedTouches[0],
      dx = t.clientX - touchStart.clientX,
      dy = t.clientY - touchStart.clientY;
    touchStart = null;
    if (Math.abs(dx) > 60 && Math.abs(dx) > 1.5 * Math.abs(dy)) turn(dx < 0 ? 1 : -1);
  },
  { passive: true },
);
function hashPage() {
  const key = location.hash.slice(1);
  return pages.some((p) => p[0] === key) ? key : 'replay';
}
window.addEventListener('hashchange', () => gotoPage(hashPage(), false));
window.addEventListener('resize', fit);
narrow.addEventListener('change', () => {
  fit();
  show();
});
fit();
S.page = hashPage();
if (S.page !== 'replay') S.play = false;
show();
requestAnimationFrame(animate);
