"""注目銘柄のページ（docs/picks.html）。次の取引日・1週間・半年・長期の注目銘柄を、全業種からまとめる。

文章は docs/data/picks.json に定期タスクが日曜〜金曜の19時ごろ書く。次の決算日・決算以外の予定・大きく動いた会社・
業種ごとのニュースは、すでにあるデータから自動で足すので、picks.json には書かない。
ページは scraper/pages.py の build() からも作るので、日付や予定が変わると1日2回の更新で反映される。

使い方:
    python -m scraper.picks --check   # 形を点検する
    python -m scraper.picks           # 点検してページを作る
    python -m scraper.picks --prep    # 原稿を書く前に見る材料を、まとめて短く出す
"""
from __future__ import annotations

import calendar
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scraper import milestones as ms
from scraper import pages as p
from scraper.kessan import FAMOUS

PICKS = p.DOCS / "data" / "picks.json"
MOVERS = p.DOCS / "data" / "movers.json"
LOG = p.DOCS / "data" / "picks_log.json"   # 選んだ銘柄のその後（scraper/picks_log.py）
ART = p.DOCS / "img" / "art"     # 絵。原稿の art に、拡張子を除いた名前を書く
ICON = p.DOCS / "img" / "icon"   # 業種の印。名前は業種の id
INDUSTRY_ART = {"telecom": "telecom", "auto": "auto", "machine": "machine", "service": "service", "water": "water", "chem": "chem", "software": "software", "medical": "hospital", "steel": "steel", "rail": "train", "trade": "ship", "realestate": "crane", "food": "food", "retail": "market", "chip": "chip", "car": "robotaxi", "robot": "robot", "bio": "lab", "ent": "controller", "space": "satellite", "energy": "grid", "cyber": "cyber", "quantum": "quantum", "bank": "bank"}
KEEP_DAYS = 8       # 先頭の日と、「これまでに取り上げた銘柄」に出す7日分
STALE_CHECK = {"week": 3, "half": 21, "long": 21}    # 1週間・半年・長期の銘柄は、これより長く見直していなければ --check が知らせる
PAST_OPEN, PAST_MAX = 5, 60   # これまでの回を、開いたまま出す数と、たたんで出す分も合わせた数
COUNT_FROM = 10     # 値動きの記録がこれより少ないあいだは、上がった数・下がった数を出さない
NEWS_HOURS = 48     # 業種ごとのニュースは、これより古いものを出さない
MOVERS_DAYS = 4     # 株価の集計がこれより古ければ出さない
DATED = re.compile(r"\d+年\d+月\d+日")   # 日にちまで決まっている予定（ms.when と jp_date の形）
ADVICE = re.compile(r"買い時|買いどき|おすすめ|オススメ|推奨|狙い目|必ず上が|上がるはず|今が買い|仕込み")


def load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def next_trading_day(d: date) -> date:
    """d より後で、東京の株式市場が開く最初の日。"""
    from scraper.update import business_day_on_or_before
    d += timedelta(days=1)
    while business_day_on_or_before(d, "Asia/Tokyo") != d:
        d += timedelta(days=1)
    return d


def months_later(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1]))


def day_word(day: date, today: date, far: str) -> str:
    """その日の呼び方。docs/site.js の data-day も同じ決まりで、日付が変わったあとの呼び方を直す。"""
    return "直近" if day < today else {0: "今日", 1: "明日"}.get((day - today).days, far)


def texts(x: dict) -> str:
    return " ".join(v for v in x.values() if isinstance(v, str))


def problems(data: dict, ids: set[str], today: date) -> list[str]:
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
        if x.get("why") and not (ART / f"{x.get('art')}.webp").exists():
            out.append(f"{where}: art は docs/img/art にある名前にしてください（{'・'.join(sorted(f.stem for f in ART.glob('*.webp')))}）")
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
    if dates:
        try:
            first = date.fromisoformat(dates[0])
            if first != next_trading_day(first - timedelta(days=1)):
                out.append(f"days の先頭（{first}）は、東京の株式市場が休みの日です")
            if first > next_trading_day(today):
                out.append(f"days の先頭は、次の取引日（{next_trading_day(today)}）までにしてください")
        except ValueError:
            out.append("days の date は 2026-12-25 の形で書いてください")
    for d in days[:1]:
        if not 2 <= len(d.get("stocks", [])) <= 5:
            out.append("days の先頭の stocks は2〜5社")
        for x in d.get("stocks", []):
            look(f"{d['date']} {x.get('company')}", x)
        for x in d.get("tonight", []):
            if not 1 <= len(x.get("time", "")) <= 12 or not 5 <= len(x.get("text", "")) <= 60:
                out.append(f"tonight: time は12字まで、text は5〜60字（{x.get('text', '')}）")
            links("tonight", {"title": "予定", **x})
    for d in days:
        for x in d.get("stocks", []):
            w = f"{d['date']} {x.get('company')}"
            company(w, x)
            links(w, x)
            if not 40 <= len(x.get("body", "")) <= 220 or not x.get("watch"):
                out.append(f"{w}: body は40〜220字（いま{len(x.get('body', ''))}字）、watch も要ります")
            if ("move" in x) != ("when" in x) or not re.fullmatch(r"[+−]\d+(\.\d+)?%", x.get("move", "+1%")):
                out.append(f"{w}: move は「+4.4%」「−3.1%」の形で、when（いつの値か）と一緒に書いてください")
    for key, name in (("week", "1週間"), ("half", "半年"), ("long", "長期")):
        part = data.get(key, {})
        cos = [x.get("company") for x in part.get("stocks", [])]
        low, high = (3, 6) if key == "week" else (4, 8)
        if not low <= len(cos) <= high or len(cos) != len(set(cos)):
            out.append(f"{name}: 重なりのない{low}〜{high}社にしてください")
        try:
            if key == "long" and date.fromisoformat(part["until"]) <= today:
                out.append(f"{name}: until が過ぎています")
            if today - date.fromisoformat(part["checked"]) > timedelta(days=STALE_CHECK[key]):
                out.append(f"{name}: {STALE_CHECK[key]}日より長く見直していません（checked）")
        except (KeyError, ValueError):
            out.append(f"{name}: checked（長期は until も）は 2027-06-30 の形で書いてください")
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


def stamp(data: dict, today: date) -> bool:
    """これからの取引日に選んだ銘柄に、選んだ時刻（at）を付ける。その後の値動きを、この時刻より後の取引で見るため。"""
    d = data["days"][0]
    new = [x for x in d["stocks"] if "at" not in x] if d["date"] > today.isoformat() else []
    for x in new:
        x["at"] = data["updated_at"]
    return bool(new)


def md(d: date) -> str:
    return f"{d.month}月{d.day}日"


def signed(x: float) -> str:
    return "0.0%" if round(x, 3) == 0 else p.pct(x).replace("-", "−")


def sl(d: date, dow: bool = False) -> str:
    return f"{d.month}/{d.day}" + (f"・{p.DOW[d.weekday()]}" if dow else "")


class Page:
    def __init__(self, picks: dict, data: dict, today: date, plans: list[dict], movers: dict, news: dict[str, dict], now: datetime, log: dict | None = None):
        self.picks, self.today, self.plans, self.now, self.news = picks, today, plans, now, news
        self.comp = {c["id"]: c for c in data["companies"]}
        by_c: dict[str, list[dict]] = {}
        for e in data["events"]:
            by_c.setdefault(e["company"], []).append(e)
        self.next = {i: p.next_event(by_c.get(i, []), today) for i in self.comp}
        fresh = movers and now - _t(movers["generated_at"]) <= timedelta(days=MOVERS_DAYS)
        self.events = data["events"]
        self.log = (log or {}).get("days", [])
        # 期間は、更新した日から数える
        self.base = _t(picks["updated_at"]).astimezone(p.JST).date()
        self.until = {"week": self.base + timedelta(days=7), "half": months_later(self.base, 6), "long": date.fromisoformat(picks["long"]["until"])}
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
        return (f'<li class="pk-card {cls}"><img src="img/{img or 'art/' + p.esc(x.get('art', 'chart'))}.webp" alt=""{'' if img else ' width=640 height=400 loading=lazy'}>'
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

    def word(self, far: str = "次の取引日") -> str:
        day = date.fromisoformat(self.picks["days"][0]["date"])
        return f'<span data-day="{day}" data-far="{far}">{day_word(day, self.today, far)}</span>'

    def day_html(self) -> str:
        d = self.picks["days"][0]
        day = date.fromisoformat(d["date"])
        lis = []
        for x in self.known(d["stocks"]):
            e = self.earnings(x["company"])
            more = f'<p>{p.esc(x["body"])}</p><p class="pk-see"><b>このあと見るところ</b>{p.esc(x["watch"])}{f"{e}です。" if e else ""}</p>'
            # 絵は、業種がひと目で分かる小さな印
            i = self.comp[x["company"]].get("industry", "chip")
            icon = f"icon/{i}" if (ICON / f"{i}.webp").exists() else "art/chart"
            lis.append(self.card(x, self.who(x["company"]), self.stat(x), more, "pk-now", img=icon))
        return f"""
      <section class="pk-sec" id="day" aria-labelledby="day-h"><div class="pk-h"><h2 id="day-h">{self.word()}（{sl(day, True)}）の注目銘柄</h2></div>
        <ul class="pk-today">{"".join(lis)}</ul>{self.tonight_html(day)}</section>"""

    def tonight_html(self, day: date) -> str:
        """取引の始まりまでに入ってくる、夜中の米国の予定。米国の会社の決算は自動で足す。"""
        rows = [f'<li><span>{p.esc(x["time"])}</span><div>{p.esc(x["text"])}<br><span class="small">出典：'
                + "・".join(f'<a href="{p.esc(l["url"])}" target="_blank" rel="noopener">{p.esc(l["source"])}</a>' for l in x["links"]) + "</span></div></li>"
                for x in self.picks["days"][0].get("tonight", [])]
        start, end = f"{self.base}T18:00", f"{day}T09:00"
        us = [e["company"] for e in self.events if e.get("jst") and start <= e["jst"][:16] <= end and self.comp.get(e["company"], {}).get("market") == "US"]
        if us:
            rows.append(f'<li><span>決算</span><div>{self.names(us)}</div></li>')
        return f"""
        <div class="pk-plan-box"><h3>{sl(self.base)}の夜の米国の予定<span class="muted small">日本時間</span></h3><ul class="pk-plan pk-night">{"".join(rows)}</ul></div>""" if rows else ""

    def moved(self, x: dict) -> str:
        """1社のその後。その日の値動きと、同じ日の市場平均。"""
        if "change" not in x:
            return '<b class="muted">結果はこれから</b>'
        up = "up" if x["change"] > 0 else "down" if x["change"] < 0 else ""
        market = f'<span class="muted small">市場平均 {signed(x["market"])}</span>' if "market" in x else ""
        return f'<b class="{up}">{signed(x["change"])}</b>{market}'

    def after_html(self) -> str:
        """結果が出たいちばん新しい回の、全銘柄のその後。上がった銘柄も下がった銘柄も同じように出す。"""
        shown = [d for d in self.log if any("change" in x for x in d["stocks"])][:1]
        lis = "".join(f'<li><div>{self.link(x["company"])}<p>{p.esc(x["title"])}</p></div><p class="pk-moved">{self.moved(x)}</p></li>'
                      for d in shown for x in self.known(d["stocks"]))
        when = f'<span class="muted small">{sl(date.fromisoformat(shown[0]["date"]), True)}の分</span>' if shown else ""
        text = ("選んだあと最初の取引日に、前の日の終値からどう動いたかです（米国株は夜中の取引）。下がった銘柄も、そのまま残します。" if shown else
                "選んだ銘柄が次の取引日にどう動いたかを、取引が終わったあとにここへ載せます。下がった銘柄も、そのまま残します。")
        return f"""
      <section class="pk-sec" id="after" aria-labelledby="after-h"><div class="pk-h"><h2 id="after-h">選んだ銘柄のその後</h2>{when}</div>
        <p class="pk-sub muted">{text}</p>{f'<ul class="pk-after">{lis}</ul>' if lis else ""}</section>"""

    def names(self, ids: list[str], most: int = 4) -> str:
        """知られた会社を先に、most 社まで。"""
        ids = sorted(dict.fromkeys(i for i in ids if i in self.comp), key=lambda i: i not in FAMOUS)
        return "・".join(self.link(i) for i in ids[:most]) + (f" ほか{len(ids) - most}社" if len(ids) > most else "")

    def week_plan_html(self) -> str:
        """1週間の決算と予定を、全業種から日付順に。"""
        a, b = (self.base + timedelta(days=1)).isoformat(), self.until["week"].isoformat()
        days: dict[str, list[str]] = {}
        for status, label in (("confirmed", "決算"), ("estimated", "決算（予想）")):
            by: dict[str, list[str]] = {}
            for e in self.events:
                d = p.place(e).isoformat()
                if e["status"] == status and not e.get("approx") and a <= d <= b:
                    by.setdefault(d, []).append(e["company"])
            for d, ids in by.items():
                days.setdefault(d, []).append(f"{label}：{self.names(ids)}")
        for x in self.plans:
            if x["state"] == "plan" and x.get("day") and a <= x["day"] <= b:
                t = p.esc(re.sub(r"（[^（）]*）$", "", x["title"]))   # 同じ予定が業種ごとにあるので、かっこの前でまとめる
                if t not in days.setdefault(x["day"], []):
                    days[x["day"]].append(t)
        lis = "".join(f'<li><span>{sl(date.fromisoformat(d))}<small>（{p.DOW[date.fromisoformat(d).weekday()]}）</small></span><div>{"<br>".join(ts)}</div></li>' for d, ts in sorted(days.items()))
        return f"""
        <div class="pk-plan-box"><h3>この1週間の予定</h3><ol class="pk-plan pk-line">{lis}</ol></div>""" if lis else ""

    def news_html(self) -> str:
        """業種ごとに、いちばん大きいニュースを1本ずつ。ニュースのページの「今日のポイント」の先頭を使う。"""
        lis = []
        for i, nav in p.INDUSTRY_NAV.items():
            g = self.news.get(i) or {}
            if not g.get("points") or self.now - _t(g["updated_at"]) > timedelta(hours=NEWS_HOURS):
                continue
            t = _t(g["updated_at"]).astimezone(p.JST)
            lis.append(f'<li><img src="img/art/{INDUSTRY_ART.get(i, "chart")}.webp" alt="" width="640" height="400" loading="lazy"><div><p class="small"><b>{nav["name"]}</b> <span class="muted">{t.month}/{t.day}</span></p>'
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
        until = self.until[key]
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
            head, span = "長期で見る注目・成長銘柄", f"{self.base.year}年〜{until.year}年ごろ"
            note = '<p class="pk-sub muted">数年かけて事業や市場が大きくなると、会社や調査会社が見込んでいる分野の銘柄です。見込みどおりに進むとは限りません。</p>'
        else:
            head, note = {"week": "1週間で注目の銘柄", "half": "半年で注目の銘柄"}[key], ""
            span = f"{sl(self.base)}〜{sl(until)}" if self.base.year == until.year else f"{self.base.year}/{sl(self.base)}〜{until.year}/{sl(until)}"
        return f"""
      <section class="pk-sec" id="{key}" aria-labelledby="{key}-h"><div class="pk-h"><h2 id="{key}-h">{head}</h2><span class="pk-span"><b>{span}</b><span class="muted small">{sl(c)}に見直し</span></span></div>{note}
        <ul class="pk-cards">{"".join(lis)}</ul>{side}</section>"""

    def plan_html(self) -> str:
        """半年の銘柄の予定を、日付が決まっているものだけ1本の並びにする。"""
        until = self.until["half"]
        rows = sorted((d, w, t, x["company"]) for x in self.known(self.picks["half"]["stocks"]) for d, w, t in self.dates(x["company"], until) if DATED.match(w))
        lis = "".join(f'<li><span>{int(d[5:7])}/{int(d[8:])}</span><div>{self.link(i)}<br>{p.esc(t)}</div></li>' for d, _, t, i in rows[:12])
        return f"""
        <div class="pk-plan-box"><h3>半年の銘柄の日程</h3><ol class="pk-plan pk-line">{lis}</ol></div>""" if lis else ""

    def past_html(self) -> str:
        """これまでの回。値動きの記録がある日は記録から、ない日は原稿の題名だけを出す。"""
        first = self.picks["days"][0]["date"]
        days = {d["date"]: d for d in self.picks["days"][1:KEEP_DAYS]} | {d["date"]: d for d in self.log if d["date"] != first}
        rows = [f'<li><span>{sl(date.fromisoformat(k))}</span><div>'
                + "".join(f'<p>{self.link(x["company"])}：{p.esc(x["title"])}{f"<br>{self.moved(x)}" if "at" in x else ""}</p>' for x in self.known(d["stocks"])) + "</div></li>"
                for k, d in sorted(days.items(), reverse=True)]
        if not rows:
            return ""
        done = [x for d in self.log for x in d["stocks"] if "change" in x]
        total = ""
        if len(done) >= COUNT_FROM:
            up, down = sum(x["change"] > 0 for x in done), sum(x["change"] < 0 for x in done)
            total = (f'<p class="note">{sl(date.fromisoformat(self.log[-1]["date"]))}の分から{len(done)}件：上がった {up}・下がった {down}・変わらず {len(done) - up - down}。'
                     f'市場平均より上 {sum(x["change"] > x["market"] for x in done if "market" in x)}件。</p>')
        more = f'<details class="pk-more"><summary>もっと前の分</summary><ul class="pk-plan pk-past">{"".join(rows[PAST_OPEN:PAST_MAX])}</ul></details>' if rows[PAST_OPEN:] else ""
        return f"""
      <section class="panel" aria-labelledby="past-h"><div class="panel-head"><h2 id="past-h">これまでに取り上げた銘柄</h2></div>{total}
        <ul class="pk-plan pk-past">{"".join(rows[:PAST_OPEN])}</ul>{more}</section>"""

    def html(self, image: str | None = None) -> str:
        d = self.picks["days"][0]
        day = date.fromisoformat(d["date"])
        word = day_word(day, self.today, "次の取引日")
        names = [self.name(x["company"]) for x in self.known(d["stocks"])]
        t = _t(self.picks["updated_at"]).astimezone(p.JST)
        title = f"{word}（{sl(day)}）の注目銘柄｜1週間・半年・長期で注目の日本株・米国株｜{p.BRAND}"
        desc = (f"{md(day)}（{p.DOW[day.weekday()]}）の注目銘柄は{'、'.join(names)}。何が起きたかと、このあと見るところを短くまとめました。"
                "1週間・半年・長期で注目の銘柄は、決算や新薬の承認などの日程と、心配な点も一緒に載せています。日曜から金曜の19時ごろに更新します。")
        url = f"{p.SITE}picks.html"
        ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "カレンダー", "item": p.SITE},
            {"@type": "ListItem", "position": 2, "name": "注目銘柄", "item": url}]}]
        half, last = self.until["half"], self.until["long"]
        tabs = "".join(f'<a href="#{i}"><b>{n}</b><span>{x}</span></a>' for i, n, x in (
            ("day", self.word(sl(day)), f"{sl(day)}({p.DOW[day.weekday()]})"), ("week", "1週間", f"〜{sl(self.until['week'])}"),
            ("half", "半年", f"〜{half.year}/{half.month}"), ("long", "長期", f"〜{last.year}年")))
        body = f"""    <nav class="crumbs small"><a href="./">カレンダー</a> › 注目銘柄</nav>
    <h1>{self.word()}（{sl(day, True)}）の注目銘柄</h1>
    <p class="pk-lead-in">大きなニュースや、これからの節目がある銘柄を、全業種からまとめています。</p>
    <p class="pk-note small muted"><b>{t.year}年{t.month}月{t.day}日 {t.hour}:{t:%M} 更新</b>（日本時間、日曜から金曜の19時ごろ）。値上がりの予想や、売り買いのすすめではありません。</p>
    <nav class="pk-nav" data-spy aria-label="このページの中"><div>{tabs}</div></nav>
    <div class="pk-page">{self.day_html()}{self.after_html()}{self.term_html("week", self.week_plan_html())}{self.term_html("half", self.plan_html())}{self.term_html("long")}{self.news_html()}
      <div class="pk-two pk-end">{self.movers_html()}{self.past_html()}
        <section class="panel" aria-labelledby="how-h"><div class="panel-head"><h2 id="how-h">選び方</h2></div>
          <div class="next-body"><p>日曜から金曜の19時ごろに、次の取引日に向けて選び直します。その日の夕方までの発表や報道から、業績や事業に関わるものがあった会社を選び、下がった会社も載せます。夜中の米国株の動きは入っていません。</p>
          <p>上がると見込んだ銘柄の一覧ではないので、「その後」には下がった銘柄も並びます。選んだ銘柄と値動きは、あとから消したり書き換えたりしません。株価は Yahoo Finance のデータによります。</p>
          <p>1週間の銘柄は、更新した日から7日の間に、決算や政策の決定などの予定がある会社から選んでいます。</p>
          <p>半年の銘柄は、更新した日から6か月の間に、決算、承認、発売、打ち上げなど、時期の分かる節目がある会社から選んでいます。</p>
          <p>長期の銘柄は、会社の目標や受注、市場の予測など、数年先の成長を考える材料がある会社から選んでいます。どれも、業種がかたよらないようにしています。</p></div></section>
      </div>
    </div>"""
        return p.page_shell(title, desc, url, body, depth="", jsonld=ld, image=image, industry="")


def card(picks: dict, comp: dict[str, dict]) -> dict:
    d = picks["days"][0]
    day = date.fromisoformat(d["date"])
    names = [comp[x["company"]]["name"].split("（")[0] for x in d["stocks"] if x["company"] in comp]
    return {"top": "日本株・米国株・海外株", "title": "注目銘柄", "label": f"{md(day)}（{p.DOW[day.weekday()]}）", "badge": "",
            "lines": ["・".join(names[:2]), "1週間・半年・長期で注目の銘柄も"], "brand": p.BRAND}


def build(data: dict, today: date, out: Path, docs: Path, plans: list[dict], now: datetime | None = None) -> list[str]:
    """ページを書き出し、docs から見た URL（サイトマップ用）を返す。原稿がなければ何もしない。"""
    picks = load(docs / "data" / "picks.json", None)
    if not picks:
        return []
    news = {i: load(docs / "data" / ("digest.json" if i == "chip" else f"digest_{i}.json"), {}) for i in p.INDUSTRY_NAV}
    pg = Page(picks, data, today, list(plans), load(docs / "data" / "movers.json", {}), news, now or datetime.now(timezone.utc), load(docs / "data" / "picks_log.json", {}))
    # 画像の名前は home で終える（pages.py が会社のものでない画像を片づけるため）
    (docs / "picks.html").write_text(pg.html(p.share_image(out, "picks-home", card(picks, pg.comp))), encoding="utf-8")
    return ["picks.html"]


def prep(picks: dict, data: dict, movers: dict, items: list[dict], today: date) -> list[str]:
    """定期タスクが原稿を書く前に見る材料。データを1つずつ開かなくてすむように、要る欄だけを並べる。"""
    name = {c["id"]: c["name"] for c in data["companies"]}
    who = lambda i: f"{i} {name.get(i, '')}"
    nxt, soon = next_trading_day(today), (today + timedelta(days=7)).isoformat()
    out = [f"今日 {today}、次の取引日 {nxt}、原稿の先頭 {picks['days'][0]['date']}（更新 {picks['updated_at']}）"]
    out += ["", "## 最近取り上げた会社"] + [f"{d['date']}: " + "、".join(f"{who(s['company'])}「{s['title']}」" for s in d["stocks"]) for d in picks["days"][:4]]
    for key, label in (("week", "1週間"), ("half", "半年"), ("long", "長期")):
        out += ["", f"## {label}（見直した日 {picks[key]['checked']}）"] + [f"{who(s['company'])}「{s['title']}」{s['point']}" for s in picks[key]["stocks"]]
    out += ["", "## 今日のポイント（業種ごと、48時間以内）"]
    for f in sorted((p.DOCS / "data").glob("digest*.json")):
        d = load(f, {})
        if d.get("points") and datetime.now(timezone.utc) - _t(d["updated_at"]) < timedelta(hours=NEWS_HOURS):
            out += [f"[{f.stem.removeprefix('digest').strip('_') or 'chip'} {d['updated_at'][5:16]}]"]
            out += [f"- {x['title']}（{'・'.join(x.get('companies', []))}）{' '.join(k['url'] for k in x.get('links', [])[:2])}" for x in d["points"]]
    out += ["", "## 1日で大きく動いた会社"] + [f"{who(x['id'])} {x['change']:+.1%}（{x['day']}）" for k in ("up", "down") for x in movers.get("stocks", {}).get(k, [])]
    out += ["", "## 決算（今日から7日。★＝よく検索される会社）"]
    rows: dict[str, list[str]] = {}
    for e in sorted(data["events"], key=lambda e: e["date"]):
        day = (e.get("jst") or e["date"])[:10]
        if today.isoformat() <= day <= soon:
            kind = {"done": "発表済み", "confirmed": "確定"}.get(e["status"], "予想")
            rows.setdefault(f"{day} {kind}", []).append(("★" if e["company"] in FAMOUS else "") + who(e["company"]))
    for k, v in sorted(rows.items()):   # 決算が集中する日は、よく検索される会社だけを名前で出す
        big = [x for x in v if x.startswith("★")]
        out.append(f"{k} {len(v)}社: " + "、".join(v if len(v) <= 25 else big) + ("" if len(v) <= 25 else "（★だけ。ほかは docs/data/earnings.json）"))
    out += ["", "## 決算以外の予定（7日以内）"] + [f"{x['start']}{'〜' + x['end'] if x['end'] != x['start'] else ''} {x['title']}（{'・'.join(x['companies'][:5])}）"
                                              for x in items if x["state"] != "done" and x["start"] <= soon and x["end"] >= today.isoformat() and (len(x.get("date") or "") == 10)]
    flash = sorted((p.DOCS / "data" / "flash").glob("*.json"), key=lambda f: f.stem[-10:], reverse=True)
    out += ["", "## 決算速報（5日以内）"] + [f.stem for f in flash if f.stem[-10:] >= (today - timedelta(days=5)).isoformat()]
    out += ["", "## 使える絵", " ".join(sorted(f.stem for f in ART.glob("*.webp")))]
    return out


def main(argv: list[str]) -> int:
    today = datetime.now(p.JST).date()
    cfg = json.loads((p.ROOT / "companies.json").read_text(encoding="utf-8"))
    if "--prep" in argv:
        print("\n".join(prep(load(PICKS, {}), load(p.DATA, {}), load(MOVERS, {}), ms.prepare(ms.load(), today), today)))
        return 0
    if bad := problems(load(PICKS, {}), {c["id"] for c in cfg["companies"]}, today):
        print("\n".join(bad))
        return 1
    print("点検OK")
    if "--check" not in argv:
        picks = load(PICKS, {})
        if stamp(picks, today):
            PICKS.write_text(json.dumps(picks, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        build(load(p.DATA, {}), today, p.OUT, p.DOCS, ms.prepare(ms.load(), today))
        print("docs/picks.html を作りました")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
