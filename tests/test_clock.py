"""自動更新の見張り（scraper/clock.py）のテスト。"""
from datetime import datetime, timezone

from scraper.clock import clock_alive, clock_ready, due, last_slot


def at(h, m=0, d=22):
    return datetime(2026, 12, d, h, m, tzinfo=timezone.utc)


def run(t, event="workflow_dispatch"):
    return {"created_at": f"{t:%Y-%m-%dT%H:%M:%SZ}", "event": event}


def test_last_slot():
    assert last_slot(at(8, 45)) == at(8, 30)
    assert last_slot(at(22)) == at(21, 30)
    assert last_slot(at(3)) == at(21, 30, 21)


def test_due():
    assert due(at(8, 45), [run(at(8, 44), "push")], [run(at(21, 0, 21), "schedule")], [run(at(15, 5, 21))]) == ["update.yml"]
    assert due(at(8, 45), [run(at(8, 44))], [run(at(8, 40), "push")], [run(at(15, 5, 21))]) == ["update.yml"]   # push の回はテストだけ
    assert due(at(10, 45), [run(at(8, 44))], [run(at(8, 46))], [run(at(15, 5, 21))]) == ["news.yml"]
    assert due(at(9, 45), [run(at(8, 44))], [run(at(8, 46))], [run(at(15, 5, 21))]) == []


def test_pages_are_remade_once_after_midnight_in_japan():
    news, update = [run(at(15, 1))], [run(at(8, 46))]
    assert due(at(15, 10), news, update, [run(at(15, 5, 21))]) == ["pages.yml"]
    assert due(at(16, 10), news, update, [run(at(15, 10))]) == []
    assert due(at(14, 50), [run(at(14, 1))], update, [run(at(15, 5, 21))]) == []


def test_clock_needs_a_wait_timer():
    assert not clock_ready(None)
    assert not clock_ready({"protection_rules": []})   # 待ち時間が無いまま回さない
    assert not clock_ready({"protection_rules": [{"type": "wait_timer", "wait_timer": 1}]})
    assert clock_ready({"protection_rules": [{"type": "wait_timer", "wait_timer": 60}]})


def test_only_one_clock():
    runs = [{"id": 5, "status": "in_progress"}, {"id": 4, "status": "completed"}]
    assert not clock_alive(runs, "5")
    assert clock_alive(runs + [{"id": 6, "status": "waiting"}], "5")


def test_matome_runs_twice_on_weekday_evenings():
    base = lambda h: ([run(at(h))], [run(at(8, 46))], [run(at(15, 5, 21))])   # 12/22 は火曜
    assert due(at(9), *base(8), []) == ["matome.yml"]
    assert due(at(9), *base(8), [run(at(8, 50))]) == []
    assert due(at(9), *base(8), [run(at(8, 50), "push")]) == ["matome.yml"]
    assert due(at(10, 30), *base(10), [run(at(8, 50))]) == ["matome.yml"]
    assert due(at(14, 50), *base(14), []) == []   # 4時間たったら、その日はもう動かさない
