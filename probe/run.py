import json, time, sys
import yfinance as yf
out={}
for s in open('probe/cands.txt').read().split():
    r={}
    try:
        t=yf.Ticker(s)
        h=t.history(period='1mo')
        r['last']=[str(h.index[-1].date()),float(h.Close.iloc[-1]),float(h.Close.iloc[0])] if len(h) else None
        try:
            i=t.info
            for k in ('longName','marketCap','website','irWebsite','currency','exchangeTimezoneName','totalRevenue','lastFiscalYearEnd','longBusinessSummary'):
                r[k]=i.get(k)
            r['longBusinessSummary']=(r['longBusinessSummary'] or '')[:300]
        except Exception as e: r['ierr']=str(e)
        try:
            d=t.get_earnings_dates(limit=12)
            r['dates']=[[str(x),None if y!=y else float(y),None if z!=z else float(z)] for x,y,z in zip(d.index,d['EPS Estimate'],d['Reported EPS'])] if d is not None else []
        except Exception as e: r['derr']=str(e)
    except Exception as e: r['err']=str(e)
    out[s]=r; time.sleep(1)
json.dump(out,open('probe/out.json','w'),ensure_ascii=False,indent=1)
