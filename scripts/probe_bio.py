
from scraper import bio_ir, fetch
from datetime import date
from bs4 import BeautifulSoup
for k in ("4565","4593","4894"):
    u,r=bio_ir.PAGES[k]
    try: h=fetch.get(u,render=r)
    except Exception as e: print(k,"NG",e); continue
    g=bio_ir.releases(h,u); print(k,len(g),g[:3])
    if not g:
        s=BeautifulSoup(h,"html.parser")
        for x in s(["script","style"]): x.decompose()
        n=s.find(string=__import__("re").compile("適時開示|2026"))
        b=n
        for _ in range(4): b=b.parent if b and b.parent else b
        print(k,"HTML",str(b)[:1800]); print(s.get_text(" ",strip=True)[:1200])
fetch.close()
