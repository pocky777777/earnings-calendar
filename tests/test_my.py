"""マイ銘柄（my.html）のデータと、会社ごとの予定表（docs/ics）。"""
import json
import re
from pathlib import Path

from scraper.pages import build
from tests.test_pages import DATA, TODAY


def run(tmp_path, data=DATA, plans=()):
    build(data, TODAY, out=tmp_path / "c", docs=tmp_path, plans=plans)
    return {c["id"]: c for c in json.loads((tmp_path / "data" / "my.json").read_text(encoding="utf-8"))["companies"]}


def test_my_data_uses_japan_dates(tmp_path):
    cos = run(tmp_path)
    assert set(cos) == {c["id"] for c in DATA["companies"]}
    nv = [e for e in cos["NVDA"]["events"] if e["status"] != "done"][0]
    assert (nv["date"], nv["day"], nv["time"]) == ("2027-02-24", "2027-02-25", "7:00")
    assert cos["7735"]["events"][-1]["approx"] == "1月下旬"


def test_company_calendar_has_only_that_company(tmp_path):
    run(tmp_path)
    ics = (tmp_path / "ics" / "NVDA.ics").read_bytes().decode("utf-8")
    assert "DTSTART;VALUE=DATE:20270225" in ics and "6857" not in ics
    assert "X-WR-CALNAME:" in ics and "\r\n" in ics


def test_company_calendar_is_rewritten_only_when_changed(tmp_path):
    run(tmp_path)
    path = tmp_path / "ics" / "NVDA.ics"
    path.write_bytes(path.read_bytes().replace(b"DTSTAMP:2", b"DTSTAMP:1"))   # 作った時刻だけが違う
    old = path.read_bytes()
    (tmp_path / "ics" / "GONE.ics").write_text("old")
    run(tmp_path)
    assert path.read_bytes() == old
    assert not (tmp_path / "ics" / "GONE.ics").exists()
    moved = {**DATA, "events": [{**e, "jst": "2027-02-26T07:00"} if e["company"] == "NVDA" and e["status"] == "confirmed" else e for e in DATA["events"]]}
    run(tmp_path, moved)
    assert b"DTSTART;VALUE=DATE:20270226" in path.read_bytes()


def test_plan_without_a_day_is_listed(tmp_path):
    """日付が決まっていない予定（時期だけ）でも止まらず、一覧に出る。"""
    plan = {"id": "p1", "industry": "bio", "companies": ["6857"], "kind": "trial", "kind_name": "治験", "title": "治験の結果", "note": "", "approx": "2027年前半",
            "start": "2027-01-01", "end": "2027-06-30", "day": None, "state": "plan", "source": "https://example.com", "source_name": "例", "checked": "2026-11-24"}
    p = run(tmp_path, plans=[plan])["6857"]["plans"][0]
    assert p["approx"] == "2027年前半" and p["until"] == "2027-06-30"


def test_my_page_is_in_the_menu_and_not_in_search(tmp_path):
    run(tmp_path)
    h = (tmp_path / "my.html").read_text(encoding="utf-8")
    assert 'name="robots" content="noindex"' in h
    assert '<a href="./my.html" aria-current="page">マイ銘柄</a>' in h
    assert 'id="home"' in h and '<a href="./my.html#home" class="home-link">' in h   # ホーム画面に追加する手順
    assert "my.html" not in (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    c = (tmp_path / "c" / "NVDA.html").read_text(encoding="utf-8")
    assert 'data-fav="NVDA"' in c and 'href="../my.html"' in c


def test_one_name_and_the_mark_on_every_page(tmp_path):
    """呼び名は「マイ銘柄」だけ（星や「お気に入り」は使わない）。登録の印と知らせの fav.js は全ページで読む。"""
    run(tmp_path)
    docs = Path(__file__).parents[1] / "docs"
    pages = [tmp_path / "my.html", tmp_path / "c" / "NVDA.html", docs / "index.html"]
    for p in pages:
        h = p.read_text(encoding="utf-8")
        assert "fav.js?v=" in h and 'class="my-link"' in h, p.name
        assert re.search(r'class="my-link" href="[^"]*my\.html">マイ銘柄<', h), p.name   # 絵だけだと何のリンクか伝わらない
        assert not re.search("[★☆]|お気に入り", h), p.name
    for f in ("app.js", "my.js", "fav.js"):
        assert not re.search("[★☆]|お気に入り", (docs / f).read_text(encoding="utf-8")), f
    assert 'data-ind="' in pages[1].read_text(encoding="utf-8")
    assert all(c["ind"] for c in json.loads((tmp_path / "data" / "my.json").read_text(encoding="utf-8"))["companies"])
