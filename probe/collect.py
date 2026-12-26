"""Actions で、trade の会社だけ 決算日の更新→過去の補い→値動き を行い out.json に書く"""
import json,sys
n=int(sys.argv[1])
from datetime import datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from scraper import update,backfill,results
cfg=json.loads(Path('companies.json').read_text()); tr=[c for c in cfg['companies'] if c.get('industry')=='medical'][n::4]; ids={c['id'] for c in tr}
full=json.loads(Path('docs/data/earnings.json').read_text())
cf=Path('probe/cfg_%d.json'%n); df=update.ROOT/('probe/data_%d.json'%n)
cf.write_text(json.dumps({**cfg,'companies':tr})); df.write_text(json.dumps({'events':[e for e in full['events'] if e['company'] in ids],'status':{}}))
update.CONFIG=cf; update.DATA=df
update.run()
data=json.loads(df.read_text()); print('backfill',backfill.run(data,tr,datetime.now(ZoneInfo('Asia/Tokyo')).date(),pause=.3))
df.write_text(json.dumps(data,ensure_ascii=False)); update.run(offline=True)
data=json.loads(df.read_text())
out=results.run(data,tr,{},datetime.now(timezone.utc),pause=.3)
Path('probe/results_%d.json'%n).write_text(json.dumps(out,ensure_ascii=False))
