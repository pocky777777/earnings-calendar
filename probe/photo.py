import glob,os
for f in glob.glob('probe/ph/*'): os.remove(f)
import requests,json,io,re,time
from PIL import Image
Q=dict(mk_gear=["gears","gear wheel"],mk_gauge=["pressure gauge","manometer"],mk_shoe=["sneakers","running shoe"],mk_bike=["bicycle chain","bicycle wheel"],mk_racket=["tennis racket","badminton"],mk_chair=["office chair","office furniture"],mk_pen=["fountain pen","ballpoint pen"],mk_engine=["car engine","automobile engine"],mk_auto=["automobile factory","car assembly line"],mk_tool=["electric drill","power tool"],
 sv_books=["bookshelf","books"],sv_study=["pencils","notebook pencil"],sv_dumb=["dumbbell","weights gym"],sv_wed=["wedding bouquet","wedding cake"],sv_ring=["wedding ring","engagement ring"],sv_clean=["mop","cleaning bucket"],sv_play=["playground","playground slide"],sv_meet=["conference room","meeting room"],sv_hair=["scissors","barber chair"],sv_sign=["handshake","fountain pen paper"],sv_hat=["hard hat","safety helmet"])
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
for k,q in [(k+x,q) for k,v in Q.items() for x,q in zip("ab",v)]:
    try: r=G(A,params=dict(action='query',format='json',generator='search',gsrsearch=f'{q} filetype:bitmap haslicense:unrestricted',gsrnamespace=6,gsrlimit=50,prop='imageinfo',iiprop='url|extmetadata|size',iiurlwidth=640)).json()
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
