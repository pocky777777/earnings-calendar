"""全業種の今週・来週・月ごとの決算のページ（scraper/kessan.py）。ネットワークは使わない。"""
from datetime import date

from scraper import kessan
from scraper.pages import ROOT, build
from tests.test_pages import DATA


def make(tmp_path, today, data=DATA, results=None):
    build(data, today, out=tmp_path / "c", docs=tmp_path, results=results or {})
    return tmp_path / "kessan"


def test_week_pages_answer_first_and_use_japan_time(tmp_path):
    k = make(tmp_path, date(2027, 2, 24))
    this = (k / "index.html").read_text(encoding="utf-8")
    assert "<title>今週の決算発表予定（2/22〜2/28）" in this
    assert "今週（2月22日〜2月28日）に決算を発表するのは、エヌビディアの1社です。" in this
    assert "2027年2月25日（木）の決算" in this          # 現地は24日
    k = make(tmp_path, date(2027, 2, 17))
    assert "来週（2月22日〜2月28日）に決算を発表するのは、エヌビディア" in (k / "next-week.html").read_text(encoding="utf-8")
    assert "次は2027年2月25日（木）のエヌビディアです" in (k / "index.html").read_text(encoding="utf-8")


def test_today_and_tomorrow_never_show_another_day_as_today(tmp_path):
    k = make(tmp_path, date(2027, 2, 24))
    now, spare = (k / "today.html").read_text(encoding="utf-8").split('<template data-on="2027-02-25"')
    assert "今日の決算発表（2月24日・水）" in now and "次の決算発表は2月25日（木）のエヌビディアの1社です。" in now
    assert "今日（2月25日・木）に決算発表があるのは、エヌビディアの1社です。" in spare   # 日付が変わったら入れ替わる分
    assert 'data-on="2027-02-26"' in spare and "更新が遅れている" in spare
    t = (k / "tomorrow.html").read_text(encoding="utf-8").split("<template")[0]
    assert "<title>明日の決算発表（2月25日・木）" in t and "明日（2月25日・木）に決算発表があるのは、エヌビディアの1社です。" in t
    assert "/kessan/today.html</loc>" in (tmp_path / "sitemap.xml").read_text(encoding="utf-8")


def test_tomorrow_becomes_the_next_business_day_only_when_a_holiday_is_empty():
    comps = [{"id": c, "name": c.upper(), "market": "US", "category": "x"} for c in "abc"]
    def book(today, *days):
        return kessan.Book({"companies": comps, "events": [{"company": c, "date": d, "status": "confirmed"} for c, d in zip("abc", days)]}, {}, today, "", [])
    fri = date(2026, 12, 25)
    assert kessan.upcoming(book(fri, "2026-12-26", "2026-12-28"), fri) == ("明日", date(2026, 12, 26))   # 土曜でも発表があれば明日
    b = book(fri, "2026-12-27", "2026-12-28")
    assert kessan.upcoming(b, fri) == ("翌営業日", date(2026, 12, 28))
    html = kessan.day_body(b, fri, "tomorrow.html")
    assert "翌営業日（12月28日・月）に決算発表があるのは、Bの1社です。その前の休みの日にも、Aの1社の発表があります。" in html
    assert "休みの日に発表する会社" in html and "1社・休みの日に1社" in html   # 日曜の発表を隠さない
    assert kessan.upcoming(b, date(2026, 12, 26)) == ("明日", date(2026, 12, 27))
    assert kessan.upcoming(b, date(2026, 12, 27)) == ("明日", date(2026, 12, 28))
    assert kessan.upcoming(b, date(2026, 12, 30)) == ("翌営業日", date(2027, 1, 4))   # 年末年始
    # 2/11 は祝日、1/11 は成人の日。海外の発表があれば「明日」のまま、なければ次の営業日
    assert kessan.upcoming(book(fri, "2027-02-11"), date(2027, 2, 10)) == ("明日", date(2027, 2, 11))
    assert kessan.upcoming(b, date(2027, 2, 10)) == ("翌営業日", date(2027, 2, 12))
    assert kessan.upcoming(b, date(2027, 1, 8)) == ("翌営業日", date(2027, 1, 12))


def test_estimated_dates_are_not_stated_as_certain():
    evs = [{"company": c, "date": "2027-01-28", "status": s} for c, s in (("a", "confirmed"), ("b", "estimated"))]
    comps = [{"id": c, "name": c.upper(), "market": "JP", "category": "x"} for c in "ab"]
    lead = lambda es: kessan.day_lead(kessan.Book({"companies": comps, "events": es}, {}, date(2027, 1, 28), "", []), date(2027, 1, 28), date(2027, 1, 28), "今日")
    assert lead(evs) == "今日（1月28日・木）に決算発表があるのは、Aの1社です。ほかに、日付が予想の会社が1社あります。"
    assert "確定している会社はありません。この日ごろと予想しているのは、Bの1社です。" in lead(evs[1:])


def test_busy_days_are_grouped_by_industry():
    """会社が多い日は業種ごとに分け、選ぶ欄の社数と、その業種に出る会社の数が合うこと。"""
    import re
    comps = [{"id": f"x{i}", "name": f"X{i}", "market": "JP", "category": "x", "industry": "bio" if i < 8 else "car",
              **({"also": {"chip": "x"}} if i == 0 else {})} for i in range(12)]
    evs = [{"company": c["id"], "date": "2027-02-12", "status": "confirmed"} for c in comps]
    page = lambda n: kessan.day_body(kessan.Book({"companies": comps, "events": evs[:n]}, {}, date(2027, 2, 12), "", []), date(2027, 2, 12), "today.html")
    assert "<select" not in page(kessan.GROUP_FROM - 1)
    html = page(12)
    assert "すべての業種（12社）" in html and "ほか5社を見る" in html
    for i, n in (("chip", 1), ("car", 4), ("bio", 8)):
        assert re.search(rf'value="{i}">[^<]+（{n}社）', html)
        assert html.split(f'data-day-ind="{i}"')[1].split("</section>")[0].count("<li") == n


def test_month_pages_change_from_plan_to_result(tmp_path, monkeypatch):
    monkeypatch.setattr(kessan, "MIN_EVENTS", 1)
    k = make(tmp_path, date(2026, 11, 24), results={"6857|2026-10-28": {
        "company": "6857", "date": "2026-10-28", "base_date": "2026-10-28", "react_date": "2026-10-29", "change": 0.05, "eps": "beat"}})
    done = (k / "2026-10.html").read_text(encoding="utf-8")
    assert "2026年10月の決算発表一覧と株価の反応" in done and "+5.0%" in done
    plan = (k / "2027-01.html").read_text(encoding="utf-8")
    assert "2027年1月の決算発表予定一覧" in plan and "予想1社" in plan
    assert "時期だけ発表している会社" in plan and "1月下旬" in plan   # 日付が未定の会社は数に入れない
    sm = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert "/kessan/</loc>" in sm and "/kessan/2027-01.html</loc>" in sm


def test_thin_future_months_are_not_made(tmp_path):
    assert not (make(tmp_path, date(2026, 11, 24)) / "2027-01.html").exists()


def test_famous_companies_exist_and_nightly_push_includes_the_pages():
    import json
    ids = {c["id"] for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    assert set(kessan.FAMOUS) <= ids
    assert "docs/kessan" in (ROOT / "scripts" / "push_data.sh").read_text(encoding="utf-8")


def test_industry_pages_say_the_industry_and_answer_first(tmp_path):
    from scraper.pages import pipeline_page, week_page
    this = week_page(DATA, {}, date(2027, 2, 24), "今")
    assert "<title>今週の半導体・AI株の決算予定（2/22〜2/28）" in this
    assert "半導体・AI株は、エヌビディアの1社です。" in this
    none = week_page(DATA, {}, date(2027, 2, 17), "今")
    assert "ありません。次は2027年2月25日（木）のエヌビディアです。" in none
    past = {"id": "a", "industry": "space", "kind": "launch", "kind_name": "打ち上げ", "companies": [], "title": "古い打ち上げ",
            "note": "", "source": "https://example.com", "source_name": "x", "state": "check", "day": "2026-12-23", "until": "2026-12-23",
            "start": "2026-12-23", "end": "2026-12-23", "date": "2026-12-23", "tz": "Asia/Tokyo"}
    html = pipeline_page({"companies": []}, [past, {**past, "id": "b", "title": "新しい「H3」", "state": "plan", "day": "2027-01-05",
                         "until": "2027-01-05", "start": "2027-01-05", "end": "2027-01-05", "date": "2027-01-05"}], date(2026, 12, 24), "今", "space")
    assert "次の打ち上げは、2027年1月5日（火）の「新しい『H3』」です。" in html   # 過ぎた予定を「次」と書かない
