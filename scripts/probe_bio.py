import re,sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
from scraper import fetch as F
from scraper.extract import html_to_lines
U={"4587":["https://www.peptidream.com/ir/","https://www.peptidream.com/news/","https://www.peptidream.com/ir/news/"],
"4588":["https://www.oncolys.com/jp/news/","https://www.oncolys.com/jp/ir/","https://www.oncolys.com/jp/"],
"219A":["https://heartseed.jp/ir/","https://heartseed.jp/news/","https://heartseed.jp/ir/news/index.html"],
"4565":["https://www.nxera.life/jp/investors/","https://www.nxera.life/jp/news/","https://www.nxera.life/jp/"],
"4592":["https://www.sanbio.com/ir/","https://www.sanbio.com/news/","https://www.sanbio.com/"],
"4593":["https://www.healios.co.jp/ir/","https://www.healios.co.jp/news/","https://www.healios.co.jp/"],
"4894":["https://cuorips.co.jp/","https://cuorips.co.jp/news/","https://cuorips.co.jp/irrelation/"],
"4599":["https://stemrim.com/investors/","https://stemrim.com/news/","https://stemrim.com/"],
"4884":["https://www.kringle-pharma.com/","https://www.kringle-pharma.com/news/","https://www.kringle-pharma.com/ir_info/"],
"4563":["https://www.anges.co.jp/ir/","https://www.anges.co.jp/news/","https://www.anges.co.jp/"],
"4575":["https://www.canbas.co.jp/ir/news","https://www.canbas.co.jp/"],
"190A":["https://www.chordiatherapeutics.com/ir/","https://www.chordiatherapeutics.com/ja/ir/","https://www.chordiatherapeutics.com/ja/news/"]}
D=re.compile(r"20(26|27)\s*[年./-]\s*\d{1,2}\s*[月./-]\s*\d{1,2}")
def show(k,u,r,html):
    L=html_to_lines(html); idx=[i for i,x in enumerate(L) if D.search(x)][:4]
    print("==",k,u,"render" if r else "plain",len(html),"dates",sum(bool(D.search(x)) for x in L))
    for i in idx: print("   ",i," | ".join(x[:70] for x in L[i:i+3]))
    if not r:
        print("    links:",list(dict.fromkeys(urljoin(u,h) for h in re.findall(r'href="([^"]+)"',html) if re.search("news|release|disclos",h)))[:5])
        print("    embed:",sorted(set(re.findall(r'(?:xj-storage|eir-parts|irpocket|pronexus|irmovie|ir-parts|ssl4\.eir-parts|xbrl|tdnet)[^"\']{0,60}',html)))[:4])
    return len(idx)
def one(k):
    import io,contextlib
    out=[]
    for u in U[k]:
        try:
            if not F._allowed(u): out.append((k,u,None,"robots")); continue
            out.append((k,u,F._get_plain(u),None))
        except Exception as e: out.append((k,u,None,str(e)[:80]))
    return out
with ThreadPoolExecutor(12) as p: res=list(p.map(one,U))
for rs in res:
    for k,u,h,e in rs:
        if e: print("==",k,u,"NG",e); continue
        if not show(k,u,False,h):
            try: show(k,u,True,F._get_rendered(u))
            except Exception as x: print("   render NG",str(x)[:80])
F.close()
