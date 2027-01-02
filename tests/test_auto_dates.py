"""全業種の決算日を自動で入れる処理（海外の予定表・Yahoo の確定日）のテスト。ページの文は 2026-12-23 に実際に読んだもの。"""
import json
from datetime import date, datetime, timezone

from scraper import update, yahoo
from scraper.extract import Candidate
from scraper.schedule import extract_schedule
from scraper.update import estimate, merge, merge_next, pick_next

TODAY = date(2026, 12, 23)
NOW = "2026-12-23T12:00:00Z"
CO = {"id": "X", "name": "X", "tz": "Europe/Berlin", "market": "INTL", "ir_url": "https://example.com/", "usual_time": "07:00"}


def days(lines, **kw):
    return [c.date.isoformat() for c in extract_schedule(lines, TODAY, **kw)]


def ev(d, status="done", **kw):
    return {"company": "X", "date": d, "status": status, "time": None, "tz": CO["tz"], **kw}


def quote(d, estimate_flag=False):
    ts = int(datetime(d.year, d.month, d.day, 11, tzinfo=timezone.utc).timestamp())
    return {"symbol": "X.DE", "earningsTimestampStart": ts, "isEarningsDateEstimate": estimate_flag}


def nexts(events):
    return [(e["date"], e["status"], e.get("via")) for e in events if e["status"] != "done"]


def test_schedule_reads_day_first_dates_and_skips_other_events():
    assert days(["07 Jan 2027 Lyon, France ODDO BHF Forum", "23 Feb 2027 18:00 CET Quarterly results Q4 2026"]) == ["2027-02-23"]
    assert days(["18 Feb 2027 Annual Results Conference FY and Q4 2026 Add to calendar",
                 "15 Apr 2027 Virtual Annual General Meeting 2027 Add to calendar"]) == ["2027-02-18"]
    assert days(["2027年 1月29日 2027年3月期第3四半期 決算開示", "3月31日 配当基準日"]) == ["2027-01-29"]


def test_schedule_pairs_date_only_lines_with_neighbours():
    assert days(["2027-03-03", "Annual results 2026", "2027-04-22", "Annual general meeting 2027"]) == ["2027-03-03"]
    assert days(["January 27 2027", "7:30 am - 8:30 am EST", "4th Quarter 2026 Earnings Webcast"]) == ["2027-01-27"]
    assert days(["2026 Results", "Feb 25, 2027"], date_line="after") == ["2027-02-25"]


def test_schedule_ignores_dates_the_company_calls_tentative():
    assert days(["Estimated", "Earnings Dates:", "4Q/FY2027 results: February 11, 2027"]) == []
    assert days(["Planned Earnings Date Apr 8, 2027* Jun 30, 2027*"]) == []


def test_pick_next_keeps_one_date_per_quarter_near_last_year():
    done = [date(2026, 2, 26), date(2026, 5, 1), date(2026, 7, 30), date(2026, 10, 29)]
    cands = [Candidate(date=d) for d in (date(2027, 1, 11), date(2027, 3, 4), date(2027, 3, 31), date(2027, 4, 29))]
    assert [c.date for c in pick_next(cands, done, TODAY)] == [date(2027, 3, 4), date(2027, 4, 29)]


def test_company_page_does_not_override_hand_checked_date():
    events = [ev("2026-02-26"), ev("2027-02-25", "confirmed", via="manual")]
    assert nexts(merge_next(events, CO, [Candidate(date=date(2027, 3, 3))], TODAY, NOW)) == [("2027-02-25", "confirmed", "manual")]


def test_company_page_replaces_moved_date_and_yahoo():
    events = [ev("2026-02-26"), ev("2027-02-25", "estimated", via="yahoo")]
    got = merge_next(events, CO, [Candidate(date=date(2027, 3, 3), context="https://example.com/")], TODAY, NOW)
    assert nexts(estimate(got, CO, TODAY)) == [("2027-03-03", "confirmed", None)]
    # 前からある読み方（merge）でも、会社のページで確かめられたら Yahoo の印は消える
    got = merge(events, CO, [Candidate(date=date(2027, 2, 25))], TODAY, NOW)
    assert nexts(got) == [("2027-02-25", "confirmed", None)]


def test_yahoo_date_is_shown_as_an_estimate():
    got = estimate(yahoo.apply([ev("2026-02-26")], CO, quote(date(2027, 3, 4)), TODAY, NOW), CO, TODAY)
    assert nexts(got) == [("2027-03-04", "estimated", "yahoo")]
    assert got[-1]["jst"] == "2027-03-04T15:00" and got[-1]["source"].startswith("https://finance.yahoo.com/")


def test_yahoo_estimate_is_not_used_and_withdrawn_date_goes_back_to_estimate():
    events = [ev("2026-02-26"), ev("2027-03-04", "estimated", via="yahoo")]
    got = estimate(yahoo.apply(events, CO, quote(date(2027, 3, 4), True), TODAY, NOW), CO, TODAY)
    assert nexts(got) == [("2027-02-25", "estimated", None)]


def test_yahoo_never_replaces_company_date_or_period():
    fixed = [ev("2027-02-25", "confirmed")]
    assert nexts(yahoo.apply(fixed, CO, quote(date(2027, 3, 4)), TODAY, NOW)) == [("2027-02-25", "confirmed", None)]
    early = [ev("2027-02-05", "confirmed", approx="2月上旬")]
    assert nexts(yahoo.apply(early, CO, quote(date(2027, 2, 2)), TODAY, NOW)) == [("2027-02-05", "confirmed", None)]
    late = [ev("2027-01-25", "confirmed", approx="1月下旬")]
    assert nexts(yahoo.apply(late, CO, quote(date(2027, 2, 2)), TODAY, NOW)) == [("2027-01-25", "confirmed", None)]


def test_passed_yahoo_estimate_becomes_done():
    events = [ev("2026-12-16", "estimated", via="yahoo", basis="x")]
    update.close_passed(events, CO, TODAY)
    assert events[0]["status"] == "done" and "basis" not in events[0]


def test_yahoo_records_a_result_that_was_never_announced_ahead():
    got = yahoo.apply([ev("2026-09-16")], CO, quote(date(2026, 12, 16)), TODAY, NOW)
    assert [(e["date"], e["status"]) for e in got] == [("2026-09-16", "done"), ("2026-12-16", "done")]


def test_estimate_stays_when_only_a_later_quarter_is_announced():
    events = [ev("2026-02-26"), ev("2026-10-29"), ev("2027-04-29", "confirmed")]
    assert ("2027-02-25", "estimated", None) in nexts(estimate(events, CO, TODAY))


def test_every_company_in_every_industry_has_an_automatic_way():
    """どの業種の会社も、会社のページか Yahoo のどちらかで自動で決算日を探せること。"""
    companies = json.loads(update.CONFIG.read_text(encoding="utf-8"))["companies"]
    none = [c["id"] for c in companies if c.get("manual") and not yahoo.usable(c)]
    # 上場したばかり、または Yahoo の日付が発表日と違う会社（韓国の会社は報告書の提出日になる）。
    # 週2回の定期タスクが会社の発表で確かめる
    assert len([i for i in none if not i.endswith((".KS", ".KQ"))]) <= 12, none


def test_todo_lists_only_companies_that_need_a_person():
    from scraper.todo import todo
    auto = {**CO, "id": "A", "name": "A", "market": "US"}
    hand = {**CO, "id": "H", "name": "H", "manual": True, "quote": None}
    data = {"status": {"A": {"ok": False, "last_success": "2026-12-10T00:00:00Z", "message": "HTTP 500"}},
            "events": [{"company": "A", "date": "2027-01-05", "status": "estimated"}, {"company": "H", "date": "2027-03-05", "status": "estimated"}]}
    got = todo([auto, hand], data, TODAY)
    assert [len(v) for v in got.values()] == [1, 1, 1, 0]
    data["events"] = [{"company": "A", "date": "2027-01-05", "status": "confirmed"}, {"company": "H", "date": "2027-03-05", "status": "confirmed"}]
    data["status"] = {}
    assert [len(v) for v in todo([auto, hand], data, TODAY).values()] == [0, 0, 0, 0]


# ---- 2026-12-23 の総点検で見つかった読み違い（ページの文は実際のもの） ----

def ja(lines):
    from scraper.extract import extract_candidates
    return {c.date.isoformat(): c for c in extract_candidates(lines, "ja", TODAY)}


def test_notice_dates_are_not_earnings_dates():
    ntt = ja(["2026年12月23日 更新情報 2026年度 第3四半期決算の発表予定日（2027年2月4日）を掲載しました",
              "2027年2月4日（予定） 2026年度 第3四半期決算発表"])
    assert list(ntt) == ["2027-02-04"]
    assert ja(["2026年12月23日 （訂正）「2027年３月期 第２四半期決算説明資料」の一部訂正について (1MB）"]) == {}


def test_briefing_weeks_after_the_announcement_is_not_an_earnings_date():
    got = ja(["4月下旬 2027年3月期 決算発表 5月中旬 2027年3月期 決算説明会（アナリスト・機関投資家向け）"])
    assert [c.approx for c in got.values()] == ["4月下旬"]


def test_half_past_and_quarter_after_brackets():
    c = ja(["2027年02月10日 2027年6月期 第2四半期 決算発表（15時半予定）"])["2027-02-10"]
    assert c.time == "15:30"
    c = ja(["1月27日 第150期（2027年3月期） 第3四半期決算発表 ＊15時30分に開示を予定しています"])["2027-01-27"]
    assert (c.time, c.label) == ("15:30", "2027年3月期 第3四半期")


def test_date_too_close_to_last_results_is_dropped_unless_same_as_last_year():
    from scraper.update import drop_misread
    c = [Candidate(date=date(2026, 12, 28))]
    left = ev("2026-12-28", "confirmed")
    assert drop_misread([ev("2026-02-05"), ev("2026-11-04"), left], CO, c, TODAY) == ([ev("2026-02-05"), ev("2026-11-04")], [])
    # 前年も同じころに発表していれば残す。人が書いた日付には触らない
    same = [ev("2025-12-30"), ev("2026-11-04"), left]
    assert drop_misread(same, CO, c, TODAY) == (same, c)
    hand = [ev("2026-11-04"), ev("2026-12-28", "confirmed", via="manual")]
    assert drop_misread(hand, CO, [], TODAY)[0] == hand


def test_yahoo_conflict_is_reported():
    events = [ev("2027-02-03", "confirmed")]
    assert yahoo.conflict(events, CO, quote(date(2027, 2, 2)), TODAY) == "2027-02-02"
    assert yahoo.conflict(events, CO, quote(date(2027, 2, 3)), TODAY) is None
    assert yahoo.conflict(events, CO, quote(date(2027, 2, 2), estimate_flag=True), TODAY) is None


def test_estimate_avoids_exchange_holidays():
    day = update.business_day_on_or_before
    assert day(date(2027, 2, 9), "Asia/Seoul") == date(2027, 2, 5)         # 旧正月
    assert day(date(2027, 2, 9), "Asia/Hong_Kong") == date(2027, 2, 5)
    assert day(date(2027, 1, 11), "Asia/Tokyo") == date(2027, 1, 8)        # 成人の日
    assert day(date(2027, 1, 18), "America/New_York") == date(2027, 1, 15)  # キング牧師の日


def test_yahoo_estimate_survives_handwritten_past_dates():
    """過去の決算日だけを手で書いた会社でも、Yahoo の予定日が消えて前年からの推定に戻らない（高島屋）。"""
    guess = {"company": "X", "date": "2027-01-29", "time": None, "tz": "Europe/Berlin", "label": None,
             "status": "estimated", "via": "yahoo", "basis": yahoo.BASIS, "source": "y"}
    past = Candidate(date=date(2026, 2, 5), context="s")
    out = estimate(merge([guess], CO, [past], TODAY, NOW), CO, TODAY)
    assert [(e["date"], e.get("via")) for e in out if e["status"] == "estimated"] == [("2027-01-29", "yahoo")]
    # 会社の日付が分かったら、そちらに置き換える
    told = Candidate(date=date(2027, 1, 29), context="s")
    ev = [e for e in merge(out, CO, [past, told], TODAY, NOW) if e["date"] == "2027-01-29"]
    assert ev[0]["status"] == "confirmed" and "basis" not in ev[0] and "via" not in ev[0]


def test_near_lists_undecided_companies_close_to_the_date():
    from scraper.todo import near
    today = date(2026, 12, 26)
    cos = [{"id": i} for i in "ABCDEFG"]
    rows = [("A", "2027-01-05", "estimated", None), ("B", "2027-01-05", "confirmed", None),
            ("C", "2027-01-06", "estimated", None), ("D", "2027-01-15", "confirmed", "1月"),
            ("E", "2027-01-15", "confirmed", "1月中旬"), ("F", "2026-12-25", "done", None), ("F", "2027-01-04", "estimated", None),
            ("G", "2027-01-04", "confirmed", None), ("G", "2027-01-05", "estimated", None)]
    data = {"events": [{"company": c, "date": d, "status": s, "approx": a} for c, d, s, a in rows]}
    assert [c["id"] for c, _ in near(cos, data, today)] == ["F", "A", "D"]
    assert "E" in [c["id"] for c, _ in near(cos, data, today, 15)]


def test_last_years_calendar_is_not_read_as_next_year():
    """2026-12-28 に、年のない前年度の予定表（三洋化成・オープンハウスなど9社）を1年あとの「確定」と出していた。"""
    from scraper.update import drop_misread, drop_old_year, old_label
    d = date(2027, 2, 9)
    assert old_label("2026年３月期第３四半期", d) and old_label("2026年3月期", date(2027, 5, 14))
    assert old_label("2025年12月期", date(2027, 2, 12))
    for ok in ("2027年3月期 第3四半期", "2027年3月期", "2026年12月期 第4四半期", "2027年９月期 第１四半期", None, "Q3 FY2027"):
        assert not old_label(ok, d)
    co = {"id": "A", "name": "A", "tz": "Asia/Tokyo"}
    base = {"company": "A", "status": "confirmed", "source": "u"}
    events = [{**base, "date": "2027-02-09", "label": "2026年3月期 第3四半期"}, {**base, "date": "2027-05-14", "label": None},
              {**base, "date": "2027-02-05", "label": "2027年3月期 第3四半期", "via": "manual"}]
    assert [e["date"] for e in drop_old_year(events, co)] == ["2027-02-05"]
    cands = [Candidate(date=date(2027, 2, 9), label="2026年3月期 第3四半期", context="u", scheduled=True),
             Candidate(date=date(2027, 5, 14), context="u", scheduled=True)]
    assert drop_misread([], co, cands, date(2026, 12, 28))[1] == []


def test_a_date_removed_from_manual_dates_does_not_stay_confirmed():
    from scraper.update import drop_unwritten
    ev = {"company": "A", "date": "2027-02-12", "status": "confirmed", "via": "manual"}
    assert drop_unwritten([ev], "A", []) == []
    assert drop_unwritten([ev], "A", [Candidate(date=date(2027, 2, 12))]) == [ev]
    assert drop_unwritten([{**ev, "status": "done"}], "A", []) != []


def test_estimate_does_not_skip_a_quarter_whose_last_year_date_is_still_ahead():
    """10/2 から3か月後の 1/1 が過ぎても、前年の 1/6 と同じころの決算がこれから出る。4月へは進めない。"""
    events = [ev("2026-01-06"), ev("2026-10-02")]
    assert nexts(estimate(events, CO, date(2027, 1, 2))) == [("2027-01-05", "estimated", None)]
