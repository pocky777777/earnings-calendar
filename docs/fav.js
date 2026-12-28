// マイ銘柄の登録。全ページで読む: 登録の印（カレンダーの絵）、登録・解除の知らせ、上の帯の社数。
// 保存先はブラウザの中だけ。カレンダー本体（app.js）とマイ銘柄（my.js）も、ここの Favs を使う。
(() => {
  "use strict";
  const KEY = "earnings-calendar-favorites";
  const base = new URL(".", document.currentScript.src);
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const make = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const picture = (path) => { const i = make("img"); i.src = new URL(path, base); i.alt = ""; return i; };

  // ---------- 保存 ----------
  const load = () => {
    try {
      const v = JSON.parse(localStorage.getItem(KEY) || "[]");
      return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
    } catch { return []; }
  };
  // 保存できたら true（プライベートブラウズなど、保存できない環境では false）
  const save = (ids) => {
    try { localStorage.setItem(KEY, JSON.stringify([...new Set(ids)])); return true; } catch { return false; }
  };
  const toggle = (id) => {
    const ids = load();
    return save(ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);
  };

  // ---------- 上の帯の「マイ銘柄」の社数 ----------
  const menuLink = [...document.querySelectorAll("#site-menu > a")].find((a) => /(^|\/)my\.html$/.test(a.getAttribute("href")));
  menuLink?.append(make("span", "my-n"));
  // 下へ動かして上の帯が見えないときに、右上に出す小さな「マイ銘柄」（飛んでいく先）
  const spot = make("div", "fav-spot", "マイ銘柄");
  spot.setAttribute("aria-hidden", "true");
  spot.append(make("span", "my-n"));
  const counters = [...document.querySelectorAll(".my-n"), spot.lastChild];
  const count = () => {
    const n = load().length;
    for (const c of counters) { c.textContent = n || ""; c.hidden = !n; }
  };
  count();

  // ---------- 印 ----------
  const LINE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M3 10h18M8 2.5v4M16 2.5v4"/></svg>';
  const mark = () => {
    const m = make("span", "fav-mark");
    m.innerHTML = LINE;
    m.append(picture("img/mark/on.webp"));
    return m;
  };
  const paint = (b, on) => {
    b.classList.toggle("on", on);
    b.setAttribute("aria-pressed", String(on));
    if (!b.dataset.name) return;
    b.title = on ? "マイ銘柄から外す" : "マイ銘柄に登録";
    const [first, second] = on ? ["登録済み", ""] : ["マイ銘柄", "に登録"];   // 一覧の行では2行、詳細では1行に並ぶ
    b.lastChild.replaceChildren(make("span", "", first), make("span", "", second));
  };
  const paintAll = (id, on) => {
    for (const b of document.querySelectorAll("[data-fav-id]")) if (b.dataset.favId === id) paint(b, on);
  };
  const play = (b, on) => {
    b.classList.remove("go", "back");
    void b.offsetWidth;   // 続けて押したときも、動きを初めから
    b.classList.add(on ? "go" : "back");
  };

  // ---------- 登録・解除の知らせ。業種の絵が出て、登録なら上の「マイ銘柄」へ飛び、解除なら飛び去る ----------
  let box, timer, flight, spotTimer;
  const hide = () => { box?.classList.remove("show"); };
  const stop = () => {
    clearTimeout(timer);
    clearTimeout(flight);
    clearTimeout(spotTimer);
    spot.classList.remove("show");
    document.querySelectorAll(".fav-fly").forEach((g) => g.remove());
  };
  const bump = () => {
    count();
    if (!calm.matches) for (const c of counters) c.animate([{ transform: "scale(1)" }, { transform: "scale(1.5)" }, { transform: "scale(1)" }], { duration: 320 });
  };
  // 飛んでいく先（スマホは上の帯の「マイ銘柄」、パソコンはメニューの「マイ銘柄」）。見えていなければ右上に出す
  const goal = () => [document.querySelector(".my-link"), menuLink].find((n) => {
    const r = n?.getBoundingClientRect();
    return r && r.width && r.bottom > 0;
  }) || spot;
  function fly(img) {
    const to = goal();
    const a = img.getBoundingClientRect();
    if (!a.width) { bump(); return; }
    if (to === spot) {
      box.parentNode.append(spot);
      void spot.offsetWidth;
      spot.classList.add("show");
      spotTimer = setTimeout(() => spot.classList.remove("show"), 2200);
    }
    const b = to.getBoundingClientRect();
    const g = img.cloneNode();
    g.className = "fav-fly";
    g.style.cssText = `left:${a.left}px;top:${a.top}px;width:${a.width}px`;
    box.parentNode.append(g);
    const x = b.left + b.width / 2 - a.left - a.width / 2, y = b.top + b.height / 2 - a.top - a.height / 2;
    g.animate([{ transform: "none" }, { transform: `translate(${x * 0.25}px, ${y * 0.55}px) scale(.85) rotate(-10deg)`, offset: 0.5 },
      { transform: `translate(${x}px, ${y}px) scale(.2) rotate(8deg)` }], { duration: 620, easing: "ease-in-out" }).onfinish = () => { g.remove(); bump(); };
  }
  // c: {id, name, ind}。undo: 「戻す」を押したときにすること
  function toast(c, on, undo) {
    stop();
    box ||= make("div", "fav-toast");
    box.setAttribute("role", "status");
    box.className = "fav-toast";
    const open = document.querySelector("dialog[open]");   // 詳細を開いている間は、その中に出さないと後ろに隠れる
    (open || document.body).append(box);
    box.classList.toggle("up", !!open);
    const art = make("span", "fav-art");
    const img = picture(`img/3d/ind/${c.ind}.webp`);
    art.append(img);
    const text = make("p");
    text.append(make("b", "", c.name), on ? "マイ銘柄に登録しました" : "マイ銘柄から外しました");
    box.replaceChildren(art, text);
    if (!on && undo) {
      const b = make("button", "", "戻す");
      b.type = "button";
      b.addEventListener("click", undo);
      box.append(b);
    } else if (on && !document.getElementById("my-list")) {
      const a = make("a", "", "一覧");
      a.href = new URL("my.html", base);
      box.append(a);
    }
    void box.offsetWidth;
    box.classList.add("show", on ? "in" : "away");
    if (on && !calm.matches) flight = setTimeout(() => fly(img), 680);
    else bump();
    timer = setTimeout(hide, 5000);
  }
  function failed() {
    stop();
    box ||= make("div");
    box.className = "fav-toast plain show";
    box.setAttribute("role", "status");
    box.replaceChildren(make("p", "", "このブラウザでは保存できません。プライベートブラウズを切ってお試しください。"));
    (document.querySelector("dialog[open]") || document.body).append(box);
    timer = setTimeout(hide, 5000);
  }
  // 詳細を閉じたら、中に出していた知らせも消す
  document.addEventListener("close", (e) => { if (box && e.target.contains(box)) { stop(); hide(); count(); document.body.append(box); } }, true);

  // 登録と解除。after(on) は、そのページの表示を合わせるため
  function change(c, after) {
    if (!toggle(c.id)) { failed(); return false; }
    const on = load().includes(c.id);
    paintAll(c.id, on);
    after?.(on);
    toast(c, on, () => change(c, after));
    return true;
  }
  // 印のボタン
  function button(c, after) {
    const b = make("button", "fav");
    b.type = "button";
    b.dataset.favId = c.id;
    b.dataset.name = c.name;
    b.setAttribute("aria-label", `${c.name}をマイ銘柄に登録`);
    b.append(mark(), make("span", "fav-t"));
    paint(b, load().includes(c.id));
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      if (change(c, after)) play(b, b.classList.contains("on"));
    });
    return b;
  }
  window.Favs = { load, save, toggle, button, mark, toast, count };

  window.addEventListener("storage", (e) => { if (e.key === KEY) count(); });
  window.addEventListener("pageshow", (e) => { if (e.persisted) count(); });

  // ---------- 会社ごとのページのボタン ----------
  const place = document.querySelector("[data-fav]");
  if (!place) return;
  const c = { id: place.dataset.fav, name: place.dataset.name, ind: place.dataset.ind };
  const b = make("button", "btn fav-btn");
  b.type = "button";
  const label = make("span");
  b.append(mark(), label);
  const link = make("a", "", "マイ銘柄の一覧・カレンダーに入れる");
  link.href = new URL("my.html", base);
  const show = () => {
    const on = load().includes(c.id);
    paint(b, on);
    label.textContent = on ? "マイ銘柄に登録済み" : "マイ銘柄に登録";
    link.hidden = !on;
  };
  b.addEventListener("click", () => { if (change(c, show)) play(b, b.classList.contains("on")); });
  place.append(b, link);
  place.hidden = false;
  show();
  window.addEventListener("pageshow", show);   // 「戻る」で開き直したときも、今の登録に合わせる
})();
