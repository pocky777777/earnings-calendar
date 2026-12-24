import json,re
from bs4 import BeautifulSoup
from scraper import fetch
from cos import ROWS
out={}
D=re.compile(r'(?<![\d/])(20\d\d/\d\d/\d\d)(?![\d/])')
for c in [r[0] for r in ROWS if r[3]=='JP']:
    try:
        s=BeautifulSoup(fetch.get(f'https://irbank.net/{c}/ir'),'html.parser'); t=s.get_text(' ',strip=True)
        p=D.split(t); r=[]; last=[]
        for d,x in zip(p[1::2],p[2::2]):
            for m in re.finditer(r'(\S*決算短信[^（]{0,60}(?:（[^（）]*連結[^（）]*）)?[^（]{0,20})（(\d\d?:\d\d)）',x): r.append([d,m[2],m[1][:70]])
            if re.search('公開買付|上場廃止|MBO|商号|株式交換|株式移転|持株会社',x): last.append([d,x[:160]])
        out[c]={'title':s.title.get_text() if s.title else '','t':r,'news':last[:6]}
    except Exception as e: out[c]={'err':str(e)[:150]}
json.dump(out,open('probe/tan.json','w'),ensure_ascii=False,indent=0)
