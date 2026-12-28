"""会社ごとの解説（company_notes.json → 会社ページ）。"""
import json
from datetime import date

from scraper import notes
from scraper.pages import ROOT, company_page

IDS = {c["id"] for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
EVENTS = json.loads((ROOT / "docs" / "data" / "earnings.json").read_text(encoding="utf-8"))["events"]
DONE = {(e["company"], e["date"]) for e in EVENTS if e["status"] == "done"}
GUIDED = {g["id"] for g in json.loads((ROOT / "drug_guides.json").read_text(encoding="utf-8"))["items"]}
NOTE = {"id": "1", "after": "2026-10-09", "checked": "2026-12-28", "watch": [["売上<b>", "説明"], ["利益", "説明"]],
        "reason": {"text": "予想を上げたため。", "kind": "guess", "why": "同じ日に発表"}, "faq": [["質問？", "答え"]], "sources": [["短信", "https://example.com/a"]]}
MOVE = {"change": -0.05, "base_date": "2026-10-08", "react_date": "2026-10-13"}


def test_notes_are_well_formed():
    assert notes.problems(notes.load(), IDS, DONE, GUIDED) == []


def test_mistakes_are_found():
    done = {("1", "2026-10-09")}
    assert notes.problems([NOTE], {"1"}, done) == []
    for change in ({"after": "2026-10-10"}, {"checked": "きのう"}, {"watch": [["1つだけ", "説明"]]}, {"faq": []},
                   {"reason": {"text": "x", "kind": "guess"}}, {"sources": [["短信", "example.com"]]}):
        assert len(notes.problems([{**NOTE, **change}], {"1"}, done)) == 1, change
    assert notes.problems([NOTE], {"1"}, done, {"1"}) and notes.problems([NOTE, NOTE], {"1"}, done)


def test_section_uses_the_recorded_move_and_marks_guesses():
    html = notes.section("A&B", NOTE, "2026-10-09", MOVE)
    assert "A&amp;Bの次の決算の見どころ" in html and "売上&lt;b&gt;" in html
    assert "前回の決算で株価が下がった理由" in html and "10月8日の終値から10月13日の終値までに−5.0%" in html
    assert "推測の理由：同じ日に発表" in html
    assert "あまり動かなかった理由" in notes.section("A", NOTE, None, {**MOVE, "change": 0.002})
    assert notes.section("A", None, None, None) == ""


def test_old_points_disappear_after_the_next_results():
    html = notes.section("A", NOTE, "2027-01-12", MOVE)
    assert "見どころ" not in html and "2026年10月9日の決算で株価が下がった理由" in html


def test_company_page_shows_note_and_faq():
    c = {"id": "1", "name": "A社", "name_en": "A", "market": "JP", "category": "製造装置", "tz": "Asia/Tokyo", "ir_url": "https://example.com/"}
    ev = {"company": "1", "date": "2026-10-09", "time": None, "jst": None, "label": None, "status": "done", "source": "https://example.com/"}
    html = company_page(c, [ev], [], date(2026, 12, 28), "", {"1|2026-10-09": {**MOVE, "eps": None}}, own_note=NOTE)
    assert "A社の次の決算の見どころ" in html and "<dt>質問？</dt><dd>答え</dd>" in html
    assert '"name": "質問？"' in html
