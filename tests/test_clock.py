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
    assert due(at(8, 45), [run(at(8, 44), "push")], [run(at(21, 0, 21), "schedule")]) == ["update.yml"]
    assert due(at(8, 45), [run(at(8, 44))], [run(at(8, 40), "push")]) == ["update.yml"]   # push の回はテストだけ
    assert due(at(10, 45), [run(at(8, 44))], [run(at(8, 46))]) == ["news.yml"]
    assert due(at(9, 45), [run(at(8, 44))], [run(at(8, 46))]) == []


def test_clock_needs_a_wait_timer():
    assert not clock_ready(None)
    assert not clock_ready({"protection_rules": []})   # 待ち時間が無いまま回さない
    assert not clock_ready({"protection_rules": [{"type": "wait_timer", "wait_timer": 1}]})
    assert clock_ready({"protection_rules": [{"type": "wait_timer", "wait_timer": 60}]})


def test_only_one_clock():
    runs = [{"id": 5, "status": "in_progress"}, {"id": 4, "status": "completed"}]
    assert not clock_alive(runs, "5")
    assert clock_alive(runs + [{"id": 6, "status": "waiting"}], "5")
