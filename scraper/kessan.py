"""全業種をまとめた「今日の決算」「明日の決算」「今週の決算」「来週の決算」「月ごとの決算予定」のページ（docs/kessan/）を作る。

week.html などは業種ごとのページ。こちらは「今週の決算」「2月の決算発表予定」のように、
業種を決めずに検索する人のためのページで、全社を日本時間の日付順に並べる。
月のページは URL を変えずに残し、終わった月は発表の一覧と株価の反応に変わる。scraper/pages.py の build() から呼ばれる。
"""
from __future__ import annotations

import json
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

from scraper import matome, pages as p

FIRST = (2026, 10)   # これより前の月は作らない
AHEAD = 3            # 何か月先まで作るか
SPARE_DAYS = 2       # 「今日」「明日」のページに、更新が遅れたときのため何日先の分まで入れておくか
GROUP_FROM = 10      # 「今日」「明日」の会社がこれ以上のとき、業種ごとに分けて、業種を選ぶ欄を出す
GROUP_TOP = 3        # そのとき、業種ごとにはじめから見せる会社の数
MIN_EVENTS = 10      # 予定がこれより少ない先の月は、まだ作らない（中身の薄いページを増やさない）

# 「主な会社」に先に出す、よく検索される会社。並びは出す優先順
FAMOUS = """NVDA MSFT GOOGL AMZN META TSLA AVGO TSM 7203 7974 6758 9984 8035 6857 285A MU AMD ASML 7011 6501 6503 4063
NFLX DIS LLY PFE JNJ NVO 4502 4519 4568 5803 5801 6920 6146 6861 6954 6506 6902 7267 7201 6981 6594 6723 7013 7012 9501 9503
7832 9766 9697 9684 4661 LMT RTX BA GE GEV 005930.KS BABA 0700.HK ORCL INTC QCOM ARM XOM CVX 1605 5020 4503 4523 4578 9468 9602 9601
8306 8316 8411 8766 8604 JPM BAC GS V MA BRK-B
8058 8001 8031 8002 8053 9101 9104 9107 9064 9147 FDX UPS BHP RIO MAERSK-B.CO
5401 5411 5406 NUE AA MT 5741
UNH ABT MDT 4543 7733 6869 2413 SYK BSX CI HCA
AAPL CRM ADBE NOW SAP.DE ACN INTU SNOW 6098 7751 4684 2413 4768 3626 4324 7911 7912 7731
4188 3407 4005 4183 6988 4901 3402 5108 5201 LIN MMM BAS.DE
6370 6368 9551 XYL AWK
7269 7261 6586 7309 7936 6113 7630 2371 9735 CTAS HON
9432 9433 9434 7270 7272 T VZ TMUS AMT EQIX CMCSA GM F CVNA KMX AZO STLA""".split()


def months(today: date, events: list[dict]) -> list[tuple[int, int]]:
    out, (y, m) = [], FIRST
    last = today.year * 12 + today.month - 1 + AHEAD
    while y * 12 + m - 1 <= last:
        now = (y, m) <= (today.year, today.month)
        n = sum((d.year, d.month) == (y, m) for d in map(p.place, events))
        if n >= MIN_EVENTS or (now and n):
            out.append((y, m))
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return out


def file_of(ym: tuple[int, int]) -> str:
    return f"{ym[0]}-{ym[1]:02d}.html"


class Book:
    """ページどうしで使い回すデータ。"""

    def __init__(self, data: dict, results: dict, today: date, generated: str, plans: list[dict]):
        self.today, self.generated, self.plans, self.results = today, generated, list(plans), results
        self.comp = {c["id"]: c for c in data["companies"]}
        self.events = sorted((e for e in data["events"] if e["company"] in self.comp),
                             key=lambda e: (p.place(e), (e.get("jst") or "")[11:16] or "99", e["company"]))
        self.by_c: dict[str, list[dict]] = {}
        for r in sorted(results.values(), key=lambda r: r["date"]):
            self.by_c.setdefault(r["company"], []).append(r)
        self.months = months(today, self.events)
        self.matome: dict[str, dict] = {}   # 当日の決算のまとめ（build が入れる）
        self.rank = {c: i for i, c in enumerate(FAMOUS)}

    def avg(self, cid: str, least: int = 2) -> float | None:
        ch = [abs(r["change"]) for r in self.by_c.get(cid, []) if "change" in r]
        return sum(ch) / len(ch) if len(ch) >= least else None

    def result(self, e: dict) -> dict | None:
        return self.results.get(f"{e['company']}|{e['date']}") if e["status"] == "done" else None

    def item(self, e: dict) -> str:
        c, r, t = self.comp[e["company"]], self.result(e), p.jst_time(e)
        if e["status"] == "done":
            extra = p.result_badge(r) if r else p.badge(e)
            if r and "change" in r:
                extra += f' <span class="muted small">株価 {p.pct(r["change"])}</span>'
        else:
            prev = next((x for x in reversed(self.by_c.get(c["id"], [])) if x["date"] < e["date"]), None)
            a = self.avg(c["id"])
            bits = [f"前回は{p.VERDICT[prev['eps']][0]}" if prev and prev.get("eps") else "", f"平均±{a * 100:.1f}%" if a else ""]
            extra = p.badge(e) + (f' <span class="muted small">{p.esc("・".join(b for b in bits if b))}</span>' if any(bits) else "")
        when = p.esc(e["approx"]) if e.get("approx") and e["status"] != "done" else t
        return (f'<li><a href="../c/{p.esc(c["id"])}.html">{p.esc(c["name"])}</a>'
                f'<span class="muted small">（{p.esc(c["id"])}・{p.MARKET_SHORT.get(c["market"], "")}・{p.esc(c["category"])}{("・" + when) if when else ""}）</span>'
                f'<span class="wk-extra">{extra}</span></li>')

    def famous(self, evs: list[dict], n: int) -> list[dict]:
        """主な会社。よく検索される会社を先に選び、日付順に戻す。"""
        return sorted(sorted((e for e in evs if e["company"] in self.rank), key=lambda e: self.rank[e["company"]])[:n], key=p.place)

    def name(self, e: dict) -> str:
        return self.comp[e["company"]]["name"].split("（")[0]


def undated(e: dict) -> bool:
    return bool(e.get("approx")) and e["status"] != "done"


def by_day(b: Book, evs: list[dict]) -> str:
    out, days = [], {}
    for e in evs:
        days.setdefault(p.place(e), []).append(e)
    for d, items in days.items():
        out.append(f'<h3 class="wk-day" id="d{d.isoformat()}">{p.jp_date(d)}の決算 <span class="muted">{len(items)}社</span></h3>'
                   f'<ul class="peer-list wk-list">{"".join(b.item(e) for e in items)}</ul>')
    return "".join(out)


def links(b: Book, here: str) -> str:
    """今週・来週・月ごとのページの行き来。"""
    rows = [("today.html", "今日"), ("tomorrow.html", "明日・翌営業日"), ("./", "今週"), ("next-week.html", "来週")] + [(file_of(m), f"{m[0]}年{m[1]}月") for m in b.months]
    return '<nav class="ks-links" id="months" aria-label="ほかの期間">' + "".join(
        f'<a class="btn" href="{h}"{" aria-current=" + chr(34) + "page" + chr(34) if h == here else ""}>{n}</a>' for h, n in rows) + "</nav>"


def by_industry(section: str, label: str) -> str:
    return ('<section class="panel"><div class="panel-head"><h2>' + label + '</h2></div><div class="next-body ks-links">'
            + "".join(f'<a class="btn" href="../{p.section_url(section, i)}">{n["name"]}</a>' for i, n in p.INDUSTRY_NAV.items()) + "</div></section>")


def crumbs(name: str, url: str) -> tuple[str, list[dict]]:
    ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "カレンダー", "item": p.SITE},
        {"@type": "ListItem", "position": 2, "name": name, "item": url}]}]
    return f'<nav class="crumbs small"><a href="../">カレンダー</a> › {p.esc(name)}</nav>', ld


def pickup(b: Book, docs: Path) -> dict | None:
    """「来週の注目決算」の画像（scraper/weekly_image.py が日曜に作る）。載せた会社の日付があとで変わったら、古い日付を見せないように出さない。"""
    path = docs / "data" / "pickup.json"
    if not path.exists():
        return None
    x = json.loads(path.read_text(encoding="utf-8"))
    now = {(e["company"], p.place(e).isoformat()) for e in b.events}
    return x if all((c, d) in now for c, d in x["picks"]) else None


def pickup_html(b: Book, x: dict) -> str:
    who = "、".join(f"{p.md(date.fromisoformat(d))} {b.comp[c]['name'].split('（')[0]}" for c, d in x["picks"])
    return f"""
      <section class="panel" aria-labelledby="pk-h"><div class="panel-head"><h2 id="pk-h">{p.esc(x["title"])}</h2></div>
        <div class="next-body"><img src="../img/pickup/square.png?v={x["v"]}" width="1080" height="1080" alt="{p.esc(x["title"])}。{p.esc(who)}" style="display:block;width:100%;max-width:560px;height:auto;margin:0 auto;border:1px solid var(--line)"></div></section>"""


def week(b: Book, start: date, word: str, file: str, image: str | None, pick: dict | None = None) -> str:
    end = start + timedelta(days=6)
    evs = [e for e in b.events if start <= p.place(e) <= end and not undated(e)]
    span = f"{p.md(start)}〜{p.md(end)}"
    fam = [b.name(e) for e in b.famous(evs, 5)] or [b.name(e) for e in evs[:5]]
    days: dict[date, int] = {}
    for e in evs:
        days[p.place(e)] = days.get(p.place(e), 0) + 1
    if evs:
        top = max(days, key=lambda d: days[d])
        lead = f"{word}（{span}）に決算を発表するのは、{'、'.join(fam)}{'など' if len(evs) > len(fam) else 'の'}{len(evs)}社です。"
        if len(days) > 1 and days[top] > 1:
            lead += f"いちばん多い日は{p.jp_date(top).split('年')[1]}の{days[top]}社です。"
    else:
        lead = f"{word}（{span}）に決算を発表する会社は、掲載している{len(b.comp)}社の中にはありません。"
        nxt = next((e for e in b.events if p.place(e) > end and not undated(e)), None)
        if nxt:
            lead += f"次は{p.jp_date(p.place(nxt))}の{b.name(nxt)}です。"
    body = by_day(b, evs) or '<p class="next-body muted">この週の決算発表の予定はありません。</p>'
    this = [x for x in b.plans if x.get("day") and x["day"] <= end.isoformat() and x["until"] >= start.isoformat()]
    more = f"""
      <section class="panel" aria-labelledby="pl-h"><div class="panel-head"><h2 id="pl-h">{word}の、決算以外の予定（新薬の承認・治験、打ち上げなど）</h2></div>
        <div class="wk-body">{p.plan_rows(this, {k: c["name"] for k, c in b.comp.items()}, "../")}</div></section>""" if this else ""
    url = f"{p.SITE}kessan/{'' if file == 'index.html' else file}"
    crumb, ld = crumbs(f"{word}の決算", url)
    title = f"{word}の決算発表予定（{start.month}/{start.day}〜{end.month}/{end.day}）｜注目の日本株・米国株の一覧｜{p.BRAND}"
    page = f"""    {crumb}
    <h1>{word}の決算発表予定（{span}）</h1>
    <p class="lead">{p.esc(lead)}日付と時刻は日本時間です（{p.esc(b.generated)} 時点）。</p>
    {links(b, "./" if file == "index.html" else file)}
    <div class="company-main">{pickup_html(b, pick) if pick else ""}
      <section class="panel" aria-labelledby="wk-h"><div class="panel-head"><h2 id="wk-h">日ごとの決算一覧</h2><span class="muted small">{len(evs)}社</span></div>
        <div class="wk-body">{body}</div>
        <p class="note">「前回」は前回の1株利益が市場予想を上回ったかどうか、「平均」は過去の決算での値動きの大きさ、「株価」は発表後の値動きです。「予想」の日付は、会社の発表をまだ確かめられていないため、前年の同じ時期や Yahoo Finance の予定日から出した目安です。</p>
      </section>{more}
      {by_industry("week.html", "業種ごとに見る")}
    </div>"""
    return p.page_shell(title, lead + "日本株・米国株・海外株の決算スケジュールを日本時間でまとめ、前回の結果と過去の値動きも載せています。毎晩更新。",
                        url, page, jsonld=ld, image=image, industry="")


def events_on(b: Book, d: date) -> list[dict]:
    return [e for e in b.events if p.place(e) == d and not undated(e)]


def upcoming(b: Book, today: date) -> tuple[str, date]:
    """「明日」のページに出す日と、その呼び方。明日が土日や祝日でも、発表があれば「明日」のまま出す。
    ないときだけ、東京市場が次に開く日を「翌営業日」として出す（2026-12-25 yuhoの決定）。docs/app.js の renderSoon も同じ決まり。"""
    from scraper.picks import next_trading_day   # picks もこのファイルを使うので、ここで読み込む
    tomorrow, opens = today + timedelta(days=1), next_trading_day(today)
    if tomorrow == opens or events_on(b, tomorrow):
        return "明日", tomorrow
    return "翌営業日", opens


def slot(b: Book, today: date, file: str) -> tuple[str, date]:
    return ("今日", today) if file == "today.html" else upcoming(b, today)


def off_days(b: Book, today: date, d: date) -> list[dict]:
    """明日は発表がなくても、翌営業日までの休みの日にある発表（連休の2日目など）。"""
    return [e for e in b.events if today < p.place(e) < d and not undated(e)]


def day_switch(b: Book, today: date, word: str) -> str:
    """「今日」「明日」のページの上の切り替え。日付と社数を書き、開く前に多い少ないが分かるようにする。"""
    out = []
    for file in ("today.html", "tomorrow.html"):
        w, day_ = slot(b, today, file)
        n = len(events_on(b, day_))
        cur = ' aria-current="page"' if w == word else ""
        out.append(f'<a href="{file}"{cur}><b>{w}</b><span>{p.md(day_)}（{p.DOW[day_.weekday()]}）</span><span>{f"{n}社" if n else "発表なし"}{f"・休みの日に{k}社" if (k := len(off_days(b, today, day_))) else ""}</span></a>')
    return f'<nav class="day-switch" aria-label="今日と明日の切り替え">{"".join(out)}</nav>'


def day_row(b: Book, e: dict, rest: bool = False) -> str:
    """「今日」「明日」の一覧の1社。左に時刻、右に結果か前回の成績。"""
    c, r = b.comp[e["company"]], b.result(e)
    t = (e.get("jst") or "")[11:16]
    when = f'<b>{int(t[:2])}{t[2:]}</b>{"<small>例年</small>" if e.get("jst_guess") else ""}' if t else "<small>時刻<br>未確認</small>"
    if e["status"] == "done":
        mark = p.result_badge(r) if r else p.badge(e)
        sub = f'発表後の株価 {p.pct(r["change"])}' if r and "change" in r else ""
    else:
        mark = p.badge(e)
        prev = next((x for x in reversed(b.by_c.get(c["id"], [])) if x["date"] < e["date"]), None)
        a = b.avg(c["id"])
        sub = "・".join(x for x in (f"前回は{p.VERDICT[prev['eps']][0]}" if prev and prev.get("eps") else "", f"値動きは平均±{a * 100:.1f}%" if a else "") if x)
    src = ""
    if m := b.matome.get(f"{e['company']}|{e['date']}"):   # 当日のまとめがあれば、前回の成績より先に見せる
        sub = matome.sentence(m) + (f" {m['comment']}" if m.get("comment") else "")
        src = matome.source_link(m)
        mark = mark if e["status"] == "done" else '<span class="badge b-done">発表済み</span>'
    return (f'<li{" class=" + chr(34) + "rest" + chr(34) if rest else ""}><span class="dr-time">{when}</span>'
            f'<span class="dr-main"><a href="../c/{p.esc(c["id"])}.html">{p.esc(c["name"])}</a>'
            f'<span class="muted small">{p.esc(c["id"])}・{p.MARKET_SHORT.get(c["market"], "")}・{p.esc(c["category"])}</span>'
            + (f'<span class="small">{p.esc(sub)}</span>' if sub else "") + f"{src}</span>{mark}</li>")


def day_groups(b: Book, evs: list[dict]) -> str:
    """会社が多い日の一覧。業種ごとに分け、はじめは主な会社だけを見せる。上の欄で選ぶと、その業種の全社だけになる。
    複数の業種に載る会社はどちらにも出す（業種を選んだときの社数と合わせるため）。"""
    of: dict[str, list[dict]] = {}
    for e in evs:
        c = b.comp[e["company"]]
        for i in {c.get("industry", "chip"), *(c.get("also") or {})}:
            of.setdefault(i, []).append(e)
    opts, out = [], []
    for i, nav in p.INDUSTRY_NAV.items():
        if not (xs := of.get(i)):
            continue
        opts.append(f'<option value="{i}">{nav["name"]}（{len(xs)}社）</option>')
        best = sorted(xs, key=lambda e: (b.rank.get(e["company"], len(FAMOUS)), e["status"] == "estimated"))[:GROUP_TOP if len(xs) > GROUP_TOP + 1 else len(xs)]
        rows = "".join(day_row(b, e, rest=e not in best) for e in xs)   # 時刻の順のまま、主な会社のほかを畳んでおく
        rest = len(xs) - len(best)
        more = f'<button type="button" class="day-more" data-day-more>ほか{rest}社を見る</button>' if rest else ""
        out.append(f"""
      <section class="panel" data-day-ind="{i}"><div class="panel-head"><h2 class="day-ind"><img src="../img/icon/{i}.webp" alt="" width="24" height="24">{nav["name"]}</h2><span class="muted small">{len(xs)}社</span></div>
        <ul class="day-list{" folded" if rest else ""}">{rows}</ul>{more}</section>""")
    return (f'<div class="day-filter"><label for="day-ind">業種</label><select id="day-ind" data-day-filter><option value="">すべての業種（{len(evs)}社）</option>{"".join(opts)}</select>'
            f'<p data-day-none role="status" hidden></p></div>{"".join(out)}')


def day_title(today: date, d: date, word: str) -> str:
    if word == "翌営業日":
        return f"翌営業日の決算発表（{d.month}月{d.day}日・{p.DOW[d.weekday()]}）｜明日{p.md(today + timedelta(days=1))}は東京市場が休み｜{p.BRAND}"
    return f"{word}の決算発表（{d.month}月{d.day}日・{p.DOW[d.weekday()]}）｜日本株・米国株の一覧と時刻｜{p.BRAND}"


def day_lead(b: Book, today: date, d: date, word: str) -> str:
    """見出しの下の答え。日付が「予想」の会社は、発表があると言い切らずに分けて書く。"""
    evs = events_on(b, d)
    sure, guess = [e for e in evs if e["status"] != "estimated"], [e for e in evs if e["status"] == "estimated"]

    def who(xs: list[dict]) -> str:
        fam = b.famous(xs, 5)
        names = [b.name(e) for e in (fam + [e for e in xs if e not in fam])[:5]]
        return f"{'、'.join(names)}{'など' if len(xs) > len(names) else 'の'}{len(xs)}社"

    on = f"{word}（{p.md(d)}・{p.DOW[d.weekday()]}）"
    if off := off_days(b, today, d):
        tail = f"その前の休みの日にも、{who(off)}の発表が{'予想されています' if all(e['status'] == 'estimated' for e in off) else 'あります'}。"
    else:
        tail = ""
    if sure:
        return f"{on}に決算発表があるのは、{who(sure)}です。" + (f"ほかに、日付が予想の会社が{len(guess)}社あります。" if guess else "") + tail
    if guess:
        return f"{on}に決算発表の日付が確定している会社はありません。この日ごろと予想しているのは、{who(guess)}です。" + tail
    lead = f"{on}に決算を発表する会社は、掲載している{len(b.comp)}社の中にはありません。"
    after = [e for e in b.events if p.place(e) > d and not undated(e)]
    if after:
        nxt = p.place(after[0])
        lead += f"次の決算発表は{p.md(nxt)}（{p.DOW[nxt.weekday()]}）の{who([e for e in after if p.place(e) == nxt])}です。"
    return lead + tail


def day_body(b: Book, today: date, file: str) -> str:
    """1日分の見出しと一覧。決算がない日は、次に決算がある日の一覧を見せる。"""
    word, d = slot(b, today, file)
    evs, off = events_on(b, d), off_days(b, today, d)
    ahead: dict[date, list[dict]] = {}
    for e in b.events:
        if p.place(e) > d and not undated(e) and (p.place(e) in ahead or len(ahead) < 5):
            ahead.setdefault(p.place(e), []).append(e)
    shown = d if evs else next(iter(ahead), None)
    items = evs or ahead.get(shown, [])
    out = []
    if items:
        head = f"{word}{'に' if word == '翌営業日' else ''}決算を発表する会社" if evs else f"次の決算発表（{p.md(shown)}・{p.DOW[shown.weekday()]}）"
        note = """<p class="note">「未確認」は、発表の時刻を確かめられていない会社です。「例年」の時刻は、いつもの発表時刻から出した目安です。「前回」は前回の1株利益が市場予想を上回ったかどうか、「平均」は過去の決算での値動きの大きさです。「予想」の日付は、前年の同じ時期や Yahoo Finance の予定日から出した目安です。</p>"""
        if len(items) >= GROUP_FROM:
            out.append(f"""
      <h2 class="day-h">{head}<span class="muted small">{len(items)}社</span></h2>
      {day_groups(b, items)}
      {note}""")
        else:
            out.append(f"""
      <section class="panel"><div class="panel-head"><h2>{head}</h2><span class="muted small">{len(items)}社</span></div>
        <ul class="day-list">{"".join(day_row(b, e) for e in items)}</ul>
        {note}</section>""")
    if off:
        days = "".join(f'<h3 class="wk-day">{p.md(x)}（{p.DOW[x.weekday()]}）</h3><ul class="day-list">{"".join(day_row(b, e) for e in off if p.place(e) == x)}</ul>'
                       for x in sorted({p.place(e) for e in off}))
        out.append(f"""
      <section class="panel"><div class="panel-head"><h2>その前の、休みの日に発表する会社</h2><span class="muted small">{len(off)}社</span></div>{days}</section>""")
    first = d if d == today else today + timedelta(days=1)   # 翌営業日のページには、休みのあいだの予定も入れる
    if this := [x for x in b.plans if x.get("day") and first.isoformat() <= x["day"] <= d.isoformat()]:
        out.append(f"""
      <section class="panel"><div class="panel-head"><h2>{word}{"まで" if first < d else ""}の、決算以外の予定</h2></div>
        <div class="wk-body">{p.plan_rows(this, {k: c["name"] for k, c in b.comp.items()}, "../")}</div></section>""")
    rows = []
    for x, xs in ahead.items():
        if x == shown:
            continue
        when, names = f"{p.md(x)}（{p.DOW[x.weekday()]}）", [b.name(e) for e in b.famous(xs, 3)] or [b.name(e) for e in xs[:3]]
        link = f'<a href="{file_of((x.year, x.month))}#d{x.isoformat()}">{when}</a>' if (x.year, x.month) in b.months else when
        rows.append(f'<li>{link}<span class="muted small">{p.esc("、".join(names))}{" ほか" if len(xs) > len(names) else ""}</span><span class="wk-extra">{len(xs)}社</span></li>')
    if rows:
        out.append(f"""
      <section class="panel"><div class="panel-head"><h2>そのあとの決算発表</h2></div><ul class="peer-list wk-list">{"".join(rows)}</ul></section>""")
    return f"""{day_switch(b, today, word)}
    <h1>{word}の決算発表（{p.md(d)}・{p.DOW[d.weekday()]}）</h1>
    <p class="lead">{p.esc(day_lead(b, today, d, word))}日付と時刻は日本時間です（{p.esc(b.generated)} 時点）。</p>
    <div class="company-main">{"".join(out)}
    </div>"""


# 開いた時点の日本時間の日付に合う中身へ入れ替える。開いたままのスマホのタブが翌日に戻ってきたときも同じ
DAY_SCRIPT = """<script>
(() => {
  const box = document.getElementById("day-box");
  // 業種ごとの表示。選んだ業種は、今日と明日を行き来しても残す（このタブの中だけ）
  const KEY = "day-industry";
  const keep = (v) => { try { v ? sessionStorage.setItem(KEY, v) : sessionStorage.removeItem(KEY); } catch { /* 保存できなくても使える */ } };
  const kept = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "null"); } catch { return null; } };
  const open = (b, on) => { b.previousElementSibling.classList.toggle("folded", !on); b.hidden = on; };
  const pick = (id) => {
    for (const s of box.querySelectorAll("[data-day-ind]")) {
      s.hidden = Boolean(id) && s.dataset.dayInd !== id;
      const b = s.querySelector("[data-day-more]");
      if (b) open(b, Boolean(id));
    }
  };
  const restore = () => {
    const select = box.querySelector("[data-day-filter]"), was = kept();
    if (!select || !was) return;
    const has = [...select.options].some((o) => o.value === was.id);
    select.value = has ? was.id : "";
    pick(select.value);
    const none = box.querySelector("[data-day-none]");
    none.hidden = has;
    none.textContent = has ? "" : `${was.name}の決算発表はないため、すべての業種を出しています。`;
  };
  const show = () => {
    const now = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
    if (now <= box.dataset.on) return;
    const t = document.querySelector(`template[data-on="${now}"]`) || document.querySelector('template[data-on="late"]');
    box.replaceChildren(t.content.cloneNode(true));
    box.dataset.on = now;
    document.title = t.dataset.title;
    restore();
  };
  box.addEventListener("change", (e) => {
    if (!e.target.matches("[data-day-filter]")) return;
    const o = e.target.selectedOptions[0];
    keep(o.value && JSON.stringify({ id: o.value, name: o.text.split("（")[0] }));
    box.querySelector("[data-day-none]").hidden = true;
    pick(o.value);
    const bar = e.target.closest(".day-filter");
    if (bar.getBoundingClientRect().top <= 1) bar.previousElementSibling.scrollIntoView();   // 下のほうで選び直したら、一覧の始まりへ戻す
  });
  box.addEventListener("click", (e) => {
    const b = e.target.closest("[data-day-more]");
    if (!b) return;
    open(b, true);
    b.previousElementSibling.querySelector(".rest a").focus({ preventScroll: true });
  });
  restore();
  show();
  document.addEventListener("visibilitychange", show);
  window.addEventListener("pageshow", show);
})();
</script>"""


def day(b: Book, file: str, image: str | None) -> str:
    """「今日の決算」「明日（翌営業日）の決算」のページ。作った日の分のほかに翌日からの分も <template> で持ち、
    日付が変わった直後や更新が遅れた日にも、違う日の一覧を「今日」と見せない。"""
    word, d = slot(b, b.today, file)
    name = "今日" if file == "today.html" else "明日・翌営業日"   # 日付が変わっても入れ替わらない所に書く呼び方
    spare = "".join(f'\n    <template data-on="{(on := b.today + timedelta(days=i)).isoformat()}" data-title="{p.esc(day_title(on, *slot(b, on, file)[::-1]))}">'
                    f'{day_body(b, on, file)}</template>' for i in range(1, SPARE_DAYS + 1))
    url = f"{p.SITE}kessan/{file}"
    crumb, ld = crumbs(f"{name}の決算", url)
    page = f"""    {crumb}
    <div id="day-box" data-on="{b.today.isoformat()}">{day_body(b, b.today, file)}</div>{spare}
    <template data-on="late" data-title="{name}の決算発表｜{p.BRAND}"><h1>{name}の決算発表</h1>
    <p class="lead">ページの更新が遅れているため、{name}の一覧を出せません。<a href="../">カレンダー</a>か、下の月ごとのページで日付を確かめてください。</p></template>
    {DAY_SCRIPT}
    {links(b, file)}
    <div class="company-main">
      {by_industry("week.html", "業種ごとに今週の決算を見る")}
    </div>"""
    return p.page_shell(day_title(b.today, d, word), day_lead(b, b.today, d, word) + "日本株・米国株・海外株の決算発表を日本時間でまとめ、前回の結果と過去の値動きも載せています。毎日更新。",
                        url, page, jsonld=ld, image=image, industry="")


def grid(ym: tuple[int, int], counts: dict[date, int]) -> str:
    """日ごとの社数の小さなカレンダー。押すとその日の一覧へ移る。"""
    first, n = date(ym[0], ym[1], 1), monthrange(*ym)[1]
    cells = ["<td></td>"] * first.weekday()
    for i in range(n):
        d = first + timedelta(days=i)
        k = counts.get(d, 0)
        cells.append(f'<td><a href="#d{d.isoformat()}"><span>{d.day}</span><b>{k}社</b></a></td>' if k else f"<td><span>{d.day}</span></td>")
    cells += ["<td></td>"] * (-len(cells) % 7)
    rows = "".join(f"<tr>{''.join(cells[i:i + 7])}</tr>" for i in range(0, len(cells), 7))
    return f'<table class="ks-grid"><thead><tr>{"".join(f"<th>{x}</th>" for x in p.DOW)}</tr></thead><tbody>{rows}</tbody></table>'


def month(b: Book, ym: tuple[int, int], image: str | None) -> str:
    y, m = ym
    every = [e for e in b.events if (p.place(e).year, p.place(e).month) == ym]
    evs, loose = [e for e in every if not undated(e)], [e for e in every if undated(e)]
    over = ym < (b.today.year, b.today.month)
    counts: dict[date, int] = {}
    for e in evs:
        counts[p.place(e)] = counts.get(p.place(e), 0) + 1
    fam = [b.name(e) for e in b.famous(evs, 5)] or [b.name(e) for e in evs[:5]]
    who = "、".join(fam)
    moved = sorted(((e, r) for e in evs if (r := b.result(e)) and "change" in r), key=lambda x: -x[1]["change"])
    judged = [r for e in evs if (r := b.result(e)) and r.get("eps")]
    top = max(counts, key=lambda d: counts[d]) if counts else None
    peak = f"いちばん多い日は{p.jp_date(top).split('年')[1]}の{counts[top]}社です。" if top and counts[top] > 1 else ""
    if over:
        lead = f"{y}年{m}月は、掲載している{len(b.comp)}社のうち、{who}など{len(evs)}社が決算を発表しました。"
        if judged:
            lead += f"市場予想と比べられる{len(judged)}社のうち、1株利益が予想を上回ったのは{sum(r['eps'] == 'beat' for r in judged)}社です。"
        title = f"{y}年{m}月の決算発表一覧と株価の反応｜日本株・米国株{len(evs)}社の結果｜{p.BRAND}"
        h1 = f"{y}年{m}月の決算発表一覧と株価の反応"
    else:
        sure = sum(e["status"] == "confirmed" for e in evs)
        guess = sum(e["status"] == "estimated" for e in evs)
        done = len(evs) - sure - guess
        parts = [f"{n}{k}社" for n, k in (("発表済み", done), ("日付が確定", sure), ("予想", guess)) if k]
        lead = f"{y}年{m}月は、掲載している{len(b.comp)}社のうち、{who}など{len(evs)}社の決算発表を予定しています（{'、'.join(parts)}）。{peak}"
        title = f"{y}年{m}月の決算発表予定一覧｜日本株・米国株{len(evs)}社の日程（日本時間）｜{p.BRAND}"
        h1 = f"{y}年{m}月の決算発表予定一覧"

    sections = []
    if picks := b.famous(evs, 15):
        sections.append(f"""
      <section class="panel" aria-labelledby="fa-h"><div class="panel-head"><h2 id="fa-h">{m}月に決算を発表{"した" if over else "する"}主な会社</h2></div>
        <ul class="peer-list wk-list">{"".join(b.item(e).replace("<li>", f'<li><span class="ks-date">{p.md(p.place(e))}（{p.DOW[p.place(e).weekday()]}）</span>', 1) for e in picks)}</ul></section>""")
    if moved and (over or len(moved) >= 10):
        def rows(xs: list) -> str:
            return "".join(f'<li><a href="../c/{p.esc(e["company"])}.html">{p.esc(b.name(e))}</a><span>{p.pct(r["change"])}</span></li>' for e, r in xs)
        ups, downs = [x for x in moved if x[1]["change"] > 0][:5], [x for x in reversed(moved) if x[1]["change"] < 0][:5]
        sections.append(f"""
      <section class="panel" aria-labelledby="mv-h"><div class="panel-head"><h2 id="mv-h">決算のあと大きく動いた会社</h2></div>
        <div class="ks-two"><div><h3 class="wk-day">上がった会社</h3><ul class="peer-list">{rows(ups)}</ul></div><div><h3 class="wk-day">下がった会社</h3><ul class="peer-list">{rows(downs)}</ul></div></div></section>""")
    if not over:
        wild = sorted(((b.avg(e["company"], 4), e) for e in evs if e["status"] != "done" and b.avg(e["company"], 4)), key=lambda x: -x[0])[:10]
        if len(wild) >= 5:
            lis = "".join(f'<li><a href="../c/{p.esc(e["company"])}.html">{p.esc(b.name(e))}</a><span>{p.md(p.place(e))}</span><span>平均±{a * 100:.1f}%</span></li>' for a, e in wild)
            sections.append(f"""
      <section class="panel" aria-labelledby="wi-h"><div class="panel-head"><h2 id="wi-h">これから発表する会社のうち、決算で株価が動きやすい会社</h2></div>
        <ul class="peer-list">{lis}</ul><p class="note">過去4回以上の決算について、発表直前の終値から発表後最初の終値までの値動きの大きさ（上げ下げの向きは見ない）を平均したものです。</p></section>""")
    sections.append(f"""
      <section class="panel" aria-labelledby="day-h"><div class="panel-head"><h2 id="day-h">日ごとの決算一覧</h2><span class="muted small">{len(evs)}社</span></div>
        <div class="wk-body">{by_day(b, evs)}</div>
        <p class="note">「好決算」は1株利益が市場予想を上回った決算です。「予想」の日付は、会社の発表をまだ確かめられていないため、前年の同じ時期や Yahoo Finance の予定日から出した目安で、会社が発表すると置き換わります。株価と市場予想は Yahoo Finance のデータによります。投資の助言ではありません。</p></section>""")
    if loose:
        sections.append(f"""
      <section class="panel" aria-labelledby="lo-h"><div class="panel-head"><h2 id="lo-h">時期だけ発表している会社</h2></div>
        <ul class="peer-list wk-list">{"".join(b.item(e) for e in loose)}</ul></section>""")

    url = f"{p.SITE}kessan/{file_of(ym)}"
    crumb, ld = crumbs(f"{y}年{m}月の決算", url)
    page = f"""    {crumb}
    <h1>{h1}</h1>
    <p class="lead">{p.esc(lead)}日付は日本時間です（{p.esc(b.generated)} 時点）。</p>
    {links(b, file_of(ym))}
    <div class="company-main">
      <section class="panel" aria-labelledby="gr-h"><div class="panel-head"><h2 id="gr-h">{m}月の日ごとの社数</h2><span class="muted small">日付を押すと一覧へ</span></div>{grid(ym, counts)}</section>{"".join(sections)}
    </div>"""
    return p.page_shell(title, lead + ("" if over else "日本株・米国株・海外株の日程を日本時間でまとめています。毎晩更新。"), url, page, jsonld=ld, image=image, industry="")


def build(data: dict, results: dict, today: date, generated: str, out: Path, docs: Path, plans: list[dict] = ()) -> list[str]:
    """ページを書き出し、docs から見た URL（サイトマップ用）を返す。"""
    b = Book(data, results, today, generated, plans)
    b.matome = matome.load(docs / "data" / "matome")
    folder = docs / "kessan"
    folder.mkdir(parents=True, exist_ok=True)
    ws = p.week_start(today)

    def card(name: str, title: str, label: str, evs: list[dict]) -> str | None:
        who = [b.name(e) for e in b.famous(evs, 4)] or [b.name(e) for e in evs[:4]]
        lines = [f"{len(evs)}社が発表", "・".join(who) + (" ほか" if len(evs) > len(who) else "")] if evs else ["発表の予定はありません"]
        return p.share_image(out, name, {"top": "日本株・米国株・海外株", "title": title, "label": label, "badge": "", "lines": lines, "brand": p.BRAND})

    made, pick = {}, pickup(b, docs)
    for file in ("today.html", "tomorrow.html"):
        word, d = slot(b, today, file)
        evs = events_on(b, d)
        made[file] = day(b, file, card(f"all-{file[:-5]}", f"{word}の決算発表", f"{p.md(d)}（{p.DOW[d.weekday()]}）", evs))
    for word, file, start in (("今週", "index.html", ws), ("来週", "next-week.html", ws + timedelta(days=7))):
        end = start + timedelta(days=6)
        evs = [e for e in b.events if start <= p.place(e) <= end and not undated(e)]
        here = pick if pick and pick["start"] <= start.isoformat() <= pick["end"] else None   # 日曜は来週、月曜からは今週のページに出る
        image = card(f"all-{'next-' if word == '来週' else ''}week", f"{word}の決算発表", f"{p.md(start)}〜{p.md(end)}", evs)
        made[file] = week(b, start, word, file, f"{p.SITE}img/pickup/share.png?v={here['v']}" if here else image, here)
    for ym in b.months:
        evs = [e for e in b.events if (p.place(e).year, p.place(e).month) == ym and not undated(e)]
        made[file_of(ym)] = month(b, ym, card(f"{ym[0]}-{ym[1]:02d}-month", f"{ym[1]}月の決算発表", f"{ym[0]}年{ym[1]}月", evs))
    for name, text in made.items():
        (folder / name).write_text(text, encoding="utf-8")
    for old in folder.glob("*.html"):   # 予定が減って作らなくなった先の月
        if old.name not in made:
            old.unlink()
    return ["kessan/" + ("" if n == "index.html" else n) for n in made]
