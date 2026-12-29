"""上場予定カレンダー（ipo.json から、一覧と会社ごとのページを作る）。

「決定」と「報道」を混ぜないため、会社ごとに STATUS の4つの印のどれかを必ず付ける。
使い方: python -m scraper.ipo 出力先フォルダ   # 試作。公開ページにはまだ入れていない
"""
from __future__ import annotations

import json
import sys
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
            out.setdefault(d, []).append((0 if main else 1, "日本", "main" if main else "", c["name"], what, f'ipo/{c["id"]}.html'))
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
        tail = f' <a class="ip-more" href="ipo/{c["id"]}.html">上場はいつ？くわしく見る</a>' if page else f' <span class="small">出典：{link(c["source"][1], c["source"][0])}</span>'
        return f"""
        <li id="c-{c["id"]}" data-c="{area(c["country"])}"><img src="./img/icon/{c["industry"]}.webp" alt="" width="40" height="40">
          <div class="ip-who"><b>{name}</b><span class="small muted">{esc(c["country"])} ・ {esc(c["what"])}</span></div>
          <div>{badge(c)} <b>{esc(c["when"])}</b><p>{esc(c["short"])}{tail}</p>{f'<p class="small">関わる上場会社：{rel}</p>' if rel else ""}</div></li>"""
    def chip(c: dict) -> str:
        sure = c["status"] == "decided"
        to = f'ipo/{c["id"]}.html' if sure else f'#c-{c["id"]}'
        when = f'{short(day(c["date"]))} 上場' if sure else c["when"]
        return (f'<a class="ip-chip {"ip-main" if sure else "ip-guess"}" data-c="{area(c["country"])}" href="{to}"><b>{esc(c["name"])}</b>'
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
    start = min(d for d in days if d >= today)
    start -= timedelta(days=start.weekday())
    last = max(days)
    end = last + timedelta(days=4 - last.weekday())
    first = min(days) - timedelta(days=min(days).weekday())
    past = sum(1 for d, xs in days.items() for x in xs if d < monday and x[2] == "main")
    sources = "、".join(dict.fromkeys([link("https://www.jpx.co.jp/listing/stocks/new/index.html", "日本取引所グループ")] + [link(e["source"][1], e["source"][0]) for e in data["events"] if day(e["date"]) >= monday]))
    body = f"""    <h1>上場予定カレンダー</h1>
    <p class="lead">これから株式を上場する会社の日程と、上場が注目されている会社の今の状況がわかります。</p>
    <div class="ip-filter" role="group" aria-label="国でしぼり込む"><button type="button" data-f="" aria-pressed="true">すべて</button><button type="button" data-f="jp" aria-pressed="false">日本</button><button type="button" data-f="world" aria-pressed="false">海外</button></div>
    <section aria-labelledby="ip-y"><h2 class="ip-h" id="ip-y">2027年の見通し</h2>
      <ul class="ip-key" aria-label="色の意味"><li><i class="ip-main"></i>日程が決まった会社</li><li><i class="ip-guess"></i>会社の発言や報道による目安</li></ul>
      <div class="ip-year">{year}</div></section>
    <section aria-labelledby="ip-d"><h2 class="ip-h" id="ip-d">決まっている日程</h2>
      <ul class="ip-key" aria-label="色の意味"><li><i class="ip-main"></i>上場する日</li><li><i></i>申し込みや価格の決定</li><li><i class="ip-lock"></i>売却制限の解除（上場前からの株主が売れるようになる日）</li></ul>
      {calendar(days, start, end, data["closed"], today)}
      <details class="ip-before"><summary>12月に上場した日本の{past}社を見る</summary>{calendar(days, first, monday - timedelta(days=1), {}, today)}</details>
      <p class="small muted">出典：{sources}</p></section>
    <section aria-labelledby="ip-w"><h2 class="ip-h" id="ip-w">注目の会社の今の状況</h2>
      <p class="muted">まだ日程が決まっていない{len(watch)}社です。時期は、会社の発言や報道による目安です。</p>
      <ul class="ip-legend" aria-label="印の意味">{legend}</ul>{outlook}</section>
    <p class="small muted">{pg.jp_date(day(data["checked"]))}に確かめた内容です。日程は変わることがあります。投資の助言ではありません。</p>
    <script>{JS}</script>"""
    return ("上場予定カレンダー｜OpenAI・サカナAI・東証の新規上場", "OpenAIやサカナAIなど上場が注目される会社の今の状況と、日本と海外の新規上場の日程をまとめています。", body)


def company_page(c: dict, data: dict, names: dict, events: dict, today: date) -> tuple[str, str, str]:
    full = c.get("full", c["name"])
    if c["status"] == "decided":
        s = c["schedule"]
        steps = [(day(s["range"]), day(s["range"]), "仮条件（値段の範囲）の発表"), (*map(day, s["book"]), "申し込み（ブックビルディング）"),
                 (day(s["price"]), day(s["price"]), "公開価格の決定"), (*map(day, s["buy"]), "当選した人などの購入"), (day(c["date"]), day(c["date"]), "上場")]
        nxt = next((i for i, (_, b, _) in enumerate(steps) if b >= today), len(steps))
        flow = [("done" if i < nxt else "next" if i == nxt else "todo", t, short(a) if a == b else f"{short(a)}〜{short(b)}") for i, (a, b, t) in enumerate(steps)]
    else:
        flow = c["steps"]
    mark = {"done": "済み", "next": "次", "todo": ""}
    flow_html = "".join(f'<li class="ip-{k}"><b>{esc(t)}</b><span>{esc(w)}</span>{f"<em>{mark[k]}</em>" if mark[k] else ""}</li>' for k, t, w in flow)
    note = f'<p class="small muted">{esc(c["steps_note"])}</p>' if c.get("steps_note") else ""

    pace = ""
    if c.get("pace"):
        trs, ns = "", []
        for p in data["pace"]:
            a, b = day(p["open"]), day(p["listed"])
            ns.append((b - a).days)
            trs += (f'<tr><td><a href="{pg.SITE}c/{p["company"]}.html">{esc(names[p["company"]])}</a></td><td>{pg.md(a)}</td><td>{pg.md(b)}</td><td><b>{ns[-1]}日</b></td>'
                    f'<td>{p["price"]} → {p["close"]}（{p["move"]}）<span class="small">{link(p["source"][1], "出典")}</span></td></tr>')
        guess = date(2027, 2, 28) + timedelta(days=max(ns))
        pace = f"""
    <section class="panel"><div class="panel-head"><h2>2026年に上場した2社は、書類の公開から約3週間半で上場</h2></div><div class="next-body">
      <p>もし2月末に書類が公開され、同じ速さで進むと、上場は{guess.month}月下旬ごろになります。当サイトの計算で、会社の予定ではありません。</p>
      <div class="ip-scroll"><table class="ip-table"><thead><tr><th>会社</th><th>書類の公開</th><th>上場</th><th>かかった日数</th><th>公開価格 → 初日の終値</th></tr></thead><tbody>{trs}</tbody></table></div></div></section>"""
    table = ""
    if c.get("table"):
        table = (f'\n    <section class="panel"><div class="panel-head"><h2>上場のくわしい内容</h2></div><div class="next-body"><dl class="ip-dl">'
                 + "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in c["table"])
                 + f'</dl><p class="small muted">出典：{"、".join(link(u, n) for n, u in c["sources"])}</p></div></section>')
    rel = ""
    for i, what, src, url in c["related"]:
        e = pg.next_event(events.get(i, []), today)
        when = f'次の決算 {short(pg.place(e))}{"" if e["status"] == "confirmed" else "予想"}' if e else ""
        rel += f'<li><a href="{pg.SITE}c/{i}.html"><b>{esc(names[i])}</b></a><span>{esc(what)} <span class="small">{link(url, "出典")}</span></span><span class="small muted">{when}</span></li>'
    facts = "".join(f'<li><b>{esc(d)}</b><span><span class="ip-kind">{esc(k)}</span>{esc(t)} <span class="small">出典：{link(u, n)}</span></span></li>' for d, k, t, n, u in c["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in c["faq"])
    body = f"""    <nav class="crumbs small" aria-label="現在地"><a href="../ipo.html">上場予定カレンダー</a> › {esc(c["name"])}</nav>
    <h1>{esc(full)}の上場はいつ？</h1>
    <p class="lead">{esc(c["what"])}{f'（{c["code"]}・{c["market"]}）' if c.get("code") else ""}</p>
    <section class="panel"><div class="next-body"><p class="ip-top">{badge(c)}<span class="small muted">{pg.jp_date(day(data["checked"]))}時点</span></p>
      <p class="answer">{esc(c["answer"])}</p>
      <ol class="ip-flow">{flow_html}</ol>{note}</div></section>{pace}{table}
    <section class="panel"><div class="panel-head"><h2>関わりのある上場会社</h2></div><div class="next-body"><p>{esc(c["related_lead"])}</p><ul class="ip-rel">{rel}</ul></div></section>
    <section class="panel"><div class="panel-head"><h2>これまでの動き</h2></div><div class="next-body"><ul class="ip-facts">{facts}</ul></div></section>
    <section class="panel"><div class="panel-head"><h2>よくある質問</h2></div><dl class="faq">{faq}</dl></section>
    <p class="small muted">日程は変わることがあります。投資の助言ではありません。</p>"""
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
document.querySelectorAll('.ip-year [href^="#c-"]').forEach(a => a.addEventListener('click', e => { e.preventDefault(); document.querySelector(a.getAttribute('href')).scrollIntoView({ block: 'center' }); }));
}"""


CAL_INDUSTRIES = ("cyber", "software")   # 上場予定を出す業種のカレンダー（いまは試作の2つ）


def industry_calendar(data: dict, today: date) -> dict[str, dict]:
    """業種の決算カレンダーに出す上場予定（docs/data/ipo_cal.json）。
    日程が決まった会社は、決算以外の予定（milestones.json）と同じ形。決まっていない会社は、注目の順に2社の名前だけ"""
    out = {}
    for ind in CAL_INDUSTRIES:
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
                "source": c["facts"][0][4], "source_name": c["facts"][0][3], "checked": data["checked"], "href": f'ipo/{c["id"]}.html'})
        watch = [{"name": c["name"], "href": f'ipo/{c["id"]}.html' if "answer" in c else f'ipo.html#c-{c["id"]}'}
                 for c in own if c["status"] != "decided"][:2]
        if items or watch:
            out[ind] = {"items": items, "watch": watch}
    return out


def build(today: date) -> dict[str, tuple[str, str, str]]:
    data = json.loads((ROOT / "ipo.json").read_text(encoding="utf-8"))
    site = json.loads((ROOT / "docs/data/earnings.json").read_text(encoding="utf-8"))
    names = {c["id"]: c["name"].split("（")[0] for c in site["companies"]}
    events: dict[str, list] = {}
    for e in site["events"]:
        events.setdefault(e["company"], []).append(e)
    out = {"ipo.html": list_page(data, names, today)}
    for c in data["companies"]:
        if "answer" in c:
            out[f'ipo/{c["id"]}.html'] = company_page(c, data, names, events, today)
    return out


CSS = """
.ip-h { margin: 28px 0 12px; font-size: 22px; color: var(--navy); }
.ip-h + p { margin: -6px 0 12px; }
.ip-rows, .ip-legend, .ip-cal, .ip-flow, .ip-rel, .ip-facts { list-style: none; margin: 0; padding: 0; }
.ip-filed { color: var(--navy); font-weight: 700; box-shadow: inset 0 0 0 2px var(--navy); }
.ip-said { color: var(--navy); font-weight: 700; background: var(--soft); }
.ip-top { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
.ip-more { color: var(--blue); font-weight: 700; }
.ip-season { margin-top: 24px; }
.ip-season h3 { margin: 0; padding-bottom: 6px; border-bottom: 2px solid var(--navy); font-size: 18px; color: var(--navy); }
.ip-rows li { display: grid; grid-template-columns: 40px minmax(0, 2fr) minmax(0, 3fr); gap: 4px 16px; padding: 12px 0; border-bottom: 1px solid var(--line-2); }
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
.ip-before { margin-top: 12px; }
.ip-before summary { min-height: 44px; padding: 10px 0; color: var(--blue); cursor: pointer; }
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
.ip-table { width: 100%; border-collapse: collapse; }
.ip-table th { font-size: 14px; font-weight: 400; color: var(--muted); text-align: left; white-space: nowrap; }
.ip-table th, .ip-table td { padding: 9px 14px 9px 0; border-bottom: 1px solid var(--line-2); font-variant-numeric: tabular-nums; }
.ip-table td .small { margin-left: 8px; }
.ip-scroll { overflow-x: auto; }
.ip-scroll td { white-space: nowrap; }
.company-page .panel { margin-top: 16px; }
.ip-table td:first-child { white-space: nowrap; }
.ip-flow { display: flex; gap: 0; margin: 18px 0 8px !important; }
.ip-flow li { position: relative; flex: 1 1 0; padding: 24px 14px 0 0; }
.ip-flow li::before { content: ""; position: absolute; top: 1px; left: 0; z-index: 1; box-sizing: border-box; width: 16px; height: 16px; border: 3px solid var(--line); border-radius: 50%; background: #fff; }
.ip-flow li:not(:last-child)::after { content: ""; position: absolute; top: 8px; left: 16px; right: 0; height: 2px; background: var(--line); }
.ip-flow .ip-done::before { background: var(--navy); border-color: var(--navy); }
.ip-flow .ip-done::after { background: var(--navy) !important; }
.ip-flow .ip-next::before { border-color: var(--navy); }
.ip-flow b, .ip-flow span { display: block; line-height: 1.5; }
.ip-flow span { font-size: 14px; color: var(--ink-2); }
.ip-flow em { font-style: normal; font-size: 13px; font-weight: 700; color: var(--navy); }
.ip-dl { margin: 0 0 10px; }
.ip-dl div { display: grid; grid-template-columns: 210px minmax(0, 1fr); gap: 2px 16px; padding: 9px 0; border-bottom: 1px solid var(--line-2); }
.ip-dl dt { color: var(--muted); } .ip-dl dd { margin: 0; }
.ip-rel li { display: grid; grid-template-columns: 230px minmax(0, 1fr) 170px; align-items: center; gap: 0 16px; min-height: 44px; padding: 4px 0; border-top: 1px solid var(--line-2); }
.ip-rel li > a { display: flex; align-items: center; min-height: 44px; }
.ip-facts li { display: grid; grid-template-columns: 150px minmax(0, 1fr); gap: 2px 16px; padding: 10px 0; }
.ip-facts li + li { border-top: 1px solid var(--line-2); }
.ip-kind { margin-right: 10px; font-weight: 700; color: var(--navy); }
@media (max-width: 640px) {
    .ip-dl div, .ip-facts li { grid-template-columns: minmax(0, 1fr); }
  .ip-rows li { grid-template-columns: 40px minmax(0, 1fr); gap: 4px 12px; } .ip-rows li > :last-child { grid-column: 2; }
  .ip-year, .ip-col:last-child { grid-template-columns: minmax(0, 1fr); }
  .ip-col .ip-chip b, .ip-col .ip-chip span { display: inline; }
  .ip-cal { display: block; }
  .ip-dow, .ip-none, .ip-pc { display: none; }
  .ip-sp { display: inline; }
  .ip-cell { min-height: 0; padding: 10px; border-left: 0 !important; }
  .ip-chip { padding: 10px; font-size: 14px; } .ip-chip b, .ip-chip span { display: inline; } .ip-chip b { margin-right: 8px; }
  .ip-table th, .ip-table td { padding-right: 10px; }
  .ip-scroll tr { display: grid; grid-template-columns: 110px 74px 66px minmax(0, 1fr); border-bottom: 1px solid var(--line-2); }
  .ip-scroll th, .ip-scroll td { border: 0; padding-right: 0; }
  .ip-scroll th { font-size: 13px; }
  .ip-scroll th:last-child { display: none; }
  .ip-scroll td:last-child { grid-column: 1 / -1; padding-top: 0; font-size: 14px; }
  .ip-scroll td:last-child::before { content: "公開価格 → 初日の終値　"; color: var(--muted); display: block; }
  .ip-flow { display: block; }
  .ip-flow li { padding: 0 0 16px 30px; }
  .ip-flow li::before { top: 4px; }
  .ip-flow li:not(:last-child)::after { top: 20px; bottom: -4px; left: 7px; right: auto; width: 2px; height: auto; }
  .ip-rel li { grid-template-columns: minmax(0, 1fr); padding: 4px 0 10px; }
}
"""


def main(out: Path) -> int:
    today = datetime.now(pg.JST).date()
    (out / "ipo").mkdir(parents=True, exist_ok=True)
    for path, (title, desc, body) in build(today).items():
        page = pg.page_shell(title, desc, pg.SITE + path, body, depth="../" if "/" in path else "./", industry="")
        (out / path).write_text(page.replace("</head>", f"<style>{CSS}</style>\n</head>", 1), encoding="utf-8")
        print(path, title)
    data = json.loads((ROOT / "ipo.json").read_text(encoding="utf-8"))
    (out / "data").mkdir(exist_ok=True)
    (out / "data/ipo_cal.json").write_text(json.dumps(industry_calendar(data, today), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
