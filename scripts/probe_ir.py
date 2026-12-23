"""手入力の会社のIRページを実際に開き、決算の日付が取れるページを探す（調査用。データは更新しない）。"""
import json, re, sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.extract import extract_candidates, html_to_lines
from scraper.update import CONFIG

shard, total = int(sys.argv[1]), int(sys.argv[2])
today = datetime.now(ZoneInfo("Asia/Tokyo")).date()
out = Path("probe_out"); out.mkdir(exist_ok=True)
CAL = re.compile(r"event|calendar|key dates|financial dates|カレンダー|スケジュール|日程|予定", re.I)
NEWS = re.compile(r"press release|news|ニュース|お知らせ|リリース", re.I)
cos = [c for c in json.loads(CONFIG.read_text())["companies"] if c.get("manual")]

def site(u): return ".".join(urlparse(u).netloc.split(".")[-3:])

def look(url, lang, render):
    r = {"url": url, "render": render}
    try:
        html = fetch.get(url, render=render)
    except Exception as e:
        r["error"] = str(e)[:160]; return r, None
    lines = html_to_lines(html)
    r["chars"] = sum(map(len, lines))
    for mode in ("before", "after"):
        r[mode] = [[c.date.isoformat(), c.time, c.label, c.scheduled, c.approx, c.context[:120]]
                   for c in extract_candidates(lines, lang, today, date_line=mode)]
    r["lines"] = [l[:240] for l in lines if re.search(r"20\d\d|\d月|Jan|Feb|Mar|Apr", l)][:120]
    return r, html

for c in cos[shard::total]:
    pages, seen = [], set()
    todo = [(0, c["ir_url"])] + [(0, s["url"]) for s in c.get("sources") or []]
    n = 0
    while todo and n < 6:
        todo.sort(key=lambda t: t[0])
        _, url = todo.pop(0)
        if url in seen: continue
        seen.add(url); n += 1
        r, html = look(url, c["lang"], False)
        pages.append(r)
        if html is None or r["chars"] < 1500 or not (r["before"] or r["after"]):
            if not (html is None and "robots" in r["error"]):
                r2, h2 = look(url, c["lang"], True)
                pages.append(r2)
                html = h2 or html
        if not html: continue
        k = 0
        for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
            t = a.get_text(" ", strip=True)[:80]; u = urljoin(url, a["href"]).split("#")[0]
            if not u.startswith("http") or u in seen or site(u) != site(url) or u.endswith(".pdf"): continue
            p = 1 if CAL.search(t) or re.search(r"event|calendar|schedule", u, re.I) else 3 if NEWS.search(t) and len(t) < 40 else None
            if p and k < 12: todo.append((p, u)); k += 1
    (out / f"{c['id']}.json").write_text(json.dumps({"id": c["id"], "name": c["name"], "pages": pages}, ensure_ascii=False, indent=1))
    print(c["id"], [(p["url"], p["render"], p.get("error") or len(p["before"])) for p in pages], flush=True)
fetch.close()
