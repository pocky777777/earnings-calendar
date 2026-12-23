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
