import json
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
    x, reply, yt = w.posts(b, "注目決算", start, end, 3, w.choose(b, evs, note("C0", "C1", "C2")))
    assert "会社1HD※" in x and "※は予想日" in x and "会社1HD（予想）" in yt
    assert "https://" not in x and "リプ" in x and w.weight(x) <= w.X_LIMIT
    assert reply.endswith("https://hitokuchi-kessan.com/x") and w.weight(reply) <= w.X_LIMIT
    assert "kessan/2027-01.html" in yt


def test_weight_counts_like_x():
    assert w.weight("決算 ab") == 7
    assert w.weight("決算\nhttps://hitokuchi-kessan.com/kessan/") == 4 + 1 + 23


def test_pickup_shows_on_its_week_and_hides_when_a_date_moves(tmp_path):
    (tmp_path / "data").mkdir()
    def pages(today: str, day: str) -> list[bool]:
        (tmp_path / "data" / "pickup.json").write_text(json.dumps(
            {"title": "注目決算", "start": "2026-12-28", "end": "2027-01-01", "v": "abc", "picks": [["C0", day]]}), encoding="utf-8")
        b = book(["2026-12-30", "2026-12-28"], today)
        data = {"companies": list(b.comp.values()), "events": b.events}
        for c in data["companies"]:
            c.update(market="JP", category="x")
        kessan.build(data, {}, b.today, "", tmp_path / "c", tmp_path)
        return ["img/pickup/share.png?v=abc" in (t := (tmp_path / "kessan" / n).read_text(encoding="utf-8")) and "square.png" in t for n in ("index.html", "next-week.html")]
    assert pages("2026-12-27", "2026-12-30") == [False, True]
    assert pages("2026-12-28", "2026-12-30") == [True, False]
    assert pages("2026-12-27", "2026-12-29") == [False, False]
