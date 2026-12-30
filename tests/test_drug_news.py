"""創薬の会社の重要な発表（drug_news.json）と、お知らせの見出し集め（bio_ir.py）。"""
import json
from datetime import date

from scraper import bio_ir, drug_news, guides
from scraper.news import news_page
from scraper.pages import ROOT

COMPANIES = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]
NAMES = {c["id"]: c["name"] for c in COMPANIES}
ITEM = {"company": "4588", "day": "2026-12-25", "level": 3, "kind": "提携", "tone": "down", "title": "海外の販売提携が2027年にずれ込む", "body": "あ" * 50,
        "links": [{"source": "会社の発表", "url": "https://example.com/a"}]}


def test_file_is_well_formed():
    assert drug_news.problems(drug_news.load(), set(NAMES), date.today().max) == []
    assert drug_news.problems([{**ITEM, "title": "短い"}], set(NAMES), date(2026, 12, 30))
    assert drug_news.problems([ITEM], set(NAMES), date(2026, 12, 24))   # 未来の日付


def test_news_page_puts_big_ones_first():
    small = {**ITEM, "company": "4587", "level": 2, "title": "小さめの発表のみだし"}
    h = drug_news.news_panel([small, ITEM], NAMES, date(2026, 12, 30))
    assert h.index(ITEM["title"]) < h.index("そのほかの発表（1件）") < h.index(small["title"])
    assert drug_news.news_panel([ITEM], NAMES, date(2027, 2, 1)) == ""   # 古いものはニュースには出さない


def test_only_drug_news_page_shows_them():
    store = {"generated_at": "2026-12-30T04:00:00Z", "items": []}
    assert 'id="dn-h"' in news_page(store, COMPANIES, industry="bio")
    assert 'id="dn-h"' not in news_page(store, COMPANIES)


def test_company_page_folds_old_ones():
    assert "これまでの重要な発表" not in drug_news.company_panel([ITEM], "4588", date(2026, 12, 30))
    assert "これまでの重要な発表（1件）" in drug_news.company_panel([ITEM], "4588", date(2027, 6, 1))
    assert drug_news.company_panel([ITEM], "4587", date(2026, 12, 30)) == ""


def test_every_guided_company_is_watched():
    assert set(bio_ir.PAGES) == {g["id"] for g in guides.load()}


def test_releases_from_common_shapes():
    table = '<ul><li><span>2026.12.23</span> <span>適時開示</span> <a href="/a.pdf">業績予想の修正に関するお知らせ PDF （149KB）</a></li><li><span>2026.12.10</span><a href="/b.pdf">治験の開始に関するお知らせ</a></li></ul>'
    got = bio_ir.releases(table, "https://x.jp/ir/")
    assert got == [{"day": "2026-12-23", "title": "業績予想の修正に関するお知らせ", "url": "https://x.jp/a.pdf"},
                   {"day": "2026-12-10", "title": "治験の開始に関するお知らせ", "url": "https://x.jp/b.pdf"}]
    link = '<a href="/n/1"><p>2026.12.24</p><p>IR情報</p><p>新株予約権の大量行使に関するお知らせ</p></a>'
    assert bio_ir.releases(link, "https://x.jp/")[0] == {"day": "2026-12-24", "title": "新株予約権の大量行使に関するお知らせ", "url": "https://x.jp/n/1"}


def test_waiting_keeps_vague_titles_and_skips_routine():
    items = [{"day": "2026-12-25", "title": t, "url": "u"} for t in ("お問い合わせへの回答に関するお知らせ", "年末年始休業のお知らせ", "済んだ発表")]
    left = bio_ir.waiting({"4588": {"items": items}}, {"4588|2026-12-25|済んだ発表"})
    assert [x["title"] for _, x in left] == ["お問い合わせへの回答に関するお知らせ"]   # 題名だけでは中身が分からないものを落とさない


def test_unread_companies_are_reported():
    state = {c: {"read": "2026-12-30", "items": []} for c in bio_ir.PAGES if c != "4593"}
    assert bio_ir.unread(state, date(2026, 12, 30)) == ["4593"]
