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


def test_every_section_can_switch_industry():
    """どの種類のページでも業種を切り替えられ、同じ種類のページへ移ること。"""
    import re

    from scraper.pages import INDUSTRY_NAV, SITE, page_shell
    assert [(i["id"], i["name"]) for i in CFG["industries"]] == [(k, v["name"]) for k, v in INDUSTRY_NAV.items()]
    for a, b, depth in [("analysis.html", "car-analysis.html", ""), ("news.html", "car-news.html", ""), ("week.html", "car-week.html", ""),
                        ("ranking.html", "car-ranking.html", ""), ("c/", "c/car.html", "../")]:
        for path, ind in ((a, "chip"), (b, "car")):
            h = page_shell("題", "説明", SITE + path, "", depth=depth, industry=ind)
            sw = h[h.index('<nav class="industries"'):h.index("</header>")]
            root = depth or "./"
            assert re.findall(r'href="([^"]+)"', sw) == [root + a, root + b]
            assert re.search(r'aria-current="true">([^<]+)<', sw)[1] == INDUSTRY_NAV[ind]["name"]
    h = page_shell("題", "説明", SITE + "c/TSLA.html", "", industry="car")
    assert 'href="../car.html#month"' in h and 'href="../car-week.html"' in h
    assert 'href="../c/" ' not in h and 'aria-current="true">会社一覧' in h


def test_car_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "car")
    pick = lambda t, lang="ja": r.pick(lang, "nikkei.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("ウェイモ、東京で無人タクシーの試験を拡大へ")
    assert got and got["topic"] == "無人タクシー・バス"
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None
    assert pick("Tesla robotaxi crash prompts NHTSA investigation", "en")["topic"] == "規制・安全"
