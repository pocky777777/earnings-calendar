from datetime import date

import pytest

from scraper import kessan
from scraper import weekly_image as w


def book(days: list[str], today: str = "2026-12-27") -> kessan.Book:
    comps = [{"id": f"C{i}", "name": f"会社{i}ホールディングス", "industry": "chip"} for i in range(len(days))]
    evs = [{"company": f"C{i}", "date": d, "status": "estimated" if i % 2 else "confirmed"} for i, d in enumerate(days)]
    return kessan.Book({"companies": comps, "events": evs}, {}, date.fromisoformat(today), "", [])


def note(*ids: str, point: str = "ひとこと") -> dict:
    return {"picks": [{"id": i, "point": point, "source": "https://example.com/"} for i in ids]}


def test_period_is_next_week_and_grows_when_quiet():
    busy = w.period(book(["2026-12-28"] * 6 + ["2027-01-06"]))
    assert busy[:2] == (date(2026, 12, 28), date(2027, 1, 1)) and len(busy[2]) == 6
    quiet = w.period(book(["2026-12-28", "2027-01-06", "2027-01-08"]))
    assert quiet[:2] == (date(2026, 12, 28), date(2027, 1, 8)) and len(quiet[2]) == 3


def test_choose_checks_the_note_and_sorts_by_date():
    b = book(["2026-12-30", "2026-12-28", "2026-12-29"])
    evs = w.period(b)[2]
    assert [e["company"] for e, _ in w.choose(b, evs, note("C0", "C1", "C2"))] == ["C1", "C2", "C0"]
    for bad in (note("C0", "C1"), note("C0", "C1", "X"), note("C0", "C1", "C2", point="あ" * 25)):
        with pytest.raises(ValueError):
            w.choose(b, evs, bad)


def test_posts_mark_estimates_and_fit_x():
    b = book(["2026-12-28", "2027-01-06", "2027-01-08"])
    start, end, evs = w.period(b)
    x, yt = w.posts(b, "注目決算", start, end, 3, w.choose(b, evs, note("C0", "C1", "C2")))
    assert "会社1HD※" in x and "※は予想日" in x and "会社1HD（予想）" in yt
    assert "kessan/2027-01.html" in x and w.weight(x) <= w.X_LIMIT


def test_weight_counts_like_x():
    assert w.weight("決算 ab") == 7
    assert w.weight("決算\nhttps://hitokuchi-kessan.com/kessan/") == 4 + 1 + 23
