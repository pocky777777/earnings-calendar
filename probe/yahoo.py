import json,time,yfinance as yf
from cos import ROWS
o={}
for r in ROWS:
    c=r[0]; s=c+'.T' if r[3]=='JP' else c
    if c=='9035': s='9035.F'
    try:
        t=yf.Ticker(s); i=t.info
        x={k:i.get(k) for k in('longName','marketCap','earningsTimestampStart','earningsTimestampEnd','isEarningsDateEstimate')}
        try:
            d=t.get_earnings_dates(limit=12); x['d']=[] if d is None else [str(z) for z in d.index]
        except Exception as e: x['e']=str(e)[:80]
        h=t.history(period='1mo'); x['last']=[str(h.index[-1])[:10],round(float(h.Close.iloc[-1]),2)] if len(h) else None
    except Exception as e: x={'err':str(e)[:80]}
    o[c]=x; json.dump(o,open('probe/yahoo.json','w'),ensure_ascii=False,indent=0); time.sleep(.4)
