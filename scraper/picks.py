"""注目銘柄のページ（docs/picks.html）。今日の注目銘柄と業種、半年・長期の見どころを、全業種からまとめる。

文章は docs/data/picks.json に定期タスクが毎朝書く。次の決算日・決算以外の予定・業種の値動き・大きく動いた会社・
業種ごとのニュースは、すでにあるデータから自動で足すので、picks.json には書かない。
ページは scraper/pages.py の build() からも作るので、日付や予定が変わると1日2回の更新で反映される。

使い方:
    python -m scraper.picks --check   # 形を点検する
    python -m scraper.picks           # 点検してページを作る
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scraper import milestones as ms
from scraper import pages as p

PICKS = p.DOCS / "data" / "picks.json"
MOVERS = p.DOCS / "data" / "movers.json"
ART = p.DOCS / "img" / "art"     # 絵。原稿の art に、拡張子を除いた名前を書く
ICON = p.DOCS / "img" / "icon"   # 業種の印。名前は業種の id
INDUSTRY_ART = {"retail": "market", "chip": "chip", "car": "robotaxi", "robot": "robot", "bio": "lab", "ent": "controller", "space": "satellite", "energy": "grid", "cyber": "cyber", "quantum": "quantum", "bank": "bank"}
KEEP_DAYS = 8       # 今日と、「これまでに取り上げた銘柄」に出す7日分
STALE_CHECK = 14    # 半年・長期の銘柄は、これより長く見直していなければ --check が知らせる
NEWS_HOURS = 48     # 業種ごとのニュースは、これより古いものを出さない
MOVERS_DAYS = 4     # 株価の集計がこれより古ければ出さない
DATED = re.compile(r"\d+年\d+月\d+日")   # 日にちまで決まっている予定（ms.when と jp_date の形）
ADVICE = re.compile(r"買い時|買いどき|おすすめ|オススメ|推奨|狙い目|必ず上が|上がるはず|今が買い|仕込み")


def load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def texts(x: dict) -> str:
    return " ".join(v for v in x.values() if isinstance(v, str))


def problems(data: dict, ids: set[str], industries: set[str], today: date) -> list[str]:
    out = []

    def links(where: str, x: dict) -> None:
        ls = x.get("links", [])
        if not ls or any(not l.get("source") or not re.match(r"https?://", l.get("url", "")) for l in ls):
            out.append(f"{where}: links に媒体名とURLが要ります")
        if m := ADVICE.search(texts(x)):
            out.append(f"{where}: 売り買いを勧める言葉があります（{m.group()}）")
        if not 1 <= len(x.get("title", "")) <= 28:
            out.append(f"{where}: title は28字まで（いま{len(x.get('title', ''))}字）")

    def look(where: str, x: dict) -> None:
        """カードの表に出すもの。長い説明は「くわしく」の中に入るので、ここは短くする。"""
        if (x.get("id") or x.get("why")) and not (ART / f"{x.get('art')}.svg").exists():
            out.append(f"{where}: art は docs/img/art にある名前にしてください（{'・'.join(sorted(f.stem for f in ART.glob('*.svg')))}）")
        if not 10 <= len(x.get("point", "")) <= 45:
            out.append(f"{where}: point は10〜45字（いま{len(x.get('point', ''))}字）")
        if "num" in x and (not 1 <= len(x["num"].get("value", "")) <= 12 or not 1 <= len(x["num"].get("label", "")) <= 28):
            out.append(f"{where}: num は value 12字まで、label 28字まで")

    def company(where: str, x: dict) -> None:
        if bad := [c for c in [x.get("company"), *x.get("related", [])] if c not in ids]:
            out.append(f"{where}: companies.json に無い会社 {bad}")

    try:
        if _t(data["updated_at"]) > datetime.now(timezone.utc) + timedelta(minutes=5):
            out.append("updated_at が未来の時刻です")
    except (KeyError, ValueError):
        out.append("updated_at は 2026-12-24T02:10:00Z の形で書いてください")
    days = data.get("days", [])
    dates = [d.get("date", "") for d in days]
    if not days or dates != sorted(set(dates), reverse=True):
        out.append("days は新しい日が先で、同じ日は1つだけにしてください")
    if dates and dates[0] > today.isoformat():
        out.append("days の先頭が未来の日付です")
    for d in days[:1]:
        if not 2 <= len(d.get("stocks", [])) <= 5:
            out.append("今日の stocks は2〜5社")
        if not 1 <= len(d.get("industries", [])) <= 3:
            out.append("今日の industries は1〜3つ")
        for x in [*d.get("stocks", []), *d.get("industries", [])]:
            look(f"{d['date']} {x.get('company') or x.get('id')}", x)
    for d in days:
        for x in d.get("stocks", []):
            w = f"{d['date']} {x.get('company')}"
            company(w, x)
            links(w, x)
            if not 40 <= len(x.get("body", "")) <= 220 or not x.get("watch"):
                out.append(f"{w}: body は40〜220字（いま{len(x.get('body', ''))}字）、watch も要ります")
            if ("move" in x) != ("when" in x) or not re.fullmatch(r"[+−]\d+(\.\d+)?%", x.get("move", "+1%")):
                out.append(f"{w}: move は「+4.4%」「−3.1%」の形で、when（いつの値か）と一緒に書いてください")
        for x in d.get("industries", []):
            w = f"{d['date']} {x.get('id')}"
            links(w, x)
            if x.get("id") not in industries or not 40 <= len(x.get("body", "")) <= 200:
                out.append(f"{w}: 業種の id と、40〜200字の body が要ります")
    for key, name in (("half", "半年"), ("long", "長期")):
        part = data.get(key, {})
        cos = [x.get("company") for x in part.get("stocks", [])]
        if not 4 <= len(cos) <= 8 or len(cos) != len(set(cos)):
            out.append(f"{name}: 重なりのない4〜8社にしてください")
        try:
            if date.fromisoformat(part["until"]) <= today:
                out.append(f"{name}: until が過ぎています")
            if today - date.fromisoformat(part["checked"]) > timedelta(days=STALE_CHECK):
                out.append(f"{name}: {STALE_CHECK}日以上見直していません（checked）")
        except (KeyError, ValueError):
            out.append(f"{name}: until と checked は 2027-06-30 の形で書いてください")
        for x in part.get("stocks", []):
            w = f"{name} {x.get('company')}"
            company(w, x)
            links(w, x)
            look(w, x)
            if not 5 <= len(x.get("worry", "")) <= 25:
                out.append(f"{w}: worry（心配な点を一言で）は5〜25字")
            if any(not 30 <= len(x.get(k, "")) <= 200 for k in ("why", "risk")):
                out.append(f"{w}: why と risk は30〜200字")
    return out


def md(d: date) -> str:
    return f"{d.month}月{d.day}日"


class Page:
    def __init__(self, picks: dict, data: dict, today: date, plans: list[dict], movers: dict, news: dict[str, dict], now: datetime):
        self.picks, self.today, self.plans, self.now, self.news = picks, today, plans, now, news
        self.comp = {c["id"]: c for c in data["companies"]}
        by_c: dict[str, list[dict]] = {}
        for e in data["events"]:
            by_c.setdefault(e["company"], []).append(e)
        self.next = {i: p.next_event(by_c.get(i, []), today) for i in self.comp}
        fresh = movers and now - _t(movers["generated_at"]) <= timedelta(days=MOVERS_DAYS)
        self.rows = {r["id"]: r for r in movers["industries"]} if fresh else {}
        self.stocks = movers.get("stocks", {}) if fresh else {}

    def name(self, i: str) -> str:
        return self.comp[i]["name"].split("（")[0]

    def link(self, i: str) -> str:
        return f'<a href="c/{p.esc(i)}.html">{p.esc(self.name(i))}</a>'

    def known(self, xs: list[dict]) -> list[dict]:
        """掲載をやめた会社は出さない。"""
        return [x for x in xs if x["company"] in self.comp]

    def card(self, x: dict, who: str, stat: str, more: str, cls: str = "pk-row", lines: str = "", img: str = "") -> str:
        """絵・見出し・ひとことを表に出し、長い説明は「くわしく」の中に入れる。"""
        return (f'<li class="pk-card {cls}"><img src="img/{img or 'art/' + p.esc(x.get('art', 'chart'))}.svg" alt=""{'' if img else ' width=640 height=400 loading=lazy'}>'
                f'<div class="pk-body"><p class="pk-co">{who}</p><h3>{p.esc(x["title"])}</h3>{stat}<p>{p.esc(x.get("point", ""))}</p>{lines}</div>'
                f'<details class="pk-more"><summary>くわしく<span class="sr">（{p.esc(x["title"])}）</span></summary><div>{more}{self.foot(x)}</div></details></li>')

    def who(self, i: str) -> str:
        c = self.comp[i]
        ind = p.INDUSTRY_NAV[c.get("industry", "chip")]["name"]
        return f'{self.link(i)}<span class="muted small">{p.esc(i)}・{ind}</span>'

    @staticmethod
    def stat(x: dict) -> str:
        """大きく見せる数字。値動きがあれば値動き、なければ num。"""
        if x.get("move"):
            return f'<p class="pk-num"><b class="{"down" if x["move"].startswith("−") else "up"}">{p.esc(x["move"])}</b><span>{p.esc(x["when"])}</span></p>'
        n = x.get("num")
        return f'<p class="pk-num"><b>{p.esc(n["value"])}</b><span>{p.esc(n["label"])}</span></p>' if n else ""

    def foot(self, x: dict) -> str:
        rel = "・".join(self.link(i) for i in x.get("related", []) if i in self.comp)
        src = "・".join(f'<a href="{p.esc(l["url"])}" target="_blank" rel="noopener">{p.esc(l["source"])}</a>' for l in x["links"])
        return (f'<p class="small muted">{f"関係する会社：{rel}<br>" if rel else ""}出典：{src}</p>')

    def earnings(self, i: str) -> str:
        e = self.next[i]
        if not e:
            return ""
        t = e.get("approx") or p.jp_date(p.place(e)).split("年", 1)[1]
        return f'次の決算は{p.esc(t)}{"ごろの予想" if e["status"] == "estimated" and not e.get("approx") else ""}'

    def dates(self, i: str, until: date) -> list[tuple[str, str, str]]:
        """その会社の、期限までの決算と予定。(並べ替え用の日, 表示する時期, できごと)"""
        out = []
        e = self.next[i]
        if e and p.place(e) <= until:
            guess = "（予想）" if e["status"] == "estimated" else ""
            out.append((p.place(e).isoformat(), e.get("approx") or p.jp_date(p.place(e)), f"決算発表{guess}"))
        for x in self.plans:
            if i in x["companies"] and x["state"] == "plan" and x["kind"] not in ("meeting", "event") and x["start"] <= until.isoformat():
                # 時期だけの予定は、その時期の終わりに置く
                out.append((x["day"] if x.get("day") else x["end"], ms.when(x), x["title"] + (f"（{x['kind_name']}）" if x["kind"] in ("review", "data") else "")))
        return sorted(out)

    def today_html(self) -> tuple[str, str]:
        d = self.picks["days"][0]
        day = date.fromisoformat(d["date"])
        word = "今日" if day == self.today else "直近"
        lis = []
        for x in self.known(d["stocks"]):
            e = self.earnings(x["company"])
            more = f'<p>{p.esc(x["body"])}</p><p class="pk-see"><b>このあと見るところ</b>{p.esc(x["watch"])}{f"{e}です。" if e else ""}</p>'
            # 絵は、業種がひと目で分かる小さな印
            i = self.comp[x["company"]].get("industry", "chip")
            icon = f"icon/{i}" if (ICON / f"{i}.svg").exists() else "art/chart"
            lis.append(self.card(x, self.who(x["company"]), self.stat(x), more, "pk-now", img=icon))
        return (word, f"""
      <section class="pk-sec" id="today" aria-labelledby="today-h"><div class="pk-h"><h2 id="today-h">{word}の注目銘柄</h2><span class="muted small">{md(day)}</span></div>
        <ul class="pk-today">{"".join(lis)}</ul></section>""")

    def industries_html(self) -> str:
        d = self.picks["days"][0]
        word = "今日" if d["date"] == self.today.isoformat() else "直近"
        lis = []
        for x in d["industries"]:
            nav = p.INDUSTRY_NAV.get(x["id"])
            if not nav:
                continue
            r = self.rows.get(x["id"])
            num = (f'<p class="pk-num"><b class="{"up" if r["diff"] > 0 else "down"}">{p.pct(r["diff"]).replace("-", "−")}</b><span>市場平均との差（5営業日）</span></p>') if r else ""
            lis.append(self.card(x, f'<a href="{nav["home"] or "./"}">{nav["name"]}</a>', num, f'<p>{p.esc(x["body"])}</p>', "pk-row"))
        return f"""
      <section class="pk-sec" id="industries" aria-labelledby="ind-h"><div class="pk-h"><h2 id="ind-h">{word}の注目業種</h2></div>
        <ul class="pk-cards">{"".join(lis)}</ul></section>"""

    def news_html(self) -> str:
        """業種ごとに、いちばん大きいニュースを1本ずつ。ニュースのページの「今日のポイント」の先頭を使う。"""
        lis = []
        for i, nav in p.INDUSTRY_NAV.items():
            g = self.news.get(i) or {}
            if not g.get("points") or self.now - _t(g["updated_at"]) > timedelta(hours=NEWS_HOURS):
                continue
            t = _t(g["updated_at"]).astimezone(p.JST)
            lis.append(f'<li><img src="img/art/{INDUSTRY_ART.get(i, "chart")}.svg" alt="" width="640" height="400" loading="lazy"><div><p class="small"><b>{nav["name"]}</b> <span class="muted">{t.month}/{t.day}</span></p>'
                       f'<a href="{nav["pre"]}news.html">{p.esc(g["points"][0]["title"])}</a></div></li>')
        return f"""
      <section class="pk-sec" aria-labelledby="news-h"><div class="pk-h"><h2 id="news-h">業種ごとの大きなニュース</h2></div>
        <ul class="pk-news">{"".join(lis)}</ul></section>""" if lis else ""

    def movers_html(self) -> str:
        """最後の取引日に大きく動いた会社（自動）。"""
        def rows(xs: list[dict]) -> str:
            return "".join(f'<li>{self.link(x["id"])}<span class="muted small">{int(x["day"][5:7])}/{int(x["day"][8:])}</span>'
                           f'<b class="{"up" if x["change"] > 0 else "down"}">{p.pct(x["change"]).replace("-", "−")}</b></li>' for x in xs if x["id"] in self.comp)
        up, down = rows(self.stocks.get("up", [])), rows(self.stocks.get("down", []))
        if not up and not down:
            return ""
        return f"""
        <section class="panel" aria-labelledby="mv-h"><div class="panel-head"><h2 id="mv-h">1日で大きく動いた会社</h2></div>
          <div class="pk-two"><div><h3 class="ms-sub">上がった</h3><ul class="peer-list pk-mv">{up or "<li>なし</li>"}</ul></div>
          <div><h3 class="ms-sub">下がった</h3><ul class="peer-list pk-mv">{down or "<li>なし</li>"}</ul></div></div>
          <p class="note">掲載している会社の、日付の日の終値と前の日の終値を比べたものです。株価は Yahoo Finance のデータによります。</p></section>"""

    def term_html(self, key: str, side: str = "") -> str:
        part = self.picks[key]
        until = date.fromisoformat(part["until"])
        lis = []
        for x in self.known(part["stocks"]):
            # 4つまで。日付が決まっているものを先に選び、日付順に戻す
            four = sorted(sorted(self.dates(x["company"], until), key=lambda r: (not DATED.match(r[1]), r[0]))[:4])
            ds = "".join(f"<li><span>{p.esc(w)}</span>{p.esc(t)}</li>" for _, w, t in four)
            more = (f'<p class="pk-why">{"<b>成長が見込まれる理由</b>" if key == "long" else ""}{p.esc(x["why"])}</p><p class="pk-risk"><b>心配な点</b>{p.esc(x["risk"])}</p>' + (f'<ul class="pk-dates">{ds}</ul>' if ds else ""))
            worry = f'<p class="pk-worry"><b>心配</b>{p.esc(x["worry"])}</p>' if x.get("worry") else ""
            lis.append(self.card(x, self.who(x["company"]), self.stat(x), more, "pk-row", worry))
        c = date.fromisoformat(part["checked"])
        if key == "long":
            head, span = "長期で見る注目・成長銘柄", "数年先まで"
            note = '<p class="pk-sub muted">数年かけて事業や市場が大きくなると、会社や調査会社が見込んでいる分野の銘柄です。見込みどおりに進むとは限りません。</p>'
        else:
            head, span, note = "半年で注目の銘柄", f"{until.year}年{until.month}月まで", ""
        return f"""
      <section class="pk-sec" id="{key}" aria-labelledby="{key}-h"><div class="pk-h"><h2 id="{key}-h">{head}</h2><span class="muted small">{span}・{md(c)}に見直し</span></div>{note}
        <ul class="pk-cards">{"".join(lis)}</ul>{side}</section>"""

    def plan_html(self) -> str:
        """半年の銘柄の予定を、日付が決まっているものだけ1本の並びにする。"""
        until = date.fromisoformat(self.picks["half"]["until"])
        rows = sorted((d, w, t, x["company"]) for x in self.known(self.picks["half"]["stocks"]) for d, w, t in self.dates(x["company"], until) if DATED.match(w))
        lis = "".join(f'<li><span>{int(d[5:7])}/{int(d[8:])}</span><div>{self.link(i)}<br>{p.esc(t)}</div></li>' for d, _, t, i in rows[:12])
        return f"""
        <div class="pk-plan-box"><h3>半年の銘柄の日程</h3><ol class="pk-plan pk-line">{lis}</ol></div>""" if lis else ""

    def past_html(self) -> str:
        rows = "".join(f'<li><span>{int(d["date"][5:7])}/{int(d["date"][8:])}</span><div>'
                       + "<br>".join(f'{self.link(x["company"])}：{p.esc(x["title"])}' for x in self.known(d["stocks"])) + "</div></li>" for d in self.picks["days"][1:KEEP_DAYS])
        return f"""
      <section class="panel" aria-labelledby="past-h"><div class="panel-head"><h2 id="past-h">これまでに取り上げた銘柄</h2></div>
        <ul class="pk-plan">{rows}</ul></section>""" if rows else ""

    def html(self, image: str | None = None) -> str:
        word, today_part = self.today_html()
        d = self.picks["days"][0]
        day = date.fromisoformat(d["date"])
        names = [self.name(x["company"]) for x in self.known(d["stocks"])]
        t = _t(self.picks["updated_at"]).astimezone(p.JST)
        title = f"{word}の注目銘柄と注目業種（{day.month}/{day.day}）｜半年・長期で注目の日本株・米国株｜{p.BRAND}"
        desc = (f"{md(day)}の注目銘柄は{'、'.join(names)}。何が起きたかと、このあと見るところを短くまとめました。"
                "半年・長期で注目の銘柄は、決算や新薬の承認、打ち上げなどの日程と、心配な点も一緒に載せています。")
        url = f"{p.SITE}picks.html"
        ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "カレンダー", "item": p.SITE},
            {"@type": "ListItem", "position": 2, "name": "注目銘柄", "item": url}]}]
        tabs = "".join(f'<a href="#{i}"><b>{n}</b><span>{s}</span></a>' for i, n, s in (
            ("today", word, f"{len(names)}社"), ("industries", "業種", f"{len(d['industries'])}つ"),
            *((k, n, f"{len(self.known(self.picks[k]['stocks']))}社") for k, n in (("half", "半年"), ("long", "長期")))))
        body = f"""    <nav class="crumbs small"><a href="./">カレンダー</a> › 注目銘柄</nav>
    <h1>{word}の注目銘柄と注目業種</h1>
    <p class="pk-lead-in">大きなニュースや、これからの節目がある銘柄を、全業種からまとめています。</p>
    <p class="pk-note small muted">{t.month}月{t.day}日 {t.hour}:{t:%M} 時点（日本時間）。値上がりの予想や、売り買いのすすめではありません。</p>
    <nav class="pk-nav" data-spy aria-label="このページの中"><div>{tabs}</div></nav>
    <div class="pk-page">{today_part}{self.industries_html()}{self.news_html()}{self.term_html("half", self.plan_html())}{self.term_html("long")}
      <div class="pk-two pk-end">{self.movers_html()}{self.past_html()}
        <section class="panel" aria-labelledby="how-h"><div class="panel-head"><h2 id="how-h">選び方</h2></div>
          <div class="next-body"><p>今日の銘柄は、業績や事業に関わる新しい発表・報道があった会社から選んでいます。上がった会社だけでなく、下がった会社も載せます。</p>
          <p>半年の銘柄は、決算、承認、発売、打ち上げなど、時期の分かる節目がある会社から選んでいます。</p>
          <p>長期の銘柄は、会社の目標や受注、市場の予測など、数年先の成長を考える材料がある会社から選んでいます。どちらも、業種がかたよらないようにしています。</p></div></section>
      </div>
    </div>"""
        return p.page_shell(title, desc, url, body, depth="", jsonld=ld, image=image, industry="")


def card(picks: dict, comp: dict[str, dict]) -> dict:
    d = picks["days"][0]
    day = date.fromisoformat(d["date"])
    names = [comp[x["company"]]["name"].split("（")[0] for x in d["stocks"] if x["company"] in comp]
    return {"top": "日本株・米国株・海外株", "title": "注目銘柄と注目業種", "label": f"{md(day)}（{p.DOW[day.weekday()]}）", "badge": "",
            "lines": ["・".join(names[:2]), "半年・長期で注目の銘柄も"], "brand": p.BRAND}


def build(data: dict, today: date, out: Path, docs: Path, plans: list[dict], now: datetime | None = None) -> list[str]:
    """ページを書き出し、docs から見た URL（サイトマップ用）を返す。原稿がなければ何もしない。"""
    picks = load(docs / "data" / "picks.json", None)
    if not picks:
        return []
    news = {i: load(docs / "data" / ("digest.json" if i == "chip" else f"digest_{i}.json"), {}) for i in p.INDUSTRY_NAV}
    pg = Page(picks, data, today, list(plans), load(docs / "data" / "movers.json", {}), news, now or datetime.now(timezone.utc))
    # 画像の名前は home で終える（pages.py が会社のものでない画像を片づけるため）
    (docs / "picks.html").write_text(pg.html(p.share_image(out, "picks-home", card(picks, pg.comp))), encoding="utf-8")
    return ["picks.html"]


def main(argv: list[str]) -> int:
    today = datetime.now(p.JST).date()
    cfg = json.loads((p.ROOT / "companies.json").read_text(encoding="utf-8"))
    if bad := problems(load(PICKS, {}), {c["id"] for c in cfg["companies"]}, {i["id"] for i in cfg["industries"]}, today):
        print("\n".join(bad))
        return 1
    print("点検OK")
    if "--check" not in argv:
        build(load(p.DATA, {}), today, p.OUT, p.DOCS, ms.prepare(ms.load(), today))
        print("docs/picks.html を作りました")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
