import json,pathlib
import yfinance as yf
IDS=[l for l in open('scripts/ids.txt').read().split()]
pathlib.Path('out').mkdir(exist_ok=True)
o={}
for i in IDS+['1306']:
    try:
        h=yf.Ticker(i+'.T').history(period='max',auto_adjust=False,actions=True)
        dv=h['Dividends'];sp=h['Stock Splits']
        o[i]={'div':{str(k.date()):round(float(v),4) for k,v in dv.items() if v>0},'split':{str(k.date()):float(v) for k,v in sp.items() if v>0},
              'px':[[str(k.date()),round(float(v),2)] for k,v in h['Close'].dropna().items() if str(k.date())>='2021-06-01']}
    except Exception as e: o[i]={'err':str(e)[:100]}
json.dump(o,open('out/px.json','w'))
print(len(o),[k for k,v in o.items() if 'err' in v])
