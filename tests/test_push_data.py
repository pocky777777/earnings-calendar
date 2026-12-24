"""自動更新の途中で会社が足されても、その会社の過去の決算日が消えないこと。"""
import importlib.util

from scraper.pages import ROOT

spec = importlib.util.spec_from_file_location("merge_data", ROOT / "scripts" / "merge_data.py")
merge_data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge_data)


def test_companies_added_meanwhile_keep_their_history():
    ev = lambda c, d: {"company": c, "date": d}
    mine = ({"companies": [{"id": "A"}], "events": [ev("A", "2026-11-02")]}, {"results": {"A|2026-11-02": {"company": "A", "change": 0.1}}})
    main = ({"companies": [{"id": "A"}, {"id": "B"}], "events": [ev("A", "2026-11-01"), ev("B", "2026-10-01")]},
            {"results": {"A|2026-11-01": {"company": "A", "change": 0.2}, "B|2026-10-01": {"company": "B", "change": 0.3}}})
    e, r = merge_data.merge(*mine, *main)
    assert e["events"] == [ev("B", "2026-10-01"), ev("A", "2026-11-02")]   # 前からある会社は取り直した方
    assert set(r["results"]) == {"A|2026-11-02", "B|2026-10-01"}


def test_backfilled_history_added_meanwhile_is_kept():
    old = {"company": "A", "date": "2026-08-01", "backfill": "yahoo"}
    mine = ({"companies": [{"id": "A"}], "events": [{"company": "A", "date": "2026-11-02"}]}, {"results": {}})
    main = ({"companies": [{"id": "A"}], "events": [old]}, {"results": {}})
    assert merge_data.merge(*mine, *main)[0]["events"] == [old, {"company": "A", "date": "2026-11-02"}]
