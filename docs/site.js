// 全ページ共通の上の帯: スマホの「探す」「メニュー」、「もっと見る」、会社の検索。
(() => {
  "use strict";
  const base = new URL(".", document.currentScript.src);
  const $ = (id) => document.getElementById(id);

  // ---------- 開け閉め ----------
  const panels = [...document.querySelectorAll("[data-opens]")].map((b) => [b, $(b.dataset.opens)]);
  const set = (button, panel, open) => {
    button.setAttribute("aria-expanded", String(open));
    panel.classList.toggle("open", open);
  };
  const closeAll = () => panels.forEach(([b, p]) => set(b, p, false));
  for (const [button, panel] of panels) {
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") !== "true";
      closeAll();
      set(button, panel, open);
      if (open) panel.querySelector("input")?.focus();
    });
  }
  document.addEventListener("click", (e) => {
    // 帯の外を押したとき、メニューの行き先を押したとき（同じページの中の移動もある）は閉じる
    if (!e.target.closest(".header-row") || e.target.closest(".tabs a")) closeAll();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const opened = panels.find(([b]) => b.getAttribute("aria-expanded") === "true");
    closeAll();
    opened?.[0].focus();
  });

  // ---------- 決算まであと何日（会社のページ） ----------
  for (const n of document.querySelectorAll("[data-days-to]")) {
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tokyo" }).format(new Date());
    const left = Math.round((Date.parse(n.dataset.daysTo) - Date.parse(today)) / 864e5);
    if (left >= 0) n.textContent = left ? `あと${left}日` : "今日";
  }

  // ---------- ページの中の移動（注目銘柄）。いま見ている所に印を付ける ----------
  const spy = document.querySelector("[data-spy]");
  if (spy) {
    const items = [...spy.querySelectorAll("a")].map((a) => [a, $(a.hash.slice(1))]).filter(([, s]) => s);
    let busy = false;
    const mark = () => {
      busy = false;
      const line = spy.offsetHeight + 40;
      const end = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
      const now = end ? items.at(-1) : items.findLast(([, s]) => s.getBoundingClientRect().top <= line) || items[0];
      for (const [a] of items) a === now[0] ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current");
    };
    window.addEventListener("scroll", () => { if (!busy) { busy = true; requestAnimationFrame(mark); } }, { passive: true });
    mark();
  }

  // ---------- 「明日（12/25）」の呼び方を、日付が変わったら「今日」に直す（決まりは scraper/picks.py の day_word と同じ） ----------
  const today = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
  for (const el of document.querySelectorAll("[data-day]")) {
    const n = Math.round((new Date(el.dataset.day) - new Date(today)) / 864e5);
    el.textContent = n < 0 ? "直近" : ["今日", "明日"][n] ?? el.dataset.far;
  }

  // ---------- 長い中身をスマホでたたむ（幅の判定は style.css。パソコンではボタンを出さず、全部見せる） ----------
  const openFold = (box) => { box.classList.add("open"); box.previousElementSibling.setAttribute("aria-expanded", "true"); };
  for (const box of document.querySelectorAll("[data-fold]")) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "fold-btn";
    b.textContent = box.dataset.fold;
    b.setAttribute("aria-expanded", "false");
    b.addEventListener("click", () => {
      const open = box.classList.toggle("open");
      b.setAttribute("aria-expanded", String(open));
    });
    box.classList.add("fold");
    box.before(b);
  }
  // 「#」付きのリンクで来た解説は、開いた形で見せる
  const showHash = () => {
    const target = location.hash.length > 1 && $(decodeURIComponent(location.hash.slice(1)));
    const box = target && target.querySelector(".fold");
    if (!box) return;
    openFold(box);
    target.scrollIntoView();
  };
  showHash();
  window.addEventListener("hashchange", showHash);

  // ---------- 会社の検索 ----------
  // 全業種の会社から探す。一覧は、検索の欄に触れたときに初めて読む
  const form = $("search");
  if (!form) return;
  const input = $("search-input");
  const msg = $("search-msg");
  const plain = (s) => s.toLowerCase().replace(/[（）()\s]/g, "");
  let companies = null;
  const load = () => (companies ||= fetch(new URL("data/my.json", base), { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => {
      $("company-names").replaceChildren(...d.companies.map((c) => new Option("", `${c.name}（${c.id}）`)));
      return d.companies;
    })
    .catch(() => { companies = null; return null; }));
  input.addEventListener("focus", load);
  input.addEventListener("input", () => { msg.textContent = ""; });
  const find = async () => {
    const q = plain(input.value);
    if (!q) return;
    const list = await load();
    if (!list) { msg.textContent = "会社の一覧を読み込めませんでした。もう一度お試しください。"; return; }
    const hit = list.find((c) => plain(c.name + c.id) === q)
      || list.find((c) => plain(c.id) === q || plain(c.name) === q)
      || list.find((c) => [c.name, c.id, c.en || ""].some((x) => plain(x).includes(q)));
    if (hit) location.href = new URL(`c/${encodeURIComponent(hit.id)}.html`, base);
    else msg.textContent = "見つかりませんでした。別の名前かコードで探してください。";
  };
  form.addEventListener("submit", (e) => { e.preventDefault(); find(); });
  // 候補を選んだら、そのまま会社のページへ
  input.addEventListener("change", () => { if (/（.+）$/.test(input.value)) find(); });
})();
