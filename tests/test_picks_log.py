"""注目銘柄のその後（scraper/picks_log.py）。ネットワークは使わない。"""
import copy
import json
from datetime import date, datetime, timezone

from scraper import picks as pk
from scraper import picks_log as pl
from scraper.pages import DATA

PICKS = json.loads(pk.PICKS.read_text(encoding="utf-8"))
AT = "2026-12-25T10:00:00Z"   # 金曜の19時（日本時間）
D = lambda n: date(2026, 12, n)
BARS = {D(23): (90, 1), D(24): (100, 1), D(25): (110, 1), D(28): (99, 1), D(29): (120, 1)}
now = lambda d, h: datetime(2026, 12, d, h, tzinfo=timezone.utc)


def test_first_session_after_the_pick_is_used():
    at = pl._t(AT)
    jp = pl.after(at, "7203.T", BARS, {D(25): (100, 1), D(28): (101, 1)}, now(28, 8))
    assert jp == {"day": "2026-12-28", "change": -0.1, "market": 0.01}   # 選んだ日の値動きではなく、次の取引日
    assert pl.after(at, "7203.T", BARS, {}, now(28, 3)) is None          # 取引が終わるまでは出さない
    thu = datetime(2026, 12, 24, 10, tzinfo=timezone.utc)
    assert pl.after(thu, "NVDA", BARS, {}, now(24, 22))["day"] == "2026-12-24"   # 米国株はその夜
    assert pl.after(thu, "ASML.AS", BARS, {}, now(25, 22))["day"] == "2026-12-25"   # 欧州は19時にはもう始まっている


def test_records_are_never_dropped_or_rewritten():
    pick = lambda *cs: {"days": [{"date": "2026-12-28", "stocks": [{"company": c, "title": f"題名{c}", "at": AT} for c in cs]}, {"date": "2026-12-24", "stocks": [{"company": "OLD", "title": "x"}]}]}
    log = {"days": []}
    pl.add_new(log, pick("A", "B"))
    log["days"][0]["stocks"][0].update(day="2026-12-28", change=-0.1)
    pl.add_new(log, pick("B", "C"))
    assert [x["company"] for x in log["days"][0]["stocks"]] == ["A", "B", "C"] and log["days"][0]["stocks"][0]["change"] == -0.1
    assert len(log["days"]) == 1   # 時刻のない日は対象にしない
    assert [x["company"] for x in pl.waiting(log, now(28, 8))] == ["B", "C"]


def test_only_picks_for_a_coming_day_are_stamped():
    picks = {"updated_at": AT, "days": [{"date": "2026-12-28", "stocks": [{"company": "A"}, {"company": "B", "at": "x"}]}]}
    assert not pk.stamp(copy.deepcopy(picks), D(28))   # 取引が始まる日になってから書いたもの
    assert pk.stamp(picks, D(25)) and [x["at"] for x in picks["days"][0]["stocks"]] == [AT, "x"]


def page(log):
    picks = {**PICKS, "days": [{**PICKS["days"][0], "date": "2026-12-29"}]}
    return pk.Page(picks, json.loads(DATA.read_text(encoding="utf-8")), D(28), [], {}, {}, now(28, 10), log).html()


def test_falls_are_shown_as_plainly_as_rises():
    row = lambda c, **k: {"company": c, "title": f"題名{c}", "at": AT, **k}
    log = {"days": [{"date": "2026-12-28", "stocks": [row("7203", day="2026-12-28", change=-0.0312, market=0.004), row("NVDA", day="2026-12-28", change=0.02), row("6758")]}]}
    h = page(log)
    part = h[h.index('id="after"'):h.index('id="week"')]
    assert '<b class="down">−3.1%</b>' in part and "市場平均 +0.4%" in part and '<b class="up">+2.0%</b>' in part and "結果はこれから" in part
    assert "上がった 1" not in h   # 件数が少ないあいだは数えない
    many = {"days": [{"date": f"2026-12-{n}", "stocks": [row("7203", day=f"2026-12-{n}", change=c, market=0) for c in (0.01, -0.01, 0)]} for n in (28, 25, 24, 23)]}
    assert "12件：上がった 4・下がった 4・変わらず 4。市場平均より上 4件" in page(many)
    assert "ここへ載せます" in page({"days": []})
