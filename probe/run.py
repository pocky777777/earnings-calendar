import json, time, sys
import yfinance as yf
out={}
for s in open('probe/cands.txt').read().split():
    r={}
    try:
        t=yf.Ticker(s)
        h=t.history(start='2026-09-20',auto_adjust=False)
        r['last']=[str(h.index[-1].date()),float(h.Close.iloc[-1]),float(h.Close.iloc[0])] if len(h) else None; r['hist']={str(a.date()):round(float(b),3) for a,b in zip(h.index,h.Close) if b==b}
        try:
            i=t.info
            for k in ('longName','marketCap','website','irWebsite','currency','exchangeTimezoneName','totalRevenue','lastFiscalYearEnd','longBusinessSummary','earningsTimestampStart','earningsTimestamp','isEarningsDateEstimate'):
                r[k]=i.get(k)
            r['longBusinessSummary']=(r['longBusinessSummary'] or '')[:300]
        except Exception as e: r['ierr']=str(e)
        try:
            d=t.get_earnings_dates(limit=12)
            r['dates']=[[str(x),None if y!=y else float(y),None if z!=z else float(z)] for x,y,z in zip(d.index,d['EPS Estimate'],d['Reported EPS'])] if d is not None else []
        except Exception as e: r['derr']=str(e)
    except Exception as e: r['err']=str(e)
    out[s]=r; time.sleep(.4)
json.dump(out,open('probe/out2.json','w'),ensure_ascii=False,indent=1)
with open('probe/sites2.txt','w') as f:
    for s,r in out.items():
        if s.endswith('.T') and r.get('website'): f.write(f"{s[:-2]} {r['website']} ja\n")
# 2
# sw2
