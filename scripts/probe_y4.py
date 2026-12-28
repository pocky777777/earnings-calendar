import json,re,sys,time,unicodedata,subprocess,tempfile
from html.parser import HTMLParser
from urllib.parse import urljoin,urlparse
from scraper import fetch as F
import requests
F.WAIT_SECONDS=2.0
class T(HTMLParser):
    def __init__(s): super().__init__(convert_charrefs=True); s.l=[];s.c='';s.skip=0;s.a=[];s.h=None;s.t='';s.img=[]
    def handle_starttag(s,t,a):
        a=dict(a)
        if t in('script','style','noscript'): s.skip+=1
        if t in('tr','p','li','div','h1','h2','h3','h4','dt','dl','br','table'): s.f()
        if t in('td','th','dd'): s.c+=' | '
        if t=='a': s.h=a.get('href');s.t=''
        if t=='img':
            x=a.get('alt') or ''
            s.t+=x;s.c+=' '+x if re.search('株|円',x) else ''
            if re.search(r'優待|yutai|yuutai|benefit',x+(a.get('src') or ''),re.I): s.img.append(a.get('src') or '')
    def handle_endtag(s,t):
        if t in('script','style','noscript') and s.skip: s.skip-=1
        if t in('tr','p','li','table'): s.f()
        if t=='a' and s.h: s.a.append((s.h,s.t));s.h=None
    def handle_data(s,d):
        if not s.skip: s.c+=' '.join(d.split());s.t+=d
    def f(s):
        x=unicodedata.normalize('NFKC',s.c).strip(' |')
        if x: s.l.append(x)
        s.c=''
KEY=re.compile(r'\d+ ?株|株以上|株未満|円分|円相当|ポイント|基準日|月末|\d日現在|継続|廃止|枚|割引|優待|kg|カード|セット|贈呈|実施して')
NEG=re.compile(r'(優待.{0,25}(実施して(おりません|いません)|ございません|行っておりません|導入しておりません|設けておりません|ありません))')
YU=re.compile(r'優待|yutai|yuutai|yuutai|benefit|preferential|hospitality|incentive',re.I)
host=lambda u:'.'.join(urlparse(u).netloc.split('.')[-3:])
def lines(L,n=3000):
    o=[]
    for x in L:
        if KEY.search(x) and x[:220] not in o: o.append(x[:220])
    return '\n'.join(o)[:n]
def pdf(u):
    if not F._allowed(u): return ''
    F._wait_turn();r=requests.get(u,headers={'User-Agent':F.USER_AGENT},timeout=25)
    if r.status_code!=200 or len(r.content)>8e6: return ''
    with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
        f.write(r.content);f.flush()
        t=subprocess.run(['pdftotext','-layout','-l','4',f.name,'-'],capture_output=True,timeout=40).stdout.decode('utf8','ignore')
    return lines([re.sub(r'\s{2,}',' | ',unicodedata.normalize('NFKC',x)).strip() for x in t.split('\n')],2600)
YS=re.compile(r'yutai|yuutai|benefit|preferential|hospitality|incentive|privilege|complimentary|tokuten|gift',re.I)
def smap(start):
    '''サイトマップから、株主優待らしいページを探す'''
    p=urlparse(start);root=f'{p.scheme}://{p.netloc}';H={'User-Agent':F.USER_AGENT};out=[]
    try:
        r=requests.get(root+'/robots.txt',headers=H,timeout=15);q=re.findall(r'(?im)^sitemap:\s*(\S+)',r.text) if r.ok else []
    except Exception: q=[]
    q=(q or [root+'/sitemap.xml',root+'/sitemap_index.xml'])[:3];n=0
    while q and n<8:
        u=q.pop(0);n+=1
        if not F._allowed(u) or u.endswith('.gz'): continue
        F._wait_turn()
        try: r=requests.get(u,headers=H,timeout=20)
        except Exception: continue
        if not r.ok or len(r.content)>15e6: continue
        L=[x.strip().replace('&amp;','&') for x in re.findall(r'<loc>(.*?)</loc>',r.text,re.S)]
        if '<sitemapindex' in r.text: q+=sorted(L,key=lambda x:not re.search('ir|page|stock',x))[:6]
        out+=[x for x in L if YS.search(urlparse(x).path) and not re.search(r'/en/|recruit|career|saiyo|/20[01]\d',x)]
    return sorted(set(out),key=lambda x:(not re.search('yutai|yuutai',x),not re.search('/ir|stock|share|invest',x),len(x)))[:4]
def run(start,first=()):
    q=[(3,0,start)]+[(0,0,x) for x in first];seen=set();R={'pages':[],'neg':[],'err':[],'pdf':[],'img':[]};end=time.time()+170;n=0;PD=[]
    while q and n<20 and len(R['pages'])<3 and time.time()<end:
        q.sort();p,_,u=q.pop(0)
        if u in seen: continue
        seen.add(u);n+=1
        for rend in (False,True):
            try: h=F.get(u,render=rend)
            except Exception as e: R['err'].append(f'{u} {str(e)[:70]}');h=''
            if not h: break
            t=T()
            try: t.feed(h);t.f()
            except Exception: break
            txt='\n'.join(t.l)
            if len(t.a)>=6 and (p!=0 or re.search(r'\d+ ?株',txt)): break
        if not h: continue
        m=NEG.search(txt)
        if m: R['neg'].append([u,m[0][:80]])
        if '優待' in txt and re.search(r'\d+ ?株|単元',txt) and (p==0 or re.search(r'優待.{0,400}(円|贈呈|進呈|割引)',txt,re.S)):
            i=min([j for j,x in enumerate(t.l) if '優待' in x] or [0])
            L=t.l if p==0 else t.l[max(0,i-3):i+90]
            R['pages'].append([u,lines(L)]);R['img']+=[urljoin(u,x) for x in t.img][:4]
        for a,x in t.a:
            try: v=urljoin(u,a).split('#')[0]
            except ValueError: continue
            if not v.startswith('http') or v in seen: continue
            if '.pdf' in v.lower():
                if '優待' in x: PD.append((x.strip()[:80],v))
                continue
            if host(v).split('.')[-2:]!=host(u).split('.')[-2:] and not YU.search(x+v): continue
            if host(v).split('.')[-2:]==host(start).split('.')[-2:] or host(v)==host(u):
                if YU.search(x+v) and not re.search(r'login|contact|en/|/news/20[01]',v): q.append((0,len(v),v))
                elif re.search(r'株式情報|株式について|株式・|株主還元|個人投資家|株主・|配当|株主の皆|株主メモ|株式のご案内|株主様',x): q.append((1,len(v),v))
                elif re.search(r'\bIR\b|IR情報|投資家|株主',x) or re.search(r'/ir/?$|/investors?/?$',v): q.append((2,len(v),v))
                elif re.search(r'会社情報|企業情報|会社案内|会社概要|企業サイト|コーポレート|corporate',x,re.I): q.append((4,len(v),v))
    for x,v in list(dict.fromkeys(PD))[:2]:
        try: R['pdf'].append([v,x,pdf(v)])
        except Exception as e: R['err'].append(f'{v} {str(e)[:60]}')
    R['pdfs']=list(dict.fromkeys(PD))[:6];return R
if __name__=='__main__':
    n,of=map(int,sys.argv[1].split('/'));L=json.load(open('out/list4.json'))[n::of];O={}
    for c in L:
        r=O[c['id']]={'website':c['website']}
        try: m=smap(c['website']);r['map']=m;r['y']=run(c['website'],m)
        except Exception as e: r['cerr']=str(e)[:100]
        json.dump(O,open(f'out/y4_{n}.json','w'),ensure_ascii=False)
    F.close()
