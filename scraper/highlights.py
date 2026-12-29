"""注目の予定（全業種の決算以外の予定を、週ごとに1ページにまとめる）。

材料は milestones.json（各業種の予定）・monthly.json（毎月の売上の発表日）・attention.json（会社の注目度）。
新しい予定を手で選ばず、次の決まりで大きさを決める:
  大きく出す … 市場全体が動く予定（MACRO）、いちばん関わる会社の注目度が BIG 以上の、その会社が主役の予定（OWN）、毎月の売上（TSMC など）
  ふつう     … 会社が主役の予定で MID 以上、国の統計や政策
  たたむ     … 残り

docs/events.html は scraper/pages.py が毎日作り直す。絞り込みは docs/highlights.js、見た目は docs/style.css の「注目の予定」。
使い方: python -m scraper.highlights   # monthly.json の点検と、次の発表日を足す会社の一覧
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from scraper import milestones as ms
from scraper import pages as pg

ROOT = Path(__file__).resolve().parent.parent
FILE = "events.html"
WEEKS = 9
BIG, MID = 70, 55
TOP_EARNINGS = 70
MACRO = ("日銀の金融政策決定会合", "FOMC", "米国の雇用統計", "米国の消費者物価指数", "CES 20", "「GTC」", "東京オートサロン")
OWN = ("release", "launch", "review", "approval", "data", "deal", "merger", "plan", "step", "filing", "output", "monthly")
FAMOUS_BONUS = 12   # TSMC のように、有名でも値動きが小さくて注目度が低めに出る会社を補う
GROUPS = [   # 絞り込みのボタン: (id, 名前, 種類)
    ("sales", "月の売上", ("monthly",)),
    ("economy", "金利・経済", ("stats", "central")),
    ("release", "発売・公開", ("release",)),
    ("bio", "薬", ("review", "approval", "data", "filing", "panel")),
    ("space", "ロケット", ("launch", "landing")),
    ("event", "催し・学会", ("event", "meeting")),
    ("rule", "政策・買収など", ()),   # 残り全部
]


def group_of(x: dict) -> str:
    return next((g for g, _, kinds in GROUPS if x["kind"] in kinds), "rule")


def monthly(path: Path = ROOT / "monthly.json") -> tuple[list[dict], dict[str, str]]:
    """monthly.json を milestones.json と同じ形にする。2つ目は、もとからある予定（題名の頭）→ 会社。"""
    out, already = [], {}
    for i in json.loads(path.read_text(encoding="utf-8"))["items"]:
        if head := i.get("from_milestones"):
            already[head] = i["point"]
            continue
        base = {"companies": [i["company"]], "industry": "chip" if i["company"] == "TSM" else "retail", "kind": "monthly",
                "note": i["point"], "source_name": i["source_name"], "source": i["source"], "checked": i["checked"], "tz": i.get("tz", "Asia/Tokyo")}
        for month, d in i.get("dates", {}).items():
            out.append(dict(base, id=f"m-{i['company']}-{month}", title=f"{i['what']}（{int(month[5:])}月分）", date=d, time="13:30" if i["company"] == "TSM" else "15:30"))
        for month, (text, a, b) in i.get("about", {}).items():
            out.append({**base, "id": f"m-{i['company']}-{month}", "title": f"{i['what']}（{int(month[5:])}月分）", "approx": text, "from": a, "to": b})
    return out, already


def problems(ids: set[str], path: Path = ROOT / "monthly.json") -> list[str]:
    """monthly.json の書き方の点検。"""
    out = []
    for i in json.loads(path.read_text(encoding="utf-8"))["items"]:
        k = i.get("company", "?")
        if k not in ids:
            out.append(f"{k}: companies.json に無い会社")
        if not i.get("what") or not i.get("point"):
            out.append(f"{k}: what と point が要ります")
        if i.get("from_milestones"):
            continue
        if not re.match(r"https?://", i.get("source", "")) or not i.get("source_name") or not i.get("checked"):
            out.append(f"{k}: 出典の名前とURL、checked が要ります")
        for month, d in [*i.get("dates", {}).items(), *((m, a[1]) for m, a in i.get("about", {}).items())]:
            if not 0 <= (date.fromisoformat(d) - date.fromisoformat(month + "-01")).days <= 62:
                out.append(f"{k}: {month}月分の発表日 {d} が離れすぎています")
    return out


def todo(today: date, path: Path = ROOT / "monthly.json") -> list[str]:
    """次の発表日が入っていない会社（毎月足す）。"""
    out = []
    for i in json.loads(path.read_text(encoding="utf-8"))["items"]:
        days = [*i.get("dates", {}).values(), *(a[2] for a in i.get("about", {}).values())]
        if not i.get("from_milestones") and max(days, default="") < today.isoformat():
            out.append(f"月の売上の次の発表日を足す（monthly.json）: {i['company']} {i['source_name']} {i['source']}")
    return out


def collect(plans: list[dict], today: date) -> list[dict]:
    extra, already = monthly()
    items = sorted([*plans, *ms.prepare(extra, today)], key=lambda x: (x["start"], x["end"], x["id"]))
    att = json.loads((ROOT / "attention.json").read_text(encoding="utf-8"))["companies"]
    famous = set(json.loads((ROOT / "docs/data/famous.json").read_text(encoding="utf-8")))
    out, seen = [], {}
    for x in items:
        if x["state"] == "done" or x["end"] < today.isoformat():
            continue
        for head, point in already.items():
            if x["title"].startswith(head):
                x = dict(x, kind="monthly", kind_name="月の売上", note=point)
        lead = x["companies"][0] if x["companies"] else ""
        score = att.get(lead, {}).get("score", 0) + (FAMOUS_BONUS if lead in famous else 0)
        macro = any(m in x["title"] for m in MACRO)
        if macro or (x["kind"] in OWN and (score >= BIG or x["kind"] == "monthly" and score >= 65 and x.get("day"))):
            size = "big"
        elif x["kind"] in OWN and score >= MID or x["kind"] in ("stats", "central", "policy", "event") and x.get("day"):
            size = "mid"
        else:
            size = "small"
        x = dict(x, size=size, score=score + (50 if macro else 0), group=group_of(x))
        # 同じ催しや統計が、業種ごとに別々に書いてあることがある（雇用統計は銀行とサービス）。1つにまとめる
        key = (x["start"], x["title"].replace(" ", "")[:6])
        if x.get("day") and key in seen:
            y = seen[key]
            y["companies"] = list(dict.fromkeys(y["companies"] + x["companies"]))
            y["size"] = min(y["size"], x["size"], key=("big", "mid", "small").index)
            continue
        seen[key] = x
        out.append(x)
    return out


def page(data: dict, plans: list[dict], today: date) -> str:
    att = json.loads((ROOT / "attention.json").read_text(encoding="utf-8"))["companies"]
    names = {c["id"]: c["name"].split("（")[0] for c in data["companies"]}
    ind_name = {i["id"]: i["name"] for i in data["industries"]}
    famous = set(json.loads((ROOT / "docs/data/famous.json").read_text(encoding="utf-8")))
    items = collect(plans, today)
    monday = today - timedelta(days=today.weekday())
    esc, md = pg.esc, pg.md

    def dow(d: date) -> str:
        return f"{d.month}/{d.day}（{pg.DOW[d.weekday()]}）"

    def when(x: dict) -> str:
        if not x.get("day"):
            return x["approx"]
        a, b = date.fromisoformat(x["day"]), date.fromisoformat(x["until"])
        return dow(a) if a == b else f"{dow(a)}〜{b.month}/{b.day}"

    def left(x: dict) -> str:
        if not x.get("day"):
            return "目安"
        n = (date.fromisoformat(x["day"]) - today).days
        return "今日" if n == 0 else "明日" if n == 1 else f"あと{n}日" if n > 0 else "開催中"

    def who(x: dict, n: int) -> str:
        return "・".join(f'<a href="c/{esc(i)}.html">{esc(names[i])}</a>' for i in x["companies"][:n] if i in names)

    def src(x: dict) -> str:
        return f'<a href="{esc(x["source"])}" target="_blank" rel="noopener">出典（{esc(x["source_name"])}）</a>'

    def big(x: dict) -> str:
        own = x["kind"] in OWN
        lead = who(x, 1) if own and names.get(x["companies"][0], "") not in x["title"] else ""   # 題名に会社名があれば重ねない
        related = "" if own else f'<p class="hl-who">関わる会社：{who(x, 3)}</p>' if x["companies"] else ""
        est = '<span class="badge b-est">目安</span>' if not x.get("day") else f'<span class="hl-left">{left(x)}</span>'
        return (f'<li class="hl-big" data-g="{x["group"]}"><img src="img/icon/{x["industry"]}.webp" alt="" width="56" height="56">'
                f'<div><p class="hl-date"><b>{esc(when(x))}</b>{est}</p>'
                f'<h3>{f"<span>{lead}</span>" if lead else ""}{esc(x["title"])}</h3>'
                f'<p>{esc(x["note"])}</p>{related}<p class="small muted">{esc(x["kind_name"])} ・ {src(x)}</p></div></li>')

    def row(x: dict) -> str:
        lead = who(x, 1) if x["kind"] in OWN else ""
        return (f'<li data-g="{x["group"]}"><p class="hl-day">{esc(when(x))}</p><details><summary>{esc(names[x["companies"][0]] + "の" if x["kind"] == "monthly" else "")}{esc(x["title"])}'
                f'<span class="muted small">{esc(ind_name[x["industry"]])}</span></summary><p class="small">{esc(x["note"])} '
                f'{("会社：" + (lead or who(x, 3)) + "。") if x["companies"] else ""}{src(x)}</p></details></li>')

    def top_earnings(a: date, b: date) -> str:
        es = {}
        for e in data["events"]:
            s = att.get(e["company"], {}).get("score", 0) + (2 * FAMOUS_BONUS if e["company"] in famous else 0)   # 決算は、よく検索される会社を強めに先に出す
            if not e.get("approx") and max(a, today) <= pg.place(e) <= b and s >= TOP_EARNINGS:
                es[e["company"]] = (pg.place(e), -s, e)
        if not es:
            return ""
        pick = sorted(sorted(es.values(), key=lambda t: t[1])[:5], key=lambda t: t[:2])
        chips = "".join(f'<li><a href="c/{esc(e["company"])}.html"><b>{md(d)}</b> {esc(names[e["company"]])}</a>'
                        f'{"" if e["status"] == "confirmed" else "<span class=small>予想</span>"}</li>' for d, _, e in pick)
        return f'<div class="hl-earn"><h3>注目度の高い会社の決算</h3><ul>{chips}</ul></div>'

    secs = []
    for w in range(WEEKS):
        a, b = monday + timedelta(weeks=w), monday + timedelta(weeks=w, days=6)
        xs = [x for x in items if x["start"] <= b.isoformat() and x["start"] >= a.isoformat() and (x.get("day") or (date.fromisoformat(x["to"]) - date.fromisoformat(x["from"])).days <= 7)]
        if w == 0:   # 前の週から続いている催しも今週に入れる
            xs += [x for x in items if x.get("day") and x["start"] < a.isoformat() <= x["end"]]
        xs.sort(key=lambda x: (x["start"], -x["score"]))
        bs, rest = [x for x in xs if x["size"] == "big"], [x for x in xs if x["size"] != "big"]
        mids, small = [x for x in rest if x["size"] == "mid"], [x for x in rest if x["size"] == "small"]
        if w > 1:   # 先の週は、大きな予定だけを見せて残りはたたむ
            mids, small = [], rest
        name = "今週" if w == 0 else "来週" if w == 1 else ""
        span = f"{a.month}月{a.day}日〜{b.month}月{b.day}日"
        secs.append(f'''
    <section class="hl-week" aria-labelledby="w{w}">
      <h2 id="w{w}">{f"{name} <span>{span}</span>" if name else span}</h2>
      {f'<ul class="hl-bigs">{"".join(map(big, bs))}</ul>' if bs else ""}{top_earnings(a, b)}
      {f'<ul class="hl-rows">{"".join(map(row, mids))}</ul>' if mids else ""}
      {f'<details class="hl-more"><summary>ほかの予定 {len(small)}件</summary><ul class="hl-rows">{"".join(map(row, small))}</ul></details>' if small else ""}
    </section>''')

    last = monday + timedelta(weeks=WEEKS)
    far = [x for x in items if x["size"] == "big" and x["start"] >= last.isoformat() and x["start"] < (today + timedelta(days=370)).isoformat() and x["kind"] not in ("stats", "monthly")]
    far_html = "".join(row(x) for x in far)
    first = next((x for x in items if x["size"] == "big" and x.get("day") and x["day"] >= today.isoformat()), None)
    soon = f'\n    <p class="hl-next">次の大きな予定は、<b>{esc(when(first))}</b>の「{esc(first["title"].replace("「", "『").replace("」", "』"))}」です。</p>' if first else ""
    chips = '<button type="button" data-f="" aria-pressed="true">すべて</button>' + "".join(f'<button type="button" data-f="{g}" aria-pressed="false">{n}</button>' for g, n, _ in GROUPS)
    body = f"""    <nav class="crumbs small"><a href="./">カレンダー</a> › 注目の予定</nav>
    <h1>注目の予定</h1>
    <p class="lead">決算のほかに株価が動きやすい予定を、全業種からまとめました。注目度の高い会社と、市場全体が動く予定を大きく出しています。日付は日本時間です。</p>{soon}
    <div class="hl-filter" role="group" aria-label="予定の種類">{chips}</div>{"".join(secs)}
    <section class="hl-week" aria-labelledby="far"><h2 id="far">その先の大きな予定</h2><ul class="hl-rows">{far_html}</ul></section>
    <p class="note">「目安」は、会社が日を出していないので、これまでの発表日から見込んだ時期です。予定は変わることがあります。投資の助言ではありません。</p>"""
    title = f"注目の予定｜月の売上・経済指標・新作の発売・ロケットの打ち上げはいつ？｜{pg.BRAND}"
    desc = "決算のほかに株価が動きやすい予定を、全業種から週ごとにまとめています。ユニクロや無印良品、TSMCの月の売上、米国の雇用統計、FOMC、日銀の会合、ゲームの発売、新薬の審査、ロケットの打ち上げなど。"
    return pg.page_shell(title, desc, pg.SITE + FILE, body + f'\n    <script src="highlights.js?v={pg.ASSET_V}" defer></script>', depth="", industry="")


def build(data: dict, plans: list[dict], today: date, docs: Path) -> str:
    (docs / FILE).write_text(page(data, plans, today), encoding="utf-8")
    return FILE


def main() -> int:
    ids = {c["id"] for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    bad = problems(ids)
    print("\n".join(bad or todo(datetime.now(pg.JST).date()) or ["OK"]))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
