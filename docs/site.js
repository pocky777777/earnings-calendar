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

  // ---------- 2つのカレンダーの切り替えに、次の日付と社数を入れる（data/next.json は scraper/pages.py が作る。読めないときは元の言葉のまま） ----------
  const nextDays = [...document.querySelectorAll("[data-next]")];
  if (nextDays.length) {
    fetch(new URL("data/next.json", base), { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d) return;
      const now = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tokyo" }).format(new Date());
      for (const n of nextDays) {
        const [day, count] = d[n.dataset.next].find(([x]) => x >= now) || [];
        if (!day) continue;
        const date = new Date(`${day}T00:00:00Z`);
        const word = day === now ? "今日" : `${date.getUTCMonth() + 1}/${date.getUTCDate()}（${"日月火水木金土"[date.getUTCDay()]}）`;
        const wide = document.createElement("span");   // 社数はスマホでは出さない（style.css）
        wide.textContent = `・${count}社`;
        n.replaceChildren(n.dataset.next === "rights" ? `${word}まで` : day === now ? word : `次は${word}`, wide);
      }
    }).catch(() => { /* 元の言葉のまま */ });
  }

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
    const shut = target && target.querySelector("details");
    if (shut) { shut.open = true; target.scrollIntoView(); }   // 「薬の段階の説明」（bio-pipeline.html#road）など
    const box = target && target.querySelector(".fold");
    if (!box) return;
    openFold(box);
    target.scrollIntoView();
  };
  showHash();
  window.addEventListener("hashchange", showHash);

  // ---------- 横に動かせる並びと表。続きがある側の端だけをぼかす（style.css の data-more） ----------
  for (const n of document.querySelectorAll(".ind-strip, .scroll-x")) {
    const mark = () => {
      const rest = n.scrollWidth - n.clientWidth - n.scrollLeft;
      n.dataset.more = `${n.scrollLeft > 4 ? "l" : ""}${rest > 4 ? "r" : ""}`;
    };
    n.addEventListener("scroll", mark, { passive: true });
    new ResizeObserver(mark).observe(n);
    mark();
  }

  // ---------- 会社の検索で打った言葉の読み取り（上の検索と、マイ銘柄の「会社を足す」で使う） ----------
  // ひらがな・カタカナ、全角・半角、大文字・小文字、「ニッポン」と「ニホン」、「キャノン」と「キヤノン」の違いを無くして比べる
  const BIG = { ァ: "ア", ィ: "イ", ゥ: "ウ", ェ: "エ", ォ: "オ", ッ: "ツ", ャ: "ヤ", ュ: "ユ", ョ: "ヨ", ヮ: "ワ" };
  const plain = (s) => s.normalize("NFKC").toLowerCase().replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60))
    .replace(/([ァ-ヶー])[\-‐‑–—―−]/g, "$1ー").replace(/[()「」\s・.,$\-‐‑–—―−]/g, "").replace(/[ァィゥェォッャュョヮ]/g, (c) => BIG[c]).replace(/ニツポン/g, "ニホン");
  // 打った言葉を、探す言葉の組にする。前の組で1社も見つからないときだけ、次の組を試す（組の中はすべて合うこと）
  const readings = (text) => {
    // 「株式会社」「(株)」と、コードの後ろの市場の印（7203.T、NVDA.US）は外す
    const bare = text.normalize("NFKC").replace(/株式会社|有限会社|\((株|有)\)/g, " ").replace(/([0-9a-z]{1,5})[.\-](t|jp|tyo|us|o|n)(?![0-9a-z])/gi, "$1");
    const words = bare.split(/[\s()「」,、\/]+/).map(plain).filter(Boolean);
    return [[plain(text)], [plain(bare)], words].filter((ws) => ws.length && ws.every(Boolean));
  };
  // 近い順: コードか名前がぴったり → 先頭が同じ → 途中に含む
  const near = (keys, q) => (keys.includes(q) ? 0 : keys.some((k) => k.startsWith(q)) ? 1 : keys.some((k) => k.includes(q)) ? 2 : 9);
  const find = (rows, text) => {   // rows: [{ keys: [コード, 名前, …] }]
    for (const words of readings(text)) {
      const hit = rows.map((r) => [Math.max(...words.map((w) => near(r.keys, w))), r]).filter(([n]) => n < 9);
      if (hit.length) return hit.sort((a, b) => a[0] - b[0]).map(([, r]) => r);
    }
    return [];
  };
  // 日本語に変える前の「とy」のような途中の字は、まだ読まない
  const typed = (value, composing) => (composing ? value.normalize("NFKC").replace(/([ぁ-ヶー一-龠])[a-z]+$/i, "$1") : value);
  window.CompanyFinder = { plain, find, typed, WAIT: 700 };

  // ---------- 会社の検索 ----------
  // 全業種の会社を社名の読みの50音順に並べ、業種で絞り込める。データは data/search.json（scraper/pages.py が作る）で、初めて開いたときに読む
  const form = $("search");
  if (!form) return;
  const input = $("search-input");
  const box = $("search-panel");
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const SMALL = "ァィゥェォッャュョヮ", LARGE = "アイウエオツヤユヨワ";
  const ROWS = ["アイウエオ", "カキクケコ", "サシスセソ", "タチツテト", "ナニヌネノ", "ハヒフヘホ", "マミムメモ", "ヤユヨ", "ラリルレロ", "ワヲン"];
  const hira = (c) => String.fromCharCode(c.charCodeAt(0) - 0x60);
  // 見出しの字（濁点と小さい字は元の字に入れる。ガ→カ、ヴ→ウ）
  const headOf = (kana) => {
    const c = (kana[0] || "").normalize("NFD")[0] || "";
    return LARGE[SMALL.indexOf(c)] || c;
  };

  let view = null;   // 読み込みが済んだら { show }
  let loading = null;
  const build = (d) => {
    const order = new Intl.Collator("ja");
    const rows = d.companies.map(([id, name, en, kana, inds]) => {
      const li = el("li");
      const a = el("a");
      a.href = new URL(`c/${encodeURIComponent(id)}.html`, base);
      const label = el("span", "sr-name", name);
      if (/^[A-Za-z]/.test(name)) label.append(el("small", "", kana));   // 英字の社名は、並んでいる場所が分かるよう読みを添える
      a.append(label, el("span", "sr-code", id));
      li.append(a);
      return { li, keys: [id, name, kana, en].map(plain), sort: kana, head: headOf(kana), inds: inds.map((i) => d.industries[i].id) };
    }).sort((a, b) => order.compare(a.sort, b.sort));

    const select = el("select");
    select.setAttribute("aria-label", "業種で絞り込む");
    select.append(new Option(`すべての業種（${rows.length.toLocaleString("ja-JP")}社）`, ""), ...d.industries.map((i) =>
      new Option(`${i.name}（${rows.filter((r) => r.inds.includes(i.id)).length}社）`, i.id)));
    const go = el("a", "sr-go");
    const jump = el("div", "sr-jump");
    jump.setAttribute("role", "group");
    jump.setAttribute("aria-label", "50音で移動");
    const list = el("div", "sr-list");
    const none = el("p", "sr-none");
    none.setAttribute("role", "status");
    const all = el("button", "btn", "すべての業種から探す");
    all.type = "button";

    const jumps = ROWS.map((row) => {
      const b = el("button", "", hira(row[0]));
      b.type = "button";
      b.setAttribute("aria-label", `${hira(row[0])}行へ`);
      b.addEventListener("click", () => {
        const h = [...list.querySelectorAll("h3")].find((x) => row.includes(x.dataset.head));
        if (h) list.scrollTop = h.nextElementSibling.offsetTop - h.offsetHeight;
      });
      jump.append(b);
      return [row, b];
    });

    let wait;
    // typing: 打っている途中。1社も合わなくても、手が止まるまでは前の一覧のまま待つ
    const show = (typing = false, composing = false) => {
      clearTimeout(wait);
      const text = typed(input.value, composing);
      const q = plain(text);
      const ind = d.industries.find((i) => i.id === select.value);
      const inside = ind ? rows.filter((r) => r.inds.includes(ind.id)) : rows;
      const hit = q ? find(inside, text) : inside;
      if (typing && !hit.length) {
        wait = setTimeout(() => show(), window.CompanyFinder.WAIT);
        return;
      }
      go.hidden = !ind;
      if (ind) {
        go.href = new URL(ind.home, base);
        go.textContent = `${ind.name}の決算カレンダーを開く`;
      }
      jump.hidden = Boolean(q);
      const parts = [];
      if (q) {
        const ul = el("ul");
        ul.append(...hit.map((r) => r.li));
        parts.push(ul);
      } else {
        const groups = new Map();
        for (const r of hit) groups.has(r.head) ? groups.get(r.head).push(r.li) : groups.set(r.head, [r.li]);
        for (const [head, lis] of groups) {
          const h = el("h3", "", hira(head));
          h.dataset.head = head;
          const ul = el("ul");
          ul.append(...lis);
          parts.push(h, ul);
        }
        for (const [row, b] of jumps) b.disabled = ![...groups.keys()].some((k) => row.includes(k));
      }
      list.replaceChildren(...parts);
      list.scrollTop = 0;
      list.hidden = !hit.length;
      none.textContent = hit.length ? "" : ind ? `「${ind.name}」には見つかりませんでした。` : "見つかりませんでした。別の名前かコードで探してください。";
      none.hidden = Boolean(hit.length);
      all.hidden = Boolean(hit.length) || !ind;
    };
    select.addEventListener("change", () => show());
    all.addEventListener("click", () => { select.value = ""; show(); input.focus(); });
    box.replaceChildren(select, go, jump, none, all, list);
    show();
    return { show };
  };
  const load = () => {
    if (view || loading) return loading;
    box.replaceChildren(el("p", "sr-none", "会社の一覧を読み込んでいます…"));
    return (loading = fetch(new URL("data/search.json", base), { cache: "no-cache" })
      .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then((d) => { view = build(d); })
      .catch(() => { box.replaceChildren(el("p", "sr-none", "会社の一覧を読み込めませんでした。もう一度お試しください。")); })
      .finally(() => { loading = null; }));
  };
  const openSearch = (on) => {
    box.hidden = !on;
    if (on) load();
  };
  input.addEventListener("focus", () => openSearch(true));
  input.addEventListener("input", (e) => { openSearch(true); view?.show(true, e.isComposing); });
  document.addEventListener("click", (e) => { if (!form.contains(e.target) && !e.target.closest(".find-btn")) openSearch(false); });
  document.addEventListener("focusin", (e) => { if (!form.contains(e.target) && !e.target.closest(".find-btn")) openSearch(false); });
  document.querySelector(".find-btn")?.addEventListener("click", (e) => openSearch(e.currentTarget.getAttribute("aria-expanded") === "true"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!input.value.trim()) return;
    openSearch(true);
    await load();
    view?.show();
    box.querySelector(".sr-list a")?.click();
  });
  form.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !box.hidden) {   // 1回目は一覧だけを閉じる
      openSearch(false);
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp" || e.target.tagName === "SELECT" || e.isComposing) return;
    const links = [...box.querySelectorAll(".sr-list a")];
    const at = links.indexOf(e.target);
    if (at < 0 && e.target !== input) return;
    e.preventDefault();
    const next = at + (e.key === "ArrowDown" ? 1 : -1);
    next < 0 ? input.focus() : links[next]?.focus();
  });
})();
