"""銘柄ごとのくわしい解説（drug_guides.json → docs/drug/）。"""
import json

from scraper import guides
from scraper.pages import ROOT, company_plans, plan_text, section_of, section_url

COMPANIES = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]
NAMES = {c["id"]: c["name"] for c in COMPANIES}


def test_guides_are_well_formed():
    assert guides.problems(guides.load(), set(NAMES)) == []


def test_guess_needs_a_reason():
    g = json.loads(json.dumps(guides.load()[0]))
    g["when"][0] = ["2027年", "申請", "", "guess"]
    assert guides.problems([g], set(NAMES))


def test_page_separates_guesses_from_announcements():
    items = guides.load()
    g = next(x for x in items if x["id"] == "219A")
    html = guides.guide_page(g, items, NAMES, None)
    assert html.count("推測の理由：") == sum(w[3] == "guess" for w in g["when"]) > 0
    assert "ハートシードの治験・承認はいつ？" in html and "HS-001の効果は？" in html and "オンコリスとの比較" in html
    assert "投資の助言ではありません" in html and '"FAQPage"' in html


def test_build_removes_old_pages(tmp_path):
    (tmp_path / "drug").mkdir()
    (tmp_path / "drug" / "OLD.html").write_text("x")
    made = guides.build(guides.load(), NAMES, {}, tmp_path)
    assert not (tmp_path / "drug" / "OLD.html").exists()
    assert all((tmp_path / p).exists() for p in made) and "bio-guide.html" in made


def test_menu_place():
    assert section_of("drug/219A.html", "bio") == "guide.html"
    assert section_url("guide.html", "car") == "car.html"


def test_company_page_links_to_guide():
    c = next(x for x in COMPANIES if x["id"] == "4588")
    g = next(x for x in guides.load() if x["id"] == "4588")
    assert "../drug/4588.html" in company_plans(c, [], "bio", g)
    assert company_plans(c, [], "bio") == ""


def test_plan_text():
    assert plan_text([{"approx": "2027年内", "title": "薬の承認"}]) == "2027年内に「薬の承認」"


def test_every_guide_has_pictures_and_stage():
    items = guides.load()
    for g in items:
        html = guides.guide_page(g, items, NAMES, None)
        assert html.count('class="art-pic"') == 3 and html.count('aria-current="step"') == 1, g["id"]
        assert html.count('class="hbars"') == len(g.get("charts", []))


def test_bad_picture_and_chart_are_reported():
    g = json.loads(json.dumps(guides.load()[0]))
    g["art"][0][0], g["charts"][0]["rows"][0][1] = "nothing", 999
    assert len(guides.problems([g], set(NAMES))) == 2


def test_every_drug_maker_has_a_stage_picture():
    from scraper import guide_art
    items, others = guides.load(), guides.load_others()
    assert guides.other_problems(others, items, set(NAMES)) == []
    stages = guides.stage_data(items, others)
    assert {c["id"] for c in COMPANIES if c["category"] in ("バイオベンチャー", "国内の製薬大手", "海外の製薬大手")} == set(stages)
    for s in guide_art.STAGES:
        html = guide_art.strip(s)
        assert html.count("<li") == 6 and html.count('class="now"') == 1 and f"今は{s}" in html
        assert html.count('class="st st-') == 6 and "<svg" not in html   # 段階の絵は、ほかと同じ立体の絵


def test_stage_is_shown_on_company_page():
    st = guides.stage_data(guides.load(), guides.load_others())["2160"]
    c = next(x for x in COMPANIES if x["id"] == "2160")
    html = company_plans(c, [], "bio", None, st)
    assert "road-strip" in html and "次は：" in html and st["source"] in html


def test_every_picture_is_the_same_3d_art():
    """薬の解説の絵は、どれも立体の絵のファイルがある（平らな図形に戻さない）。"""
    from scraper import guide_art
    from scraper.pages import DOCS
    assert {f.stem for f in (DOCS / "img" / "drug").glob("*.webp")} == set(guide_art.ICONS)
    assert "<svg" not in guide_art.flow([["pill", "説明"]]) + guide_art.road()
