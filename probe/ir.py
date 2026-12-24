"""IRのトップから予定表を探し、どのURL・読み方で次の決算日が取れるかを調べる。"""
import json,re,threading,time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urlparse
from scraper import fetch
from scraper.audit import links, dates_in, CALENDAR
from scraper.extract import html_to_lines
from cos import ROWS
T=date(2026,12,24); R={}; lock=threading.Lock()
def rd(c,u,html,rend):
    ls=html_to_lines(html); r={'u':u,'r':rend}
    for st in ('','calendar'):
        f=[[x['date'],x['time'],x['approx'],x['text'][:140]] for x in dates_in(c,u,html,{'style':st},T)]
        r[st or 'std']=f[:6]
    if not r['std'] and not r['calendar']: r['l']=[str(l)[:110] for l in ls if re.search(r'2027|決算発表',str(l))][:6]
    return r
def one(x):
    c={'id':x[0],'lang':'ja' if x[3]=='JP' else 'en'}; todo=[(x[7],0)]; seen=set(); rows=[]
    while todo and len(seen)<7:
        u,d=todo.pop(0)
        if u in seen: continue
        seen.add(u)
        try:
            if not fetch._allowed(u): rows.append({'u':u,'e':'robots'}); continue
            h=fetch._get_plain(u)
        except Exception as e: rows.append({'u':u,'e':str(e)[:100]}); time.sleep(2); continue
        rows.append(rd(c,u,h,False))
        if d<2: todo+=[(l,d+1) for l in links(h,u) if l not in seen]
        time.sleep(2.5)
    with lock: R[x[0]]=rows
with ThreadPoolExecutor(16) as p: list(p.map(one,ROWS))
def save(): json.dump(R,open('probe/ir.json','w'),ensure_ascii=False,indent=0)
save(); end=time.time()+1200
for x in ROWS:
    if time.time()>end: break
    rows=R[x[0]]
    if any(r.get('std') or r.get('calendar') for r in rows) or any('403' in r.get('e','') or r.get('e')=='robots' for r in rows): continue
    ok=[r['u'] for r in rows if 'e' not in r]; cal=[u for u in ok if CALENDAR.search(urlparse(u).path)]
    for u in (cal[:1] or ok[:1]):
        try: rows.append(rd({'id':x[0],'lang':'ja' if x[3]=='JP' else 'en'},u,fetch.get(u,render=True),True))
        except Exception as e: rows.append({'u':u,'r':True,'e':str(e)[:100]})
    save()
fetch.close()
