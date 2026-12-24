import json,re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from scraper import fetch
S="""9010 https://www.fujikyu.co.jp/
9081 https://www.kanachu.co.jp/
9046 https://www.shintetsu.co.jp/
9083 https://www.shinkibus.co.jp/
9708 https://www.imperialhotel.co.jp/
9708b https://www.imperialhotel.co.jp/company
9713 https://www.rihga.co.jp/
7102 https://www.n-sharyo.co.jp/
6743 https://www.daido-signal.co.jp/
C6L.SI https://www.singaporeair.com/
9049 https://www.keifuku.co.jp/
9723 https://www.hotelokurakyoto.com/
9723b https://www.hotel.kyoto/
6561 https://www.hanatourjapan.jp/
6561b https://www.hanatourjapan.com/
9376 https://www.eurasia.co.jp/
6548 https://about.tabikobo.com/
6548b https://www.tabikobo.com/
9012 https://www.chichibu-railway.co.jp/
1055.HK https://www.csair.com/
9048 https://www.meitetsu.co.jp/
9035 https://www.daiichi-koutsu.co.jp/
9035b https://www.0152.jp/
CNI https://www.cn.ca/en/investors/""".splitlines()
P=re.compile(r'\bIR\b|ＩＲ|投資家|株主|investor|企業情報|会社情報|会社案内',re.I)
def f(l):
    k,u=l.split()
    try:
        h=BeautifulSoup(fetch._get_plain(u),'html.parser'); o=[]
        for a in h.find_all('a',href=True):
            t=a.get_text(' ',strip=True)
            if P.search(t) or re.search(r'/ir(/|\.|$)|investor',a['href']): 
                v=[t[:30],urljoin(u,a['href'])]
                if v not in o:o.append(v)
        return k,o[:7]
    except Exception as e: return k,str(e)[:90]
with ThreadPoolExecutor(12) as p: json.dump(dict(p.map(f,S)),open('probe/top.json','w'),ensure_ascii=False,indent=0)
