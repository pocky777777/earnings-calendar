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
    data = {"checked": "2026-12-29", "companies": [c for c in ipo.load()["companies"] if "answer" in c]}   # 会社が増えても変わらないように、形だけを見る
    cal = ipo.industry_calendar(data, date(2026, 12, 29))
    fixed = {c["id"] for c in data["companies"] if c["status"] == "decided"}
    for x in cal.values():
        assert all(m["id"].removeprefix("ipo-") in fixed and m["day"] for m in x["items"])
        assert len(x["watch"]) <= 2 and not {w["name"] for w in x["watch"]} & {c["name"] for c in data["companies"] if c["id"] in fixed}


def test_todo_asks_again_after_a_week():
    d = date.fromisoformat(ipo.load()["checked"])
    assert ipo.todo(d) == [] and len(ipo.todo(date(2030, 1, 1))) >= 2


def test_new_company_without_its_own_page(tmp_path, monkeypatch):
    data = ipo.load()
    data["companies"].append({"id": "new", "name": "新しい会社", "code": "999A", "country": "日本", "market": "東証グロース", "status": "decided", "date": "2027-02-10", "industry": "bank", "what": "例",
                              "source": ["会社の発表", "https://example.com/new"], "schedule": {"range": "2027-01-20", "book": ["2027-01-21", "2027-01-27"], "price": "2027-01-28", "buy": ["2027-01-29", "2027-02-03"]}})
    monkeypatch.setattr(ipo, "load", lambda: data)
    assert ipo.problems({c["id"] for c in site()["companies"]}) == []
    (tmp_path / "data").mkdir()
    ipo.build(site(), date(2026, 12, 29), tmp_path)
    html = (tmp_path / "ipo.html").read_text(encoding="utf-8")
    assert "ipo/new.html" not in html and "https://example.com/new" in html
