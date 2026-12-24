import json,re,time,yfinance as yf
out={}
for s in open('probe/syms.txt').read().split():
    q=s+'.T' if re.fullmatch(r'\d{3}[0-9A-Z]',s) else s
    r={'q':q}
    try:
        t=yf.Ticker(q); i=t.info
        r.update({k:i.get(k) for k in ('shortName','longName','marketCap','currency','earningsTimestampStart','earningsTimestamp','isEarningsDateEstimate','website','industry')})
        try:
            df=t.get_earnings_dates(limit=14)
            r['e']=[[str(a),*[None if x!=x else x for x in b]] for a,b in zip(df.index,df[['EPS Estimate','Reported EPS','Surprise(%)']].values.tolist())] if df is not None else []
        except Exception as e: r['e_err']=str(e)[:100]
        h=t.history(start='2026-09-15')['Close']
        r['p']=[[str(d.date()),round(float(c),3)] for d,c in h.items() if c==c]
    except Exception as e: r['err']=str(e)[:120]
    out[s]=r; time.sleep(.4)
json.dump(out,open('probe/hist2.json','w'),ensure_ascii=False)
