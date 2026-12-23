import sys,json,re
from datetime import date
from urllib.parse import urljoin,urlparse
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.update import collect
C=json.load(open('scripts/ir.json')); k,n=int(sys.argv[1]),int(sys.argv[2]); out={}
T=date(2026,12,23); site=lambda u:'.'.join(urlparse(u).netloc.split('.')[-3 if urlparse(u).netloc.endswith('.co.jp') else -2:])
for cid,m in list(C.items())[k::n]:
    ja=m['lang']=='ja'; res=[]; tried=set(); q=[(u,0) for u in m['urls']]; blocked=0
    while q and len(tried)<7 and blocked<3:
        u,dep=q.pop(0)
        if u in tried or re.search(r'\.(pdf|zip|xlsx?|ics|mp4|jpg|png)$',u): continue
        tried.add(u); hit=False
        for r in (False,True):
            for style in ((None,'calendar') if ja else ('calendar',)):
                s=dict(url=u,next_only=True)
                if r: s['render']=True
                if style: s['style']=style
                c=dict(id=cid,name=cid,lang=m['lang'],tz=m['tz'],market=m['market'],sources=[s],ir_url=u)
                try:
                    cs,used,msg=collect(c,T); got=sorted((str(x.date),x.time,x.label,x.context[:90]) for x in cs)
                    s2={k:v for k,v in s.items() if k!='next_only'}
                    al=sorted((str(x.date),x.time,x.label,x.context[:90]) for x in collect({**c,'sources':[s2]},T)[0]) if not got else got
                    res.append((s,al[-7:])); hit=hit or any(x[0]>str(T) for x in al)
                except fetch.FetchError as e:
                    res.append((s,str(e)[:110]))
                    if re.search(r'robots|40\d|429',str(e)): blocked+=1; r='stop'; break
                except Exception as e: res.append((s,'EXC '+str(e)[:100]))
                if hit: break
            if hit or r=='stop': break
        if hit: break
        if dep<2:
            for rr in (False,True):
                try: h=fetch.get(u,render=rr)
                except Exception: break
                new=[]
                for a in BeautifulSoup(h,'html.parser').find_all('a',href=True):
                    t=a.get_text(' ',strip=True)[:60]; v=urljoin(u,a['href']).split('#')[0]
                    if not v.startswith('http') or site(v)!=site(u) or v in tried: continue
                    if re.search('カレンダー|スケジュール|calendar|calender|schedule|IR日程|IR予定',t+v,re.I): q.insert(0,(v,dep+1)); new.append(v)
                    elif dep==0 and re.search(r'投資家|株主・投資|IR情報|/ir/?$|events? ?(and|&)|events-|financial-dates',t+v,re.I) and len(q)<6: q.append((v,dep+1)); new.append(v)
                if new: break
    out[cid]=res; print(cid,json.dumps(res[-1:],ensure_ascii=False)[:500],flush=True)
    json.dump(out,open(f'probe_out/ir{k}.json','w'),ensure_ascii=False)
fetch.close()
