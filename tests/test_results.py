"""発表済みの決算への株価の反応（scraper/results.py）のテスト。ネットにはつながない。"""
from datetime import date, datetime, timezone

from scraper.results import compute, quote_symbol, reaction_days, run, settled

DAYS = [date(2026, 11, d) for d in (17, 18, 19, 20, 21, 24, 25)]   # 11/22・23 は休み
UTC = timezone.utc


def test_quote_symbol():
    assert quote_symbol({"id": "8035", "market": "JP"}) == "8035.T"
    assert quote_symbol({"id": "NVDA", "market": "US"}) == "NVDA"
    assert quote_symbol({"id": "TSM", "market": "INTL", "quote": "2330.TW"}) == "2330.TW"
    assert quote_symbol({"id": "ANT", "market": "US", "quote": None}) is None


def test_us_after_close_reacts_next_day():
    # 日本時間 11/20 6:20 = 米国東部 11/19 16:20（引け後）→ 11/19 終値 → 11/20 終値
    ev = {"company": "NVDA", "date": "2026-11-19", "jst": "2026-11-20T06:20"}
    when = datetime.fromisoformat("2026-11-20T06:20+09:00")
    assert reaction_days(when, "NVDA", DAYS) == (date(2026, 11, 19), date(2026, 11, 20))


def test_us_before_open_reacts_same_day():
    when = datetime.fromisoformat("2026-11-19T21:00+09:00")   # 米国東部 7:00
    assert reaction_days(when, "VRT", DAYS) == (date(2026, 11, 18), date(2026, 11, 19))


def test_japan_unknown_time_is_after_close_and_skips_holiday():
    assert reaction_days(date(2026, 11, 21), "8035.T", DAYS) == (date(2026, 11, 21), date(2026, 11, 24))


def test_japan_intraday_takes_full_next_day():
    when = datetime.fromisoformat("2026-11-19T15:00+09:00")   # 大引け（15:30）前
    assert reaction_days(when, "6857.T", DAYS) == (date(2026, 11, 18), date(2026, 11, 20))


def test_not_settled_while_market_open():
    now = datetime(2026, 11, 20, 12, 17, tzinfo=UTC)   # 米国は 11/20 の取引前
    assert not settled(date(2026, 11, 20), "NVDA", now)
    assert settled(date(2026, 11, 19), "NVDA", now)
    assert settled(date(2026, 11, 20), "8035.T", now)   # 日本は 21:17 なので引けている


def test_compute_change_verdict_and_eps():
    closes = {d: 100.0 for d in DAYS}
    closes[date(2026, 11, 20)] = 106.0
    ev = {"company": "NVDA", "date": "2026-11-19", "jst": "2026-11-20T06:20"}
    eps = [{"date": date(2026, 11, 19), "surprise": 4.2}]
    r = compute(ev, {"tz": "America/Los_Angeles"}, "NVDA", closes, eps, datetime(2026, 11, 25, tzinfo=UTC))
    assert r["change"] == 0.06 and r["verdict"] == "good"
    assert r["eps"] == "beat" and r["eps_surprise"] == 4.2
    assert (r["base_date"], r["react_date"]) == ("2026-11-19", "2026-11-20")


def test_run_keeps_old_results_and_skips_unlisted():
    data = {"events": [
        {"company": "8035", "date": "2026-11-19", "status": "done", "jst": None},
        {"company": "8035", "date": "2027-02-05", "status": "confirmed"},
        {"company": "ANT", "date": "2026-11-19", "status": "done"},
    ]}
    companies = [{"id": "8035", "market": "JP", "tz": "Asia/Tokyo"}, {"id": "ANT", "market": "US", "quote": None, "tz": "UTC"}]
    closes = {d: 100.0 for d in DAYS}
    closes[date(2026, 11, 20)] = 95.0
    calls = []
    out = run(data, companies, {}, datetime(2026, 11, 25, tzinfo=UTC),
              fetch_closes=lambda s: calls.append(s) or closes, fetch_eps=lambda s: [], pause=0)
    assert calls == ["8035.T"]
    r = out["results"]["8035|2026-11-19"]
    assert r["verdict"] == "bad" and r["change"] == -0.05
    # 2回目は取りに行かない
    calls.clear()
    out2 = run(data, companies, out, datetime(2026, 11, 26, tzinfo=UTC),
               fetch_closes=lambda s: calls.append(s) or closes, fetch_eps=lambda s: [], pause=0)
    assert calls == [] and out2["results"] == out["results"]
