"""取り直したデータに、動いているあいだに main で足された会社の分を足す（push_data.sh から呼ぶ）。

取り直しは数分かかる。そのあいだに会社と過去の決算日が main に入ると、
取り直したデータで上書きしたときに消えてしまうため。
使い方: python scripts/merge_data.py 取り直したデータのフォルダ
"""
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"


def merge(earnings: dict, results: dict, main_earnings: dict, main_results: dict) -> tuple[dict, dict]:
    known = {c["id"] for c in earnings["companies"]}
    have = {(e["company"], e["date"]) for e in earnings["events"]}
    # 会社はもう入っていても、動いているあいだに main へ足された過去の決算日（backfill）は残す
    events = earnings["events"] + [e for e in main_earnings["events"] if e["company"] not in known
                                   or (e.get("backfill") and (e["company"], e["date"]) not in have)]
    found = {**{k: v for k, v in main_results["results"].items() if v["company"] not in known}, **results["results"]}
    return ({**earnings, "events": sorted(events, key=lambda e: (e["date"], e["company"]))},
            {**results, "results": dict(sorted(found.items()))})


if __name__ == "__main__":
    keep = Path(sys.argv[1])
    names = ["earnings.json", "results.json"]
    load = lambda d: [json.loads((d / n).read_text(encoding="utf-8")) for n in names]
    for name, data, indent in zip(names, merge(*load(keep), *load(DATA)), [2, 1]):
        (DATA / name).write_text(json.dumps(data, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")
