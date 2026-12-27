import json,re,sys,time,unicodedata
from html.parser import HTMLParser
from urllib.parse import urljoin,urlparse
from scraper import fetch as F
class T(HTMLParser):
    def __init__(s): super().__init__(); s.l=[];s.c='';s.skip=0;s.a=[];s.h=None;s.t=''
    def handle_starttag(s,t,a):
        a=dict(a)
        if t in('script','style'): s.skip+=1
        if t in('tr','p','li','div','h1','h2','h3','h4','dt','dl','br','table'): s.f()
        if t in('td','th','dd'): s.c+=' | '
        if t=='a': s.h=a.get('href');s.t=''
        if t=='img' and a.get('alt'): s.t+=a['alt'];s.c+=' '+a['alt'] if re.search('株|円',a['alt']) else ''
    def handle_endtag(s,t):
        if t in('script','style') and s.skip: s.skip-=1
        if t in('tr','p','li','table'): s.f()
        if t=='a' and s.h: s.a.append((s.h,s.t));s.h=None
    def handle_data(s,d):
        if not s.skip: s.c+=' '.join(d.split());s.t+=d
    def f(s):
        x=unicodedata.normalize('NFKC',s.c).strip(' |')
        if x: s.l.append(x)
        s.c=''
KEY=re.compile(r'\d+ ?株|株以上|円分|円相当|ポイント|基準日|月末|\d日現在|継続|廃止|枚|割引')
def run(c):
    host=lambda u:'.'.join(urlparse(u).netloc.split('.')[-3:])
    q=[(3,c['ir_url'])];seen=set();out=[];end=time.time()+150
    while q and len(seen)<9 and len(out)<3 and time.time()<end:
        q.sort();p,u=q.pop(0)
        if u in seen: continue
        seen.add(u)
        try: h=F.get(u,render=True)
        except Exception as e:
            print(c['id'],u,str(e)[:80]);continue
        t=T();t.feed(h);t.f()
        if p==0:
            L=[]
            for x in t.l:
                if KEY.search(x) and x[:160] not in L: L.append(x[:160])
            if L: out.append(u+'\n'+'\n'.join(L)[:3500])
        for a,x in t.a:
            v=urljoin(u,a).split('#')[0]
            if '.pdf' in v.lower() or not v.startswith('http') or host(v)!=host(u) or v in seen: continue
            if re.search(r'優待|yutai|yuutai|benefit|preferential|/treat',x+v,re.I) and not re.search(r'faq|news',v): q.append((0,v))
            elif re.search(r'株式情報|株式について|株式・|株主還元|個人投資家|株主・|配当|株主の皆|株主メモ',x): q.append((1,v))
    return out
if __name__=='__main__':
    n,of=map(int,sys.argv[1].split('/'))
    ids=open('scripts/ids2.txt').read().split()[n::of]
    cs={c['id']:c for c in json.load(open('companies.json'))['companies']}
    with open(f'out/y2_{n}.txt','w') as f:
        for i in ids:
            o=run(cs[i]);f.write(f'### {i} {cs[i]["name"]}\n'+'\n'.join(o)+'\n\n');f.flush()
    F.close()
