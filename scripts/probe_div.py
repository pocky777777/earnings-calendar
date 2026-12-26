import json,re,sys,unicodedata,pathlib
from concurrent.futures import ProcessPoolExecutor
from urllib.parse import urljoin,urlparse
from html.parser import HTMLParser
from scraper import fetch as F, matome as M
IDS=open('scripts/ids.txt').read().split()
C={c['id']:c for c in json.load(open('companies.json'))['companies']}
class T(HTMLParser):
    def __init__(s): super().__init__(); s.l=[];s.c='';s.skip=0
    def handle_starttag(s,t,a):
        if t in('script','style'): s.skip+=1
        if t in('tr','p','li','div','h1','h2','h3','h4','dt','dl','br','table'): s.f()
        if t in('td','th','dd'): s.c+=' | '
    def handle_endtag(s,t):
        if t in('script','style') and s.skip: s.skip-=1
        if t in('tr','p','li','table'): s.f()
    def handle_data(s,d):
        if not s.skip: s.c+=' '.join(d.split())
    def f(s):
        x=unicodedata.normalize('NFKC',s.c).strip(' |')
        if x: s.l.append(x)
        s.c=''
def pdf(c):
    try:
        u=M.find_pdf(c)
        if not u: return ['TANSHIN none']
        t=unicodedata.normalize('NFKC',M.pdf_text(u)).splitlines()
        i=next((k for k,x in enumerate(t) if re.search(r'配\s*当\s*の\s*状\s*況',x)),None)
        d=next((x.strip() for x in t[:15] if re.search(r'20\d\d年\d+月\d+日',x)),'')
        if i is None: return ['TANSHIN '+u+' nodiv '+d]
        return ['TANSHIN '+u+' ## '+d]+[re.sub(r'\s+',' ',x) for x in t[i:i+16] if re.search(r'\d.*(期|予)|期末|修正',x)]
    except Exception as e: return ['TANSHIN err '+str(e)[:80]]
def page(c):
    out=[];host=lambda u:'.'.join(urlparse(u).netloc.split('.')[-3:])
    q=list(dict.fromkeys([c['ir_url']]+[s['url'] for s in c.get('sources',[])]))[:3];seen=set();hits=[]
    render=any(s.get('render') for s in c.get('sources',[]))
    while (hits or q) and len(seen)<6:
        good=bool(hits); u=(hits or q).pop(0)
        if u in seen: continue
        seen.add(u)
        try: h=F.get(u,render=render,tls_legacy=bool(c.get('tls_legacy')))
        except Exception as e: out.append('ERR '+u+' '+str(e)[:60]);continue
        if good:
            t=T();t.feed(h);t.f()
            L=[x[:170] for x in t.l if (re.search(r'20(25|26|27)|予想|令和',x) and re.search(r'\d',x) and re.search(r'円|\||配当',x)) or re.search(r'(基準日|累進|DOE|分割).*\d',x) or '期連続' in x or '年連続' in x]
            if L: out+=['PAGE '+u]+L[:22]
            if len(L)>4 and sum(o.startswith('PAGE') for o in out)>=2: break
        p=M._Links();p.feed(h)
        for a,t,_ in p.out:
            v=urljoin(u,a).split('#')[0]
            if re.search(r'配当|株主還元|dividend',t+a,re.I) and '.pdf' not in v.lower() and host(v)==host(u) and v not in seen and v not in hits: hits.append(v)
    return out
def one(i):
    c=C[i]
    try: return f"### {i} {c['name']}\n"+'\n'.join(pdf(c)+page(c))[:3500]
    except Exception as e: return f"### {i} FAIL {e}"
if __name__=='__main__':
    pathlib.Path('out').mkdir(exist_ok=True)
    f=open('out/div.txt','w')
    with ProcessPoolExecutor(4) as ex:
        for r in ex.map(one,IDS): f.write(r+'\n\n'); f.flush()
