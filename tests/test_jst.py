"""日付と時刻をすべて日本時間で表示するための変換（set_jst）のテスト。"""
from datetime import date

from scraper.update import estimate, set_jst

MU = {"id": "MU", "market": "US", "tz": "America/New_York", "usual_time": "16:00", "ir_url": "x"}
TOKYO = {"id": "8035", "market": "JP", "tz": "Asia/Tokyo", "ir_url": "x"}


def test_time_unknown_us_after_close_moves_to_next_morning_jst():
    # マイクロン: 米国12/17（木）引け後 → 日本時間12/18（金）朝
    ev = {"company": "MU", "date": "2026-12-17", "time": None, "tz": "America/New_York"}
    set_jst(ev, MU)
    assert ev["jst"] == "2026-12-18T06:00" and ev["jst_guess"] is True


def test_announced_time_wins_and_clears_guess():
    ev = {"company": "MU", "date": "2026-12-17", "time": "16:30", "tz": "America/New_York", "jst_guess": True}
    set_jst(ev, MU)
    assert ev["jst"] == "2026-12-18T06:30" and "jst_guess" not in ev


def test_approx_and_japanese_without_time_stay_without_jst():
    ev = {"company": "MU", "date": "2027-01-25", "time": None, "approx": "1月下旬"}
    set_jst(ev, MU)
    assert ev["jst"] is None
    ev = {"company": "8035", "date": "2027-02-05", "time": None}
    set_jst(ev, TOKYO)
    assert ev["jst"] is None


def test_estimated_us_event_is_placed_in_jst():
    events = [{"company": "MU", "date": "2026-09-23", "status": "done"}]
    out = estimate(events, MU, date(2026, 12, 1))
    est = [e for e in out if e["status"] == "estimated"][0]
    assert est["jst"] and est["jst"][:10] > est["date"]
