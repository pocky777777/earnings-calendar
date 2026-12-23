import json,time,yfinance as yf
S="""6474.T 6302.T 6724.T 6480.T 6965.T 0300.HK 000333.SZ BB.TO QXO RRX""".split()

o={}
for s in S:
    t=yf.Ticker(s); r={}
    try:
        i=t.info; r={k:i.get(k) for k in ('longName','shortName','marketCap','currency','website','irWebsite','sector','fullExchangeName','regularMarketPrice')}
    except Exception as e: r['err']=str(e)[:80]
    try:
        d=t.get_earnings_dates(limit=12)
        r['dates']=[[x.strftime('%Y-%m-%d %H:%M %z'),None if a!=a else a,None if f!=f else f] for x,a,f in zip(d.index,d['EPS Estimate'],d['Reported EPS'])]
    except Exception as e: r['derr']=str(e)[:80]
    o[s]=r; print(s,r.get('longName'),len(r.get('dates',[])),flush=True); json.dump(o,open('probe_out/yf.json','w'),ensure_ascii=False); time.sleep(.6)
