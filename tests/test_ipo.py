"""上場予定のページ（scraper/ipo.py）。ネットワークは使わない。"""
import json
from datetime import date

from scraper import ipo


def site():
    cs = json.loads((ipo.ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]
    return {"companies": cs, "events": []}


def test_file_is_valid():
    assert ipo.problems({c["id"] for c in site()["companies"]}) == []


def test_pages_work_before_and_after_listing(tmp_path):
    (tmp_path / "data").mkdir()
    for d, word in ((date(2026, 12, 29), "上場日"), (date(2030, 1, 1), "上場した日")):   # 予定が全部過ぎても作れる
        assert "ipo.html" in ipo.build(site(), d, tmp_path)
        assert f'<p class="ip-kick">{word}</p>' in (tmp_path / "ipo/gmo-ierae.html").read_text(encoding="utf-8")


def test_calendar_separates_fixed_dates_from_reports():
    cal = ipo.industry_calendar(ipo.load(), date(2026, 12, 29))
    assert [x["day"] for x in cal["cyber"]["items"]] == ["2027-02-03"]
    assert not cal["software"]["items"] and [x["name"] for x in cal["software"]["watch"]] == ["OpenAI", "サカナAI"]


def test_todo_asks_again_after_a_week():
    d = date.fromisoformat(ipo.load()["checked"])
    assert ipo.todo(d) == [] and len(ipo.todo(date(2030, 1, 1))) >= 2
