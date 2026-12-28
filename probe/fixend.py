import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from scraper import dividends as V
ids=set(json.loads(Path('probe/fix.json').read_text())); c=json.loads(Path('companies.json').read_text())['companies']
Path('probe/fixed.json').write_text(json.dumps(V.fetch({x['id']:x for x in c if x['id'] in ids},datetime.now(ZoneInfo('Asia/Tokyo')).date()),ensure_ascii=False))
from scraper import results
d=json.loads(Path('docs/data/earnings.json').read_text()); d['events']=[e for e in d['events'] if e['company']=='9744']
r=results.run(d,[x for x in c if x['id']=='9744'],{'results':{}},datetime.now(ZoneInfo('Asia/Tokyo')),pause=.3)
Path('probe/r9744.json').write_text(json.dumps(r,ensure_ascii=False))
# 2
