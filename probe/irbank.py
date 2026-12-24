import json,time
from scraper import fetch
from scraper.extract import html_to_lines
out={}; bad=0
for s in dict.fromkeys(open('probe/cands.txt').read().split()):
    if not s.endswith('.T'): continue
    try: out[s[:-2]]=[l[:200] for l in html_to_lines(fetch.get(f'https://irbank.net/{s[:-2]}/ir')) if '決算短信' in l or '/' in l[:12]][:80]
    except Exception as e:
        out[s[:-2]]=str(e)[:200]; bad+=1
        if bad>=3 and bad==len(out): break
json.dump(out,open('probe/irbank.json','w'),ensure_ascii=False,indent=1)
