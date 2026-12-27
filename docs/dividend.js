// 権利落ち日カレンダー（dividend.html）の絞り込み・並べ替え・利回りの表示と、会社ごとの過去の記録。
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const body = $("dv-body");
  if (!body) return;
  const TAX = 0.20315, HIGH = 0.04, SHOW = 30;
  const chips = [...document.querySelectorAll(".dv-chip")];
  const tabs = [...document.querySelectorAll(".dv-tab")];
  const modes = [...document.querySelectorAll(".dv-mode button")];
  const groups = [...body.querySelectorAll(".dv-group")].map((el) => ({ el, list: el.querySelector(".dv-list"), all: el.querySelector(".dv-all"), items: [...el.querySelectorAll(".dv-list > li")], open: false }));
  const sort = $("dv-sort"), ind = $("dv-ind"), count = $("dv-count");
  const on = (b) => b.getAttribute("aria-pressed") === "true";
  const pick = (list, b) => list.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  const store = { get: () => { try { return localStorage.getItem("dvMode"); } catch { return null; } }, set: (v) => { try { localStorage.setItem("dvMode", v); } catch { /* 保存できないブラウザでは、そのまま使う */ } } };

  // 選んだ表示の利回り。t は優待を足した分、n は税金を引いた分
  const rate = (li, mode) => (mode === "t" ? +li.dataset.t : mode === "n" ? li.dataset.r * (1 - TAX) : +li.dataset.r);
  const sub = (li, mode) => {
    if (mode === "n") return "税引き後";
    if (mode !== "t") return "";
    return +li.dataset.t > +li.dataset.r ? "優待込み" : "配当だけ";
  };

  function apply(keep) {
    const mode = modes.find(on).dataset.mode;
    const want = chips.filter(on).map((b) => b.dataset.tag);
    const key = tabs.find(on).dataset.key;
    let n = 0;
    for (const g of groups) {
      if (key && g.el.dataset.key !== key) { g.el.hidden = true; continue; }
      if (!keep) g.open = false;
      const by = sort.value;
      const val = new Map(g.items.map((li) => [li, by === "rate" ? -rate(li, mode) : by === "up" ? -li.dataset.up : +li.dataset.swing]));
      g.items.sort((a, b) => val.get(a) - val.get(b));
      let m = 0;
      for (const li of g.items) {
        const r = rate(li, mode);
        const tags = li.dataset.tags.split(" ");
        const ok = want.every((t) => (t === "high" ? r >= HIGH : tags.includes(t))) && (!ind.value || li.dataset.ind === ind.value);
        li.hidden = !ok;
        if (ok) m += 1;
        li.classList.toggle("late", ok && m > SHOW && !g.open);
        const box = li.querySelector(".dv-rate");
        box.firstChild.textContent = r ? `${(r * 100).toFixed(2)}%` : "—";
        box.lastChild.textContent = sub(li, mode);
      }
      g.list.append(...g.items);
      g.all.hidden = g.open || m <= SHOW;
      g.all.textContent = `残りの${m - SHOW}社も見る`;
      g.el.hidden = m === 0;
      n += m;
    }
    count.textContent = `${n}社`;
    $("dv-none").hidden = n > 0;
    // 選んだ条件をURLに残し、そのまま人に送れるようにする
    const q = new URLSearchParams();
    if (want.length) q.set("f", want.join("-"));
    if (mode !== "r") q.set("y", mode);
    if (tabs[1] !== tabs.find(on)) q.set("key", key || "all");
    if (ind.value) q.set("ind", ind.value);
    if (sort.selectedIndex) q.set("sort", sort.value);
    history.replaceState(null, "", q.size ? `?${q}` : location.pathname);
  }

  const q = new URLSearchParams(location.search);
  const first = (q.get("f") || "").split("-");
  chips.forEach((b) => { b.setAttribute("aria-pressed", String(first.includes(b.dataset.tag))); b.addEventListener("click", () => { b.setAttribute("aria-pressed", String(!on(b))); apply(); }); });
  const tab = q.has("key") ? tabs.find((b) => b.dataset.key === (q.get("key") === "all" ? "" : q.get("key"))) : q.has("f") ? tabs[0] : null;
  if (tab) pick(tabs, tab);
  // 月は業種の切り替えと同じ場所に1列で並ぶ。選んだ月が見えるところまで動かし、「すべての月」で折り返して全部見せる
  const strip = tabs[0].parentElement, months = $("dv-months");
  const reveal = () => { const b = tabs.find(on); strip.scrollLeft = b === tabs[1] ? 0 : b.offsetLeft - (strip.clientWidth - b.offsetWidth) / 2; };
  tabs.forEach((b) => b.addEventListener("click", () => { pick(tabs, b); reveal(); apply(); }));
  months.addEventListener("click", () => {
    const open = strip.classList.toggle("open");
    months.setAttribute("aria-expanded", String(open));
    if (!open) reveal();
  });
  reveal();
  const mode = modes.find((b) => b.dataset.mode === (q.get("y") || store.get()));
  if (mode) pick(modes, mode);
  modes.forEach((b) => b.addEventListener("click", () => { pick(modes, b); store.set(b.dataset.mode); apply(true); }));
  for (const [el, k] of [[ind, "ind"], [sort, "sort"]]) {
    if ([...el.options].some((o) => o.value === q.get(k))) el.value = q.get(k);
    el.addEventListener("change", () => apply());
  }
  groups.forEach((g) => g.all.addEventListener("click", () => { g.open = true; apply(true); }));
  if (location.search || !on(modes[0])) apply();

  // ---------- 過去の記録（押したときだけ読む） ----------
  let stats;
  const pct = (v, sign = true) => `${sign && v > 0 ? "+" : ""}${(v * 100).toFixed(1)}%`.replace("-", "−");
  const cell = (tag, text, cls) => { const n = document.createElement(tag); n.textContent = text; if (cls) n.className = cls; return n; };
  const table = (heads, rows) => {
    const t = document.createElement("table");
    const tr = (cells) => { const r = document.createElement("tr"); r.append(...cells); return r; };
    t.append(tr(heads.map((h) => cell("th", h))), ...rows.map(tr));
    return t;
  };
  function past(s) {
    const box = document.createDocumentFragment();
    if (s.events.length) {
      box.append(cell("h3", "権利落ち日の値動き"), table(["権利落ち日", "その日の株価", "前後の揺れ", "戻るまで"], s.events.map(([ex, day, swing, fill]) => [
        cell("td", ex.replaceAll("-", "/")), cell("td", pct(day), day > 0 ? "up" : day < 0 ? "down" : ""), cell("td", pct(swing, false)),
        cell("td", fill === "wait" ? "まだ戻っていない" : fill === null ? "60日で戻らず" : fill === 0 ? "当日" : `${fill}営業日`)])));
    }
    if (s.years.length) {
      box.append(cell("h3", "1株配当（年度ごと、株式分割は調整ずみ）"), table(s.years.map(([y]) => `${y}年`), [s.years.map(([, v]) => cell("td", `${+v.toFixed(2)}円`))]));
    }
    return box;
  }
  body.addEventListener("click", async (ev) => {
    const b = ev.target.closest(".dv-more");
    if (!b) return;
    const li = b.closest("li");
    const box = li.querySelector(".dv-past");
    const open = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", String(open));
    box.hidden = !open;
    if (!open || box.childElementCount) return;
    try {
      stats ??= fetch("data/dividend_stats.json", { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
      const s = (await stats).companies[li.dataset.id];
      const foot = cell("p", "", "small");
      if (li.dataset.src) {
        const src = cell("a", "配当の予想の出典");
        Object.assign(src, { href: li.dataset.src, target: "_blank", rel: "noopener" });
        foot.append(src);
      }
      if (li.dataset.note) foot.append(`　${li.dataset.note}。`);
      box.replaceChildren(s ? past(s) : cell("p", "記録がまだありません。"), foot);
    } catch {
      stats = undefined;
      box.replaceChildren(cell("p", "読み込めませんでした。時間をおいて押し直してください。"));
    }
  });
})();
