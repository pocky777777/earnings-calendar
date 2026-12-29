"""上場予定カレンダー（ipo.json から、一覧と会社ごとのページを作る）。

「決定」と「報道」を混ぜないため、会社ごとに STATUS の4つの印のどれかを必ず付ける。
毎日の更新で pages.py から作り直す。点検は python -m scraper.ipo（日付の間違いと、確かめ直す会社が出る）。
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from scraper import pages as pg

ROOT = Path(__file__).resolve().parent.parent
STATUS = {   # 印: (名前, 見た目, 説明)
    "decided": ("日程決定", "b-conf", "取引所が上場を承認し、日程を発表した会社"),
    "filed": ("申請済み", "ip-filed", "上場を、当局や取引所に申請した会社"),
    "said": ("会社が発言", "ip-said", "社長や創業者が、上場の準備や考えを話した会社"),
    "report": ("報道のみ", "b-est", "報道だけで、会社は認めていない会社"),
}
esc = pg.esc


def area(country: str) -> str:
    """しぼり込みのボタンの区分。"""
    return "jp" if country == "日本" else "world"


def day(iso: str) -> date:
    return date.fromisoformat(iso)


def short(d: date) -> str:
    return f"{d.month}/{d.day}（{pg.DOW[d.weekday()]}）"


def span(a: str, b: str) -> str:
    return f"{short(day(a))}〜{short(day(b))}"


def badge(c: dict) -> str:
    name, cls, _ = STATUS[c["status"]]
    return f'<span class="badge {cls}">{name}</span>'


def link(url: str, name: str) -> str:
    return f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(name)}</a>'


def page_url(c: dict) -> str:
    """会社のページ。まだ作っていない会社は出典へ"""
    return f'ipo/{c["id"]}.html' if "answer" in c else c["source"][1]


def plans(c: dict) -> list[tuple[date, str, bool]]:
    """カレンダーに置く日: (日付, 何の日, 上場の日か)。"""
    s = c["schedule"]
    first, last = map(day, s["book"])
    out = [(day(s["range"]), "仮条件の発表", False), (first, "申し込み開始", False), (last, "申し込み締切", False),
           (day(s["price"]), "公開価格の決定", False), (day(c["date"]), "上場", True)]
    if day(s["range"]) == first:
        out[:2] = [(first, "仮条件の発表・申し込み開始", False)]
    return out


def chips_by_day(data: dict, fixed: list[dict], known: set[str]) -> dict[date, list[tuple]]:
    """日付 → [(並び順, 国, 見た目, 会社名, 何の日, リンク先)]。東証の日程は companies の schedule から、ほかは events から。"""
    out: dict[date, list] = {}
    for c in fixed:
        for d, what, main in plans(c):
            out.setdefault(d, []).append((0 if main else 1, "日本", "main" if main else "", c["name"], what, page_url(c)))
    for e in data["events"]:
        look = {"list": "main", "apply": "", "lock": "lock"}[e["kind"]]
        url = f'{pg.SITE}c/{e["code"]}.html' if e["code"] in known else e["source"][1]
        out.setdefault(day(e["date"]), []).append(({"list": 0, "apply": 2, "lock": 3}[e["kind"]], e["country"], look, e["name"], e["what"], url))
    return out


def calendar(days: dict[date, list], a: date, b: date, closed: dict[str, str], today: date) -> str:
    cells = "".join(f'<li class="ip-dow" aria-hidden="true">{w}</li>' for w in pg.DOW[:5])
    d, month = a, 0
    while d <= b:
        if d.weekday() == 0:
            thin = " ip-thin" if not any(days.get(d + timedelta(days=i)) for i in range(5)) else ""   # 予定のない週は細い行にする
        if d.weekday() < 5:
            chips = "".join(f'<a class="ip-chip{" ip-" + look if look else ""}" data-c="{area(country)}" href="{esc(url)}"{"" if url.startswith("ipo/") else " target=_blank rel=noopener"}>'
                            f'<b>{esc(name)}</b><span>{"" if country == "日本" else country + " ・ "}{esc(what)}</span></a>'
                            for _, country, look, name, what, url in sorted(days.get(d, [])))
            rest = closed.get(d.isoformat(), "")
            cells += (f'<li class="ip-cell{"" if chips else " ip-none"}{" ip-today" if d == today else ""}{" ip-past" if d < today else ""}{thin}">'
                      f'<time datetime="{d}"><span class="ip-pc">{d.month}/{d.day}</span><span class="ip-sp">{short(d)}</span>{" 今日" if d == today else ""}</time>'
                      f'{f"<span class=ip-rest>{rest}</span>" if rest else ""}{chips}</li>').replace(f'<span class="ip-pc">{d.month}/', '<span class="ip-pc">' if d.month == month else f'<span class="ip-pc">{d.month}/')
            month = d.month
        d += timedelta(days=1)
    return f'<ol class="ip-cal">{cells}</ol>'


def list_page(data: dict, names: dict[str, str], today: date) -> tuple[str, str, str]:
    cs = data["companies"]
    fixed = sorted((c for c in cs if c["status"] == "decided" and day(c["date"]) >= today), key=lambda c: c["date"])
    watch = [c for c in cs if c["status"] != "decided"]
    def row(c: dict) -> str:
        page = "answer" in c
        name = f'<a href="ipo/{c["id"]}.html">{esc(c["name"])}</a>' if page else esc(c["name"])
        rel = "、".join(f'<a href="{pg.SITE}c/{i}.html">{esc(names[i])}</a>' for i in c.get("rel", ()) if i in names)
        more = f'<a class="ip-more" href="ipo/{c["id"]}.html">絵で見る：上場はいつ？</a>' if page else (
            f'<details><summary>くわしく ▾</summary><p>{esc(c["short"])} <span class="small">出典：{link(c["source"][1], c["source"][0])}</span></p>'
            + (f'<p class="small">関わる上場会社：{rel}</p>' if rel else "") + "</details>")
        return f"""
        <li id="c-{c["id"]}" data-c="{area(c["country"])}"><img src="./img/icon/{c["industry"]}.webp" alt="" width="40" height="40">
          <div class="ip-who"><b>{name}</b><span class="small muted">{esc(c["country"])} ・ {esc(c["what"])}</span></div>
          <div class="ip-now">{badge(c)}<b>{esc(c["when"])}</b>{more}</div></li>"""
    def chip(c: dict) -> str:
        sure = c["status"] == "decided"
        to = page_url(c) if sure or "answer" in c else f'#c-{c["id"]}'
        when = f'{short(day(c["date"]))} 上場' if sure else c["when"]
        return (f'<a class="ip-chip {"ip-main" if sure else "ip-guess"}" data-c="{area(c["country"])}" href="{to}"><img src="./img/icon/{c["industry"]}.webp" alt="" width="32" height="32"><b>{esc(c["name"])}</b>'
                f'<span>{"" if c["country"] == "日本" else c["country"] + " ・ "}{esc(when)}</span></a>')

    def season(d: date) -> str:
        return "q1" if d.month < 4 else "q2" if d.month < 7 else "h2"
    year = "".join(f'<div class="ip-col"><h3>{esc(name)}</h3>' + "".join(chip(c) for c in fixed if season(day(c["date"])) == key)
                   + "".join(chip(c) for c in watch if c["season"] == key) + "</div>" for key, name in data["seasons"])
    outlook = "".join(f"""
      <div class="ip-season"><h3>{esc(name)}</h3><ul class="ip-rows">{"".join(row(c) for c in watch if c["season"] == key)}
      </ul></div>""" for key, name in data["seasons"])
    legend = "".join(f'<li><span class="badge {cls}">{n}</span>{t}</li>' for n, cls, t in STATUS.values())

    days = chips_by_day(data, fixed, set(names))
    monday = today - timedelta(days=today.weekday())
    ahead = [d for d in days if d >= today]
    table = ""
    if ahead:
        start, last = max(monday, min(ahead) - timedelta(days=min(ahead).weekday())), max(ahead)
        sources = "、".join(dict.fromkeys(link(u, n) for n, u in [c["source"] for c in fixed] + [e["source"] for e in data["events"] if day(e["date"]) >= today]))
        table = f"""
    <section aria-labelledby="ip-d"><h2 class="ip-h" id="ip-d">決まっている日程</h2>
      <ul class="ip-key" aria-label="色の意味"><li><i class="ip-main"></i>上場する日</li><li><i></i>申し込みや価格の決定</li><li><i class="ip-lock"></i>売却制限の解除（上場前からの株主が売れるようになる日）</li></ul>
      {calendar(days, start, last + timedelta(days=4 - last.weekday()), data["closed"], today)}
      <p class="small muted">出典：{sources}</p></section>"""
    body = f"""    <h1>上場予定カレンダー</h1>
    <p class="lead">上場とは、会社の株をだれでも売り買いできるようにすること。次に上場する会社がわかります。</p>
    <div class="ip-filter" role="group" aria-label="国でしぼり込む"><button type="button" data-f="" aria-pressed="true">すべて</button><button type="button" data-f="jp" aria-pressed="false">日本</button><button type="button" data-f="world" aria-pressed="false">海外</button></div>
    <section aria-labelledby="ip-y"><h2 class="ip-h" id="ip-y">2027年の見通し</h2>
      <ul class="ip-key" aria-label="色の意味"><li><i class="ip-main"></i>日程が決まった会社</li><li><i class="ip-guess"></i>会社の発言や報道による目安</li></ul>
      <div class="ip-year">{year}</div></section>{table}
    <section aria-labelledby="ip-w"><h2 class="ip-h" id="ip-w">注目の会社の今の状況</h2>
      <ul class="ip-legend" aria-label="印の意味">{legend}</ul>{outlook}</section>
    <p class="small muted">{pg.jp_date(day(data["checked"]))}に確かめた内容です。日程は変わることがあります。投資の助言ではありません。</p>
    <script>{JS}</script>"""
    return ("上場予定カレンダー｜OpenAI・サカナAI・東証の新規上場", "OpenAIやサカナAIなど上場が注目される会社の今の状況と、日本と海外の新規上場の日程をまとめています。", body)


def company_page(c: dict, data: dict, names: dict, inds: dict, events: dict, today: date) -> tuple[str, str, str]:
    """はじめての人向けに、絵と短い言葉を先に出す。くわしい文章と出典は、いちばん下の「くわしい情報と出典」にたたむ"""
    full = c.get("full", c["name"])
    pic = lambda name, size=96: f'<img src="../img/map/{name}.webp" alt="" width="{size}" height="{size}" loading="lazy">'
    decided = c["status"] == "decided"
    if decided:
        s = c["schedule"]
        steps = [(s["range"], s["range"], "open", "値段の範囲が出る", "いくらぐらいか"), (*s["book"], "apply", "申し込む", "買いたい人が手をあげる"),
                 (s["price"], s["price"], "price", "値段が決まる", "1株の売り出し価格"), (*s["buy"], "buy", "買う", "当選した人がお金を払う"), (c["date"], c["date"], "bell", "上場", "だれでも売り買いできる")]
        nxt = next((i for i, x in enumerate(steps) if day(x[1]) >= today), len(steps))
        flow = [("done" if i < nxt else "next" if i == nxt else "todo", icon, t, what, short(day(a)) if a == b else span(a, b)) for i, (a, b, icon, t, what) in enumerate(steps)]
    else:
        flow = c["steps"]
    mark = {"done": "済み", "next": "次はここ", "todo": ""}
    flow_html = "".join(f'<li class="ip-{k}">{pic("ipo_" + icon)}<div>{f"<em>{mark[k]}</em>" if mark[k] else ""}<b>{esc(t)}</b><span class="ip-what">{esc(what)}</span><span class="ip-when">{esc(w)}</span></div></li>' for k, icon, t, what, w in flow)

    pace = ""
    if c.get("pace") and today < date(2027, 3, 1):   # 2月末に公開されなければ、目安が合わなくなるので出さない
        rows, ns = "", []
        for p in data["pace"]:
            a, b = day(p["open"]), day(p["listed"])
            ns.append((b - a).days)
            rows += (f'<li><b class="ip-name">{esc(names.get(p["company"], p["company"]))}</b><span>{pg.md(a)}</span><span class="ip-bar"><b>{ns[-1]}日</b></span><span>{pg.md(b)}</span>'
                     f'<span class="ip-up"><small>初日の株価</small>{esc(p["move"])}</span></li>')
        guess = date(2027, 2, 28) + timedelta(days=max(ns))
        rows += f'<li class="ip-maybe"><b class="ip-name">{esc(c["name"])}</b><span>2月末？</span><span class="ip-bar"><b>同じ速さなら</b></span><span>{guess.month}月下旬？</span><span class="ip-up"></span></li>'
        pace = f"""
    <section class="panel"><div class="panel-head"><h2>中身の公開から上場まで、どれくらい？</h2></div><div class="next-body">
      <div class="ip-ends" aria-hidden="true">{pic("ipo_open", 48)}<i></i>{pic("ipo_bell", 48)}</div>
      <ul class="ip-pace">{rows}</ul><p class="small muted">点線は当サイトの計算で、会社の予定ではありません。</p></div></section>"""
    nums = ""
    if c.get("nums"):
        nums = '\n    <section class="panel"><div class="panel-head"><h2>どんな会社？ 数字で見る</h2></div><div class="next-body"><ul class="ip-nums">' + "".join(
            f'<li>{pic("ipo_price" if i == "price" else i, 64)}<div><span>{esc(t)}</span><b>{esc(v)}</b><small>{esc(n)}</small></div></li>' for i, t, v, n in c["nums"]) + "</ul></div></section>"
    rel = src_rel = ""
    for i, what, src, url, (big, unit) in c["related"]:
        if i not in names:
            continue
        e = pg.next_event(events.get(i, []), today)
        when = f'<small>次の決算 <i>{pg.md(pg.place(e))}{"" if e["status"] == "confirmed" else "予想"}</i></small>' if e else ""
        rel += f'<li><a href="{pg.SITE}c/{i}.html"><img src="../img/icon/{inds.get(i, "chip")}.webp" alt="" width="44" height="44" loading="lazy"><span><b>{esc(names[i])}</b><span class="ip-val"><strong>{esc(big)}</strong>{esc(unit)}</span>{when}</span></a></li>'
        src_rel += f'<div><dt>{esc(names[i])}</dt><dd>{esc(what)}<span class="small">（{link(url, src)}）</span></dd></div>'
    table = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in c.get("table", ()))
    if table:
        table = f'<h3>上場の内容</h3><dl class="ip-dl">{table}</dl><p class="small muted">出典：{"、".join(link(u, n) for n, u in c["sources"])}</p>'
    if c.get("pace"):
        table = '<h3>前の2社の公開価格と初日の終値</h3><dl class="ip-dl">' + "".join(
            f'<div><dt>{esc(names.get(p["company"], p["company"]))}</dt><dd>{esc(p["price"])} → {esc(p["close"])}（{esc(p["move"])}）<span class="small">（{link(p["source"][1], p["source"][0])}）</span></dd></div>' for p in data["pace"]) + "</dl>"
    facts = "".join(f'<div><dt>{esc(d)}</dt><dd><span class="ip-kind">{esc(k)}</span>{esc(t)}<span class="small">（{link(u, n)}）</span></dd></div>' for d, k, t, n, u in c["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in c["faq"])
    note = f'<p class="small muted">{esc(c["steps_note"])}</p>' if c.get("steps_note") else ""
    d = day(c["date"]) if decided else None
    past = d and d < today
    kicker = ("上場した日" if past else "上場日") if d else c["kicker"]
    sub = f'{c["market"]}に上場しました。' if past else c.get("sub") or f'{c["market"]}に上場します。'
    big = f'<small>{d.year}年</small>{d.month}月{d.day}日<small>（{pg.DOW[d.weekday()]}）</small>' if d else esc(c["big"])
    body = f"""    <nav class="crumbs small" aria-label="現在地"><a href="../ipo.html">上場予定カレンダー</a> › {esc(c["name"])}</nav>
    <h1>{esc(full)}の上場はいつ？</h1>
    <section class="ip-hero"><img src="../img/art/{c["art"]}.webp" alt="" width="640" height="400">
      <div><p class="ip-kick">{kicker}</p><p class="ip-big">{big}</p><p class="ip-sub">{esc(sub)}</p>
      <p class="ip-top">{badge(c)}<span class="small muted">{esc(c["what"])}{f'（{c["code"]}）' if c.get("code") else ""}</span></p></div></section>
    <section class="panel"><div class="panel-head"><h2>上場までの{len(flow)}つのステップ</h2></div><div class="next-body"><ol class="ip-steps">{flow_html}</ol></div></section>{pace}{nums}
    <section class="panel"><div class="panel-head"><h2>{esc(c["related_title"])}</h2></div><div class="next-body"><ul class="ip-cos">{rel}</ul></div></section>
    <details class="panel ip-deep"><summary>くわしい情報と出典</summary><div class="next-body">
      <h3>これまでの動き</h3><dl class="ip-dl">{facts}</dl>{note}{table}
      <h3>関わりのある上場会社</h3><p class="small muted">{esc(c["related_lead"])}</p><dl class="ip-dl">{src_rel}</dl>
      <h3>よくある質問</h3><dl class="faq">{faq}</dl></div></details>
    <p class="small muted">{pg.jp_date(day(data["checked"]))}時点。日程は変わることがあります。投資の助言ではありません。</p>"""
    return f"{full}の上場はいつ？日程と今の状況", c["answer"], body


JS = """{
const bs = [...document.querySelectorAll('.ip-filter button')];
bs.forEach(b => b.addEventListener('click', () => {
  const f = b.dataset.f;
  bs.forEach(x => x.setAttribute('aria-pressed', x === b));
  document.querySelectorAll('[data-c]').forEach(x => { x.hidden = !!f && x.dataset.c !== f; });
  document.querySelectorAll('.ip-cell').forEach(x => x.classList.toggle('ip-none', !x.querySelector('.ip-chip:not([hidden])')));
  document.querySelectorAll('.ip-col').forEach(x => x.classList.toggle('ip-zero', !x.querySelector('.ip-chip:not([hidden])')));
  document.querySelectorAll('.ip-season').forEach(x => { x.hidden = !x.querySelector('[data-c]:not([hidden])'); });
}));
document.querySelectorAll('.ip-year [href^="#c-"]').forEach(a => a.addEventListener('click', e => { e.preventDefault(); const li = document.querySelector(a.getAttribute('href')); li.querySelector('details').open = true; li.scrollIntoView({ block: 'center' }); }));
}"""


def industry_calendar(data: dict, today: date) -> dict[str, dict]:
    """業種の決算カレンダーに出す上場予定（docs/data/ipo_cal.json）。
    日程が決まった会社は、決算以外の予定（milestones.json）と同じ形。決まっていない会社は、注目の順に2社の名前だけ"""
    out = {}
    for ind in dict.fromkeys(c["industry"] for c in data["companies"]):
        own = [c for c in data["companies"] if c["industry"] == ind]
        items = []
        for c in own:
            if c["status"] != "decided":
                continue
            d = c["date"]
            s = c["schedule"]
            items.append({
                "id": "ipo-" + c["id"], "industry": ind, "companies": [], "market": "JP" if c["country"] == "日本" else "US" if c["country"] == "米国" else "INTL",
                "kind": "ipo", "kind_name": "上場", "title": f'{c["name"]}が{c["market"]}に上場', "short": f'上場 {c["name"]}',
                "date": d, "day": d, "until": d, "start": d, "end": d, "state": "plan" if day(d) >= today else "done",
                "note": c["what"], "rows": [["公開価格の決定", short(day(s["price"]))], ["申し込みの期間", span(*s["book"])]],
                "source": c["source"][1], "source_name": c["source"][0], "checked": data["checked"], "href": page_url(c) if "answer" in c else ""})
        watch = [{"name": c["name"], "href": f'ipo/{c["id"]}.html' if "answer" in c else f'ipo.html#c-{c["id"]}'}
                 for c in own if c["status"] != "decided"][:2]
        if items or watch:
            out[ind] = {"items": items, "watch": watch}
    return out


def load() -> dict:
    return json.loads((ROOT / "ipo.json").read_text(encoding="utf-8"))


def build(site: dict, today: date, docs: Path) -> list[str]:
    """一覧・会社ごとのページ・業種のカレンダーに混ぜるデータを書き出し、ページの場所を返す"""
    data = load()
    names = {c["id"]: c["name"].split("（")[0] for c in site["companies"]}
    inds = {c["id"]: c.get("industry", "chip") for c in site["companies"]}
    events: dict[str, list] = {}
    for e in site["events"]:
        events.setdefault(e["company"], []).append(e)
    out = {"ipo.html": list_page(data, names, today)}
    for c in data["companies"]:
        if "answer" in c:
            out[f'ipo/{c["id"]}.html'] = company_page(c, data, names, inds, events, today)
    (docs / "ipo").mkdir(exist_ok=True)
    for path, (title, desc, body) in out.items():
        page = pg.page_shell(f"{title}｜{pg.BRAND}", desc, pg.SITE + path, body, depth="../" if "/" in path else "", industry="")
        (docs / path).write_text(page.replace("</head>", f"<style>{CSS}</style>\n</head>", 1), encoding="utf-8")
    (docs / "data" / "ipo_cal.json").write_text(json.dumps(industry_calendar(data, today), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return list(out)


def problems(ids: set[str]) -> list[str]:
    out = []
    data = load()
    for c in data["companies"]:
        if c["status"] not in STATUS:
            out.append(f'{c["id"]}: 印（status）が違う')
        need = ["name", "country", "industry", "what", "source"] + (["code", "market", "date", "schedule"] if c["status"] == "decided" else ["when", "season", "short"])
        if miss := [k for k in need if not c.get(k) and "answer" not in c]:
            out.append(f'{c["id"]}: 足りない項目 {miss}')
        elif c["status"] == "decided":
            s = c["schedule"]
            order = [s["range"], *s["book"], s["price"], *s["buy"], c["date"]]
            if order != sorted(order):
                out.append(f'{c["id"]}: 日程の順番が合わない')
        if any("www.jpx.co.jp" in str(x) for x in c.values()):
            out.append(f'{c["id"]}: 東証のサイトの情報は規約で載せられない。会社の発表か報道を出典にする')
        out += [f'{c["id"]}: 載せていない会社 {r[0]}' for r in c.get("related", ()) if r[0] not in ids]
        if "answer" in c and not (ROOT / "docs/img/art" / f'{c["art"]}.webp').exists():
            out.append(f'{c["id"]}: 絵がない')
    return out


def todo(today: date) -> list[str]:
    """人が確かめる番のもの（milestones --todo にも出る）"""
    data = load()
    out = [f'上場した: {c["name"]} {c["date"]}（ipo.json の状況を直し、companies.json に足す）' for c in data["companies"] if c["status"] == "decided" and day(c["date"]) < today]
    if (today - day(data["checked"])).days >= 7:
        out.append(f'上場予定を確かめ直す（前回 {data["checked"]}）: OpenAI とサカナAIの状況、新しく上場が決まった会社、決まっている会社の日程の変更。直したら ipo.json の checked を今日にする')
    return out


CSS = """
.ip-h { margin: 28px 0 12px; font-size: 22px; color: var(--navy); }
.ip-h + p { margin: -6px 0 12px; }
.ip-rows, .ip-legend, .ip-cal { list-style: none; margin: 0; padding: 0; }
.ip-filed { color: var(--navy); font-weight: 700; box-shadow: inset 0 0 0 2px var(--navy); }
.ip-said { color: var(--navy); font-weight: 700; background: var(--soft); }
.ip-top { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
.ip-more { color: var(--blue); font-weight: 700; }
.ip-season { margin-top: 24px; }
.ip-season h3 { margin: 0; padding-bottom: 6px; border-bottom: 2px solid var(--navy); font-size: 18px; color: var(--navy); }
.ip-rows { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 32px; }
.ip-rows li { display: grid; grid-template-columns: 48px minmax(0, 1fr); align-content: start; gap: 2px 14px; padding: 14px 0; border-bottom: 1px solid var(--line-2); }
.ip-rows li > img { grid-row: span 2; width: 48px; height: 48px; }
.ip-now > .badge { margin-right: 8px; } .ip-now summary, .ip-now .ip-more { display: inline-block; padding: 9px 0; color: var(--blue); font-size: 14px; cursor: pointer; } .ip-now .ip-more { display: block; }
.ip-year .ip-chip { display: grid; grid-template-columns: 32px minmax(0, 1fr); gap: 0 10px; } .ip-year .ip-chip img { grid-row: span 2; border-radius: 7px; } .ip-chip[hidden] { display: none !important; }
.ip-rows img { border-radius: 8px; }
.ip-rows p { margin: 2px 0 0; }
.ip-rows p > .small { display: inline-block; }
.ip-who > * { display: block; }
.ip-rows [hidden], .ip-rows li[hidden], .ip-chip[hidden] { display: none; }
.ip-filter { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 28px; }
.ip-filter button { min-height: 44px; padding: 0 18px; border: 1px solid var(--line); border-radius: 22px; background: var(--surface); color: var(--ink); }
.ip-filter button[aria-pressed="true"] { background: var(--navy); border-color: var(--navy); color: #fff; font-weight: 700; }
.ip-filter + section .ip-h { margin-top: 16px; }
.ip-year { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 12px; }
.ip-col:last-child { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 6px; }
.ip-col:last-child h3 { grid-column: 1 / -1; margin: 0 0 2px; }
.ip-year .ip-col:last-child .ip-chip { margin: 0; }
.ip-col { padding: 12px; border-radius: 8px; background: var(--sub); }
.ip-col h3 { margin: 0 0 8px; font-size: 18px; color: var(--navy); }
.ip-col .ip-chip { margin-top: 6px; padding: 8px 10px; font-size: 14px; }
.ip-col .ip-chip b { font-size: 15px; }
.ip-chip.ip-guess, .ip-key i.ip-guess { background: #fff; box-shadow: inset 0 0 0 1px #b9c3da; }
.ip-zero::after { content: "今のところありません"; font-size: 14px; color: var(--muted); }
.ip-rows li { scroll-margin: 80px; }
.ip-cell.ip-thin { min-height: 44px; }
.ip-key { display: flex; flex-wrap: wrap; gap: 4px 20px; margin: 0; padding: 0; list-style: none; font-size: 14px; color: var(--muted); }
.ip-key i { display: inline-block; box-sizing: border-box; width: 16px; height: 16px; margin-right: 6px; vertical-align: -3px; border-radius: 4px; background: var(--soft); }
.ip-key i.ip-main { background: var(--navy); }
.ip-rest { display: block; margin: 0 2px; font-size: 13px; color: var(--muted); }
.ip-today { background: #f3f6fd; box-shadow: inset 0 0 0 2px var(--blue); }
.ip-chip span { display: block; }
.ip-legend { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); gap: 6px 24px; margin-top: 14px; font-size: 14px; color: var(--muted); }
.ip-legend .badge { margin-right: 8px; }
.ip-cal { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); margin-top: 16px; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
.ip-dow { padding: 6px 8px; background: var(--sub); color: var(--muted); font-size: 14px; }
.ip-cell { min-height: 92px; padding: 6px; border-top: 1px solid var(--line-2); }
.ip-cell:not(:nth-child(5n+1)) { border-left: 1px solid var(--line-2); }
.ip-cell time { display: block; margin: 0 2px 4px; font-weight: 700; font-size: 14px; }
.ip-sp { display: none; }
.ip-chip { display: block; margin-top: 4px; padding: 5px 8px; border-radius: 6px; background: var(--soft); color: var(--navy); font-size: 13px; line-height: 1.45; text-decoration: none; }
.ip-chip b { display: block; }
.ip-chip:hover { text-decoration: underline; }
.ip-main { background: var(--navy); color: #fff; }
.ip-lock, .ip-key i.ip-lock { background: #fff; box-shadow: inset 0 0 0 1px #8593b3; }
.company-page .panel { margin-top: 16px; }
.ip-hero { display: grid; grid-template-columns: minmax(0, 1fr) 240px; align-items: center; gap: 24px; margin: 12px 0 20px; padding: 20px 24px; border-radius: 14px; background: var(--soft); }
.ip-hero img { order: 1; display: block; width: 100%; height: auto; border-radius: 14px; }
.ip-hero .ip-said { background: #fff; }
.ip-kick { margin: 0; font-size: 16px; font-weight: 700; }
.ip-big { margin: 2px 0 6px; font-size: 72px; font-weight: 700; line-height: 1.2; color: var(--navy); }
.ip-big small { font-size: 32px; }
.ip-sub { margin: 0 0 12px; font-size: 18px; }
.ip-steps { display: flex; gap: 14px; margin: 6px 0; padding: 0; list-style: none; }
.ip-steps li { position: relative; flex: 1 1 0; padding: 16px 10px 14px; border: 2px solid var(--line-2); border-radius: 12px; text-align: center; }
.ip-steps li:not(:last-child)::after { content: ""; position: absolute; top: 56px; right: -14px; border: 7px solid transparent; border-left-color: #8593b3; border-right: 0; }
.ip-steps img { border-radius: 14px; }
.ip-steps b, .ip-steps span { display: block; line-height: 1.5; }
.ip-steps b { margin-top: 8px; font-size: 17px; }
.ip-what { font-size: 14px; color: var(--muted); }
.ip-when { margin-top: 4px; font-weight: 700; font-size: 15px; color: var(--navy); }
.ip-steps em { position: absolute; top: -13px; left: 50%; transform: translateX(-50%); padding: 1px 12px; border-radius: 12px; background: var(--soft); color: var(--navy); font-style: normal; font-size: 13px; font-weight: 700; white-space: nowrap; }
.ip-steps .ip-next { border-color: #f0701a; } .ip-next em { background: #b04a06; color: #fff; }
.ip-pace, .ip-nums, .ip-cos { list-style: none; margin: 0; padding: 0; }
.ip-ends { display: grid; grid-template-columns: 210px 1fr 210px; align-items: center; } .ip-ends img { border-radius: 10px; } .ip-ends img:first-child { justify-self: end; margin-right: 22px; } .ip-ends img:last-child { margin-left: 22px; }
.ip-pace li { display: grid; grid-template-columns: 120px 90px minmax(0, 1fr) 90px 120px; align-items: center; gap: 0 10px; padding: 8px 0; text-align: center; }
.ip-name { text-align: left; }
.ip-bar { padding: 6px; border-radius: 17px; background: var(--navy); color: #fff; font-size: 17px; }
.ip-maybe .ip-bar { padding: 4px; border: 2px dashed #8593b3; background: none; color: var(--navy); font-size: 15px; }
.ip-up { font-weight: 700; font-size: 18px; color: var(--up, #c62828); } .ip-up small { display: block; font-size: 13px; font-weight: 400; color: var(--muted); }
.ip-nums { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.ip-nums li { display: flex; align-items: center; gap: 14px; } .ip-nums img { border-radius: 12px; }
.ip-nums span, .ip-nums b, .ip-nums small { display: block; } .ip-nums span { font-size: 14px; } .ip-nums b { font-size: 21px; line-height: 1.35; color: var(--navy); } .ip-nums small { font-size: 13px; color: var(--muted); }
.ip-cos { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 12px; }
.ip-cos a { display: flex; align-items: center; gap: 12px; height: 100%; padding: 12px; border: 1px solid var(--line); border-radius: 12px; color: var(--ink); text-decoration: none; } .ip-cos a:hover { background: var(--sub); }
.ip-cos img { flex: none; border-radius: 10px; }
.ip-cos b, .ip-cos small, .ip-val { display: block; } .ip-cos small i { font-style: normal; white-space: nowrap; } .ip-cos b { color: var(--blue); } .ip-cos small { font-size: 13px; color: var(--muted); }
.ip-val { font-size: 14px; } .ip-val strong { margin-right: 3px; font-size: 20px; color: var(--navy); }
.ip-deep summary { min-height: 52px; padding: 14px 18px; color: var(--blue); font-weight: 700; cursor: pointer; }
.ip-deep h3 { margin: 18px 0 4px; font-size: 17px; color: var(--navy); }
.ip-dl { margin: 0 0 10px; }
.ip-dl div { display: grid; grid-template-columns: 210px minmax(0, 1fr); gap: 2px 16px; padding: 9px 0; border-bottom: 1px solid var(--line-2); }
.ip-dl dt { color: var(--muted); } .ip-dl dd { margin: 0; }
.ip-kind { margin-right: 10px; font-weight: 700; color: var(--navy); }
@media (max-width: 640px) {
  .ip-dl div { grid-template-columns: minmax(0, 1fr); }
  .ip-rows { grid-template-columns: minmax(0, 1fr); }
  .ip-year, .ip-col:last-child { grid-template-columns: minmax(0, 1fr); }
  .ip-col .ip-chip b, .ip-col .ip-chip span { display: inline; }
  .ip-cal { display: block; }
  .ip-dow, .ip-none, .ip-pc { display: none; }
  .ip-sp { display: inline; }
  .ip-cell { min-height: 0; padding: 10px; border-left: 0 !important; }
  .ip-chip { padding: 10px; font-size: 14px; } .ip-chip b, .ip-chip span { display: inline; } .ip-chip b { margin-right: 8px; }
  .ip-hero { grid-template-columns: minmax(0, 1fr) 104px; gap: 8px 12px; padding: 16px; } .ip-hero > div { display: contents; } .ip-hero p { grid-column: 1 / -1; } .ip-hero .ip-kick { grid-column: 1; align-self: center; } .ip-hero img { order: 0; grid-area: 1 / 2; }
  .ip-big { margin: 0; font-size: 38px; } .ip-big small { font-size: 21px; } .ip-sub { font-size: 16px; }
  .ip-steps { display: block; } .ip-steps li { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; padding: 12px; text-align: left; }
  .ip-steps img { width: 76px; height: 76px; } .ip-steps b { margin: 0; } .ip-steps em { left: auto; right: 12px; transform: none; }
  .ip-steps li:not(:last-child)::after { top: auto; right: auto; bottom: -13px; left: 43px; border: 7px solid transparent; border-top-color: #8593b3; border-bottom: 0; }
  .ip-ends { display: none; }
  .ip-pace li { grid-template-columns: 62px minmax(0, 1fr) 74px; gap: 4px 8px; padding: 12px 0; font-size: 14px; border-bottom: 1px solid var(--line-2); }
  .ip-name { grid-column: 1 / 3; } .ip-up { grid-area: 1 / 3; font-size: 15px; } .ip-up small { font-size: 13px; }
  .ip-nums { grid-template-columns: minmax(0, 1fr); } .ip-cos { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .ip-cos a { display: block; padding: 10px; } .ip-cos img { width: 36px; height: 36px; margin-bottom: 4px; } .ip-val strong { font-size: 18px; }
}
"""


def main() -> int:
    bad = problems({c["id"] for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]})
    print("\n".join(bad or todo(datetime.now(pg.JST).date()) or ["OK"]))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
