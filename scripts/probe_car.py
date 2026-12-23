import json,io,re,requests
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import yfinance as yf
from PIL import Image,ImageDraw
UA={"User-Agent":"earnings-news-image-picker/1.0"}
Q={"car":["Waymo self-driving car","Waymo Jaguar","robotaxi","autonomous bus shuttle","self-driving car lidar","lidar sensor","car dashboard steering wheel","electric car charging","car factory assembly line","highway traffic Japan","traffic light Japan","Tesla Model Y","truck highway semi","Shinjuku traffic night","car interior screen","Zoox robotaxi","taxi Tokyo","radar sensor automotive","automobile engine control unit","crosswalk pedestrians city","autonomous car test vehicle","Baidu Apollo robotaxi","bus Japan road","parking lot aerial","road map navigation"],
"bot":["humanoid robot","industrial robot arm","robot factory welding","warehouse robot","quadruped robot","Boston Dynamics Spot robot","surgical robot","robot hand gripper","servo motor","ball bearing","gear reducer harmonic drive","drone flying","collaborative robot","automated guided vehicle warehouse","robot Fanuc","robot Kuka","robot Yaskawa","Unitree robot","factory automation","conveyor belt factory","machine vision camera","agricultural robot tractor","electric motor winding","robot exhibition","construction machine excavator"]}
def find(kq):
    k,q=kq; out=[]
    try:
        j=requests.get("https://commons.wikimedia.org/w/api.php",headers=UA,timeout=30,params=dict(action="query",format="json",generator="search",gsrnamespace=6,gsrlimit=40,gsrsearch=q+' filetype:bitmap haslicense:unrestricted',prop="imageinfo",iiprop="url|extmetadata|size",iiurlwidth=640)).json()
        for p in sorted(j.get("query",{}).get("pages",{}).values(),key=lambda p:p["index"]):
            i=p["imageinfo"][0]; m=i["extmetadata"]; l=m.get("LicenseShortName",{}).get("value","")
            if not re.search(r"CC0|public domain",l,re.I) or i["width"]<800: continue
            out.append(dict(kind=k,q=q,title=p["title"][5:].rsplit(".",1)[0],license="CC0" if "CC0" in l else "Public domain",author=re.sub("<[^>]+>","",m.get("Artist",{}).get("value","")).strip()[:60],source=i["descriptionurl"],thumb=i["thumburl"]))
            if len(out)>=5: break
    except Exception as e: print("ERR",q,e)
    return out
qs=[(k,q) for k in Q for q in Q[k]]
with ThreadPoolExecutor(3) as p: L=[x for r in p.map(find,qs) for x in r]
seen=set(); L=[x for x in L if not(x["source"] in seen or seen.add(x["source"]))]
def dl(x):
    try:
        r=requests.get(x["thumb"],headers=UA,timeout=30); im=Image.open(io.BytesIO(r.content)).convert("RGB"); w,h=im.size; t=min(w/3,h/2); im=im.crop((int(w/2-t*1.5),int(h/2-t),int(w/2+t*1.5),int(h/2+t))).resize((288,192),Image.LANCZOS); return im
    except Exception as e: return None
with ThreadPoolExecutor(3) as p: I=list(p.map(dl,L))
o=Path("probe_out"); o.mkdir(exist_ok=True); n=0; keep=[]
for x,im in zip(L,I):
    if im is None: continue
    x["n"]=n; im.save(o/f"{n}.webp",quality=78); keep.append((x,im)); n+=1
for s in range(0,n,48):
    sh=Image.new("RGB",(8*200,6*150),"white"); d=ImageDraw.Draw(sh)
    for j,(x,im) in enumerate(keep[s:s+48]): sh.paste(im.resize((192,128)),(j%8*200,j//8*150)); d.text((j%8*200+2,j//8*150+130),f"{x['n']} {x['title'][:28]}",fill="black")
    sh.save(o/f"sheet{s//48}.jpg",quality=80)
(o/"list.json").write_text(json.dumps([x for x,_ in keep],ensure_ascii=False,indent=0))
print("IMGS",n)
T={}
for c in json.load(open("companies.json"))["companies"]:
    if c["market"]!="JP": continue
    try: T[c["id"]]=[t.tz_convert("Asia/Tokyo").strftime("%Y-%m-%d %H:%M") for t in yf.Ticker(c["id"]+".T").get_earnings_dates(limit=10).index]
    except Exception as e: T[c["id"]]=str(e)[:60]
(o/"times.json").write_text(json.dumps(T,ensure_ascii=False))
