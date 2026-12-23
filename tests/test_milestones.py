"""決算以外の予定（申請・審査の期限・承認・治験・学会）のテスト。"""
import json
from datetime import date

from scraper import milestones as ms
from scraper.pages import ROOT, calendar_ics, company_plans, pipeline_page, section_url

CFG = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
BASE = {"id": "a", "industry": "bio", "companies": ["LLY"], "title": "見本の薬", "note": "説明", "source_name": "会社",
        "source": "https://example.com/", "checked": "2026-12-23"}


def one(today="2026-12-23", **k):
    return ms.prepare([{**BASE, **k}], date.fromisoformat(today))[0]


def test_file_is_valid():
    assert ms.problems(ms.load(), {c["id"] for c in CFG["companies"]}, {i["id"] for i in CFG["industries"]}) == []


def test_dates_are_japan_time():
    us = one(kind="review", date="2027-02-04", tz="America/New_York")
    assert us["day"] == "2027-02-05" and ms.when(us) == "2027年2月5日（金）" and ms.local(us) == "現地 2月4日"
    jp = one(kind="panel", date="2027-01-28")
    assert jp["day"] == "2027-01-28" and ms.local(jp) == ""
    conf = one(kind="meeting", date="2027-01-11", date_end="2027-01-14", tz="America/Los_Angeles")
    assert (conf["day"], conf["until"]) == ("2027-01-12", "2027-01-15")


def test_rough_period_has_no_day():
    x = one(kind="filing", approx="2027年1〜3月", **{"from": "2027-01-01", "to": "2027-03-31"})
    assert "day" not in x and ms.when(x) == "2027年1〜3月" and x["state"] == "plan"


def test_past_without_result_is_not_shown_as_decided():
    k = dict(kind="review", date="2027-02-04", tz="America/New_York")
    assert one("2027-02-05", **k)["state"] == "plan"
    assert one("2027-02-06", **k)["state"] == "check"
    assert one("2027-02-06", **k, result="承認されました")["state"] == "done"


def test_mistakes_are_found():
    ids, ind = {"LLY"}, {"bio"}
    ok = {**BASE, "kind": "review", "date": "2027-02-04"}
    assert ms.problems([ok], ids, ind) == []
    for bad in ({"companies": ["XXX"]}, {"source": ""}, {"kind": "x"}, {"date": "2027-02-31"}, {"date": None}):
        assert ms.problems([{**ok, **bad}], ids, ind), bad
    assert ms.problems([ok, ok], ids, ind)


def test_shown_on_pages():
    x = one(kind="review", date="2027-02-04", tz="America/New_York")
    lly = next(c for c in CFG["companies"] if c["id"] == "LLY")
    data = {"companies": [lly], "events": []}
    today = date(2026, 12, 23)
    html = pipeline_page(data, [x], today, "今", "bio")
    assert "2027年2月5日（金）" in html and "現地 2月4日" in html and 'href="https://example.com/"' in html
    assert "見本の薬" in company_plans(lly, [x], "bio")
    assert "DTSTART;VALUE=DATE:20270205" in calendar_ics(data, today, "創薬", [x])
    assert section_url("pipeline.html", "car") == "car.html" and section_url("pipeline.html", "bio") == "bio-pipeline.html"


def test_space_pipeline_splits_politics():
    """宇宙・防衛の一覧は、打ち上げと、国会・予算・展示会を別のまとまりにする。国の予定は会社を主語にしない。"""
    base = {"industry": "space", "note": "n", "source": "https://e.com", "source_name": "s", "checked": "2026-12-23", "date": "2027-01-10"}
    items = [dict(base, id="a", kind="launch", title="打つ", companies=["X"]), dict(base, id="b", kind="policy", title="決める", companies=["X"])]
    html = pipeline_page({"companies": [{"id": "X", "name": "会社X"}]}, ms.prepare(items, date(2026, 12, 23)), date(2026, 12, 23), "", "space")
    launch, politics = html.split("国会・予算・展示会の予定</h2>")
    assert "2027年1月の打ち上げ" in launch and 'id="a"' in launch and 'id="b"' not in launch
    assert 'id="b"' in politics and "会社X</a>：決める" not in politics and "関わる会社は" in politics


def test_release_day_ends_without_result():
    """発売日・公開日は過ぎたら終わり。時期だけのものは、出たかどうかを確かめるまで「確認中」。"""
    k = dict(kind="release", date="2027-05-28", tz="America/New_York")
    assert one("2027-05-28", **k)["day"] == "2027-05-28"      # 米国の公開日は日本でも同じ日付で出す
    assert one("2027-05-29", **k)["state"] == "done"
    assert one("2028-01-05", kind="release", approx="2027年内", **{"from": "2027-01-01", "to": "2027-12-31"})["state"] == "check"
