import requests,json,io,re,time
from PIL import Image
Q=dict(mk_lathe="lathe machine shop",mk_cnc="CNC milling machine",mk_gear="gears machinery",mk_gauge="pressure gauge",mk_meter="multimeter",mk_shoe="running shoes",mk_bike="bicycle gears",mk_racket="tennis racket ball",mk_chair="office chair",mk_pen="fountain pen",mk_print="printing press machine",mk_engine="car engine",mk_auto="car factory assembly line",mk_watch="wristwatch movement",mk_tool="power drill tool",
 sv_class="empty classroom desks",sv_books="textbooks stack",sv_study="pencil notebook study",sv_gym="gym treadmill",sv_dumb="dumbbells",sv_wed="wedding bouquet",sv_ring="wedding rings",sv_clean="cleaning mop bucket",sv_play="kindergarten playground",sv_meet="empty meeting room",sv_hair="hair salon",sv_ski="ski resort lift",sv_sign="signing contract document",sv_hat="construction helmet",sv_flower="funeral flowers")
S=requests.Session()
def G(u,**k):
    # 混雑の合図（429など）が来たら、言われた秒数だけ待つ
    for t in range(6):
        r=S.get(u,timeout=30,**k)
        if r.status_code not in(429,503): break
        w=int(r.headers.get('Retry-After') or 20); print('wait',r.status_code,w,flush=True); time.sleep(min(w,120)+1)
    time.sleep(1.5); return r
S.headers['User-Agent']='earnings-calendar-photo/1.0'
A='https://commons.wikimedia.org/w/api.php'; out={}; n=0
for k,q in Q.items():
    try: r=G(A,params=dict(action='query',format='json',generator='search',gsrsearch=f'{q} filetype:bitmap haslicense:unrestricted',gsrnamespace=6,gsrlimit=30,prop='imageinfo',iiprop='url|extmetadata|size',iiurlwidth=640)).json()
    except Exception as e: print(k,e); continue
    c=0
    for p in sorted((r.get('query') or {}).get('pages',{}).values(),key=lambda x:x['index']):
        i=p['imageinfo'][0]; m=i['extmetadata']; l=m.get('LicenseShortName',{}).get('value','')
        if l not in('CC0','Public domain') or i['width']<i['height']*1.1 or i['width']<700 or not i.get('thumburl'): continue
        try: im=Image.open(io.BytesIO(G(i['thumburl']).content)).convert('RGB')
        except Exception as e: print(k,'img',str(e)[:80]); continue
        w,h=im.size; t=1.5
        if w/h>t: d=int((w-h*t)/2); im=im.crop((d,0,w-d,h))
        else: d=int((h-w/t)/2); im=im.crop((0,d,w,h-d))
        im.resize((288,192),Image.LANCZOS).save(f'probe/ph/{k}_{c}.webp',quality=82)
        out[f'{k}_{c}']=dict(title=p['title'][5:],author=re.sub('<.*?>','',m.get('Artist',{}).get('value','')).strip()[:80],license=l,source=i['descriptionurl']); c+=1
        if c>=4: break
        pass
    print(k,c,flush=True)
json.dump(out,open('probe/ph.json','w'),ensure_ascii=False,indent=1)
