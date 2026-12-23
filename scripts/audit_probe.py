"""決算日の総点検のための一時的な収集（main には入れない）。"""
import json, sys, threading, time
from datetime import datetime
from pathlib import Path
from scraper import fetch
from scraper.extract import extract_candidates, find_follow_links, html_to_lines
from scraper.results import quote_symbol
from scraper.schedule import extract_schedule
from scraper.update import CONFIG, JST

today = datetime.now(JST).date()
cs = json.loads(CONFIG.read_text(encoding="utf-8"))["companies"]
out = Path("audit_out"); out.mkdir(exist_ok=True)

def yahoo():
    import yfinance as yf
    r = {}
    for c in cs:
        s = quote_symbol(c)
        if not s: continue
        try:
            t = yf.Ticker(s); i = t.info
            row = {"start": i.get("earningsTimestampStart"), "end": i.get("earningsTimestampEnd"), "ts": i.get("earningsTimestamp"), "est": i.get("isEarningsDateEstimate")}
            try:
                df = t.get_earnings_dates(limit=16)
                row["dates"] = [] if df is None else [str(x) for x in df.index]
            except Exception as e: row["err"] = str(e)[:80]
            r[c["id"]] = row
        except Exception as e: r[c["id"]] = {"err": str(e)[:80]}
        time.sleep(.4)
        (out / "yahoo.json").write_text(json.dumps(r))

def pages():
    r = {}
    for c in cs:
        if c.get("manual"): continue
        rows = []
        for src in c["sources"]:
            try:
                html = fetch.get(src["url"], render=src.get("render", False), tls_legacy=src.get("tls_legacy", False))
            except Exception as e:
                rows.append({"url": src["url"], "err": str(e)[:200]}); continue
            ps = [(src["url"], html)]
            for l in (find_follow_links(html, src["follow"], src["url"]) if src.get("follow") else []):
                try: ps.append((l, fetch.get(l, render=src.get("render_follow", False), tls_legacy=src.get("tls_legacy", False))))
                except Exception as e: rows.append({"url": l, "err": str(e)[:200]})
            for u, p in ps:
                lines = html_to_lines(p)
                f = extract_schedule if src.get("style") == "calendar" else extract_candidates
                a = (today,) if src.get("style") == "calendar" else (c["lang"], today)
                rows.append({"url": u, "lines": [str(x)[:400] for x in lines][:1500],
                             "cands": [[str(k.date), k.time, k.label, k.approx, k.scheduled, k.context[:200]] for k in f(lines, *a, date_line=src.get("date_line", "before"))]})
        r[c["id"]] = rows
        (out / "pages.json").write_text(json.dumps(r, ensure_ascii=False))

t = threading.Thread(target=yahoo); t.start(); pages(); t.join(); fetch.close()
