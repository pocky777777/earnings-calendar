"""候補の会社が今も上場しているか、Yahoo に決算日があるか、IRの予定表が読めるかを試す（データは更新しない）。"""
import json,re,sys
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urljoin
import yfinance as yf
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.extract import extract_candidates,html_to_lines
from scraper.schedule import extract_schedule
today=datetime.now().date()
for l in (["SKYD x"] if sys.argv[1]=="0" else []):
    i,u=l.split()
    sym=i+".T" if re.fullmatch(r"\d{4}|\d{3}[A-Z]",i) else i
    r={"id":i}
    try:
        t=yf.Ticker(sym); x=t.info
        r.update(n=x.get("longName"),cap=x.get("marketCap"),web=x.get("website"),ir=x.get("irWebsite"),est=x.get("isEarningsDateEstimate"),cur=x.get("currency"))
        ts=x.get("earningsTimestampStart") or x.get("earningsTimestamp")
        r["next"]=datetime.fromtimestamp(ts,timezone.utc).isoformat()[:16] if ts else None
        rt=x.get("regularMarketTime"); r["last"]=datetime.fromtimestamp(rt,timezone.utc).isoformat()[:10] if rt else None
        d=t.get_earnings_dates(limit=8)
        r["past"]=[str(k)[:16] for k in d.index] if d is not None else None
        r["eps"]=[[None if v!=v else v for v in row] for row in d.iloc[:, :2].values.tolist()][:4] if d is not None else None
        h=t.history(start="2026-09-15",auto_adjust=False)
        r["px"]={str(k)[5:10]:round(float(v),2) for k,v in h["Close"].items()}
    except Exception as e: r["err"]=str(e)[:100]
    print("Y "+json.dumps(r,ensure_ascii=False),flush=True)
if len(sys.argv)>1:
  for l in Path("scripts/cand.txt").read_text().splitlines()[int(sys.argv[1])::8]:
    i,u=l.split()
    if len(u)<12: continue
    jp=bool(re.fullmatch(r"\d{4}|\d{3}[A-Z]",i)); seen=set(); out=[]
    def tryu(url,render,depth):
        if (url,render) in seen or len(seen)>7: return
        seen.add((url,render))
        try: h=fetch.get(url,render=render)
        except Exception as e: out.append([url,render,"X "+str(e)[:60]]); return
        lines=html_to_lines(h)
        a=[c for c in extract_candidates(lines,"ja" if jp else "en",today)]
        b=extract_schedule(lines,today); b2=extract_schedule(lines,today,date_line="after")
        f=lambda cs:sorted({c.date.isoformat()+("" if getattr(c,'scheduled',True) else "x") for c in cs})[-5:]
        out.append([url,render,f(a),f(b),f(b2)])
        if depth:
            s=BeautifulSoup(h,"html.parser"); ls=[]
            for e in s.find_all("a",href=True):
                t=e.get_text(" ",strip=True)
                if re.search(r"カレンダー|スケジュール|calendar|schedule|events",t+" "+e["href"],re.I):
                    v=urljoin(url,e["href"]).split("#")[0]
                    if v not in ls and v.startswith("http"): ls.append(v)
            for v in ls[:2]: tryu(v,False,0); tryu(v,True,0)
    tryu(u,False,1)
    if len(seen)==1: tryu(u,True,1)
    print("I "+json.dumps([i,out],ensure_ascii=False),flush=True)
fetch.close()
