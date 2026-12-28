"""Actions で、新しい日本の会社だけ、短信の配当の予想と、過去の配当・株価の記録を集める"""
import json,sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
n,k=int(sys.argv[1]),int(sys.argv[2])
cfg=json.loads(Path('companies.json').read_text()); old=set(json.loads(Path('probe/old.json').read_text()))
tr=[c for c in cfg['companies'] if c['id'] not in old and c['market']=='JP'][n::k]
from scraper import dividends as V,dividends_auto as A
out=Path(f'probe/auto_{n}.json').resolve(); st=Path(f'probe/stats_{n}.json')
V.AUTO=out; out.write_text('{}')
st.write_text(json.dumps(V.fetch({c['id']:c for c in tr},datetime.now(ZoneInfo('Asia/Tokyo')).date()),ensure_ascii=False))
Path('companies.json').write_text(json.dumps({**cfg,'companies':tr},ensure_ascii=False))
A.main(['--all','--out',str(out)])
st.write_text(json.dumps(V.fetch({c['id']:c for c in tr},datetime.now(ZoneInfo('Asia/Tokyo')).date()),ensure_ascii=False))
