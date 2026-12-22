"""決算速報のページ（scraper/flash.py）のテスト。"""
import copy
import json

import pytest

from scraper import flash
from scraper.pages import ROOT

RAW = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
COMPANIES = {c["id"]: c for c in (RAW["companies"] if isinstance(RAW, dict) else RAW)}
NAMES = {i: c["name"] for i, c in COMPANIES.items()}
MU = json.loads((flash.SRC / "MU-2026-12-17.json").read_text(encoding="utf-8"))


@pytest.fixture
def d():
    return copy.deepcopy(MU)


def page(d, results=None):
    return flash.flash_page(d, COMPANIES[d["company"]], NAMES, results or {})


def test_all_sources_are_valid():
    for p in flash.SRC.glob("*.json"):
        assert flash.check(json.loads(p.read_text(encoding="utf-8")), p.stem, set(COMPANIES)) == []


@pytest.mark.parametrize("misses,mark", [(0, "◎"), (1, "○"), (2, "△"), (3, "×")])
def test_mark_follows_beats(d, misses, mark):
    for m in d["metrics"][:misses]:
        m["actual"] = m["estimate"] * .9
    assert f">{mark}</strong>" in page(d)


def test_meeting_the_estimate_is_not_a_beat(d):
    d["metrics"][0]["actual"] = d["metrics"][0]["estimate"]
    assert flash.beats(d) == 2


def test_without_after_hours_price(d):
    del d["after"]
    assert flash.check(d, "MU-2026-12-17", set(COMPANIES)) == []
    assert "まだ動きが出ていません" in page(d)


def test_next_day_close_replaces_after_hours(d):
    html = page(d, {"MU|2026-12-17": {"company": "MU", "date": "2026-12-17", "change": 0.03}})
    assert "翌日の終値" in html and "+3.0%" in html and "発表の朝の時間外は −5.1%" in html


def test_text_is_escaped(d):
    d["view"] = "<script>x</script>"
    assert "<script>x" not in page(d)


@pytest.mark.parametrize("change,word", [
    (lambda d: d.update(company="ZZZ"), "companies.json"),
    (lambda d: d["after"].update(pct=5.1), "pct"),
    (lambda d: d["metrics"].pop(), "3つ"),
    (lambda d: d.update(sources=[["x", "javascript:alert(1)"]]), "sources"),
])
def test_check_finds_mistakes(d, change, word):
    change(d)
    assert any(word in m for m in flash.check(d, "MU-2026-12-17", set(COMPANIES)))
