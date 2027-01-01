"""AI半導体ニュースを日ごとのページに残す（docs/news/2026-12-22.html と一覧の docs/news/index.html）。

news.html は直近7日分だけなので、消える前にその日の見出し・日本語訳・重要度・ポイントを
docs/data/news/日付.json へ写しておき、ページはそこから作る。scraper/news.py が更新のたびに呼ぶ。
日付は日本時間。ページになるのは、その日が終わってから。
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path

from scraper import news_images
from scraper.news import (INDUSTRY_NEWS, _t, digest_panel, filters_html, load_json, news_li, notes_html, on_page, topic_order)
from scraper.pages import BRAND, DOCS, DOW, INDUSTRY_NAV, JST, SITE, esc, jp_date, news_urls, page_shell, quiet


def _day(seen: str) -> date:
    return _t(seen).astimezone(JST).date()


def save(store: dict, digest: dict, trans: dict, importance: dict, keep: timedelta, data: Path) -> None:
    """いま news.json にある日の分を、日ごとのファイルに写す。"""
    data.mkdir(parents=True, exist_ok=True)
    oldest = _t(store["generated_at"]) - keep
    digest_day = _day(digest["updated_at"]) if digest.get("points") else None
    by_day: dict[date, list[dict]] = {}
    for i in store["items"]:
        by_day.setdefault(_day(i["seen"]), []).append(i)
    if digest_day:
        by_day.setdefault(digest_day, [])
    for d, items in by_day.items():
        path = data / f"{d}.json"
        old = load_json(path, {"items": []})
        if datetime.combine(d, time(), JST) < oldest and old["items"]:
            items = old["items"]   # news.json から一部が消え始めた日は、写してあるほうを残す
        prev = {i["url"]: i for i in old["items"]}
        rows = []
        for i in sorted(items, key=lambda i: (i["seen"], i["url"]), reverse=True):
            p = prev.get(i["url"], {})
            row = {k: v for k, v in i.items() if k not in ("ja", "imp")}
            if ja := trans.get(i["url"]) or p.get("ja"):
                row["ja"] = ja
            if imp := importance.get(i["url"]) or p.get("imp"):
                row["imp"] = imp
            rows.append(row)
        new = {"date": str(d), "items": rows}
        # その日に書いたポイントのうち、最後のもの（夕方の回）を残す
        if digest_day == d and digest["updated_at"] >= old.get("digest", {}).get("updated_at", ""):
            new["digest"] = digest
        elif "digest" in old:
            new["digest"] = old["digest"]
        path.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def subject(industry: str) -> str:
    """そのページで扱うニュースの中身。"""
    return INDUSTRY_NEWS[industry]["about"] if industry in INDUSTRY_NEWS else "AI半導体とデータセンター"


def headlines(day: dict, n: int) -> list[str]:
    """その日を表す短い見出し。ポイントがあればその題、なければ重要度の高い順。"""
    points = [p["title"] for p in day.get("digest", {}).get("points", [])]
    top = sorted(day["items"], key=lambda i: (-i.get("imp", 0), -len(i["others"])))
    return (points or [i.get("ja") or i["title"] for i in top if i.get("ja") or i["lang"] == "ja"])[:n]


def day_page(day: dict, comp: dict[str, str], older: date | None, newer: date | None, industry: str = "chip") -> str:
    d = date.fromisoformat(day["date"])
    nav = INDUSTRY_NAV[industry]
    pre, news, about = nav["pre"], nav["news"], subject(industry)
    items = day["items"]
    images = news_images.assign(items, {i["url"]: i.get("ja", "") for i in items}, industry)
    topics = Counter(i["topic"] for i in items)
    cos = Counter(c for i in items for c in i["companies"] if c in comp).most_common(8)
    t_txt = "、".join(f"{t} {topics[t]}本" for t in topic_order(industry) if topics[t])
    co_html = "".join(f'<a class="news-co" href="../c/{esc(c)}.html">{esc(comp[c])} {n}本</a>' for c, n in cos)
    big = [i for i in items if i.get("imp") == 3]
    rest = [i for i in items if i.get("imp") != 3]

    def section(id_: str, name: str, v: list[dict]) -> str:
        lis = "".join(news_li(i, comp, i.get("ja"), i.get("imp", 0), images[i["url"]], "../") for i in v)
        return f"""
      <section class="panel news-day" aria-labelledby="{id_}">
        <div class="panel-head"><h2 id="{id_}">{name}</h2><span class="muted small"><span class="news-count">{len(v)}</span>本</span></div>
        <ul class="news-list">{lis}</ul>
      </section>""" if v else ""

    def link(x: date | None, text: str) -> str:
        return f'<a href="{x}.html">{text.format(f"{x.month}月{x.day}日")}</a>' if x else "<span></span>"

    pager = f'<nav class="news-pager" aria-label="前後の日">{link(older, "← {}")}<a href="./">日付の一覧</a>{link(newer, "{} →")}</nav>'
    ymd = f"{d.year}年{d.month}月{d.day}日"
    heads = headlines(day, 3)
    title = f"{ymd}の{news}まとめ" + (f"｜{heads[0]}" if heads else "") + f"｜{BRAND}"
    desc = f"{ymd}の{about}のニュース{len(items)}本のまとめ。" + "".join(f"{h}。" for h in heads)
    body = f"""    <nav class="crumbs small"><a href="../{nav["home"]}">カレンダー</a> › <a href="../{pre}news.html">{news}</a> › {d.month}月{d.day}日</nav>
    <h1>{ymd}（{DOW[d.weekday()]}）の{news}</h1>
    <p class="lead">この日に国内外の媒体が伝えた、{about}に関する主な見出し{len(items)}本です。会社名を押すと決算発表日のページが開きます。最新のニュースは<a href="../{pre}news.html">{news}</a>で見られます。</p>
    {pager}
    <div class="news-page">
      <div class="news-main">{digest_panel(day.get("digest", {}), comp, "この日のポイント", "../")}{filters_html(topic_order(industry))}{section("big-h", "重要なニュース", big)}{section("rest-h", "そのほかのニュース" if big else "この日のニュース", rest)}
      </div>
      <aside class="news-side" aria-label="この日のまとめ">
      <section class="panel news-sum" aria-labelledby="sum-h">
        <div class="panel-head"><h2 id="sum-h">この日のまとめ</h2><span class="muted small">{len(items)}本</span></div>
        <div class="next-body"><p>{esc(t_txt)}</p>{f'<p class="news-cos"><span class="muted small">よく出た会社</span>{co_html}</p>' if co_html else ""}</div>
      </section>
      </aside>
      <div class="news-notes">{pager}
{notes_html(industry)}
      </div>
    </div>
    <script src="../news.js?v=5" defer></script>"""
    return quiet(page_shell(title, desc, f"{SITE}{pre}news/{d}.html", body, industry=industry))   # ほとんどが他の媒体の見出しなので、検索に出さない


def index_page(days: list[dict], industry: str = "chip") -> str:
    nav = INDUSTRY_NAV[industry]
    pre, news, about = nav["pre"], nav["news"], subject(industry)
    examples = INDUSTRY_NEWS[industry]["examples"] if industry in INDUSTRY_NEWS else "輸出規制、株価・決算、メモリ、製造装置"
    months: dict[str, list[dict]] = {}
    for x in days:
        d = date.fromisoformat(x["date"])
        months.setdefault(f"{d.year}年{d.month}月", []).append(x)
    html = ""
    for n, (m, v) in enumerate(months.items()):
        lis = "".join(f'<li><a href="{x["date"]}.html">{jp_date(date.fromisoformat(x["date"]))}</a><span class="muted small">{len(x["items"])}本</span>'
                      f'<p>{esc("／".join(headlines(x, 2)))}</p></li>' for x in v)
        html += f"""
      <section class="panel" aria-labelledby="m-{n}">
        <div class="panel-head"><h2 id="m-{n}">{m}</h2></div>
        <ul class="news-index">{lis}</ul>
      </section>"""
    body = f"""    <nav class="crumbs small"><a href="../{nav["home"]}">カレンダー</a> › <a href="../{pre}news.html">{news}</a> › 日付の一覧</nav>
    <h1>{news}の過去の記録</h1>
    <p class="lead">{about}のニュースを、日ごとに残しています。その日が終わると1ページ増えます。</p>
    <div class="news-page one">{html}
    </div>"""
    return page_shell(f"{news}の過去の記録（日付の一覧）｜{BRAND}",
                      f"{about}のニュースを日ごとにまとめた記録です。{examples}などの出来事を、日付からさかのぼって確認できます。",
                      f"{SITE}{pre}news/", body, industry=industry)


def update(store: dict, companies: list[dict], digest: dict, trans: dict, importance: dict, keep: timedelta,
           docs: Path = DOCS, industry: str = "chip") -> list[date]:
    """日ごとのファイルとページを作り直し、ページのある日を新しい順に返す。"""
    pre = INDUSTRY_NAV[industry]["pre"]
    data, out = docs / "data" / ("news" if industry == "chip" else f"news_{industry}"), docs / f"{pre}news"
    save(store, digest, trans, importance, keep, data)
    today = _day(store["generated_at"])
    days = [load_json(p, {}) for p in sorted(data.glob("????-??-??.json"), reverse=True)]
    days = [x for x in days if x["items"] and date.fromisoformat(x["date"]) < today]
    # データには全部の見出しを残し、ページには選んだものだけを載せる
    days = [dict(x, items=on_page(x["items"], {i["url"]: i["imp"] for i in x["items"] if "imp" in i},
                                  {i["url"]: i["ja"] for i in x["items"] if "ja" in i})) for x in days]
    days = [x for x in days if x["items"]]
    if not days:
        return []
    comp = {c["id"]: c["name"] for c in companies}
    dates = [date.fromisoformat(x["date"]) for x in days]
    out.mkdir(exist_ok=True)
    for old in out.glob("????-??-??.html"):   # 載せる見出しがなくなった日（規約で媒体を外したときなど）のページは残さない
        if old.stem not in {str(d) for d in dates}:
            old.unlink()
    for n, x in enumerate(days):
        html = day_page(x, comp, dates[n + 1] if n + 1 < len(days) else None, dates[n - 1] if n else None, industry)
        (out / f"{x['date']}.html").write_text(html, encoding="utf-8")
    (out / "index.html").write_text(index_page(days, industry), encoding="utf-8")
    sm = docs / "sitemap.xml"
    if sm.exists():   # 決算の更新を待たずに、一覧の更新日を直す
        s = re.sub(rf"  <url>\s*<loc>{re.escape(SITE)}(?:[a-z]+-)?news/.*?</url>\n", "", sm.read_text(encoding="utf-8"), flags=re.S)
        sm.write_text(s.replace("</urlset>", f"{news_urls(docs)}\n</urlset>"), encoding="utf-8")
    return dates
