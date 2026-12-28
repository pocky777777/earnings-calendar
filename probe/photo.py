import os;os.makedirs('probe/ph',exist_ok=True)
import requests,json,io,re,time
from PIL import Image
Q=dict(tel_tower="cell tower antenna",tel_mast="telecommunications mast",tel_dish="satellite dish antenna",tel_cable="ethernet cables switch",tel_camera="television camera studio",tel_radio="radio studio microphone",tel_store="smartphone hand",tel_undersea="cable laying ship",tel_booth="telephone vintage",tel_pole="utility pole telephone wires",
 au_moto="motorcycle parked",au_moto2="motorcycle engine",au_lot="used cars dealership lot",au_brake="car brake disc",au_wheel="car alloy wheel",au_steer="car steering wheel dashboard",au_light="car headlight",au_truck="truck highway",au_rv="motorhome recreational vehicle",au_line="automobile assembly line robots",au_tire="tires stack",au_scooter="scooter Vespa",au_export="cars port export terminal",au_repair="car repair garage lift",au_turbo="turbocharger")
def get(u,**k):
    for a in range(5):
        time.sleep(2.5)
        try:
            r=S.get(u,timeout=30,**k)
            if r.status_code==200: return r
            print(r.status_code,u[:60])
        except Exception as e: print(e)
        time.sleep(8*(a+1))
    raise SystemError(u)
S=requests.Session(); S.headers['User-Agent']='earnings-calendar-photo/1.0'
A='https://commons.wikimedia.org/w/api.php'; out={}; n=0
for k,q in Q.items():
    try: r=get(A,params=dict(action='query',format='json',generator='search',gsrsearch=f'{q} filetype:bitmap haslicense:unrestricted',gsrnamespace=6,gsrlimit=30,prop='imageinfo',iiprop='url|extmetadata|size',iiurlwidth=640)).json()
    except Exception as e: print(k,e); continue
    c=0
    for p in sorted((r.get('query') or {}).get('pages',{}).values(),key=lambda x:x['index']):
        i=p['imageinfo'][0]; m=i['extmetadata']; l=m.get('LicenseShortName',{}).get('value','')
        if l not in('CC0','Public domain') or i['width']<i['height']*1.1 or i['width']<700 or not i.get('thumburl'): continue
        try: im=Image.open(io.BytesIO(get(i['thumburl']).content)).convert('RGB')
        except Exception: continue
        w,h=im.size; t=1.5
        if w/h>t: d=int((w-h*t)/2); im=im.crop((d,0,w-d,h))
        else: d=int((h-w/t)/2); im=im.crop((0,d,w,h-d))
        im.resize((288,192),Image.LANCZOS).save(f'probe/ph/{k}_{c}.webp',quality=82)
        out[f'{k}_{c}']=dict(title=p['title'][5:],author=re.sub('<.*?>','',m.get('Artist',{}).get('value','')).strip()[:80],license=l,source=i['descriptionurl']); c+=1
        if c>=4: break
    print(k,c)
json.dump(out,open('probe/ph.json','w'),ensure_ascii=False,indent=1)
