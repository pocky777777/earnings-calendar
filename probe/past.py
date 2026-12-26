"""IRのページから「決算短信」を出した日を集める"""
import json,sys,re
from urllib.parse import urljoin,urlparse
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.extract import html_to_lines
part,n=int(sys.argv[1]),int(sys.argv[2])
S=[l.split() for l in open('probe/past.txt') if l.strip()][part::n]
IR=re.compile(r'\bIR\b|投資家|株主|investor',re.I); SUB=re.compile(r'短信|IRニュース|IR ?ライブラリ|IR ?資料|ニュース|お知らせ|適時開示|カレンダー|library|news|result|disclosure|calendar|kessan|tanshin',re.I)
D=re.compile(r'(20\d\d)\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})')
def links(h,base,pat):
    o=[]
    for a in BeautifulSoup(h,'html.parser').find_all('a',href=True):
        u=urljoin(base,a['href']).split('#')[0]
        if u.startswith('http') and not re.search(r'\.(pdf|zip|xlsx?)$',u) and (pat.search(a.get_text(' ',strip=True)) or pat.search(urlparse(u).path)) and u not in o: o.append(u)
    return o
def grab(h):
    ls=html_to_lines(h); out=[]
    for i,l in enumerate(ls):
        if re.search(r'決算短信|決算発表|決算を発表',l) and not re.search('訂正|補足|説明',l):
            for j in (i,i-1,i-2,i+1):
                if 0<=j<len(ls):
                    m=[x for x in D.finditer(ls[j]) if 1<=int(x[2])<=12 and 1<=int(x[3])<=31]
                    if m: out.append(['%s-%02d-%02d'%(m[0][1],int(m[0][2]),int(m[0][3])),l[:70],j-i]); break
    return out
res={}
for cid,url in S:
    r=res[cid]={}
    try:
        h=fetch.get(url); irs=links(h,url,IR)[:3]; seen=[]; subs=[]
        for u in irs:
            try: h=fetch.get(u); subs+=[x for x in links(h,u,SUB) if x not in subs and ('ir' in x.lower() or 'invest' in x.lower())]
            except Exception as e: r.setdefault('err',[]).append(str(e)[:100])
        subs.sort(key=lambda u:not re.search('tanshin|result|library|news|kessan',u,re.I))
        k=0
        for u in (irs+[x for x in subs if x not in irs])[:9]:
            try:
                g=grab(fetch.get(u))
                if len(g)<2 and k<4: k+=1; g=grab(fetch.get(u,render=True))
                if g: r[u]=g[:16]
            except Exception as e: r.setdefault('err',[]).append(str(e)[:100])
            if len({x[0] for v in r.values() if v and isinstance(v[0],list) for x in v})>=8: break
        r['tried']=irs+subs[:8]
    except Exception as e: r['fatal']=str(e)[:200]
    json.dump(res,open(f'probe/past_{part}.json','w'),ensure_ascii=False,indent=1)
fetch.close()
