import json,re,sys
from datetime import date
from scraper import fetch
from scraper.extract import extract_candidates, html_to_lines
from scraper.schedule import extract_schedule
T=date(2026,12,24); n=int(sys.argv[1]); out={}
U=[l.split() for l in open('probe/fx.txt') if l.strip()]
for c,u in U[n::6]:
    for rend in (False,True):
        k=f'{c} {u} {rend}'
        try:
            ls=html_to_lines(fetch.get(u,render=rend))
            a=sorted({str(x.date) for x in extract_candidates(ls,'en',T) if x.date>=T}); b=sorted({str(x.date) for x in extract_schedule(ls,T) if x.date>=T})
            out[k]=[a[:4],b[:4],[l[:150] for l in ls if re.search(r'2027|(Jan|Feb|Mar)\w*\.? \d',l)][:8]]
            if a or b: break
        except Exception as e: out[k]=str(e)[:110]; 
        if isinstance(out[k],str) and re.search('403|robots',out[k]): break
    json.dump(out,open(f'probe/fx_{n}.json','w'),ensure_ascii=False,indent=0)
fetch.close()
