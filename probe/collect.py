"""Actions で、chem の会社だけ 決算日の更新→過去の補い→値動き を行い out.json に書く"""
import json,sys
from datetime import datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from scraper import update,backfill,results
cfg=json.loads(Path('companies.json').read_text()); tr=[c for c in cfg['companies'] if c.get('industry')=='chem']; ids={c['id'] for c in tr}
full=json.loads(Path('docs/data/earnings.json').read_text())
cf=Path('probe/cfg.json'); df=update.ROOT/'probe/data.json'
cf.write_text(json.dumps({**cfg,'companies':tr})); df.write_text(json.dumps({'events':[e for e in full['events'] if e['company'] in ids],'status':{}}))
update.CONFIG=cf; update.DATA=df
update.run()
data=json.loads(df.read_text()); print('backfill',backfill.run(data,tr,datetime.now(ZoneInfo('Asia/Tokyo')).date(),pause=.3))
df.write_text(json.dumps(data,ensure_ascii=False)); update.run(offline=True)
import scraper.news as N
from scraper import results as R
d=json.loads(df.read_text()); out=R.run(d,tr,{},datetime.now(timezone.utc)); Path('probe/results.json').write_text(json.dumps(out,ensure_ascii=False))
st=N.refresh(N.store_path('chem'),N.Rules(N.load_config(),'chem'),True); print('news',len((st or {}).get('items',[])))
import shutil; shutil.copy(N.store_path('chem'),'probe/news_chem.json')
# 2
