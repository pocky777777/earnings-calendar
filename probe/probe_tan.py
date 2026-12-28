"""会社のIRページをたどり、決算短信の掲載日と、これからの決算発表予定日を集める"""
import json,re,sys,time,unicodedata
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from scraper import fetch
fetch.WAIT_SECONDS=1.0
n,k=int(sys.argv[1]),int(sys.argv[2]); out={}
D=re.compile(r"(20\d\d)\s*(?:年度?|[./-])\s*(\d\d?)\s*(?:月|[./-])\s*(\d\d?)(?!\d)")
A=re.compile(r"(?:(20\d\d)\s*年\s*)?(\d\d?)\s*月\s*(上旬|中旬|下旬)")
G=re.compile(r"決算|短信|ライブラリ|library|IRニュース|news|IR資料|お知らせ|カレンダー|calendar|schedule|投資家|株主|\bIR\b|/ir\b|適時開示|開示情報",re.I)
TOP=re.compile(r"短信|カレンダー|calendar|スケジュール|schedule|tanshin|適時開示|disclosure|irnews|ir-news|/ir/news",re.I)
dom=lambda u:".".join(u.split("/")[2].split(".")[-3:])
for row in json.load(open("probe/tan.json"))[n::k]:
    i=row[0]; seen=[]; q=[u for u in row[2:]]+[u for u in row[1:2] if u]; hit=[]; r=out[i]={"hit":hit}; end=time.time()+110
    base=q[-1] if q else ""
    while q and len(seen)<11 and time.time()<end:
        u=q.pop(0)
        if u in seen: continue
        seen.append(u)
        for rend in ((False,) if len(seen)>5 else (False,True)):
            try: h=fetch.get(u,render=rend)
            except Exception as e: r.setdefault("err",[]).append((u+" "+str(e))[:120]); break
            s=BeautifulSoup(h,"html.parser")
            for a in s.find_all("a",href=True):
                try: v=urljoin(u,a["href"]).split("#")[0]
                except ValueError: continue
                t=a.get_text(" ",strip=True)
                if v.startswith("http") and not re.search(r"\.(pdf|zip|xls|jpg)|/en/|english|login|recruit",v.lower()) and v not in seen+q and dom(v)[-9:]==dom(base)[-9:] and G.search(t+" "+(v.split("/",3)+[""])[3]):
                    (q.insert(0,v) if TOP.search(t+v) else q.append(v))
            q=q[:60]
            L=[unicodedata.normalize("NFKC",x).strip() for x in s.get_text("\n").split("\n") if x.strip()]
            c=0
            for j,x in enumerate(L):
                if re.search(r"決算短信|決算発表|四半期決算",x) and not re.search("訂正|説明|延期",x):
                    # 同じ行の日付を優先し、なければ前の3行（一覧は日付が先の形が多い）、次の1行
                    for lab,w in (("s",x),("p"," ".join(L[max(0,j-3):j])),("n",(L+[""])[j+1])):
                        f=[]
                        for m in list(D.finditer(w))[-1:] if lab=="p" else D.finditer(w):
                            try: d="%s-%02d-%02d"%(m[1],int(m[2]),int(m[3]))
                            except ValueError: continue
                            if "2025-10-01"<d<"2027-06-30": f.append(d)
                        if f:
                            for d in f: hit.append([d,lab,x[:70],u,(re.findall(r"\d\d?[:時]\d\d?",w) or [""])[0]])
                            c+=1; break
                    m=A.search(x) or A.search(" ".join(L[max(0,j-2):j+2]))
                    if m: r.setdefault("ap",[]).append([m[0],x[:60],u])
            if c: break
        if len({h[0] for h in hit})>=4 and any(h[0]>"2026-12-28" for h in hit): break
    r["hit"]=[list(t) for t in sorted({tuple(h) for h in hit})][-40:]; r["ap"]=r.get("ap",[])[:6]; r["seen"]=len(seen)
    json.dump(out,open(f"probe/tan_{n}.json","w"),ensure_ascii=False)
fetch.close()
