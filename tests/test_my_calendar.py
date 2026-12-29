from datetime import date
from types import SimpleNamespace

from scraper.pages import holidays_near, my_rights


def row():
    return SimpleNamespace(c={"id": "2914"}, x={"when": ["6", "12"]}, gift={"when": ["12"]})


def test_rights_keep_the_day_just_passed():
    """権利付き最終日を過ぎた当日も、マイカレンダーから権利落ち日が消えない。"""
    got = my_rights(row(), False, date(2026, 12, 29))
    assert [x["day"] for x in got] == ["2026-12-29", "2027-06-29", "2027-12-29"]
    assert got[0]["last"] == "2026-12-28" and got[0]["what"] == "配当・優待" and got[0]["url"] == "c/2914.html"
    assert my_rights(row(), True, date(2026, 12, 29))[0]["url"] == "dividend/2914.html"


def test_holidays_cover_next_year():
    days = holidays_near(date(2026, 12, 29))
    assert "2027-01-11" in days and "2027-02-11" in days
