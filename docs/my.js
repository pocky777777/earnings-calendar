// マイ銘柄（my.html）。登録した会社だけの決算予定を、全業種まとめて近い順に並べる。
// データは data/my.json（scraper/pages.py の my_files が作る）。
(async () => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const DOW = ["日", "月", "火", "水", "木", "金", "土"];
  const VERDICT = { beat: ["好決算", "b-up"], miss: ["予想未達", "b-down"], inline: ["予想どおり", "b-flat"] };
  const MARKET = { JP: "日本株", US: "米国株", INTL: "海外株" };
  // iPadのSafariはMacと名乗る。MacもiPhoneも、webcal のリンクで「カレンダー」アプリが開く
  const APPLE = /iPhone|iPad|iPod|Macintosh/.test(navigator.userAgent);
  const el = (tag, attrs = {}, ...children) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k === "class" ? "class" : k, v === true ? "" : v);
    }
    n.append(...children.flat().filter((c) => c != null && c !== false));
    return n;
  };
  const utc = (s) => Date.parse(s + "T00:00:00Z");
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tokyo" }).format(new Date());   // 見る人がどの国にいても日本の今日
  const daysTo = (s) => Math.round((utc(s) - utc(today)) / 864e5);
  const dow = (s) => DOW[new Date(utc(s)).getUTCDay()];
  const md = (s) => `${+s.slice(5, 7)}/${+s.slice(8, 10)}`;
  const mdw = (s) => `${md(s)}（${dow(s)}）`;

  // ---------- ホーム画面に追加（iPhoneはサイトから追加の画面を出せないので、手順だけ見せる） ----------
  const PHONE = /iPhone|iPod/.test(navigator.userAgent) ? "ios" : /Android/.test(navigator.userAgent) ? "android" : "";
  if (PHONE) for (const d of document.querySelectorAll("[data-home]")) d.hidden = d.dataset.home !== PHONE;
  let ask = null;
  const homeAdd = $("home-add");
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); ask = e; homeAdd.hidden = false; });
  window.addEventListener("appinstalled", () => { homeAdd.hidden = true; $("home-msg").textContent = "ホーム画面に追加しました。"; });
  homeAdd.addEventListener("click", () => { ask?.prompt(); ask = null; homeAdd.hidden = true; });   // 1回しか使えない。やめたときは下の手順から追加できる

  let companies, holidays;
  try {
    const res = await fetch("data/my.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    companies = data.companies;
    holidays = new Set(data.holidays);
  } catch {
    $("my-list").replaceChildren(el("p", {}, "データを読み込めませんでした。時間をおいて開き直してください。"));
    return;
  }
  for (const c of companies) c.keys = [c.id, c.name, c.en].map(CompanyFinder.plain);
  const byId = new Map(companies.map((c) => [c.id, c]));
  let favs = Favs.load();
  let linkNote = "";
  // 押したボタンの中に、終わったことを2.5秒だけ出す（画面の下の文や知らせを探さなくてよいように）
  const did = {};
  const done = (key, text) => {
    clearTimeout(did[key]?.timer);
    did[key] = { text, timer: setTimeout(() => { delete did[key]; render(); }, 2500) };
    render();
    document.querySelector(`[data-key="${key}"]`)?.focus({ preventScroll: true });   // 作り直したボタンに合わせ直す
  };
  const doButton = (key, text, onclick) => el("button", { type: "button", class: `btn${did[key] ? " did" : ""}`, "data-key": key, onclick }, did[key]?.text || text);
  const setFavs = (ids) => {
    favs = [...new Set(ids)];
    if (!Favs.save(favs)) linkNote = "このブラウザでは一覧を保存できません。下のボタンでリンクを作って残してください。";
    render();
    Favs.count();
  };
  // 1社の登録・解除。知らせの「戻す」で元に戻せる
  const setOne = (c, on) => {
    setFavs(on ? [...favs, c.id] : favs.filter((x) => x !== c.id));
    Favs.toast(c, on, () => setOne(c, true));
  };

  const nextOf = (c) => c.events.find((e) => e.status !== "done" && e.day >= today);
  const badge = (text, cls) => el("span", { class: `badge ${cls}` }, text);
  const stateBadge = (e) => (e.approx ? badge("時期のみ", "b-approx") : e.status === "confirmed" ? badge("確定", "b-conf") : badge("予想", "b-est"));
  const left = (s) => { const n = daysTo(s); return n === 0 ? "今日" : n === 1 ? "明日" : `あと${n}日`; };

  // ---------- カレンダーに入れる ----------
  const feed = (c) => `webcal://${location.host}${location.pathname.replace(/[^/]*$/, "")}ics/${encodeURIComponent(c.id)}.ics`;
  const subscribeUrl = (c) => (APPLE ? feed(c) : `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(feed(c))}`);
  const upcoming = (list) => list.flatMap((c) => c.events.filter((e) => e.status !== "done" && !e.approx && e.day >= today).map((e) => [c, e]));

  function downloadAll(list) {
    const esc = (t) => t.replace(/[\\;,]/g, (m) => "\\" + m);
    const compact = (s) => s.replace(/-/g, "");
    const next = (s) => new Date(utc(s) + 864e5).toISOString().slice(0, 10);
    const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");
    const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//hitokuchi-kessan//earnings-calendar//JA", "CALSCALE:GREGORIAN"];
    for (const [c, e] of upcoming(list)) {
      lines.push("BEGIN:VEVENT", `UID:${c.id}-${e.date}@hitokuchi-kessan`, `DTSTAMP:${stamp}`,
        `DTSTART;VALUE=DATE:${compact(e.day)}`, `DTEND;VALUE=DATE:${compact(next(e.day))}`,
        `SUMMARY:${esc(`${c.name}（${c.id}）決算${e.time ? ` ${e.time}${e.guess ? "頃" : ""}` : ""}${e.status === "estimated" ? "［予想］" : ""}`)}`, "END:VEVENT");
    }
    lines.push("END:VCALENDAR");
    const url = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], { type: "text/calendar" }));
    const a = el("a", { href: url, download: "my-earnings.ics" });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    done("all", "✓ ファイルを作りました");
  }

  // ---------- 一覧 ----------
  function card(c) {
    const e = nextOf(c);
    const when = e
      ? [el("b", { class: "my-day" }, e.approx || mdw(e.day)),
        el("span", { class: "my-sub" }, e.approx ? "日付は未発表" : left(e.day)),
        !e.approx && e.time ? el("span", { class: "my-sub" }, `${e.time}${e.guess ? "頃" : ""}`) : null].filter(Boolean)
      : [el("b", { class: "my-day" }, "未定"), el("span", { class: "my-sub" }, "次回の日付待ち")];
    const plans = c.plans.filter((p) => p.until >= today).sort((a, b) => (a.day || a.until).localeCompare(b.day || b.until)).slice(0, 3);
    return el("li", { class: "my-card" },
      el("div", { class: "my-when" }, when),
      el("div", { class: "my-main" },
        el("div", { class: "my-name" }, el("a", { href: `c/${encodeURIComponent(c.id)}.html` }, c.name), " ", e ? stateBadge(e) : null),
        el("div", { class: "my-sub" }, `${c.id} ・ ${MARKET[c.market] || ""} ・ ${c.industry}`),
        plans.map((p) => el("a", { class: "my-plan", href: p.url }, `${p.day ? mdw(p.day) : p.approx} ${p.kind}：${p.title}`)),
        c.ics ? el("a", { class: "btn my-sync", href: subscribeUrl(c), target: APPLE ? null : "_blank", rel: "noopener", "aria-label": `${c.name}の予定をカレンダーに追加` }, "カレンダーに追加") : null),
      el("button", { type: "button", class: "fav on my-star", "aria-label": `${c.name}をマイ銘柄から外す`, title: "マイ銘柄から外す", onclick: () => setOne(c, false) }, Favs.mark(), el("span", { class: "fav-t" }, "外す")));
  }

  // ---------- マイカレンダー（8週間。形はカレンダー本体の月間と同じ） ----------
  const WEEKS = 8;
  const add = (s, n) => new Date(utc(s) + n * 864e5).toISOString().slice(0, 10);
  const firstDay = add(today, -new Date(utc(today)).getUTCDay());
  let calStart = firstDay, calOpen = null;

  // 日ごとの予定。同じ催しに何社も関わるときは1件にまとめる
  function calendarDays(list) {
    const days = new Map();
    const put = (day, x) => days.set(day, [...(days.get(day) || []), x]);
    for (const c of list) for (const e of c.events) if (!e.approx) put(e.day, { type: e.status === "done" ? "done" : e.status === "confirmed" ? "firm" : "est", c, e, name: c.name });
    for (const c of list) for (const r of c.rights || []) put(r.day, { type: "right", c, r, name: c.name });
    const plans = new Map();
    for (const c of list) for (const p of c.plans) if (p.day && p.kind !== "経済の統計") {   // 統計は会社の予定ではないので、カレンダーには出さない
      if (plans.has(p.url)) plans.get(p.url).who.push(c.name);
      else plans.set(p.url, { type: "ms", p, who: [c.name], name: p.title });
    }
    for (const x of plans.values()) put(x.p.day, x);
    return days;
  }
  const KIND = { firm: "決算", est: "決算（予想）", done: "決算（発表済み）", right: "権利落ち日", ms: "予定" };

  function dayLine(x) {
    const line = (time, href, name, note, state) => el("li", { class: "ev" }, el("a", { class: "ev-row my-row", href },
      el("span", { class: `ev-time ${time[1]}` }, time[0]), el("span", { class: "ev-name" }, name, note ? el("span", { class: "ev-note" }, note) : null), state));
    if (x.type === "ms") return line([badge(x.p.kind, "b-ms"), ""], x.p.url, x.name, [x.who.join("、"), x.p.until > x.p.day ? `${mdw(x.p.until)}まで` : ""].filter(Boolean).join(" ・ "));
    if (x.type === "right") return line([badge("権利落ち", "b-right"), ""], x.r.url, x.name,
      `${x.r.what}の権利は${mdw(x.r.last)}までに${x.r.last < today ? "買った人が対象です" : "買うともらえます"}`);
    const e = x.e;
    const page = `c/${encodeURIComponent(x.c.id)}.html`;
    return e.status === "done" ? line(["決算", ""], page, x.name, "", badge(...(VERDICT[e.eps] || ["発表済み", "b-done"])))
      : line(e.time ? [`${e.time}${e.guess ? "頃" : ""}`, ""] : ["時刻未定", "none"], page, x.name, `決算 ・ ${x.c.industry}`, stateBadge(e));
  }

  function myCalendar(list) {
    const days = calendarDays(list);
    const keys = [...days.keys()].sort();
    const end = add(calStart, WEEKS * 7 - 1);
    const redraw = (focus) => { $("my-month").replaceWith(myCalendar(list)); (document.querySelector(focus) || $("my-now")).focus({ preventScroll: true }); };
    const toggle = (day) => {
      calOpen = calOpen === day ? null : day;
      redraw(`#my-month [data-date="${day}"]`);
      $("my-open")?.scrollIntoView({ block: "nearest" });
    };
    const go = (to, focus) => { calStart = to; calOpen = null; redraw(focus); };
    const cell = (day, first) => {
      const xs = days.get(day) || [];
      const n = +day.slice(8);
      const cls = ["cal-cell", dow(day) === "日" || holidays.has(day) ? "sun" : dow(day) === "土" ? "sat" : "", day === today && "today", xs.length && "has", calOpen === day && "open"].filter(Boolean).join(" ");
      const num = el("span", { class: "cal-num" }, first || n === 1 ? md(day) : n);
      if (!xs.length) return el("div", { class: cls }, el("div", { class: "cal-date" }, num));
      const show = xs.length > 4 ? xs.slice(0, 3) : xs;
      return el("div", { class: cls },
        el("button", { type: "button", class: "cal-date", "data-date": day, "aria-expanded": String(calOpen === day), "aria-label": `${mdw(day)} ${xs.map((x) => `${x.name} ${KIND[x.type]}`).join("、")}`, onclick: () => toggle(day) }, num),
        // 名前は日付のボタンの読み上げに入っているので、キーボードと読み上げでは二重にしない
        el("div", { class: "cal-names", "aria-hidden": "true" }, show.map((x) => el("button", { type: "button", tabindex: "-1", class: `cal-name ${x.type}`, title: `${x.name}（${KIND[x.type]}）`, onclick: () => toggle(day) },
          x.type === "right" ? el("i", {}, "権利 ") : null, x.name.replace(/（.*）$/, "") || x.name)),
          xs.length > show.length ? el("button", { type: "button", tabindex: "-1", class: "cal-rest", onclick: () => toggle(day) }, `ほか${xs.length - show.length}件`) : null));
    };
    const rows = [el("div", { class: "cal-head", "aria-hidden": "true" }, DOW.map((d, i) => el("div", { class: i === 0 ? "sun" : i === 6 ? "sat" : "" }, d)))];
    for (let w = 0; w < WEEKS; w++) {
      const week = [...Array(7)].map((_, k) => add(calStart, w * 7 + k));
      rows.push(el("div", { class: `cal-week ${week.some((d) => days.has(d)) ? "" : "quiet"}` }, week.map((d, k) => cell(d, k === 0))));
      if (week.includes(calOpen) && days.has(calOpen)) rows.push(el("section", { class: "cal-open", id: "my-open", "aria-label": `${mdw(calOpen)}の予定` },
        el("div", { class: "cal-open-head" }, el("h3", {}, mdw(calOpen)), el("button", { type: "button", class: "text-btn", onclick: () => toggle(calOpen) }, "閉じる")),
        el("ul", { class: "ev-list" }, days.get(calOpen).map(dayLine))));
    }
    const shown = keys.some((d) => d >= calStart && d <= end);
    const later = keys.find((d) => d > end);
    const waiting = list.filter((c) => { const e = nextOf(c); return !e || e.approx; });
    const move = (id, text, label, to, ok) => el("button", { type: "button", class: "btn", id, "aria-label": label, disabled: !ok, onclick: () => go(to, `#${id}:enabled`) }, text);
    return el("section", { class: "panel my-month", id: "my-month", "aria-labelledby": "my-month-h" },
      el("div", { class: "toolbar" }, el("h2", { id: "my-month-h" }, "マイカレンダー"),
        el("div", { class: "go" }, move("my-prev", "←", "前の4週間", add(calStart, -28), calStart >= firstDay),
          el("button", { type: "button", class: "btn", id: "my-now", onclick: () => go(firstDay, "#my-now") }, "今日"),
          move("my-next", "→", "次の4週間", add(calStart, 28), Boolean(later)))),
      el("p", { class: "small muted", role: "status" }, `${md(calStart)}から${md(end)}まで${shown ? "" : "、予定はありません"}`,
        !shown && later ? el("button", { type: "button", class: "text-btn", onclick: () => go(add(later, -new Date(utc(later)).getUTCDay()), "#my-now") }, `次の予定（${mdw(later)}）を見る`) : null),
      el("div", { class: "calendar" }, rows),
      el("p", { class: "cal-key" }, [["firm", "決算（会社が発表した日）"], ["", "決算（予想）"], ["done", "発表済み"], ["right", "権利落ち日"], ["ms", "そのほかの予定"]].map(([k, t]) => el("span", {}, el("i", { class: k }), t))),
      waiting.length ? el("p", { class: "small muted my-wait" }, `次の決算日がまだ出ていない会社：${waiting.map((c) => c.name + (nextOf(c)?.approx ? `（${nextOf(c).approx}）` : "")).join("、")}`) : null);
  }

  function recent(list) {
    const rows = list.flatMap((c) => c.events.filter((e) => e.status === "done").map((e) => [c, e])).sort((a, b) => b[1].day.localeCompare(a[1].day));
    if (!rows.length) return null;
    return el("section", { class: "panel" }, el("div", { class: "panel-head" }, el("h2", {}, "この30日に発表"), el("span", { class: "muted small" }, "1株利益と市場予想の比較")),
      el("ul", { class: "peer-list" }, rows.map(([c, e]) => el("li", {}, el("a", { href: `c/${encodeURIComponent(c.id)}.html` }, c.name),
        el("span", { class: "small" }, `${mdw(e.day)} `, badge(...(VERDICT[e.eps] || ["発表済み", "b-done"])))))));
  }

  const shareUrl = () => `${location.origin}${location.pathname}#c=${favs.map(encodeURIComponent).join(",")}`;
  async function makeLink() {
    window.stopAnalytics?.();   // これからURLに会社のコードが入るので、計測を止めてから書きかえる
    history.replaceState(null, "", shareUrl());
    try {
      await navigator.clipboard.writeText(shareUrl());
      linkNote = "いまのこのページをブックマークしても、同じ一覧を開けます。";
      done("link", "✓ リンクをコピーしました");
      return;
    } catch {
      linkNote = "このページのURLを、いまの一覧を開けるリンクに変えました。ブックマークするか、URLをコピーしてください。";
    }
    render();
  }

  function calendarPanel(list) {
    const n = upcoming(list).length;
    return el("section", { class: "panel my-cal" }, el("h2", {}, "スマホのカレンダーに入れる"),
      el("p", {}, el("b", {}, "日付の変更も自動で反映したいとき："), `会社ごとの「カレンダーに追加」を押します。${APPLE ? "「カレンダー」アプリに、その会社の予定が登録されます。" : "Googleカレンダーが開きます（スマホではうまく開かないことがあり、パソコンが確実です）。"}`),
      el("p", {}, el("b", {}, "一度にまとめて入れたいとき："), "いま出ている予定を1つのファイルで入れます。あとで日付が変わっても、入れた予定は変わりません。"),
      n ? doButton("all", `${n}件をまとめて入れる`, () => downloadAll(list)) : el("p", { class: "muted small" }, "日付の決まった予定は、まだありません。"));
  }

  function keepPanel() {
    return el("section", { class: "panel my-cal" }, el("h2", {}, "一覧を消さずに残す"),
      el("p", {}, "登録した会社は、このブラウザの中だけに保存されます。iPhoneのSafariでは、しばらく開かないと消えることがあります。また、ホーム画面のアイコンから開いたときの一覧は、Safariの一覧とは別になります。リンクを作ってブックマークしておくと、ほかの端末でも同じ一覧を開けます。"),
      doButton("link", "この一覧のリンクを作る", makeLink),
      el("p", { class: "small", role: "status" }, linkNote));
  }

  function render() {
    renderHits();
    renderLink();
    const list = favs.map((id) => byId.get(id)).filter(Boolean);
    if (!list.length) {
      $("my-list").replaceChildren(el("section", { class: "panel my-none" }, el("img", { src: "img/mark/on.webp", alt: "", width: "64", height: "68" }), el("div", {}, el("h2", {}, "まだ会社がありません"),
        el("p", {}, "上の欄で会社を探して「足す」を押してください。カレンダーや会社ごとのページの「マイ銘柄に登録」からも足せます。"),
        APPLE && navigator.standalone ? el("p", { class: "small" }, "ホーム画面のアイコンから開いたときの一覧は、Safariの一覧とは別です。Safariで登録した会社は、お手数ですがもう一度足してください。") : "")));
      return;
    }
    const key = (c) => nextOf(c)?.day || "9999";
    list.sort((a, b) => key(a).localeCompare(key(b)));
    // 時期だけの予定は、仮の日付で「今週」に入れない
    const month = (c) => { const e = nextOf(c); return e ? `${+e.day.slice(0, 4)}年${+e.day.slice(5, 7)}月` : "日付はまだ分かりません"; };
    const groupOf = (c) => { const e = nextOf(c); return e && !e.approx && daysTo(e.day) <= 7 ? "7日以内" : month(c); };
    const groups = new Map();
    for (const c of list) groups.set(groupOf(c), [...(groups.get(groupOf(c)) || []), c]);
    $("my-list").replaceChildren(
      myCalendar(list),
      ...[...groups].map(([name, cs]) => el("section", { class: "panel" },
        el("div", { class: "panel-head" }, el("h2", {}, name), el("span", { class: "muted small" }, `${cs.length}社`)),
        el("ul", { class: "my-cards" }, cs.map(card)))),
      ...[recent(list), calendarPanel(list), keepPanel()].filter(Boolean));
  }

  // ---------- リンクから開いたとき ----------
  function linked() {
    if (!location.hash.startsWith("#c=")) return [];
    return location.hash.slice(3).split(",").map((x) => { try { return decodeURIComponent(x); } catch { return ""; } }).filter((id) => byId.has(id));
  }
  function renderLink() {
    const extra = linked().filter((id) => !favs.includes(id));
    $("my-link").replaceChildren(...(extra.length ? [el("section", { class: "panel my-cal" },
      el("p", {}, `開いたリンクには、いまの一覧にない会社が${extra.length}社あります（${extra.slice(0, 3).map((id) => byId.get(id).name).join("、")}${extra.length > 3 ? "など" : ""}）。`),
      el("button", { type: "button", class: "btn", onclick: () => setFavs([...favs, ...extra]) }, "この会社も足す"))] : []));
  }

  // ---------- 会社を探して足す ----------
  const input = $("my-search");
  const total = $("my-search-msg").textContent;
  // 読み（にんてんどう → 任天堂）は、欄を押したときに上の検索と同じデータから足す。読めなくても名前とコードでは探せる
  let kana;
  const readKana = () => (kana ||= fetch("data/search.json", { cache: "no-cache" }).then((r) => r.json()).then((d) => {
    for (const [id, , , yomi] of d.companies) byId.get(id)?.keys.push(CompanyFinder.plain(yomi));
    if (input.value) renderHits();
  }).catch(() => { kana = null; }));
  let wait;
  // typing: 打っている途中。1社も合わなくても、手が止まるまでは前の結果のまま待つ
  function renderHits(typing = false, composing = false) {
    clearTimeout(wait);
    const text = CompanyFinder.typed(input.value, composing);
    const q = CompanyFinder.plain(text);
    const hits = q ? CompanyFinder.find(companies, text) : [];
    if (typing && q && !hits.length) {
      wait = setTimeout(() => renderHits(), CompanyFinder.WAIT);
      return;
    }
    $("my-search-msg").textContent = !q ? total : !hits.length ? "見つかりませんでした。別の書き方やコードで試してください。" : hits.length > 8 ? `${hits.length}社のうち8社を表示しています。` : "";
    $("my-hits").replaceChildren(...hits.slice(0, 8).map((c) => {
      const on = favs.includes(c.id);
      return el("li", {}, el("span", {}, c.name, el("span", { class: "muted small" }, `（${c.id}）${c.industry}`)),
        el("button", { type: "button", class: "btn", "aria-pressed": String(on), "aria-label": `${c.name}を${on ? "マイ銘柄から外す" : "マイ銘柄に足す"}`, onclick: () => setOne(c, !on) }, on ? "✓ 入っています" : "＋ 足す"));
    }));
  }
  input.addEventListener("focus", readKana);
  input.addEventListener("input", (e) => { readKana(); renderHits(true, e.isComposing); });
  window.addEventListener("hashchange", render);
  window.addEventListener("pageshow", (e) => { if (e.persisted) { favs = Favs.load(); render(); } });

  if (!favs.length && linked().length) setFavs(linked());   // 一覧が空なら、リンクの一覧をそのまま使う
  else render();
  if (location.hash === "#home") $("home").scrollIntoView();   // 一覧が出ると位置がずれるので、合わせ直す
})();
