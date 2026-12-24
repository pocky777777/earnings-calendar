"""IRカレンダーのページを探し、サイトの読み取り処理で決算日を読んでみる"""
import json,re,sys,traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urljoin,urlparse
import requests
sys.path.insert(0,'.')
from scraper.fetch import _allowed,USER_AGENT
from scraper.extract import extract_candidates,html_to_lines
import time
TODAY=date(2026,12,24)
def get(u):
    if not _allowed(u): raise Exception('robots '+u)
    time.sleep(3)
    r=requests.get(u,headers={'User-Agent':USER_AGENT,'Accept-Language':'ja'},timeout=25)
    if r.status_code!=200: raise Exception(f'HTTP {r.status_code}')
    r.encoding=r.apparent_encoding if r.encoding in(None,'ISO-8859-1') else r.encoding
    return r.text
def links(h,b):
    for m in re.finditer(r'<a\b[^>]*href="([^"#]+)[^>]*>(.*?)</a>',h,re.S|re.I):
        t=re.sub(r'<[^>]+>|\s','',m[2]); alt=''.join(re.findall(r'alt="([^"]*)"',m[2]))
        yield urljoin(b,m[1]),t or alt
def one(l):
    cid,u=l.split(); r={'home':u,'pages':[]}
    try:
        try: h=get(u)
        except Exception as e:
            r['home_err']=str(e)[:90]; p=urlparse(u); root=f'{p.scheme}://{p.netloc}/'; h=get(root)
            c=[x for x,t in links(h,root) if re.search(r'IR|投資家|株主',t)][:1]
            if not c: return cid,r
            u=c[0]; h=get(u); r['home']=u
        cal=[]
        for x,t in links(h,u):
            if re.search(r'カレンダー|スケジュール|calendar|schedule',t+x,re.I) and x not in cal and x.startswith('http'): cal.append(x)
        for x in ([u] if re.search('calendar|cld',u) else [])+cal[:2]+[u]:
            try:
                g=h if x==u else get(x)
                L=html_to_lines(g); c=extract_candidates(L,'ja',TODAY)
                r['pages'].append({'u':x,'c':[[str(k.date),k.time,k.label,k.approx,k.scheduled] for k in c],
                  'raw':[z[:110] for z in L if '決算' in z and re.search('2027|2月|1月|令和9',z)][:6]})
            except Exception as e: r['pages'].append({'u':x,'err':str(e)[:90]})
    except Exception as e: r['err']=str(e)[:120]
    return cid,r
with ThreadPoolExecutor(12) as ex: out=dict(ex.map(one,open('probe/homes.txt').read().strip().split('\n')))
json.dump(out,open('probe/ir.json','w'),ensure_ascii=False,indent=0)
