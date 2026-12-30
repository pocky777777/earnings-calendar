// 株価の目安で銘柄を探すページ（nedan.html）の絞り込みと並べ替え。
(async () => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const list = $("nd-list");
  if (!list) return;
  const STEP = 30;
  const src = document.querySelector('script[src*="nedan.js"]').src;
  const all = await fetch(new URL("data/nedan.json", src)).then((r) => r.json()).catch(() => null);
  if (!all) { list.innerHTML = "<li>データを読み込めませんでした。時間をおいて開き直してください。</li>"; return; }
  const [ID, NAME, MARKET, INDS, PRICE, PRICES, GAPS, PER, ZONE, REV, NREV, NEPS, HOW, SCORE, TAGS, NEXT] = [...Array(16).keys()];
  const chips = [...document.querySelectorAll(".dv-chip")];
  const on = (b) => b.getAttribute("aria-pressed") === "true";
  const selects = { m: $("nd-market"), ind: $("nd-ind"), sort: $("nd-sort") };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  const pct = (x) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x * 100).toFixed(Math.abs(x) < 0.1 ? 1 : 0)}%`;
  const move = (x) => (x === null ? '<span class="muted">—</span>' : `<b class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${pct(x)}</b>`);
  const goals = [...document.querySelectorAll(".nd-goals button")];
  // 「2週間以内に決算」は見る日で変わるので、ここで決める
  const day = (n) => new Date(Date.now() + 9 * 36e5 + n * 864e5).toISOString().slice(0, 10);
  const from = day(0), until = day(14);
  const has = (r, t) => (t === "soon" ? r[NEXT] >= from && r[NEXT] <= until : r[TAGS].split(" ").includes(t));
  const when = (r) => (r[NEXT] >= from ? `・決算 ${+r[NEXT].slice(5, 7)}/${+r[NEXT].slice(8)}` : "");
  const low = (v) => (v === null ? -Infinity : v);
  const SORT = { gap: (a, b) => b[GAPS][1] - a[GAPS][1], gapdown: (a, b) => a[GAPS][1] - b[GAPS][1], per: (a, b) => (a[HOW] & 32 || 0) - (b[HOW] & 32 || 0) || a[PER] - b[PER], rev: (a, b) => low(b[REV]) - low(a[REV]) };
  let show = STEP;

  // 弱気〜強気の帯と、いまの株価の位置（いまの株価を0としたときの差で描く）
  const scale = ([lo, mid, hi]) => {
    const a = Math.min(lo, 0) - 0.05, w = Math.max(hi, 0) + 0.05 - a, at = (v) => `${(((v - a) / w) * 100).toFixed(1)}%`;
    return `<span class="nd-scale mini" aria-hidden="true"><i class="nd-band" style="left:${at(lo)};right:${(100 - ((hi - a) / w) * 100).toFixed(1)}%"></i><i class="nd-mid" style="left:${at(mid)}"></i><b class="nd-now" style="left:${at(0)}"></b></span>`;
  };
  const row = (r) => `<li><a href="c/${encodeURIComponent(r[ID])}.html#nedan-h"><b>${esc(r[NAME])}</b><small>${esc(r[ID])}${r[HOW] & 32 ? "・売上で計算" : r[HOW] & 1 ? "" : "・実績で計算"}${r[HOW] & 2 ? "・同じ分野のPER" : ""}${when(r)}</small>${r[HOW] & 28 ? `<em class="nd-warn">⚠ ${r[HOW] & 4 ? "利益が急増" : r[HOW] & 8 ? "利益が急に戻る予想" : "赤字"}</em>` : ""}</a>
    <span class="nd-p"><i>いまの株価</i>${esc(r[PRICE])}<small>${r[HOW] & 32 ? "PSR" : "PER"} ${r[PER]}倍</small></span>
    <span class="nd-r">${scale(r[GAPS])}<small class="nd-three">${r[PRICES].map((x, k) => `<span><i>${["弱気", "普通", "強気"][k]}</i>${esc(x)}</span>`).join("")}</small></span>
    <span class="nd-g"><i>普通の目安との差</i>${move(r[GAPS][1])}</span>
    <span class="nd-v"><i>売上</i>${move(r[REV])}<small>次の3か月 ${r[NREV] === null ? "—" : pct(r[NREV])}</small></span></li>`;

  function draw(keep) {
    if (!keep) show = STEP;
    const zones = chips.filter((b) => on(b) && b.dataset.zone).map((b) => b.dataset.zone);
    const tags = chips.filter((b) => on(b) && b.dataset.tag).map((b) => b.dataset.tag);
    const m = selects.m.value, ind = selects.ind.value, sort = selects.sort.value;
    const hit = all.filter((r) => (!zones.length || zones.includes(r[ZONE])) && tags.every((t) => has(r, t)) && (!m || r[MARKET] === m) && (!ind || r[INDS].includes(ind)));
    if (SORT[sort]) hit.sort(SORT[sort]);
    const same = (a, b) => [...a].sort().join() === b.split(" ").filter(Boolean).sort().join();
    goals.forEach((b) => b.setAttribute("aria-pressed", String(same(zones, b.dataset.z) && same(tags, b.dataset.f))));
    list.innerHTML = hit.slice(0, show).map(row).join("");
    $("nd-count").textContent = `${hit.length.toLocaleString()}社`;
    $("nd-none").hidden = hit.length > 0;
    $("nd-more").hidden = hit.length <= show;
    const q = new URLSearchParams();
    if (zones.length) q.set("z", zones.join("-"));
    if (tags.length) q.set("f", tags.join("-"));
    for (const [k, el] of Object.entries(selects)) if (el.selectedIndex) q.set(k, el.value);
    history.replaceState(null, "", q.size ? `?${q}` : location.pathname);
  }

  const q = new URLSearchParams(location.search);
  const first = `${q.get("z") || ""}-${q.get("f") || ""}`.split("-");
  chips.forEach((b) => {
    b.setAttribute("aria-pressed", String(first.includes(b.dataset.zone || b.dataset.tag)));
    b.addEventListener("click", () => { b.setAttribute("aria-pressed", String(!on(b))); draw(); });
  });
  goals.forEach((b) => b.addEventListener("click", () => {
    const want = on(b) ? [] : `${b.dataset.z} ${b.dataset.f}`.split(" ");
    chips.forEach((c) => c.setAttribute("aria-pressed", String(want.includes(c.dataset.zone || c.dataset.tag))));
    draw();
  }));
  if (q.get("f")) document.querySelector(".nd-more").open = true;
  for (const [k, el] of Object.entries(selects)) {
    if (q.has(k) && [...el.options].some((o) => o.value === q.get(k))) el.value = q.get(k);
    el.addEventListener("change", () => draw());
  }
  $("nd-more").addEventListener("click", () => { show += STEP; draw(true); });
  draw();
})();
