"""過去の決算日を補う（scraper/backfill.py）のテスト。ネットにはつながない。"""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from scraper.backfill import add_past, run

JP = {"id": "5801", "market": "JP", "tz": "Asia/Tokyo", "ir_url": "https://example.jp/ir"}
US = {"id": "AVGO", "market": "US", "tz": "America/New_York", "usual_time": "16:15", "ir_url": "https://example.com/ir"}
TODAY = date(2026, 12, 22)


def ts(s, tz="America/New_York"):
    return datetime.fromisoformat(s).replace(tzinfo=ZoneInfo(tz))


def test_adds_only_past_and_new():
    events = [{"company": "5801", "date": "2026-11-05", "status": "done"}]
    found = [ts("2026-11-04T02:00"), ts("2026-08-06T02:00"), ts("2027-02-08T02:00"), ts("2023-01-01T02:00")]
    added = add_past(events, JP, found, TODAY)
    assert [e["date"] for e in added] == ["2026-08-06"]   # 11/4 は 11/5 と同じ決算、未来と古すぎるものは足さない
    assert added[0]["status"] == "done" and added[0]["backfill"] == "yahoo" and added[0]["source"] == JP["ir_url"]


def test_foreign_gets_japan_time_from_usual_time():
    added = add_past([], US, [ts("2026-09-04T16:15")], TODAY)
    assert added[0]["date"] == "2026-09-04" and added[0]["jst"] == "2026-09-05T05:15" and added[0]["jst_guess"]


def test_run_skips_companies_with_enough_history():
    data = {"events": [{"company": "AVGO", "date": f"2026-0{m}-01", "status": "done"} for m in range(1, 7)]}
    calls = []
    n = run(data, [JP, US], TODAY, fetch=lambda s: calls.append(s) or [ts("2026-05-07T02:00")], pause=0)
    assert calls == ["5801.T"] and n == 1
