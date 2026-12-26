
import json,re,sys
from datetime import date
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from scraper import fetch
n,k=int(sys.argv[1]),int(sys.argv[2]); out={}
D=re.compile(r"(20\d\d)\s*[年./-]\s*(\d\d?)\s*[月./-]\s*(\d\d?)")
G=re.compile(r"決算|短信|ライブラリ|library|IRニュース|news|IR資料|お知らせ|カレンダー|calendar|schedule|投資家|\bIR\b",re.I)
for row in json.load(open("probe/tan.json"))[n::k]:
    i=row[0]; seen=[]; q=[u for u in row[1:] if u][::-1]; hit=[]; r=out[i]={"hit":hit}
    while q and len(seen)<9:
        u=q.pop(0)
        if u in seen: continue
        seen.append(u)
        for rend in ((False,) if len(seen)>4 else (False,True)):
            try: h=fetch.get(u,render=rend)
            except Exception as e: r.setdefault("err",[]).append(str(e)[:80]); break
            s=BeautifulSoup(h,"html.parser")
            for a in s.find_all("a",href=True):
                v=urljoin(u,a["href"]).split("#")[0]
                if v.startswith("http") and ".pdf" not in v.lower() and v not in seen+q and v.split("/")[2].split(".")[-3:]==u.split("/")[2].split(".")[-3:] and G.search(a.get_text(" ",strip=True)+" "+v.split("/",3)[-1]):
                    (q.insert(0,v) if re.search(r"短信|カレンダー|calendar|スケジュール|schedule|tanshin",a.get_text()+v,re.I) else q.append(v))
            L=[x.strip() for x in s.get_text("\n").split("\n") if x.strip()]
            c=0
            for j,x in enumerate(L):
                if re.search(r"決算短信|決算発表",x) and "訂正" not in x:
                    w=" ".join(L[max(0,j-3):j+2])
                    for m in D.finditer(w):
                        d="%s-%02d-%02d"%(m[1],int(m[2]),int(m[3]))
                        if "2025-10-01"<d<"2027-06-30" : c+=1; hit.append([d,x[:60],u])
            if c: break
    r["hit"]=[list(t) for t in sorted({tuple(h) for h in hit})][-40:]
    json.dump(out,open(f"probe/tan_{n}.json","w"),ensure_ascii=False,indent=0)
fetch.close()
