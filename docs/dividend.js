// 権利落ち日カレンダー（dividend.html）の絞り込み・並べ替えと、会社ごとの過去の記録。
(() => {
  "use strict";
  const body = document.getElementById("dv-body");
  if (!body) return;
  const chips = [...document.querySelectorAll(".dv-chip")];
  const tabs = [...document.querySelectorAll(".dv-tab")];
  const groups = [...body.querySelectorAll(".dv-group")];
  const sort = document.getElementById("dv-sort");
  const count = document.getElementById("dv-count");
  const on = (b) => b.getAttribute("aria-pressed") === "true";
  const press = (b, v) => b.setAttribute("aria-pressed", String(v));

  function apply() {
    const want = chips.filter(on).map((b) => b.dataset.tag);
    const day = tabs.find(on)?.dataset.key;
    let n = 0;
    for (const g of groups) {
      const list = g.querySelector(".dv-list");
      const key = sort.value;
      const items = [...list.children].sort((a, b) => (key === "swing" ? a.dataset.swing - b.dataset.swing : b.dataset[key] - a.dataset[key]));
      list.append(...items);
      let m = 0;
      for (const li of items) {
        const tags = li.dataset.tags.split(" ");
        li.hidden = !want.every((t) => tags.includes(t));
        if (!li.hidden) m += 1;
      }
      g.hidden = m === 0 || (!!day && g.dataset.key !== day);
      if (!g.hidden) n += m;
    }
    count.textContent = `${n}社`;
    document.getElementById("dv-none").hidden = n > 0;
    // 選んだ条件をURLに残し、そのまま人に送れるようにする
    const q = new URLSearchParams();
    if (want.length) q.set("f", want.join("-"));
    if (day) q.set("day", day);
    history.replaceState(null, "", q.size ? `?${q}` : location.pathname);
  }

  const q = new URLSearchParams(location.search);
  const first = (q.get("f") || "").split("-");
  chips.forEach((b) => { press(b, first.includes(b.dataset.tag)); b.addEventListener("click", () => { press(b, !on(b)); apply(); }); });
  tabs.forEach((b) => {
    press(b, q.get("day") === b.dataset.key);
    b.addEventListener("click", () => { const v = !on(b); tabs.forEach((t) => press(t, false)); press(b, v); apply(); });
  });
  sort.addEventListener("change", apply);
  if (location.search) apply();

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
      box.append(cell("h3", "権利落ち日の値動き"), table(["権利落ち日", "その日の株価", "前後の揺れ", "戻るまで"], s.events.map((e) => [
        cell("td", e.ex.replaceAll("-", "/")), cell("td", pct(e.day), e.day > 0 ? "up" : e.day < 0 ? "down" : ""), cell("td", pct(e.swing, false)),
        cell("td", e.fill === "wait" ? "まだ戻っていない" : e.fill === null ? "60営業日で戻らず" : e.fill === 0 ? "当日" : `${e.fill}営業日`)])));
    }
    if (s.years.length) {
      box.append(cell("h3", "1株配当（年度ごと、株式分割は調整ずみ）"), table(s.years.map(([y]) => `${y}年`), [s.years.map(([, v]) => cell("td", `${+v.toFixed(2)}円`))]));
    }
    return box;
  }
  body.addEventListener("click", async (ev) => {
    const b = ev.target.closest(".dv-more");
    if (!b) return;
    const box = b.nextElementSibling;
    const open = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", String(open));
    box.hidden = !open;
    if (!open || box.childElementCount) return;
    try {
      stats ??= fetch("data/dividend_stats.json", { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
      const s = (await stats).companies[b.closest("li").dataset.id];
      const li = b.closest("li");
      const src = document.createElement("a");
      Object.assign(src, { href: li.dataset.src, target: "_blank", rel: "noopener", textContent: "配当の額の出典" });
      const foot = document.createElement("p");
      foot.className = "small";
      foot.append(src, li.dataset.note ? `　${li.dataset.note}。` : "");
      box.replaceChildren(s ? past(s) : cell("p", "記録がまだありません。"), foot);
    } catch {
      stats = undefined;
      box.replaceChildren(cell("p", "読み込めませんでした。時間をおいて押し直してください。"));
    }
  });
})();
