"""上場会社の一覧（EDINETコードリスト）を取り、サイトにまだない会社を並べる"""
import csv,io,json,re,zipfile,requests
z=zipfile.ZipFile(io.BytesIO(requests.get('https://disclosure2dl.edinet-fsa.go.jp/searchdocument/codelist/Edinetcode.zip',timeout=60,headers={'User-Agent':'earnings-calendar-bot/0.2 (+https://github.com/pocky777777/earnings-calendar)'}).content))
R=list(csv.reader(io.StringIO(z.read(z.namelist()[0]).decode('cp932','replace'))));print(R[0],R[1],R[2])
h=R[1];ix=lambda n:next(i for i,x in enumerate(h) if n in x)
K={k:ix(n) for k,n in dict(list='上場区分',name='提出者名',en='提出者名（英字）',yomi='ヨミ',ind='業種',code='証券コード',end='決算日').items()}
have={c['id'] for c in json.load(open('companies.json'))['companies']};yu=set(json.load(open('docs/data/yutai.json'))['companies'])
out=[];import os;os.makedirs('out',exist_ok=True)
for r in R[2:]:
    c=r[K['code']].strip()
    if len(c)<4 or r[K['list']]!='上場': continue
    c=c[:4]
    if c in yu: continue
    out.append(dict(id=c,name=r[K['name']],en=r[K['en']],yomi=r[K['yomi']],ind=r[K['ind']],end=r[K['end']],have=c in have))
json.dump(out,open('out/list.json','w'),ensure_ascii=False,indent=0);print(len(out),sum(x['have'] for x in out))
