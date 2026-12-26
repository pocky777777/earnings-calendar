import json
import yfinance as yf
IDS=[c for c in json.load(open('companies.json'))['companies'] if c['market']=='JP']
S={c['id']:c.get('quote') or c['id']+'.T' for c in IDS}
import time;t=time.time();o={}
L=list(S.values())
for k in range(0,len(L),100):
    d=yf.download(L[k:k+100],period='max',auto_adjust=False,actions=True,group_by='ticker',threads=True,progress=False)
    for s in L[k:k+100]:
        try:
            h=d[s];cl=h['Close'].dropna()
            o[s]={'div':{str(a.date()):round(float(v),4) for a,v in h['Dividends'].dropna().items() if v>0},'split':{str(a.date()):float(v) for a,v in h['Stock Splits'].dropna().items() if v>0},'px':[[str(a.date()),round(float(v),2)] for a,v in cl.items() if str(a.date())>='2021-01-01']}
        except Exception as e: o[s]={'err':str(e)[:80]}
json.dump({'sec':round(time.time()-t),'d':{i:o[s] for i,s in S.items()}},open('out/px.json','w'))
print(time.time()-t,len(o))
