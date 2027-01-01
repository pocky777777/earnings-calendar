"""読み物（scraper/learn.py）のテスト。公開しているデータで作って確かめる。"""
import json
import re
from datetime import date

from scraper import learn
from scraper.pages import DOCS

DATA = json.loads((DOCS / "data" / "earnings.json").read_text(encoding="utf-8"))
RESULTS = json.loads((DOCS / "data" / "results.json").read_text(encoding="utf-8"))["results"]
STATS = json.loads((DOCS / "data" / "dividend_stats.json").read_text(encoding="utf-8"))["companies"]
ARTICLES = learn.articles(learn.numbers(DATA, RESULTS, STATS, date(2027, 1, 1)))


def test_every_article_is_listed_and_linked():
    ids = [a["id"] for a in ARTICLES]
    assert sorted(ids) == sorted(i for _, v in learn.GROUPS for i in v)
    for a in ARTICLES:
        assert a["id"] not in a["links"] and set(a["links"]) <= set(ids)
        assert len(re.sub(r"<[^>]+>", "", "".join(h for _, h in a["body"]))) > 500, a["id"]


def test_articles_do_not_recommend_trades():
    text = json.dumps(ARTICLES, ensure_ascii=False)
    assert not re.search(r"買い時|おすすめ|買うべき|売るべき|必ず上がる|nan%", text)


def test_small_data_makes_no_pages(tmp_path):
    assert learn.build({"companies": [], "industries": [], "events": []}, {}, date(2027, 1, 1), tmp_path) == ["learn/numbers.html"]
