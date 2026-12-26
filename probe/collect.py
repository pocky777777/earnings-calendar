import json
from datetime import datetime,timezone
from pathlib import Path
from scraper import results
ids={"DAR","GPRE","MNTK","OPAL"}
tr=[c for c in json.loads(Path('companies.json').read_text())['companies'] if c['id'] in ids]
d=json.loads(Path('docs/data/earnings.json').read_text()); d['events']=[e for e in d['events'] if e['company'] in ids]
Path('probe/results.json').write_text(json.dumps(results.run(d,tr,{},datetime.now(timezone.utc)),ensure_ascii=False))
