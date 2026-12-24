"""決算日の定期点検（scraper/audit.py）の見比べのテスト。"""
from datetime import date

from scraper import audit

TODAY = date(2026, 12, 24)
CO = {"id": "X", "name": "X", "tz": "Asia/Tokyo", "market": "JP", "lang": "ja", "ir_url": "https://example.com/ir/"}


def ev(d, status="estimated", **kw):
    return {"company": "X", "date": d, "status": status, **kw}


def hit(d, approx=None):
    return {"date": d, "time": None, "approx": approx, "text": "決算発表", "url": "u"}


def test_only_differences_are_reported():
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), [hit("2027-02-05")]) is None
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), []) is None
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), [hit("2027-05-10")]) is None   # 次の四半期の日付
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), [hit("2027-02-09")])[0].startswith("確定の日付と")
    assert audit.compare(CO, ev("2027-01-05"), [hit("2026-12-25")])[1]["date"] == "2026-12-25"


def test_period_only_announcements():
    known = ev("2027-01-25", "confirmed", approx="1月下旬")
    assert audit.compare(CO, known, [hit("2027-01-25", "1月下旬")]) is None
    assert audit.compare(CO, known, [hit("2027-01-29")])[0].startswith("予想・未定だが")   # 日付が決まった
    assert audit.compare(CO, ev("2027-01-28"), [hit("2027-01-25", "1月下旬")])[0].startswith("会社は時期だけ")


def test_near_companies_only_unless_all():
    nexts = {"X": ev("2027-01-10"), "Y": ev("2027-02-10")}
    cs = [CO, {**CO, "id": "Y"}, {**CO, "id": "Z"}]
    assert [c["id"] for c in audit.select(cs, nexts, TODAY, False)] == ["X"]
    assert len(audit.select(cs, nexts, TODAY, True)) == 3


def test_odd_dates():
    rows = audit.odd([ev("2027-01-09"), ev("2027-01-20")], {"X": CO}, TODAY)
    assert any("休みの日" in r for r in rows) and any("2つ" in r for r in rows)
    assert audit.odd([ev("2027-01-08"), ev("2027-04-09")], {"X": CO}, TODAY) == []


def test_reads_day_first_dates_and_follows_calendar_links():
    html = "<p>9 February 2027 FY 2026 results</p><p>7 May 2026 Annual General Meeting</p>"
    assert [f["date"] for f in audit.dates_in({**CO, "lang": "en"}, "u", html, {}, TODAY)][-1] == "2027-02-09"
    page = '<a href="/ir/calendar/">IRカレンダー</a><a href="/a.pdf">決算発表予定日</a><a href="/news/1">決算発表予定日のお知らせ</a>'
    assert audit.links(page, "https://example.com/ir/") == ["https://example.com/ir/calendar/", "https://example.com/news/1"]
