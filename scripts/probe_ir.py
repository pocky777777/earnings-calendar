import sys,json,re
from datetime import date
from urllib.parse import urljoin,urlparse
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.update import collect
C=json.load(open('/tmp/ir.json')); k,n=int(sys.argv[1]),int(sys.argv[2]); out={}
for cid,urls in list(C.items())[k::n]:
    res=[]; tried=set(); q=[(u,0) for u in urls]; 
    while q and len(tried)<9:
        u,dep=q.pop(0)
        if u in tried: continue
        tried.add(u)
        for r in (False,True):
            c=dict(id=cid,name=cid,lang='ja',tz='Asia/Tokyo',market='JP',sources=[dict(url=u,**({'render':True} if r else {}))],ir_url=u)
            try:
                cs,used,msg=collect(c,date(2026,12,23)); res.append((u,r,[(str(x.date),x.time,x.scheduled,x.label) for x in cs][:6]))
                if any(str(x.date)>'2026-12-23' for x in cs): q=[]; break
                if cs: break
            except fetch.FetchError as e:
                res.append((u,r,str(e)[:90]))
                if re.search('robots|404|403|40\d',str(e)): break
        if q or dep<2:
            try:
                h=fetch.get(u)
                for a in BeautifulSoup(h,'html.parser').find_all('a',href=True):
                    t=a.get_text(' ',strip=True); v=urljoin(u,a['href']).split('#')[0]
                    if urlparse(v).netloc.split('.')[-3:]==urlparse(u).netloc.split('.')[-3:] and v not in tried:
                        if re.search('カレンダー|スケジュール|calendar',t+v,re.I): q.insert(0,(v,dep+1))
                        elif dep==0 and re.search('投資家|株主|IR|/ir/|決算短信',t+v) and not v.endswith('.pdf') and sum(1 for z in q)<6: q.append((v,dep+1))
            except Exception as e: pass
        if any(isinstance(x[2],list) and any(y[0]>'2026-12-23' for y in x[2]) for x in res): break
    out[cid]=res; print(cid,res[-1:] ,flush=True)
    json.dump(out,open(f'probe_out/ir{k}.json','w'),ensure_ascii=False)
fetch.close()
