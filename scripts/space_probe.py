"""一時的な調べもの（宇宙・防衛の候補の会社。main には入れない）。"""
import json, re, sys, time
from datetime import date
from urllib.parse import urljoin
from scraper import fetch
from scraper.extract import extract_candidates, html_to_lines
from scraper.schedule import extract_schedule
import yfinance as yf
JP = "7011 7013 9348 186A 290A 402A 464A 5595 9412 6701 278A 6232 7721 6946 6208 4274 6203 5631 7224 7014 7003 6703 4403 4275 6807 6507 5572 3402 9433 6965 6674 5726 5727 9233 7980 2768 6486 6838 5189 6376 6016".split()
US = "SPCX RKLB FLY LUNR VOYG SPCE ASTS PL BKSY HAWK SATL SPIR SIDU MNTS RDW YSS KRMN VSAT ECHO SATS TSAT GILT NSTR QSPC BA LMT RTX NOC GD LHX HII LDOS BAH CACI KTOS AVAV PLTR ONDS RCAT UMAC SWMR AVEX AADX LYNX ARXS MRCY XTND GE HWM HEI TDG HON HONA CW MOG-A LOAR TXT AXON BWXT ATI HXL CRS TDY ESLT".split()
IN = "MDA.TO AVIO.MI OHB.DE ETL.PA SESG.PA BA.L RR.L BAB.L QQ.L AIR.PA SAF.PA HO.PA AM.PA RHM.DE HAG.DE R3NK.DE TKMS.DE SAAB-B.ST KOG.OL LDO.MI FCT.MI CSG.AS 012450.KS 079550.KS 064350.KS 047810.KS 272210.KS 042660.KS 329180.KS 099320.KQ 462350.KQ 600118.SS 600760.SS 1045.HK BEL.NS HAL.NS EXENS.PA".split()
ALL = [s + ".T" for s in JP] + US + IN
n, k = map(int, sys.argv[1:3])
WORD = re.compile(r"カレンダー|スケジュール|calend|events|schedule|IRイベント", re.I)
IRW = re.compile(r"投資家|株主|IR情報|^\s*IR\s*$|investor", re.I)
def links(html, base, rx):
    out = []
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html, re.S | re.I):
        t = re.sub(r"<[^>]+>", " ", m[2]).strip()
        if rx.search(t) or rx.search(m[1]):
            u = urljoin(base, m[1])
            if u.startswith("http") and u not in out and not re.search(r"\.(pdf|ics)$|google|twitter|facebook", u): out.append(u)
    return out
def test(url, lang):
    r = {"url": url}
    for render in (False, True):
        try: h = fetch.get(url, render=render)
        except Exception as e: r["err" + str(int(render))] = str(e)[:70]; continue
        L = html_to_lines(h)
        a = [(c.date.isoformat(), c.time, c.scheduled, c.label) for c in extract_candidates(L, lang, date.today())][-6:]
        b = [(c.date.isoformat(), c.time) for c in extract_schedule(L, date.today())][-6:]
        r["r" + str(int(render))] = {"n": a, "cal": b}
        r["html"] = h
        if a or b: break
    return r
for s in ALL[k::n]:
    o = {"s": s}
    try:
        t = yf.Ticker(s); i = t.info
        for f in "longName marketCap currency website irWebsite fullExchangeName quoteType earningsTimestampStart isEarningsDateEstimate regularMarketPrice".split(): o[f] = i.get(f)
        try:
            d = t.get_earnings_dates(limit=12)
            o["dates"] = [] if d is None else [(x.strftime("%Y-%m-%d %H:%M %z"), None if e != e else e, None if q != q else q) for x, e, q in zip(d.index, d["EPS Estimate"], d["Reported EPS"])]
        except Exception as e: o["derr"] = str(e)[:80]
        try:
            h = t.history(period="4mo")["Close"].dropna(); o["px"] = {x.strftime("%m%d"): round(float(v), 3) for x, v in h.items()}
        except Exception as e: o["herr"] = str(e)[:80]
    except Exception as e: o["yerr"] = str(e)[:120]
    print("YF " + json.dumps(o, ensure_ascii=False), flush=True)
    lang = "ja" if s.endswith(".T") else "en"
    if o.get("website"):
        res, seen = [], set()
        def visit(u):
            if u in seen or len(seen) >= 6: return ""
            seen.add(u); r = test(u, lang); h = r.pop("html", ""); res.append(r); return h
        base = o["website"].rstrip("/") + "/"
        h = visit(base)
        irs = links(h, base, IRW)[:1] or [base + ("ir/" if lang == "ja" else "investors")]
        h2 = visit(irs[0])
        for u in (links(h2, irs[0], WORD) or links(h, base, WORD))[:3]: visit(u)
        print("IR " + json.dumps({"s": s, "res": res}, ensure_ascii=False), flush=True)
fetch.close()
