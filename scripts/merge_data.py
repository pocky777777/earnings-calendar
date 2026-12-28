"""取り直したデータに、動いているあいだに main で足された会社の分を足す（push_data.sh から呼ぶ）。

取り直しは数分かかる。そのあいだに会社と過去の決算日が main に入ると、
取り直したデータで上書きしたときに消えてしまうため。配当（dividends_auto.json・dividend_stats.json）と
注目度（attention.json）は、push_data.sh がこのあとそのまま写すので、フォルダの中のファイルのほうに足しておく。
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


def add_new(kept: dict, main: dict, known: set[str]) -> dict:
    """{会社: 値} の表に、取り直しを始めたときにはいなかった会社の分を足す。"""
    return {**{k: v for k, v in main.items() if k not in known}, **kept}


def merge_tables(keep: Path, known: set[str], root: Path = DATA.parent.parent) -> None:
    rows = lambda d, pad: ",\n".join(f"{pad}{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in d.items())
    for path in ("docs/data/dividends_auto.json", "docs/data/dividend_stats.json", "attention.json"):
        old = keep / Path(path).name
        if not old.exists() or not (root / path).exists():
            continue
        a, b = (json.loads(p.read_text(encoding="utf-8")) for p in (old, root / path))
        # ファイルの形は、それぞれを書く scraper の dividends_auto・dividends・attention とそろえる
        if "companies" not in a:
            text = "{\n" + rows(dict(sorted(add_new(a, b, known).items())), " ") + "\n}"
        elif path == "attention.json":
            head = json.dumps({k: v for k, v in a.items() if k != "companies"}, ensure_ascii=False)
            text = head[:-1] + ', "companies": {\n' + rows(add_new(a["companies"], b["companies"], known), "  ") + "\n}}"
        else:
            text = json.dumps({**a, "companies": add_new(a["companies"], b["companies"], known)}, ensure_ascii=False, separators=(",", ":"))
        old.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    keep = Path(sys.argv[1])
    names = ["earnings.json", "results.json"]
    load = lambda d: [json.loads((d / n).read_text(encoding="utf-8")) for n in names]
    merge_tables(keep, {c["id"] for c in load(keep)[0]["companies"]})
    for name, data, indent in zip(names, merge(*load(keep), *load(DATA)), [2, 1]):
        (DATA / name).write_text(json.dumps(data, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")
