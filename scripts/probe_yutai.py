import json,re,sys
from concurrent.futures import ProcessPoolExecutor
from urllib.parse import urljoin,urlparse
from scraper import fetch as F, matome as M
from scripts.probe_div import T
def run(c):
    host=lambda u:'.'.join(urlparse(u).netloc.split('.')[-3:])
    q=list(dict.fromkeys([c['ir_url']]+[s['url'] for s in c.get('sources',[])]))[:2];seen=set();hits=[];out=[];via=[]
    render=any(s.get('render') for s in c.get('sources',[]))
    while (hits or q or via) and len(seen)<6 and len(out)<2:
        good=bool(hits); u=(hits or q or via).pop(0)
        if u in seen: continue
        seen.add(u)
        try: h=F.get(u,render=render,tls_legacy=bool(c.get('tls_legacy')))
        except Exception as e: continue
        if good:
            t=T();t.feed(h);t.f();L=[]
            for x in t.l:
                if re.search(r'円|ポイント|株以上|株~|%|割引|基準日|年1回|年2回|以上保有|廃止|継続保有|優待券|カタログ',x) and re.search(r'\d|廃止',x) and x[:140] not in L: L.append(x[:140])
            if L: out.append(u+'\n'+'\n'.join(L)[:1300])
        p=M._Links();p.feed(h)
        for a,t,_ in p.out:
            v=urljoin(u,a).split('#')[0]
            if '.pdf' in v.lower() or host(v)!=host(u) or v in seen: continue
            if re.search(r'優待|yutai|yuutai|benefit',t+a,re.I) and v not in hits: hits.append(v)
            elif re.search(r'株式情報|株式について|株主還元|個人投資家',t) and v not in via: via.append(v)
    return c['id'],c['name'],out
if __name__=='__main__':
    n,of=map(int,sys.argv[1].split('/'))
    cs=[c for c in json.load(open('companies.json'))['companies'] if c['market']=='JP'][n::of]
    with ProcessPoolExecutor(4) as ex, open(f'out/yutai_{n}.txt','w') as f:
        for i,nm,o in ex.map(run,cs):
            if o: f.write(f'### {i} {nm}\n'+'\n'.join(o)+'\n\n'); f.flush()
