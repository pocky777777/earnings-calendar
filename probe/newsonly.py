from scraper import news
from datetime import timedelta
news.LOOKBACK=timedelta(days=7)
from pathlib import Path
import json
cfg=news.load_config(); s=news.refresh(news.store_path("steel"),news.Rules(cfg,"steel"),True)
print(len(s["items"])); Path("probe/titles.txt").write_text("\n".join(f"{i.get('topic')} | {i['title']} | {','.join(i.get('companies',[]))}" for i in s["items"]))
#5
#6
