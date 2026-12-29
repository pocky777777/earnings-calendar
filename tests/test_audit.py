"""決算日の定期点検（scraper/audit.py）の見比べのテスト。"""
from datetime import date

from scraper import audit

TODAY = date(2026, 12, 24)
CO = {"id": "X", "name": "X", "tz": "Asia/Tokyo", "market": "JP", "lang": "ja", "ir_url": "https://example.com/ir/"}


def ev(d, status="estimated", **kw):
    return {"company": "X", "date": d, "status": status, **kw}


def hit(d, approx=None):
    return {"date": d, "time": None, "approx": approx, "text": "決算発表", "url": "u"}


def test_only_differences_are_reported():
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), [hit("2027-02-05")]) is None
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), []) is None
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), [hit("2027-05-10")]) is None   # 次の四半期の日付
    assert audit.compare(CO, ev("2027-02-05", "confirmed"), [hit("2027-02-09")])[0].startswith("確定の日付と")
    assert audit.compare(CO, ev("2027-01-05"), [hit("2026-12-25")])[1]["date"] == "2026-12-25"


def test_period_only_announcements():
    known = ev("2027-01-25", "confirmed", approx="1月下旬")
    assert audit.compare(CO, known, [hit("2027-01-25", "1月下旬")]) is None
    assert audit.compare(CO, known, [hit("2027-01-29")])[0].startswith("予想・未定だが")   # 日付が決まった
    assert audit.compare(CO, ev("2027-01-28"), [hit("2027-01-25", "1月下旬")])[0].startswith("会社は時期だけ")


def test_near_companies_only_unless_all():
    nexts = {"X": ev("2027-01-10"), "Y": ev("2027-02-10")}
    cs = [CO, {**CO, "id": "Y"}, {**CO, "id": "Z"}]
    assert [c["id"] for c in audit.select(cs, nexts, TODAY, False)] == ["X"]
    assert len(audit.select(cs, nexts, TODAY, True)) == 3


def test_odd_dates():
    rows = audit.odd([ev("2027-01-09"), ev("2027-01-20")], {"X": CO}, TODAY)
    assert any("休みの日" in r for r in rows) and any("2つ" in r for r in rows)
    assert audit.odd([ev("2027-01-08"), ev("2027-04-09")], {"X": CO}, TODAY) == []


def test_reads_day_first_dates_and_follows_calendar_links():
    html = "<p>9 February 2027 FY 2026 results</p><p>7 May 2026 Annual General Meeting</p>"
    assert [f["date"] for f in audit.dates_in({**CO, "lang": "en"}, "u", html, {}, TODAY)][-1] == "2027-02-09"
    page = '<a href="/ir/calendar/">IRカレンダー</a><a href="/a.pdf">決算発表予定日</a><a href="/news/1">決算発表予定日のお知らせ</a>'
    assert audit.links(page, "https://example.com/ir/") == ["https://example.com/ir/calendar/", "https://example.com/news/1"]


def test_companies_without_a_next_date_are_not_left_out():
    from scraper.todo import missing
    cs = [CO, {**CO, "id": "Y"}, {**CO, "id": "Z"}]
    events = [ev("2025-12-15", "done"), ev("2027-03-15"),                                  # 去年は12月に発表、今年の記録がない
              {**ev("2025-12-15", "done"), "company": "Y"}, {**ev("2026-12-14", "done"), "company": "Y"},
              {**ev("2027-03-15"), "company": "Y"}]                                          # 今年も発表済み。Z は予定なし
    lost = {c["id"] for c in missing(cs, {"events": events}, TODAY)}
    assert lost == {"X", "Z"}
    assert [c["id"] for c in audit.select(cs, audit.next_events(events), TODAY, False, lost)] == ["X", "Z"]


def test_guessed_dates_are_checked_earlier_than_confirmed_ones():
    cs = [CO, {**CO, "id": "Y"}]
    nexts = {"X": ev("2027-01-25"), "Y": ev("2027-01-25", "confirmed")}
    assert [c["id"] for c in audit.select(cs, nexts, TODAY, False)] == ["X"]


def test_shards_cover_everyone_once_and_unread_companies_are_reported():
    cs = [{**CO, "id": str(i)} for i in range(19)]
    got = [c["id"] for i in range(1, 9) for c in audit.part(cs, f"{i}/8")]
    assert sorted(got) == sorted(c["id"] for c in cs)
    text = audit.report([CO], {"events": [ev("2027-01-10")], "status": {}}, {}, TODAY)
    assert "読み終わらなかった会社（1件）" in text


def test_plan_puts_mismatches_first_and_unchecked_before_checked():
    from scraper import todo
    cs = [{**CO, "id": i} for i in ("1", "2", "3", "4", "5")]
    data = {"events": [{**ev("2026-12-29"), "company": i} for i in ("1", "2", "3")]
            + [{**ev("2027-02-10"), "company": "4"}, {**ev("2026-12-29", "confirmed"), "company": "5"}], "status": {}}
    codes = todo.read_codes("4 会社: 予想の日付が違う\n5 会: 社: 確定の日付が違う\n確かめた会社 3")
    assert codes == {"4": 3, "5": 0}
    rows = todo.plan(cs, data, TODAY, codes, {"3": 90, "2": 50, "1": 10}, {"3": "2026-12-20"})
    assert [c["id"] for c, _, _ in rows] == ["5", "4", "2", "1", "3"]


def test_checked_record_drops_old_entries(tmp_path):
    from scraper import todo
    p = tmp_path / "c.json"
    todo.write_checked(["X"], {"X", "Y"}, date(2026, 10, 1), p)
    todo.write_checked(["Y"], {"X", "Y"}, TODAY, p)
    assert "X" not in p.read_text() and "2026-12-24" in p.read_text()


def test_overseas_companies_come_before_japanese_ones_already_compared():
    from scraper import todo
    cs = [CO, {**CO, "id": "U", "market": "US"}]
    data = {"events": [ev("2026-12-29"), {**ev("2026-12-30"), "company": "U"}], "status": {}}
    order = lambda done: [c["id"] for c, _, _ in todo.plan(cs, data, TODAY, {}, {"X": 90}, {}, compared=done)]
    assert order(True) == ["U", "X"] and order(False) == ["X", "U"]


def test_plan_reuses_a_weeks_comparison_without_repeating_finished_companies():
    from scraper import todo
    cs = [{**CO, "id": i} for i in ("1", "2", "3", "4")]
    data = {"events": [{**ev("2027-02-05", "confirmed"), "company": "1"}, {**ev("2027-02-05", "confirmed"), "company": "2"},
                       {**ev("2027-02-05"), "company": "3"}, {**ev("2026-12-29"), "company": "4"}], "status": {}}
    codes = {"1": 3, "2": 0, "3": 3, "4": 3}   # 1 は照合のあとに確定した。2 は確かめて正しかった
    rows = todo.plan(cs, data, TODAY, codes, {"3": 90}, {"2": "2026-12-23"})
    assert [c["id"] for c, _, _ in rows] == ["4", "3"]   # 発表が近い会社が先


def test_goes_from_the_top_page_to_the_investor_page():
    page = '<a href="/company/">会社情報</a><a href="/ir/library/x.html">株主通信</a><a href="/ir/">IR情報</a>'
    assert audit.links(page, "https://example.com/")[0] == "https://example.com/ir/"


def test_does_not_follow_links_to_another_company():
    page = '<a href="https://other.co.jp/ir/calendar/">IRカレンダー</a><a href="https://ir.example.com/calendar/">IRカレンダー</a>'
    assert audit.links(page, "https://www.example.com/ir/") == ["https://ir.example.com/calendar/"]


def test_quiet_companies_are_skipped_unless_a_mistake_is_suspected(tmp_path):
    from scraper import todo
    f = tmp_path / "q.json"
    f.write_text('{"companies": ["1", "2", "3", "4"]}', encoding="utf-8")
    got = todo.quiet({"1": {"level": "auto"}, "2": {"level": "deep"}, "3": {"level": "auto", "famous": 15.0}}, f)
    assert got == {"1", "4"}   # 注目度の高い会社と有名な会社は外さない
    cs = [{"id": i, "market": "JP", "tz": "Asia/Tokyo"} for i in ("1", "4")]
    data = {"events": [{"company": i, "date": TODAY.isoformat(), "status": "estimated"} for i in ("1", "4")]}
    assert [c["id"] for c, _, _ in todo.plan(cs, data, TODAY, {"4": 0}, {}, {}, skip=got)] == ["4"]
