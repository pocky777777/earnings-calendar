"""自動更新の途中で会社が足されても、その会社の過去の決算日が消えないこと。"""
import importlib.util
import json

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


def test_tables_keep_companies_added_while_running(tmp_path):
    keep, root = tmp_path / "keep", tmp_path / "root"
    (root / "docs" / "data").mkdir(parents=True)
    keep.mkdir()
    write = lambda p, d: p.write_text(json.dumps(d), encoding="utf-8")
    read = lambda name: json.loads((keep / name).read_text(encoding="utf-8"))
    write(keep / "dividends_auto.json", {"B": 2})
    write(root / "docs" / "data" / "dividends_auto.json", {"A": 9, "B": 1, "C": 3})   # A は取り直しで外れた会社、C はあとから足した会社
    for name, folder in (("dividend_stats.json", root / "docs" / "data"), ("attention.json", root)):
        write(keep / name, {"generated_at": "new", "companies": {"B": 2}})
        write(folder / name, {"generated_at": "old", "companies": {"A": 9, "B": 1, "C": 3}})
    merge_data.merge_tables(keep, {"A", "B"}, root)
    assert read("dividends_auto.json") == {"B": 2, "C": 3}
    for name in ("dividend_stats.json", "attention.json"):
        assert read(name) == {"generated_at": "new", "companies": {"C": 3, "B": 2}}
