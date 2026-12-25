document.addEventListener('click', (e) => {
  const target = e.target.closest(
    '[data-page],[data-proto],[data-speed],[data-prev],[data-point],[data-cell],[data-budget]',
  );
  if (!target) return;
  const d = target.dataset;
  if (d.page) gotoPage(d.page);
  if (d.proto) {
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
  if (d.prev) {
    manualQ({ old: +d.prev });
  }
  if (d.cell) {
    const [r, l] = d.cell.split(',').map(Number);
    manualQ({ risk: [0.125, 0.375, 0.625, 0.875][r], load: [0.15, 0.45, 0.75, 0.95][l] });
  }
  if (d.point) {
    const cat = D.catalog.find((c) => c.key === d.point);
    Object.assign(S, { p: cat.p, rep: cat.rep, mixed: +cat.mixed, d: cat.d, k: 174, ip: null, play: false });
    gotoPage('replay');
  }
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
$('full').onclick = () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else if (document.documentElement.requestFullscreen)
    document.documentElement.requestFullscreen().catch(() => {});
  else document.documentElement.webkitRequestFullscreen?.();
};
document.addEventListener('keydown', (e) => {
  if (['INPUT', 'SELECT', 'BUTTON'].includes(e.target.tagName) || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === 'f' || e.key === 'F') $('full').click();
  if (e.key === ' ' && $('play')) {
    e.preventDefault();
    $('play').click();
  }
  if (e.key === 'Enter' && e.target.matches('[data-point],[data-page]'))
    e.target.dispatchEvent(new MouseEvent('click', { bubbles: true }));
});
show();
requestAnimationFrame(animate);
