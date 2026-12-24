"""4業種の決算日の点検のための一時的な収集（main には入れない）。"""
import json, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.extract import extract_candidates, html_to_lines
from scraper.results import quote_symbol
from scraper.schedule import extract_schedule
from scraper.update import CONFIG, JST

today = datetime.now(JST).date()
cs = [c for c in json.loads(CONFIG.read_text(encoding="utf-8"))["companies"] if c.get("industry") in ("retail", "bank", "cyber", "quantum")]
cs.sort(key=lambda c: c["industry"] != "retail")
out = Path("audit_out"); out.mkdir(exist_ok=True)
CAL = re.compile(r"カレンダー|スケジュール|予定|calendar|schedule|calender", re.I)
NEWS = re.compile(r"決算発表(?:予定)?日|to (?:report|announce|release|host).*(?:results|earnings)|(?:results|earnings).*(?:date|conference call)|sets? date", re.I)
R = {}; lock = threading.Lock()

def yahoo():
    import yfinance as yf
    r = {}
    for c in cs:
        s = quote_symbol(c)
        if not s: continue
        try:
            t = yf.Ticker(s); i = t.info
            row = {k: i.get(v) for k, v in (("start", "earningsTimestampStart"), ("end", "earningsTimestampEnd"), ("ts", "earningsTimestamp"), ("est", "isEarningsDateEstimate"))}
            try:
                df = t.get_earnings_dates(limit=12)
                row["dates"] = [] if df is None else [str(x) for x in df.index]
            except Exception as e: row["err"] = str(e)[:80]
            r[c["id"]] = row
        except Exception as e: r[c["id"]] = {"err": str(e)[:80]}
        time.sleep(.4)
        (out / "yahoo.json").write_text(json.dumps(r))

def row(c, url, html, style=None, dl="before"):
    lines = html_to_lines(html)
    f = extract_schedule if style == "calendar" else extract_candidates
    a = (today,) if style == "calendar" else (c["lang"], today)
    try: k = [[str(k.date), k.time, k.label, k.approx, k.scheduled, k.context[:200]] for k in f(lines, *a, date_line=dl)]
    except Exception as e: k = [["ERR", str(e)[:80]]]
    return {"url": url, "lines": [str(x)[:600] for x in lines][:1500], "cands": k}

def links(html, base):
    a, b = [], []
    for x in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        u = urljoin(base, x["href"]).split("#")[0]; t = x.get_text(" ", strip=True)
        if not u.startswith("http") or u.lower().endswith((".pdf", ".ics", ".zip")): continue
        if CAL.search(t) or CAL.search(urlparse(u).path): a += [u] if u not in a else []
        elif NEWS.search(t): b += [u] if u not in b else []
    return a[:3] + b[:2]

def plain(c):
    rows = []; seen = set()
    todo = [(s["url"], s) for s in c.get("sources", [])] + [(c["ir_url"], {})]
    depth = {u: 0 for u, _ in todo}
    while todo and len(seen) < 8:
        u, s = todo.pop(0)
        if u in seen or "finance.yahoo" in u: continue
        seen.add(u)
        try:
            if not fetch._allowed(u): rows.append({"url": u, "err": "robots"}); continue
            html = fetch._get_plain(u)
        except Exception as e: rows.append({"url": u, "err": str(e)[:200]}); time.sleep(2); continue
        rows.append(row(c, u, html, s.get("style"), s.get("date_line", "before")))
        if depth[u] < 2:
            for l in links(html, u):
                if l not in depth: depth[l] = depth[u] + 1; todo.append((l, {}))
        time.sleep(2.5)
    with lock:
        R[c["id"]] = rows; (out / "pages.json").write_text(json.dumps(R, ensure_ascii=False))

def future(rows): return any(k[0] >= str(today) for r in rows for k in r.get("cands", []) if k[0] != "ERR")

t = threading.Thread(target=yahoo); t.start()
with ThreadPoolExecutor(16) as ex: list(ex.map(plain, cs))
print("plain done", sum(future(v) for v in R.values()), len(R), flush=True)
end = time.time() + 45 * 60
for c in cs:
    if time.time() > end: print("time", c["id"]); break
    rows = R[c["id"]]
    urls = [s["url"] for s in c.get("sources", []) if s.get("render")]
    if not future(rows) and not urls:
        if any("HTTP 403" in r.get("err", "") for r in rows): continue
        cal = [r["url"] for r in rows if CAL.search(urlparse(r["url"]).path)]
        urls = cal[:1] or [c["ir_url"]]
    for u in urls:
        try: r = row(c, u, fetch.get(u, render=True))
        except Exception as e: r = {"url": u, "err": str(e)[:200]}
        r["render"] = True; rows.append(r)
    (out / "pages.json").write_text(json.dumps(R, ensure_ascii=False))
t.join(); fetch.close()
