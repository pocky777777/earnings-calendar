"""一時ブランチ用: 決算日が決まっていない会社のIRページから、1〜4月の日付のある行を広めに拾って記録に出す。"""
import json, re, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from scraper import fetch, audit
from scraper.extract import html_to_lines
i, n = map(int, sys.argv[1].split("/"))
cs = json.load(open("companies.json"))["companies"]; d = json.load(open("docs/data/earnings.json"))
nx = audit.next_events(d["events"])
mine = [c for c in cs if c["id"] not in nx or nx[c["id"]]["status"] == "estimated" or nx[c["id"]].get("approx")][i-1::n]
CAL = re.compile(r"カレンダー|スケジュール|IR ?予定|calend[ae]r|schedule|ir_?event|/events?\b|financial-?dates|key-?dates", re.I)
NOTE = re.compile(r"決算発表(の)?(予定)?日|to (report|announce|release|host).*(result|earning)|(result|earning).*(date|conference call)", re.I)
IR = re.compile(r"\bIR\b|投資家|株主|investor|/ir(/|\.|$)|/investors?(/|\.|$)", re.I)
BAD = re.compile(r"\.(pdf|ics|zip|xlsx?|docx?|pptx?|mp4|jpe?g|png)($|\?)|mailto:|twitter|facebook|linkedin|youtube|instagram", re.I)
JP = re.compile(r"(2027\s*[年/.\-]\s*0?[1-4]\s*[月/.\-]\s*\d{1,2}|(?<![\d/.])0?[1-4]月\s*\d{1,2}\s*日|2027\s*年\s*0?[1-4]\s*月|(?<!\d)0?[1-4]月\s*[上中下]旬|(?<![\d/.])0?[1-4][/.]\d{1,2}(?![\d/.]))")
MON = r"(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?)"
EN = re.compile(rf"(\b{MON}\.?\s+\d{{1,2}}(st|nd|rd|th)?,?\s+2027|\b\d{{1,2}}(st|nd|rd|th)?\.?\s+{MON}\.?,?\s+2027|2027-0[1-4]-\d\d|\b\d{{1,2}}[./]0?[1-4][./]2027|\b0?[1-4]/\d{{1,2}}/2027)", re.I)
KJ = re.compile(r"決算|業績発表|短信|四半期")
KE = re.compile(r"result|earning|quarter|annual report|full[- ]year|interim|q[1-4]\b|fy ?20?2[67]", re.I)
def site(u):
    p = urlparse(u).netloc.split(":")[0].split(".")
    return ".".join(p[-3:] if len(p) > 2 and len(p[-2]) <= 3 else p[-2:])
def snip(html, lang):
    ls = [" ".join(x.split()) for x in html_to_lines(html)]; ls = [x for x in ls if x]
    D, K = (JP, KJ) if lang == "ja" else (EN, KE); out = []
    for k, x in enumerate(ls):
        m = D.search(x)
        if not m: continue
        ctx = x if K.search(x) else " | ".join(ls[max(0, k-1):k+3])
        if not K.search(ctx): continue
        p = ctx.find(m[0]); s = ctx[max(0, p-60):p+110]
        if s not in out: out.append(s)
    return out
lock = threading.Lock()
def one(c):
    base = c["ir_url"]; own = site(base); q = [(0, base)] + [(0, s["url"]) for s in c.get("sources", []) if "finance.yahoo" not in s["url"]]
    q.append((3, "{0.scheme}://{0.netloc}/".format(urlparse(base)))); seen, err, cal, found = set(), [], [], []
    guessed = False
    while q and len(seen) < 11:
        q.sort(key=lambda t: t[0]); pr, u = q.pop(0)
        if u in seen: continue
        seen.add(u)
        try:
            if not fetch._allowed(u): err.append("robots"); continue
            h = fetch._get_plain(u)
        except Exception as e:
            err.append(re.sub(r"https?://\S+", "", str(e))[:30]); 
            if "403" in str(e) and len(seen) == 1: break
            continue
        finally: time.sleep(1.5)
        for s in snip(h, c["lang"]):
            found.append((u, s))
        if CAL.search(urlparse(u).path): cal.append(u)
        if len(found) >= 6: break
        for a in BeautifulSoup(h, "html.parser").find_all(["a", "iframe"]):
            v = a.get("href") or a.get("src")
            if not v: continue
            v = urljoin(u, v).split("#")[0]; t = a.get_text(" ", strip=True)[:80]
            if not v.startswith("http") or v in seen or BAD.search(v): continue
            if site(v) != own and not re.search(r"eir-parts|irpocket|xj-storage|pronexus|q4web|q4inc|irbank_|net-ir|ir\.", v): continue
            pa = urlparse(v).path
            r = 1 if CAL.search(t) or CAL.search(pa) else 1.5 if NOTE.search(t) else 2 + min(len(pa), 60)/100 if IR.search(t) or IR.search(pa) else None
            if r and not any(v == x for _, x in q): q.append((r, v))
        if not q and not guessed and not cal and c["lang"] == "ja":
            guessed = True; b = "{0.scheme}://{0.netloc}".format(urlparse(base))
            q += [(4, b + x) for x in ("/ir/calendar/", "/ir/schedule/", "/ir/calendar.html", "/ir/")]
    with lock: R[c["id"]] = {"found": found, "err": err, "cal": cal, "seen": len(seen)}
R = {}
with ThreadPoolExecutor(16) as p: list(p.map(lambda c: (one(c) if True else 0), mine))
end = time.monotonic() + 65*60
for c in mine:
    r = R.get(c["id"]) or {"found": [], "err": ["x"], "cal": [], "seen": 0}
    if not r["found"] and "robots" not in r["err"] and not any("403" in e for e in r["err"]) and time.monotonic() < end:
        u = (r["cal"] + [c["ir_url"]])[0]
        try:
            h = fetch.get(u, render=True); r["found"] = [(u, s) for s in snip(h, c["lang"])]; r["err"].append("R")
        except Exception as e: r["err"].append("R:" + str(e)[:20])
for c in mine:
    r = R.get(c["id"]) or {}
    print("@@" + json.dumps([c["id"], [[u, s] for u, s in r.get("found", [])[:7]], sorted(set(r.get("err", [])))[:3], r.get("cal", [])[:2], r.get("seen")], ensure_ascii=False))
fetch.close()
