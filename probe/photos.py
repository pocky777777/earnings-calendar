import json, time, io, requests, os
from PIL import Image
UA={'User-Agent':'earnings-calendar-bot/0.2 (+https://github.com/pocky777777/earnings-calendar)'}
Q=['quantum computer', 'dilution refrigerator', 'ion trap', 'optical table laser', 'laser laboratory', 'cryostat', 'superconducting', 'quantum chip', 'atomic clock', 'optical fiber light', 'rare earth', 'neodymium magnet', 'neodymium', 'magnet', 'monazite', 'bastnasite', 'open pit mine', 'mining excavator', 'mine truck', 'drill rig', 'ore concentrate', 'electric motor stator', 'research vessel', 'drillship', 'deep sea', 'manganese nodule', 'Chikyu ship', 'europium oxide', 'mineral specimen', 'scrap metal recycling']
os.makedirs('probe/ph',exist_ok=True); out=[]; seen=set()
for q in Q:
    try:
        r=requests.get('https://commons.wikimedia.org/w/api.php',params={'action':'query','format':'json','generator':'search','gsrsearch':f'{q} filetype:bitmap ','gsrnamespace':6,'gsrlimit':8,'prop':'imageinfo','iiprop':'url|extmetadata|size','iiurlwidth':640},headers=UA,timeout=30).json()
    except Exception as e: print(q,e); continue
    k=0
    for p in (r.get('query') or {}).get('pages',{}).values():
        i=p['imageinfo'][0]; m=i['extmetadata']; lic=m.get('LicenseShortName',{}).get('value','')
        if not (lic.startswith('CC0') or 'ublic domain' in lic) or p['title'] in seen or i['width']<i['height'] or k>=3: continue
        seen.add(p['title']); time.sleep(2.5)
        try:
            b=requests.get(i['thumburl'],headers=UA,timeout=30); im=Image.open(io.BytesIO(b.content)).convert('RGB')
        except Exception as e: print(p['title'],e); continue
        w,h=im.size; t=1.5
        if w/h>t: x=(w-h*t)/2; im=im.crop((int(x),0,int(w-x),h))
        else: y=(h-w/t)/2; im=im.crop((0,int(y),w,int(h-y)))
        im=im.resize((288,192),Image.LANCZOS); im.save(f'probe/ph/{len(out)}.webp',quality=80); k+=1
        out.append({'q':q,'title':p['title'],'license':lic,'author':m.get('Artist',{}).get('value','')[:300],'source':i['descriptionurl']})
sheet=Image.new('RGB',(288*8,192*((len(out)+7)//8)))
for n in range(len(out)): sheet.paste(Image.open(f'probe/ph/{n}.webp'),(n%8*288,n//8*192))
sheet.save('probe/sheet.jpg',quality=80); json.dump(out,open('probe/photos.json','w'),ensure_ascii=False,indent=1)
