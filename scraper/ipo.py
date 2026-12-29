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
    "filed": ("申請済み", "ip-filed", "当局に申請したと、会社が公表した会社"),
    "said": ("会社が発言", "ip-said", "社長や創業者が、上場の準備や考えを話した会社"),
    "report": ("報道のみ", "b-est", "報道だけで、会社は認めていない会社"),
}
esc = pg.esc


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


def calendar(cs: list[dict], today: date) -> str:
    days: dict[date, list] = {}
    for c in cs:
        for d, what, main in plans(c):
            days.setdefault(d, []).append((not main, c, what))
    d = min(days) - timedelta(days=min(days).weekday())
    end = max(days)
    cells = "".join(f'<li class="ip-dow" aria-hidden="true">{w}</li>' for w in pg.DOW[:5])
    prev = None
    while d <= end + timedelta(days=4 - end.weekday()):
        if d.weekday() < 5:
            chips = "".join(f'<a class="ip-chip{"" if sub else " ip-main"}" href="ipo/{c["id"]}.html"><b>{esc(c["name"])}</b>{what}</a>'
                            for sub, c, what in sorted(days.get(d, []), key=lambda t: (t[0], t[1]["date"])))
            label = f"{d.month}/{d.day}" if prev is None or prev.month != d.month else str(d.day)
            cells += (f'<li class="ip-cell{"" if chips else " ip-none"}{" ip-today" if d == today else ""}">'
                      f'<time datetime="{d}"><span class="ip-pc">{label}</span><span class="ip-sp">{short(d)}</span></time>{chips}</li>')
            prev = d
        d += timedelta(days=1)
    return f'<ol class="ip-cal">{cells}</ol>'


def list_page(data: dict, known: set[str], today: date) -> tuple[str, str, str]:
    cs = data["companies"]
    fixed = sorted((c for c in cs if c["status"] == "decided" and day(c["date"]) >= today), key=lambda c: c["date"])
    watch = [c for c in cs if c["status"] != "decided"]
    big, rest = [c for c in watch if "answer" in c], [c for c in watch if "answer" not in c]
    cards = "".join(f"""
      <li><a class="ip-card" href="ipo/{c["id"]}.html"><img src="./img/icon/{c["industry"]}.webp" alt="" width="56" height="56">
        <span><span class="ip-top">{badge(c)}<span class="small muted">{esc(c["country"])}</span></span><b class="ip-name">{esc(c["name"])}</b>
        <span class="ip-when">{esc(c["when"])}</span><span class="ip-text">{esc(c["short"])}</span><span class="ip-more">上場はいつ？くわしく見る</span></span></a></li>""" for c in big)
    rows = "".join(f"""
        <li><div class="ip-who">{badge(c)}<b>{esc(c["name"])}</b><span class="small muted">{esc(c["what"])}（{esc(c["country"])}）</span></div>
          <div><b>{esc(c["when"])}</b><p>{esc(c["short"])} <span class="small">出典：{link(c["source"][1], c["source"][0])}</span></p></div></li>""" for c in rest)
    fix = "".join(f"""
        <li><a href="ipo/{c["id"]}.html"><span class="ip-day"><b>{short(day(c["date"]))}</b>上場まであと{(day(c["date"]) - today).days}日</span>
          <span><b>{esc(c["full"])}（{c["code"]}）</b>{esc(c["what"])}<span class="small muted">{c["market"]} ・ 申し込み {span(*c["schedule"]["book"])}</span></span></a></li>""" for c in fixed)
    recent = "".join(f'<tr><td>{short(day(d))}</td><td>{f"""<a href="{pg.SITE}c/{code}.html">{esc(n)}</a>""" if code in known else esc(n)}（{code}）</td><td>{p}</td></tr>'
                     for d, n, code, p in data["recent"])
    legend = "".join(f'<li><span class="badge {cls}">{n}</span>{t}</li>' for n, cls, t in STATUS.values())
    body = f"""    <h1>上場予定カレンダー</h1>
    <p class="lead">これから株式を上場する会社と、上場が注目されている会社の、今の状況がわかります。</p>
    <section aria-labelledby="ip-w"><h2 class="ip-h" id="ip-w">上場が注目されている会社</h2>
      <ul class="ip-cards">{cards}
      </ul>
      <ul class="ip-rows">{rows}
      </ul>
      <ul class="ip-legend" aria-label="印の意味">{legend}</ul></section>
    <section aria-labelledby="ip-d"><h2 class="ip-h" id="ip-d">日程が決まった会社</h2>
      <p class="muted">日本取引所グループが発表した、東証の{len(fixed)}社です。</p>
      <ul class="ip-fix">{fix}
      </ul>
      {calendar(fixed, today)}</section>
    <section aria-labelledby="ip-r"><h2 class="ip-h" id="ip-r">12月に上場した会社</h2>
      <table class="ip-table"><thead><tr><th>上場した日</th><th>会社</th><th>公開価格</th></tr></thead><tbody>{recent}</tbody></table>
      <p class="small muted">出典：{link("https://www.jpx.co.jp/listing/stocks/new/index.html", "日本取引所グループ")}（TOKYO PRO Market を除く）</p></section>
    <p class="small muted">{pg.jp_date(day(data["checked"]))}に確かめた内容です。日程は変わることがあります。投資の助言ではありません。</p>"""
    return ("上場予定カレンダー｜OpenAI・サカナAI・東証の新規上場", "OpenAIやサカナAIなど上場が注目される会社の今の状況と、東証の新規上場の日程をまとめています。", body)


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


def build(today: date) -> dict[str, tuple[str, str, str]]:
    data = json.loads((ROOT / "ipo.json").read_text(encoding="utf-8"))
    site = json.loads((ROOT / "docs/data/earnings.json").read_text(encoding="utf-8"))
    names = {c["id"]: c["name"].split("（")[0] for c in site["companies"]}
    events: dict[str, list] = {}
    for e in site["events"]:
        events.setdefault(e["company"], []).append(e)
    out = {"ipo.html": list_page(data, set(names), today)}
    for c in data["companies"]:
        if "answer" in c:
            out[f'ipo/{c["id"]}.html'] = company_page(c, data, names, events, today)
    return out


CSS = """
.ip-h { margin: 28px 0 12px; font-size: 22px; color: var(--navy); }
.ip-h + p { margin: -6px 0 12px; }
.ip-cards, .ip-rows, .ip-legend, .ip-fix, .ip-cal, .ip-flow, .ip-rel, .ip-facts { list-style: none; margin: 0; padding: 0; }
.ip-filed { color: var(--navy); font-weight: 700; box-shadow: inset 0 0 0 2px var(--navy); }
.ip-said { color: var(--navy); font-weight: 700; background: var(--soft); }
.ip-top { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
.ip-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 16px; }
.ip-card { display: flex; gap: 16px; height: 100%; padding: 18px; border-radius: 8px; box-shadow: 0 0 0 1px rgba(20,32,58,.05), 0 3px 12px rgba(20,32,58,.1); color: var(--ink); text-decoration: none; }
.ip-card img { flex: none; border-radius: 10px; }
.ip-card > span > span, .ip-card b { display: block; }
.ip-card > span > .ip-top { display: flex; }
.ip-name { margin-top: 6px; font-size: 22px; line-height: 1.4; }
.ip-when { color: var(--navy); font-weight: 700; }
.ip-text { margin: 6px 0 8px; }
.ip-more { color: var(--blue); font-weight: 700; }
.ip-card:hover .ip-more { text-decoration: underline; }
.ip-rows { margin-top: 16px; border-top: 1px solid var(--line); }
.ip-rows li { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: 4px 24px; padding: 12px 0; border-bottom: 1px solid var(--line-2); }
.ip-rows p { margin: 0; }
.ip-who { display: flex; flex-wrap: wrap; align-items: center; align-content: flex-start; gap: 2px 10px; }
.ip-who > .small { width: 100%; }
.ip-legend { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); gap: 6px 24px; margin-top: 14px; font-size: 14px; color: var(--muted); }
.ip-legend .badge { margin-right: 8px; }
.ip-fix li + li { margin-top: 10px; }
.ip-fix a { display: grid; grid-template-columns: 190px minmax(0, 1fr); gap: 4px 20px; padding: 14px 18px; border-radius: 8px; background: var(--soft); color: var(--ink); text-decoration: none; }
.ip-fix a > span > b, .ip-fix a > span > .small { display: block; }
.ip-fix a:hover b { text-decoration: underline; }
.ip-day { color: var(--navy); }
.ip-day b { font-size: 22px; line-height: 1.4; }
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
  .ip-card { padding: 16px; gap: 12px; } .ip-card img { width: 44px; height: 44px; }
  .ip-rows li, .ip-fix a, .ip-dl div, .ip-facts li { grid-template-columns: minmax(0, 1fr); }
  .ip-cal { display: block; }
  .ip-dow, .ip-none, .ip-pc { display: none; }
  .ip-sp { display: inline; }
  .ip-cell { min-height: 0; padding: 10px; border-left: 0 !important; }
  .ip-chip { padding: 10px; font-size: 14px; } .ip-chip b { display: inline; margin-right: 8px; }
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
