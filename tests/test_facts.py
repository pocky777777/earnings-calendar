"""会社ごとの記録の文（scraper/facts.py）のテスト。"""
from datetime import date

from scraper import facts

G = {"fy": "2026-03-31", "rev": [100e8, 110e8, 120e8, 130e8, 150e8], "ni": [5e8, -2e8, 6e8, 9e8, 12e8]}


def test_growth_counts_and_compares():
    t = facts.growth_text("A社", "分野", G, [dict(G, ni=[1e8] * 5)] * 5)
    assert "150億円" in t and "1.50倍" in t and "4回のうち3回" in t and "赤字だった期は5期のうち1回" in t
    assert "いちばん多かったのは最新の期" in t and "8.0%" in t and "上回っています" in t and "6社の中で1番目" in t
    assert "同じ分野" not in facts.growth_text("A社", "分野", G, [G] * 4)
    assert "4期前です" in facts.growth_text("A社", "分野", dict(G, ni=[99e8, 1e8, 1e8, 1e8, 1e8]), [])
    assert facts.growth_section("A社", "分野", None, []) == ""


def test_yen():
    assert [facts.yen(x) for x in (1.5e12, 2.34e10, -5.5e8, 3e6)] == ["1.50兆円", "234億円", "−5.5億円", "3百万円"]


def test_days_groups_same_season_across_years():
    days = [date(2025, 2, 10), date(2025, 5, 13), date(2026, 2, 9), date(2026, 5, 15), date(2025, 12, 30), date(2025, 1, 2)]
    assert [len(g) for g in facts.seasons(days)] == [2, 2, 2]
    h = facts.days_section("A社", "分野", days[:4], date(2027, 2, 9), True, 12, ["B社"])
    assert "いちばん大きくて2日" in h and "ほかに12社" in h and "B社も同じ日" in h
    assert facts.days_section("A社", "分野", days[:2], None, False, 0, []) == ""
