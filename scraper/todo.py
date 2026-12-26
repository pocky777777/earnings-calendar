"""自動では決算日が決まらない会社を並べる。週2回の定期タスクが、会社の発表で確かめる相手を決めるために使う。
予想の日が近い会社は、毎週の点検（audit.py）がまとめて確かめるので、ここには社数だけを出す。

使い方: python -m scraper.todo
        python -m scraper.todo --near [日数]   発表が近いのに日付が決まっていない会社（毎週の点検で Claude が会社の発表を調べる相手）
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta

from . import yahoo
from .update import CONFIG, DATA, JST

SOON = 21     # 予想の日付がこの日数以内なのに確定していない会社は、もう発表されている見込みが高い
STALE = 5     # この日数、自動取得に成功していない会社は、取得元が壊れている見込み

NEAR = 10     # 発表の見込みまでこの日数以内でも決まっていない会社は、人（Claude）が調べる


def near(companies: list[dict], data: dict, today: date, days: int = NEAR) -> list[tuple[dict, dict]]:
    """発表が近いのに、予想か時期だけの会社。日付の早い順。
    時期だけの予定は、その時期の中ほどの日付が入っているので、時期の始まりから数える。"""
    by_id = {c["id"]: c for c in companies}
    nexts: dict[str, dict] = {}
    for e in sorted(data["events"], key=lambda e: e["date"]):
        if e["status"] != "done" and e["company"] in by_id:
            nexts.setdefault(e["company"], e)
    out = []
    for cid, e in nexts.items():
        approx = e.get("approx")
        if e["status"] == "confirmed" and not approx:
            continue
        early = 0 if not approx else 14 if re.fullmatch(r"\d+月", approx) else 5
        if date.fromisoformat(e["date"]) - timedelta(days=early) <= today + timedelta(days=days):
            out.append((by_id[cid], e))
    return out


def todo(companies: list[dict], data: dict, today: date) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"自動の手段がない": [], "予想の日が近いのに未確定": [], "自動取得が失敗し続けている": [],
                                "Yahoo の確定日と違う": []}
    for c in companies:
        mine = [e for e in data["events"] if e["company"] == c["id"] and e["status"] != "done"]
        nxt = min(mine, key=lambda e: e["date"], default=None)
        fixed = bool(nxt) and nxt["status"] == "confirmed" and not nxt.get("approx")
        name = f"{c['id']} {c['name']}（{'いまの表示 ' + nxt['date'] if nxt else '未定'}） {c['ir_url']}"
        st = data["status"].get(c["id"], {})
        if c.get("manual") and not yahoo.usable(c):
            if not fixed:
                out["自動の手段がない"].append(name)
        elif not fixed and nxt and date.fromisoformat(nxt["date"]) <= today + timedelta(days=SOON):
            out["予想の日が近いのに未確定"].append(name)
        if st.get("yahoo_differs"):
            out["Yahoo の確定日と違う"].append(f"{name}: Yahoo は {st['yahoo_differs']}")
        if st.get("ok") is False:
            last = st.get("last_success")
            if not last or (today - date.fromisoformat(last[:10])).days >= STALE:
                out["自動取得が失敗し続けている"].append(f"{name}: {st.get('message', '')[:120]}")
    return out


def main() -> None:
    companies = json.loads(CONFIG.read_text(encoding="utf-8"))["companies"]
    data = json.loads(DATA.read_text(encoding="utf-8"))
    today = datetime.now(JST).date()
    if "--near" in sys.argv:
        rest = sys.argv[sys.argv.index("--near") + 1:]
        days = int(rest[0]) if rest else NEAR
        rows = near(companies, data, today, days)
        for title, japan in (("日本", True), ("海外", False)):
            part = [(c, e) for c, e in rows if (c["market"] == "JP") == japan]
            print(f"## {title}（{len(part)}社、{days}日以内）")
            for c, e in part:
                print(f"- {c['id']} {c['name']} {e.get('approx') or e['date'] + '（予想）'} {c['ir_url']}")
        return
    found = todo(companies, data, today)
    soon = found.pop("予想の日が近いのに未確定")
    print(f"（予想の日が近いのに未確定の{len(soon)}社は、毎週土曜の点検で確かめるので、ここでは調べない）")
    for title, rows in found.items():
        print(f"## {title}（{len(rows)}社）")
        print("\n".join(f"- {r}" for r in rows) or "- なし")


if __name__ == "__main__":
    main()
