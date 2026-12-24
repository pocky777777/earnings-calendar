"""会社のIRサイトから、決算予定のページを探して、日付が読めるか試す。"""
import json, sys, re
from datetime import date
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.extract import extract_candidates, html_to_lines
from scraper.schedule import extract_schedule
part, n = int(sys.argv[1]), int(sys.argv[2])
sites = [l.split() for l in open('probe/sites.txt') if l.strip()][part::n]
T = date(2026,12,24)
CAL = re.compile(r'カレンダー|スケジュール|calendar|schedule|events?\b', re.I)
IR = re.compile(r'\bIR\b|投資家|株主|investor', re.I)
def links(html, base, pat):
    out=[]
    for a in BeautifulSoup(html,'html.parser').find_all('a',href=True):
        u=urljoin(base,a['href']).split('#')[0]
        if u.startswith('http') and not u.endswith('.pdf') and (pat.search(a.get_text(' ',strip=True)) or pat.search(urlparse(u).path)) and u not in out: out.append(u)
    return out
res={}
for cid, url, lang in sites:
    r={'pages':[]}; res[cid]=r
    try:
        h=fetch.get(url)
        cal=links(h,url,CAL)
        irs=links(h,url,IR)[:2]
        r['ir']=irs
        for u in irs:
            try: cal+= [x for x in links(fetch.get(u),u,CAL) if x not in cal]
            except Exception as e: r.setdefault('err',[]).append(str(e)[:120])
        host=urlparse(url).netloc.split('.')[-3:]
        cal=sorted(cal,key=lambda u:('ir' not in u.lower() and 'invest' not in u.lower(), 'cal' not in u.lower() and 'sched' not in u.lower()))
        tries=(cal+irs)[:4]
        for u in tries:
            for rend in (False,True):
                p={'url':u,'render':rend}
                try:
                    ls=html_to_lines(fetch.get(u,render=rend))
                    p['a']=[str(c.date) for c in extract_candidates(ls,lang,T)]
                    p['b']=[str(c.date) for c in extract_schedule(ls,T)]
                    p['lines']=[l[:120] for l in ls if re.search(r'2027|決算',l)][:14]
                except Exception as e: p['e']=str(e)[:120]
                r['pages'].append(p)
                if any(d>'2026-12-24' for d in p.get('a',[])+p.get('b',[])) or 'robots' in p.get('e','') or '403' in p.get('e',''): break
    except Exception as e: r['fatal']=str(e)[:200]
    json.dump(res,open(f'probe/ir_{part}.json','w'),ensure_ascii=False,indent=1)
fetch.close()
# 2
