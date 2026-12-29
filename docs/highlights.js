// 注目の予定（events.html）の、種類の絞り込み
{
const bs = [...document.querySelectorAll('.hl-filter button')];
const show = f => {
  bs.forEach(b => b.setAttribute('aria-pressed', b.dataset.f === f));
  document.querySelectorAll('.hl-week').forEach(w => {
    let n = 0;
    w.querySelectorAll('[data-g]').forEach(x => { x.hidden = !!f && x.dataset.g !== f; if (!x.hidden) n++; });
    w.querySelectorAll('.hl-more').forEach(m => { m.hidden = !m.querySelector('[data-g]:not([hidden])'); m.open = !!f; m.querySelector('summary').hidden = !!f; });
    w.querySelectorAll('.hl-earn').forEach(e => { e.hidden = !!f; });
    w.hidden = !n;   // 選んだ種類がない週は出さない
  });
};
bs.forEach(b => b.addEventListener('click', () => show(b.dataset.f)));
}
