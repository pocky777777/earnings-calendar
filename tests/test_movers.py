"""いま動いている業種の選び方。"""
import json
from datetime import date, datetime, timedelta, timezone

from scraper import movers as mv
from scraper.pages import DOCS, INDUSTRY_NAV, SITE, page_shell

NOW = datetime(2026, 12, 23, 8, 30, tzinfo=timezone.utc)


def bars(last5: float, turnover: float, end: date = date(2026, 12, 22), n: int = 30) -> mv.Bars:
    """最後の5日で last5 だけ動き、売買代金がふだんの turnover 倍になる株。"""
    days = [end - timedelta(days=i) for i in range(n)][::-1]
    out = {d: (100.0, 1000.0) for d in days}
    for d in days[-5:]:
        out[d] = (100.0 * (1 + last5), 1000.0 * turnover)
    return out


def test_measure_is_relative_to_the_market():
    m = mv.measure("NVDA", bars(0.06, 1.8), bars(0.02, 1.0), NOW)
    assert round(m["ret"], 4) == 0.06 and round(m["diff"], 4) == 0.04 and round(m["turnover"], 4) == 1.8


def test_unfinished_day_and_stopped_stocks_are_not_used():
    trading = bars(0.06, 1.8, end=date(2026, 12, 23))   # 米国の12/23はまだ始まっていない
    assert mv.measure("NVDA", trading, bars(0, 1), NOW)["end"] == date(2026, 12, 22)
    assert mv.measure("NVDA", bars(0.06, 1.8, end=date(2026, 12, 1)), bars(0, 1), NOW) is None
    assert mv.measure("NVDA", bars(0.06, 1.8, n=20), bars(0, 1), NOW) is None


def test_one_company_does_not_move_the_industry():
    cos = [{"id": i, "market": "US"} for i in "ABC"]
    m = lambda d: {"ret": d, "diff": d, "turnover": 1.0}
    row = mv.summarize([{"id": "chip", "name": "半導体"}], cos, {"A": m(0.0), "B": m(0.01), "C": m(0.9)})[0]
    assert row["diff"] == 0.01 and row["companies"] == 3
    assert mv.summarize([{"id": "chip", "name": "半導体"}], cos, {"A": m(0.0)}) == []   # 3社中1社しか取れない


def test_pick_takes_both_directions_and_skips_small_moves():
    row = lambda i, diff, t: {"id": i, "diff": diff, "turnover": t}
    rows = [row("a", 0.03, 1.0), row("b", -0.05, 1.0), row("c", 0.03, 1.5), row("d", 0.005, 3.0), row("e", 0.02, 1.0)]
    assert mv.pick(rows) == ["b", "c", "a"]
    assert mv.pick([row("d", 0.005, 3.0)]) == []


def test_every_page_can_show_the_mark():
    h = page_shell("題", "説明", SITE + "c/TSLA.html", "", industry="car")
    assert '<script src="../movers.js' in h
    index = (DOCS / "index.html").read_text(encoding="utf-8")
    for i in INDUSTRY_NAV:
        assert f'data-industry-link="{i}"' in h and f'data-industry-link="{i}"' in index
    assert 'id="movers"' in index


def test_saved_data_matches_the_industries():
    d = json.loads((DOCS / "data" / "movers.json").read_text(encoding="utf-8"))
    ids = {r["id"] for r in d["industries"]}
    assert ids <= set(INDUSTRY_NAV) and set(d["top"]) <= ids and len(d["top"]) <= mv.TOP


def test_flat_mark_uses_the_same_line_as_the_picks():
    js = (DOCS / "movers.js").read_text(encoding="utf-8")
    assert f"const FLAT = {mv.MIN_DIFF};" in js
