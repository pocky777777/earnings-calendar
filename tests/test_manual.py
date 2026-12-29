"""手入力ファイル（manual_dates.json）の読み込みと反映のテスト。"""
import json
from datetime import date

from scraper.update import load_manual, merge, estimate

TODAY = date(2026, 11, 23)
NOW = "2026-11-23T12:00:00Z"
AVGO = {"id": "AVGO", "tz": "America/Los_Angeles", "market": "US", "ir_url": "https://investors.broadcom.com/"}


def test_load_and_merge_manual_date(tmp_path):
    f = tmp_path / "manual_dates.json"
    f.write_text(json.dumps({"dates": [{
        "company": "AVGO", "date": "2026-12-09", "time": "14:00", "tz": "America/Los_Angeles",
        "label": "Q4 FY2026", "source": "https://example.com/pr"}]}), encoding="utf-8")
    manual = load_manual(f)
    events = merge([], AVGO, manual["AVGO"], TODAY, NOW)
    ev = events[0]
    assert ev["status"] == "confirmed"
    assert ev["jst"] == "2026-12-10T07:00"          # 太平洋時間 14:00 は日本時間で翌朝 7:00
    assert ev["source"] == "https://example.com/pr"
    assert ev["label"] == "Q4 FY2026"
    # 確定日があれば推定は付けない
    assert [e["status"] for e in estimate(events, AVGO, TODAY)] == ["confirmed"]


def test_press_dates_are_never_confirmed_and_give_way_to_the_company(tmp_path):
    """報道で確かめた日付は「確定」にせず、予想より優先し、会社の発表があればそちらを残す。"""
    from scraper.update import apply_press, load_press
    f = tmp_path / "manual_dates.json"
    f.write_text(json.dumps({"dates": [{"company": "AVGO", "date": "2027-03-04", "press": "通信社", "source": "https://example.com/n"}]}), encoding="utf-8")
    assert load_manual(f) == {}
    rows = load_press(f)["AVGO"]
    guess = {"company": "AVGO", "date": "2027-03-10", "status": "estimated", "tz": AVGO["tz"]}
    got = apply_press([guess], AVGO, rows, TODAY, NOW)
    assert [(e["date"], e["status"], e["press"]) for e in got] == [("2027-03-04", "estimated", "通信社")]
    assert apply_press(got, AVGO, [], TODAY, NOW) == []          # 行を消せば、サイトからも消える
    firm = {**guess, "date": "2027-03-11", "status": "confirmed"}
    assert apply_press([firm], AVGO, rows, TODAY, NOW) == [firm]


def test_missing_file_is_empty(tmp_path):
    assert load_manual(tmp_path / "none.json") == {}


def test_repository_manual_file_is_valid():
    from scraper.update import CONFIG, MANUAL
    ids = {c["id"]: c for c in json.loads(CONFIG.read_text(encoding="utf-8"))["companies"]}
    for cid, cands in load_manual(MANUAL).items():
        assert cid in ids, f"{cid} は companies.json にない"
        assert all(c.context.startswith("https://") for c in cands), "出典URLが必要"


def test_estimate_uses_last_years_late_annual_results():
    """中国の会社のように通期だけ遅い場合、前回から3か月後ではなく前年の通期と同じころを予想にする。"""
    from datetime import date
    from scraper.update import estimate
    c = {"id": "X", "market": "INTL", "tz": "America/New_York", "ir_url": "https://example.com/"}
    done = [{"company": "X", "date": d, "status": "done"} for d in ("2026-03-26", "2026-05-26", "2026-08-18", "2026-11-18")]
    got = [e for e in estimate(done, c, date(2026, 12, 23)) if e["status"] == "estimated"]
    assert [e["date"] for e in got] == ["2027-03-25"]
