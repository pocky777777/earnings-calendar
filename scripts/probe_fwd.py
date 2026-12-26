"""Yahoo の予想配当（数字の点検だけに使う）"""
import json, yfinance as yf
from concurrent.futures import ThreadPoolExecutor
ids=open('scripts/ids_fwd.txt').read().split()
def f(i):
    try:
        d=yf.Ticker(i+'.T').info
        return i,[d.get('dividendRate'),d.get('trailingAnnualDividendRate'),d.get('payoutRatio')]
    except Exception as e: return i,str(e)[:40]
with ThreadPoolExecutor(6) as ex: json.dump(dict(ex.map(f,ids)),open('out/fwd.json','w'))
