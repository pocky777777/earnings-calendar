"""調査用その2。読めるサイトの予定ページの全文と、Yahoo・配信会社の予定を保存する（データは更新しない）。"""
import json, re, sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.extract import html_to_lines
from scraper.results import quote_symbol
from scraper.update import CONFIG

shard, total = int(sys.argv[1]), int(sys.argv[2])
out = Path("probe2"); out.mkdir(exist_ok=True)
allc = json.loads(CONFIG.read_text())["companies"]
cos = [c for c in allc if c.get("manual")]
CAL = re.compile(r"calendar|calender|key dates|financial dates|カレンダー|スケジュール|IR日程|IR予定|irschedule|ir-events|ir_event", re.I)
EV = re.compile(r"event|presentation|webcast|イベント|説明会", re.I)
IR = re.compile(r"investor|\bIR\b|投資家|株主|/ir\b", re.I)
NEWS = re.compile(r"press.?release|news|ニュース|お知らせ|リリース", re.I)
BAD = re.compile(r"\.(pdf|zip|xlsx?|ics|mp4|jpg|png)$|/careers|event-details|/product|/service|/training|linkedin|facebook|login", re.I)
site = lambda u: ".".join(urlparse(u).netloc.split(".")[-2:])
def base(u): p = urlparse(u); return f"{p.scheme}://{p.netloc}/"

def look(url, render):
    try: html = fetch.get(url, render=render)
    except Exception as e: return {"url": url, "render": render, "error": str(e)[:160]}, None
    return {"url": url, "render": render, "lines": [l[:400] for l in html_to_lines(html)][:1500]}, html

if shard == 0:   # Yahoo と配信会社
    import yfinance as yf
    y = {}
    for c in allc:
        s = quote_symbol(c)
        if not s: continue
        try:
            i = yf.Ticker(s).info
            y[c["id"]] = {k: i.get(k) for k in ("earningsTimestamp", "earningsTimestampStart", "earningsTimestampEnd", "earningsCallTimestampStart", "isEarningsDateEstimate")}
        except Exception as e: y[c["id"]] = {"error": str(e)[:100]}
    (out / "_yahoo.json").write_text(json.dumps(y, indent=1))
    w = {}
    for u in ["https://www.prnewswire.com/rss/financial-services-latest-news/conference-call-announcements-list.rss",
              "https://www.prnewswire.com/rss/financial-services-latest-news/earnings-list.rss",
              "https://www.prnewswire.com/news-releases/financial-services-latest-news/conference-call-announcements-list/?page=1&pagesize=100",
              "https://www.globenewswire.com/rss/list", "https://www.globenewswire.com/RssFeed/subjectcode/7-Calendar%20of%20Events/feedTitle/GlobeNewswire%20-%20Calendar%20of%20Events",
              "https://www.globenewswire.com/RssFeed/subjectcode/13-Earnings%20Releases%20And%20Operating%20Results/feedTitle/GlobeNewswire%20-%20Earnings%20Releases%20And%20Operating%20Results",
              "https://www.globenewswire.com/en/search/subject/cal", "https://www.businesswire.com/newsroom", "https://www.businesswire.com/robots.txt",
              "https://www.prnewswire.com/robots.txt", "https://www.globenewswire.com/robots.txt"]:
        try: w[u] = fetch.get(u)[:60000]
        except Exception as e: w[u] = "ERR " + str(e)[:200]
    (out / "_wires.json").write_text(json.dumps(w, indent=1))
else:
    for c in cos[shard - 1::total - 1]:
        old = json.loads(Path(f"probe_out/{c['id']}.json").read_text())["pages"]
        if all("403" in p.get("error", "") or "429" in p.get("error", "") for p in old): continue
        pages, seen, n = [], set(), 0
        todo = [(2, c["ir_url"])] + ([(9, base(c["ir_url"]))])
        for p in old:   # 前回日付が取れたページは先に見る
            if p.get("before") or p.get("after") or (CAL.search(p["url"]) and not p.get("error")): todo.append((0, p["url"]))
        while todo and n < 9:
            todo.sort(key=lambda t: t[0]); _, url = todo.pop(0)
            if url in seen or BAD.search(url): continue
            seen.add(url); n += 1
            r, html = look(url, False)
            pages.append(r)
            if html is None and "robots" in r["error"]: continue
            r2, h2 = look(url, True)
            if h2 and (html is None or r2["lines"] != r["lines"]): pages.append(r2)
            html = h2 or html
            if not html: continue
            for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
                t = a.get_text(" ", strip=True)[:60]; u = urljoin(url, a["href"]).split("#")[0]
                if not u.startswith("http") or u in seen or site(u) != site(url) or BAD.search(u): continue
                s = t + " " + urlparse(u).path
                p = 1 if CAL.search(s) else 3 if EV.search(s) and IR.search(s + url) else 4 if IR.search(s) else 5 if NEWS.search(t) and len(t) < 30 else None
                if p and (p, u) not in todo: todo.append((p, u))
        (out / f"{c['id']}.json").write_text(json.dumps(pages, ensure_ascii=False, indent=0))
        print(c["id"], [(p["url"], p["render"], p.get("error") or len(p["lines"])) for p in pages], flush=True)
fetch.close()
