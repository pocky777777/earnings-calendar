"""自動では決算日が決まらない会社を並べる。週2回の定期タスクが、会社の発表で確かめる相手を決めるために使う。
予想の日が近い会社は、毎週の点検（audit.py）がまとめて確かめるので、ここには社数だけを出す。

使い方: python -m scraper.todo
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from . import yahoo
from .update import CONFIG, DATA, JST

SOON = 21     # 予想の日付がこの日数以内なのに確定していない会社は、もう発表されている見込みが高い
STALE = 5     # この日数、自動取得に成功していない会社は、取得元が壊れている見込み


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


if __name__ == "__main__":
    found = todo(json.loads(CONFIG.read_text(encoding="utf-8"))["companies"],
                 json.loads(DATA.read_text(encoding="utf-8")), datetime.now(JST).date())
    near = found.pop("予想の日が近いのに未確定")
    print(f"（予想の日が近いのに未確定の{len(near)}社は、毎週土曜の点検で確かめるので、ここでは調べない）")
    for title, rows in found.items():
        print(f"## {title}（{len(rows)}社）")
        print("\n".join(f"- {r}" for r in rows) or "- なし")
