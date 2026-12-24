import json,re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
import time
from bs4 import BeautifulSoup
from scraper import fetch
from scraper.extract import html_to_lines
S="""9049 https://www.keifuku.co.jp/irnews.php https://www.keifuku.co.jp/cms/irmaterials/
1950 https://www.densetsuko.co.jp/news/news-cat/ir-news/ https://www.densetsuko.co.jp/ir/
1938 https://www.j-rietec.co.jp/ir/ https://www.j-rietec.co.jp/ir/calendar/
7048 https://corp.veltra.com/ir/
3926 https://www.opendoor.co.jp/ir/ https://www.opendoor.co.jp/ir/news.html
3010 https://www.polaris-holdings.com/ir/
5261 https://www.resol.jp/ir/ https://www.resol.jp/ir/calendar/
9082 https://www.daiwaj.com/ir/
9376 https://www.eurasia.co.jp/company/ir/
9723 https://www.kyotohotel.co.jp/ https://www.kyotohotel.co.jp/news/
9704 https://www.agora.jp/group/ir/news.html
6548 https://about.tabikobo.com/ir/index/
5136 https://tripla.io/ir/ https://tripla.io/ir/calendar/
9081 https://www.kanachu.co.jp/company/ https://www.kanachu.co.jp/kanachu/
9035 https://www.0152.jp/""".splitlines()
L=re.compile(r'短信|決算|ニュース|ライブラリ|開示|IR情報|news|library|tanshin',re.I)
D=re.compile(r'20\d\d\s*[./年-]\s*\d\d?\s*[./月-]\s*\d\d?')
def rd(u,o,rend=False):
    h=fetch.get(u,render=True) if rend else fetch._get_plain(u); ls=[str(x) for x in html_to_lines(h)]
    for i,l in enumerate(ls):
        if '短信' in l or '決算発表' in l:
            t=l if D.search(l) else ' / '.join(ls[max(0,i-2):i+2])
            for m in D.finditer(t): 
                x=[re.sub(r'\s','',m[0]),t[max(0,m.start()-30):m.end()+60]]
                if x not in o: o.append(x)
    return h
def f(l):
    k,*us=l.split(); o=[]; e=[]; seen=set(us); more=[]
    for u in us:
        try:
            for a in BeautifulSoup(rd(u,o),'html.parser').find_all('a',href=True):
                v=urljoin(u,a['href']).split('#')[0]
                if v.startswith('http') and v.split('/')[2]==u.split('/')[2] and not re.search(r'\.(pdf|zip|xlsx?)$',v,re.I) and v not in seen and (L.search(a.get_text(' ',strip=True)) or re.search('/ir/.*(news|lib|tan|result)',v)): seen.add(v); more.append(v)
        except Exception as x: e.append(u[-30:]+str(x)[:60])
        time.sleep(2)
    for v in more[:9]:
        try: rd(v,o)
        except Exception as x: e.append(v[-30:]+str(x)[:40])
        time.sleep(2)
    return k,{'d':o[:60],'e':e,'more':more[:12]}
with ThreadPoolExecutor(15) as p: json.dump(dict(p.map(f,S)),open('probe/tan2.json','w'),ensure_ascii=False,indent=0)
