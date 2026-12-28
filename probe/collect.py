"""Actions で、新しい会社だけ 決算日の更新→過去の補い→値動き を行う（n 番目の組）"""
import json,sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from scraper import update,backfill,results
n,k=int(sys.argv[1]),int(sys.argv[2])
cfg=json.loads(Path('companies.json').read_text()); old=set(json.loads(Path('probe/old.json').read_text()))
tr=[c for c in cfg['companies'] if c['id'] not in old][n::k]; ids={c['id'] for c in tr}
full=json.loads(Path('docs/data/earnings.json').read_text())
cf=update.ROOT/f'probe/cfg_{n}.json'; df=update.ROOT/f'probe/data_{n}.json'
cf.write_text(json.dumps({**cfg,'companies':tr})); df.write_text(json.dumps({'events':[e for e in full['events'] if e['company'] in ids],'status':{}}))
update.CONFIG=cf; update.DATA=df
update.run()
data=json.loads(df.read_text()); print('backfill',backfill.run(data,tr,datetime.now(ZoneInfo('Asia/Tokyo')).date(),pause=.3))
df.write_text(json.dumps(data,ensure_ascii=False)); update.run(offline=True)
data=json.loads(df.read_text())
r=results.run(data,tr,{'results':{}},datetime.now(ZoneInfo('Asia/Tokyo')),pause=.3); Path(f'probe/results_{n}.json').write_text(json.dumps(r,ensure_ascii=False))
