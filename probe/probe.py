import json,sys,time,yfinance as yf
n,k=int(sys.argv[1]),int(sys.argv[2]);O={}
for i in json.load(open('probe/ids.json'))[n::k]:
    t=yf.Ticker(i+'.T' if i[:4].isalnum() and len(i)==4 and i[:3].isdigit() else i);o=O[i]={}
    try:
        h=t.history(period='1mo'); o['last']=[str(h.index[-1])[:10],float(h['Close'].iloc[-1])] if len(h) else None
    except Exception as e:o['e1']=str(e)[:90]
    try:
        f=t.info;o.update({q:f.get(q) for q in('longName','website','irWebsite','marketCap','currency','quoteType')})
    except Exception as e:o['e2']=str(e)[:90]
    try:
        d=t.get_earnings_dates(limit=12);o['dates']=[[x.isoformat()] for x in d.index]
    except Exception as e:o['e3']=str(e)[:90]
    time.sleep(.4)
json.dump(O,open(f'probe/y_{n}.json','w'),ensure_ascii=False)
