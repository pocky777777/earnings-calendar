"""会社ごとの注目度の付け方。"""
from datetime import date, datetime, timedelta, timezone

from scraper import attention as at
from scraper.pages import ROOT

NOW = datetime(2026, 12, 23, 8, 30, tzinfo=timezone.utc)


def co(i, category="AI半導体", market="JP", **more):
    return {"id": i, "market": market, "category": category, **more}


def stat(diff20=0.0, diff5=0.0, turnover=1.0, yen=1e9):
    return {"diff20": diff20, "diff5": diff5, "turnover": turnover, "yen": yen}


def past(i, change, n=4):
    return {f"{i}|2026-0{m}-01": {"company": i, "date": f"2026-0{m}-01", "change": change} for m in range(1, n + 1)}


def build(cos, stats, results=None, famous=(), previous=None):
    return at.build(cos, stats, results or {}, list(famous), previous or {}, NOW)["companies"]


def test_weights_add_up_to_100():
    assert sum(at.WEIGHTS.values()) == 100 and at.COMMENT < at.DEEP


def test_bigger_moves_after_earnings_score_higher_in_either_direction():
    out = build([co("A"), co("B")], {"A": stat(), "B": stat()}, past("A", 0.02) | past("B", -0.12))
    assert out["B"]["react"] > out["A"]["react"] and out["B"]["score"] > out["A"]["score"]


def test_company_without_history_uses_its_category():
    cos = [co("A"), co("B"), co("C"), co("NEW"), co("D", "メモリ・素材")]
    results = past("A", 0.1) | past("B", 0.1) | past("C", 0.1) | past("D", 0.01) | past("NEW", 0.5, n=1)
    out = build(cos, {c["id"]: stat() for c in cos}, results)
    assert out["NEW"]["react"] == out["A"]["react"] > out["D"]["react"]


def test_trading_value_is_compared_within_the_market():
    cos = [co("A"), co("B"), co("X", market="US"), co("Y", market="US")]
    out = build(cos, {"A": stat(yen=1e8), "B": stat(yen=1e9), "X": stat(yen=1e10), "Y": stat(yen=1e12)})
    assert out["A"]["trade"] == out["X"]["trade"] < out["B"]["trade"] == out["Y"]["trade"]


def test_hot_theme_lifts_every_company_in_it_and_the_better_theme_counts():
    hot, cold = [co(i) for i in "ABC"], [co(i, "メモリ・素材") for i in "DEF"]
    both = co("G", "メモリ・素材", also={"chip": "AI半導体"})
    stats = {**{i: stat(0.2, turnover=2) for i in "ABC"}, **{i: stat(-0.1) for i in "DEF"}, "G": stat(-0.1)}
    out = build(hot + cold + [both], stats)
    assert out["A"]["theme"] == out["G"]["theme"] > out["D"]["theme"]


def test_famous_company_gets_points_and_missing_price_keeps_the_last_value():
    out = build([co("A"), co("B"), co("C"), co("D")], {"A": stat(), "B": stat()}, famous=["A"], previous={"C": {"score": 80, "level": "auto"}})
    assert out["A"]["famous"] == at.WEIGHTS["famous"] and out["B"]["famous"] == 0 and out["A"]["score"] > out["B"]["score"]
    assert out["C"] == {"score": 80, "level": "deep"} and "D" not in out


def test_stats_use_the_same_period_for_the_market():
    end = date(2026, 12, 22)
    days = [end - timedelta(days=i) for i in range(40)][::-1]
    own = {d: (100.0 + (10 if d == end else 0), 1e6) for d in days}
    bars = {"1111.T": own, "1306.T": {d: (100.0, 1.0) for d in days}}
    s = at.stats_of([co("1111"), co("2222"), co("3333", quote=None)], bars, NOW)
    assert set(s) == {"1111"} and round(s["1111"]["diff20"], 4) == 0.1 and s["1111"]["yen"] == 1e6


def test_updates_send_the_file_and_it_is_not_on_the_site():
    assert "attention.json" in (ROOT / "scripts" / "push_data.sh").read_text(encoding="utf-8")
    assert "attention.json" in (ROOT / ".github" / "workflows" / "movers.yml").read_text(encoding="utf-8")
    assert at.OUT.parent == ROOT
