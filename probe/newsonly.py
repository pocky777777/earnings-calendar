from scraper import news
from datetime import timedelta
news.LOOKBACK=timedelta(days=5)
cfg=news.load_config(); s=news.refresh(news.store_path("water"),news.Rules(cfg,"water"),True)
for i in s["items"]: print(i.get("topic"),"|",i["title"],"|",i.get("source"),"|",",".join(i.get("companies",[])))
