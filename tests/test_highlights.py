"""注目の予定のページ（scraper/highlights.py）。ネットワークは使わない。"""
import json
from datetime import date

from scraper import highlights as hl
from scraper import milestones as ms

DAY = date(2026, 12, 29)


def test_monthly_file_is_valid():
    ids = {c["id"] for c in json.loads((hl.ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    assert hl.problems(ids) == []


def test_todo_tells_when_next_date_is_missing(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"items": [{"company": "9843", "what": "売上", "point": "x", "source_name": "ニトリ", "source": "https://example.com", "checked": "2026-12-29", "dates": {"2026-12": "2027-01-05"}}]}), encoding="utf-8")
    assert hl.todo(date(2027, 1, 5), f) == []
    assert "9843" in hl.todo(date(2027, 1, 6), f)[0]


def item(**k):
    return {"id": "a", "industry": "bank", "companies": [], "kind": "stats", "title": "米国の雇用統計（12月分）", "note": "n", "source_name": "s", "source": "https://example.com", "checked": "2026-12-29", "date": "2027-01-08", **k}


def test_same_event_in_two_industries_becomes_one_big_card():
    got = [x for x in hl.collect(ms.prepare([item(companies=["JPM"]), item(id="b", industry="service", companies=["2181"])], DAY), DAY) if x["kind"] == "stats"]
    assert len(got) == 1 and got[0]["size"] == "big" and got[0]["companies"] == ["JPM", "2181"]


def test_finished_events_are_left_out_and_page_works_without_plans():
    assert not [x for x in hl.collect(ms.prepare([item(date="2026-12-01", result="済み")], DAY), DAY) if x["id"] == "a"]
    html = hl.page({"companies": [{"id": i["company"], "name": "会社"} for i in json.loads((hl.ROOT / "monthly.json").read_text(encoding="utf-8"))["items"]],
                    "industries": [{"id": "retail", "name": "小売"}, {"id": "chip", "name": "半導体"}], "events": []}, [], date(2030, 1, 1))
    assert "<h1>注目の予定</h1>" in html and "次の大きな予定" not in html
