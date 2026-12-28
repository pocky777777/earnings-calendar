import os;os.makedirs('probe/ph',exist_ok=True)
import requests,json,io,re,time
from PIL import Image
Q=dict(au2_lot="parking lot full of cars",au2_dealer="car dealership",au2_tire="tyres",au2_tire2="tire tread",au2_wheel="wheel rim car",au2_disc="brake disc caliper",au2_line="car factory assembly",au2_port="new cars port",au2_repair="mechanic repairing car",au2_mc="motorcycle",au2_mc2="motorbike closeup",au2_truck="semi truck road",au2_dash="car dashboard",au2_city="traffic jam cars",au2_tail="car tail light",tel2_ant="antenna mast sky",tel2_5g="cell site antennas",tel2_dish="parabolic antenna",tel2_studio="television studio",tel2_mic="microphone broadcast")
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
json.dump(out,open('probe/ph2.json','w'),ensure_ascii=False,indent=1)
