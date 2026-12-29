"""株式分割の権利落ち日に、利回りと値動きがずれないかの点検。"""
from datetime import date

from scraper import dividend_page as page, dividends as dv
from scraper.movers import after_split
from scraper.splits import adjust, drop_spikes

EX = "2026-12-29"
PX = [("2026-12-24", 6900.0), ("2026-12-25", 7059.0), ("2026-12-28", 7130.0), (EX, 2420.0)]


def test_price_and_dividend_are_put_on_the_new_share():
    px, div, split = adjust(PX, {"2026-09-29": 100.0, EX: 105.0}, {}, "2026-01-01")
    assert split == {EX: 3.0} and px[-1] == (EX, 2420.0) and px[-2] == ("2026-12-28", round(7130 / 3, 4))
    assert div == {"2026-09-29": 33.3333, EX: 35.0}   # 分割と同じ日の配当は、分割前の株数に出る


def test_already_adjusted_or_ordinary_moves_are_left_alone():
    done = [(d, v / 3 if d < EX else v) for d, v in PX]
    assert adjust(done, {}, {EX: 3.0}, "2026-01-01") == (done, {}, {EX: 3.0})
    for last in (5600.0, 4700.0):   # 21%安、34%安
        px = PX[:-1] + [(EX, last)]
        assert adjust(px, {}, {}, "2026-01-01")[0] == px
    cheap = [("2026-12-28", 100.0), (EX, 50.0)]
    assert adjust(cheap, {}, {}, "2026-01-01")[0] == cheap
    assert adjust(cheap, {}, {"2027-01-01": 2.0}, "2026-01-01")[2] == {EX: 2.0}


def test_wrong_price_is_dropped():
    px = [("2026-12-24", 2248.0), ("2026-12-25", 2255.0), ("2026-12-28", 1637261312.0)]
    assert drop_spikes(px) == px[:2]
    assert drop_spikes(px + [(EX, 2250.0)]) == px[:2] + [(EX, 2250.0)]


def test_amounts_checked_before_the_split_are_divided():
    s = {"years": [(2025, 58.33), (2026, 58.33)], "when": ["3", "9"], "end": 3, "year": 63.33, "paid": 30.0, "price": 1759.0, "price_day": EX, "splits": [[EX, 3.0]]}
    hand = {"when": ["3", "9"], "end": "3", "fy": 2027, "pay": {"2027-03": 100.0}, "year": 190.0, "source": "https://example.com", "checked": "2026-11-27"}
    x = dv.merge({"9999": hand}, {}, {"9999": s})["9999"]
    assert (x["year"], x["pay"]) == (63.33, {"2027-03": 33.33})
    assert dv.merge({"9999": {**hand, "checked": EX}}, {}, {"9999": s})["9999"]["year"] == 190.0   # 分割のあとに確かめた額はそのまま
    auto = {"day": "2026-11-02", "end": 3, "fy": 2027, "mid": 90.0, "last": 100.0, "total": 190.0, "before": 175.0, "source": "https://example.com"}
    assert dv.merge({}, {"9999": auto}, {"9999": s})["9999"]["year"] == 63.33
    assert dv.merge({}, {"9999": {**auto, "last": 33.0, "total": 123.0}}, {"9999": s})["9999"]["year"] is None   # 分割前と後の額が混ざった合計


def test_gift_yield_waits_until_the_shares_are_checked():
    c = {"id": "9999", "name": "テスト", "market": "JP", "industry": "bank"}
    x = {"when": ["3"], "end": "3", "pay": {}, "year": 60, "fy": 2027, "source": "https://example.com", "checked": EX}
    g = {"text": "クオカード 1,000円分", "shares": 100, "value": 1000, "source": "https://example.com", "checked": "2026-12-28"}
    s = {"price": 2000.0, "price_day": EX, "splits": [[EX, 3.0]]}
    assert page.Row(c, x, s, [], date(2026, 12, 29), g).total is None
    assert page.Row(c, x, s, [], date(2026, 12, 29), {**g, "checked": EX}).total == 0.035


def test_split_found_before_is_kept():
    assert dv.keep_splits({}, [[EX, 3.0]]) == {EX: 3.0}
    assert dv.keep_splits({"2027-01-01": 3.0}, [[EX, 3.0]]) == {"2027-01-01": 3.0}


def test_movers_do_not_count_a_split_as_a_fall():
    rows = {date.fromisoformat(d): (v, 1000.0) for d, v in PX}
    out = after_split(rows)
    assert abs(out[date(2026, 12, 29)][0] / out[date(2026, 12, 28)][0] - 1) < 0.03 and out[date(2026, 12, 28)][1] == 1000.0


def test_dividends_that_yahoo_has_not_adjusted_yet():
    raw, done = {"2025-09-29": 90.0, "2026-03-30": 90.0, "2026-09-29": 90.0}, {"2025-09-29": 30.0, "2026-03-30": 30.0, "2026-09-29": 30.0}
    before = {"end": 3, "years": [[2026, 180.0]], "year": 180.0}
    after = {"end": 3, "years": [[2026, 60.0]], "year": 60.0, "splits": [[EX, 3.0]]}
    for was in (before, after):
        for div in (raw, done):   # 株価だけ直った日も、配当まで直った日も、同じ額になる
            assert dv.late_dividends(div, {EX: 3.0}, was, date(2026, 12, 30)) == done
    assert dv.late_dividends(raw, {EX: 3.0}, {"end": 3, "years": [], "year": 180.0}, date(2026, 12, 30)) == done
    assert dv.late_dividends(raw, {}, after, date(2026, 12, 30)) == raw


def test_late_dividends_undoes_a_second_division():
    was = {"end": 11, "years": [[2025, 20.0], [2026, 22.0]], "year": 22.0, "splits": [["2026-11-27", 5.0]]}
    right = {"2025-11-27": 20.0, "2026-11-27": 22.0}
    twice = {"2025-11-27": 4.0, "2026-11-27": 4.4}
    for raw in (right, twice):
        assert dv.late_dividends(raw, {"2026-11-27": 5.0}, was, date(2026, 12, 30)) == right
