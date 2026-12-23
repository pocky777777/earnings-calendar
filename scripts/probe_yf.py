import json,time,yfinance as yf
C=json.load(open('scripts/ir.json')); o={}
for s in [x+('.T' if m['market']=='JP' else '') for x,m in C.items()]+['GEV','NEP','BWX','CWEN','TE','PSIX','NEXA','TAE']:
    t=yf.Ticker(s); r={}
    try:
        i=t.info; r={k:i.get(k) for k in ('longName','marketCap','currency','website','irWebsite','industry','fullExchangeName','regularMarketPrice','firstTradeDateMilliseconds','earningsTimestampStart','isEarningsDateEstimate')}
    except Exception as e: r['err']=str(e)[:80]
    try:
        d=t.get_earnings_dates(limit=12)
        r['dates']=[[x.strftime('%Y-%m-%d %H:%M %z'),None if a!=a else a,None if f!=f else f] for x,a,f in zip(d.index,d['EPS Estimate'],d['Reported EPS'])]
    except Exception as e: r['derr']=str(e)[:80]
    o[s]=r; print(s,r.get('longName'),len(r.get('dates',[])),flush=True); json.dump(o,open('probe_out/yf.json','w'),ensure_ascii=False); time.sleep(.6)
