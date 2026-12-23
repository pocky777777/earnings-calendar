"""業種の切り替え（自動運転など）のテスト。"""
import json

from scraper.pages import DOCS, INDUSTRY_PAGE, ROOT, only

CFG = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))


def test_categories_belong_to_one_industry():
    cats = [c for i in CFG["industries"] for c in i["categories"]]
    assert len(cats) == len(set(cats))
    by = {i["id"]: i["categories"] for i in CFG["industries"]}
    assert by["chip"] == CFG["categories"]
    for c in CFG["companies"]:
        assert c["category"] in by[c.get("industry", "chip")], c["id"]
        for ind, cat in c.get("also", {}).items():
            assert cat in by[ind] and ind != c.get("industry", "chip"), c["id"]


def test_only_picks_the_industry():
    data = {**CFG, "events": [{"company": "NVDA"}, {"company": "7203"}, {"company": "MU"}]}
    car, chip = only(data, "car"), only(data, "chip")
    assert {e["company"] for e in car["events"]} == {"NVDA", "7203"}
    assert {e["company"] for e in chip["events"]} == {"NVDA", "MU"}
    assert next(c for c in car["companies"] if c["id"] == "NVDA")["category"] == "車の頭脳（半導体）"
    assert next(c for c in chip["companies"] if c["id"] == "NVDA")["category"] == "AI半導体"


def test_industry_pages():
    for ind in CFG["industries"]:
        if ind["id"] == "chip":
            continue
        assert ind["id"] in INDUSTRY_PAGE
        html = (DOCS / ind["page"]).read_text(encoding="utf-8")
        assert f'data-industry="{ind["id"]}"' in html
        assert f'earnings-calendar/{ind["page"]}">' in html      # canonical
        head = html.split("</header>")[0]
        assert 'href="week.html"' not in head and "76社" not in html
