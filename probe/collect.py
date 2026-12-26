"""Actions で、steel の会社だけ 決算日の更新→過去の補い→値動き を行い probe/ に書く"""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from scraper import update,backfill,results
cfg=json.loads(Path('companies.json').read_text()); tr=[c for c in cfg['companies'] if c.get('industry')=='steel']; ids={c['id'] for c in tr}
full=json.loads(Path('docs/data/earnings.json').read_text())
cf=update.ROOT/'probe/cfg.json'; df=update.ROOT/'probe/data.json'
cf.write_text(json.dumps({**cfg,'companies':tr})); df.write_text(json.dumps({'events':[e for e in full['events'] if e['company'] in ids],'status':{}}))
update.CONFIG=cf; update.DATA=df
update.run()
data=json.loads(df.read_text()); print('backfill',backfill.run(data,tr,datetime.now(ZoneInfo('Asia/Tokyo')).date(),pause=.3))
df.write_text(json.dumps(data,ensure_ascii=False)); update.run(offline=True)
data=json.loads(df.read_text())
r=results.run(data,tr,{'results':{}},datetime.now(ZoneInfo('Asia/Tokyo')),pause=.3); Path('probe/results.json').write_text(json.dumps(r,ensure_ascii=False))
