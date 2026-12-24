import json,re,sys,time
bad=0
from bs4 import BeautifulSoup
from scraper import fetch
n=int(sys.argv[1]); out={}
D=re.compile(r'(?<![\d/])(20\d\d/\d\d/\d\d)(?![\d/])')
for c in open('probe/pick.txt').read().split()[n::3]:
    try:
        t=BeautifulSoup(fetch.get(f'https://irbank.net/{c}/ir'),'html.parser').get_text(' ',strip=True)
        p=D.split(t); r=[]
        for d,x in zip(p[1::2],p[2::2]):
            for m in re.finditer(r'(\S*決算短信[^（]{0,60}(?:（[^（）]*連結[^（）]*）)?[^（]{0,20})（(\d\d?:\d\d)）',x): r.append([d,m[2],m[1][:70]])
        out[c]=r or t[:300]
    except Exception as e:
        out[c]='ERR '+str(e)[:150]; bad+=1
        if bad>=3: break
    time.sleep(3)
json.dump(out,open(f'probe/tan_{n}.json','w'),ensure_ascii=False,indent=0)
