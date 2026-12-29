"""自動では決算日が決まらない会社を並べる。週2回の定期タスクが、会社の発表で確かめる相手を決めるために使う。
予想の日が近い会社は、毎週の点検（audit.py）がまとめて確かめるので、ここには社数だけを出す。

使い方: python -m scraper.todo
        python -m scraper.todo --near [日数]   発表が近いのに日付が決まっていない会社
        python -m scraper.todo --plan [--codes 照合の結果.txt] [--limit 60]
            毎週の点検で Claude が会社の発表を調べる相手を、大事な順に件数の上限まで並べる。上限で回らなかった会社の数も出す
        python -m scraper.todo --checked 1234 5678   調べたが見つからなかった会社を記録する（次の回は、まだ調べていない会社を先にする）
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from . import yahoo
from .update import CONFIG, DATA, JST, ROOT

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


CHECKS = ROOT / "date_checks.json"   # 会社のコード → 最後に会社の発表を探した日（見つからなかった会社だけ）
QUIET = ROOT / "quiet_companies.json"   # 決算の日付を事前に知らせていないと見られる会社
AGAIN = 21    # この日数以内に調べた会社は、まだ調べていない会社のあとに回す
PASSED = 30   # 前年の発表からこの日数ほど過ぎても、今年の発表の記録がない会社を出す


def missing(companies: list[dict], data: dict, today: date) -> list[dict]:
    """予定の日を数えるだけでは漏れる会社。次の予定がない会社と、前年の同じころに発表したのに今年の記録も予定もない会社
    （予想の日が静かに過ぎると、次の四半期の予想に進んでしまうため）。"""
    done: dict[str, list[date]] = {}
    coming: dict[str, list[date]] = {}
    for e in data["events"]:
        (done if e["status"] == "done" else coming).setdefault(e["company"], []).append(date.fromisoformat(e["date"]))
    out = []
    for c in companies:
        mine, ahead = done.get(c["id"], []), coming.get(c["id"], [])
        passed = False
        for d in mine:
            due = d + timedelta(days=364)
            if today - timedelta(days=PASSED) <= due < today - timedelta(days=2):
                passed = passed or not any(x != d and abs((x - due).days) <= PASSED for x in mine + ahead)
        if not ahead or passed:
            out.append(c)
    return out


KINDS = ("確定の日付が違う", "もう発表した見込みだが", "サイトに予定がないが", "予想の日付が違う", "時期だけの表示だが")


def read_codes(text: str) -> dict[str, int]:
    """scripts/verify_jquants.py --codes の出力から、会社のコード → 種類の順番（0がいちばん大事）。"""
    out = {}
    for line in text.splitlines():
        head, _, kind = line.rpartition(": ")
        rank = next((i for i, k in enumerate(KINDS) if kind.strip().startswith(k)), None)
        if head and rank is not None:
            out[head.strip("- ").split()[0]] = rank
    return out


def plan(companies: list[dict], data: dict, today: date, codes: dict[str, int], scores: dict[str, float],
         checks: dict[str, str], days: int = NEAR, compared: bool = False, skip: set[str] = frozenset()) -> list[tuple[dict, dict | None, str]]:
    """会社の発表を調べる相手を、大事な順に。(会社, 次の予定, 理由)
    compared は、日本の会社の照合が済んでいるとき。skip は、間違いの疑い（確定の日付が違う・もう発表した見込み）がなければ調べない会社。"""
    by_id = {c["id"]: c for c in companies}
    nexts: dict[str, dict] = {}
    for e in sorted(data["events"], key=lambda e: e["date"]):
        if e["status"] != "done":
            nexts.setdefault(e["company"], e)
    soon = {c["id"] for c, _ in near(companies, data, today, days)}
    lost = {c["id"] for c in missing(companies, data, today)}
    rows = []
    for cid in soon | lost | (codes.keys() & by_id.keys()):
        kind, ev, last = codes.get(cid), nexts.get(cid), checks.get(cid)
        if cid in skip and kind not in (0, 1):
            continue
        ago = (today - date.fromisoformat(last)).days if last else 999
        # 照合の結果は1週間使い回すので、そのあとに確かめた会社は外す
        if kind in (0, 1) and ago < 7:
            continue
        if kind is not None and kind > 1 and ev and ev["status"] == "confirmed" and not ev.get("approx"):
            continue
        # 0: 確定の間違い 1: 照合で違い 2: 照合できない海外の会社など、発表が近い 3: 予定がない・記録がない
        # 照合が済んだ日本の会社で違いが出ていなければ、同じ日か公表前なので、海外の会社を先にする
        rank = 0 if kind == 0 else 1 if kind is not None else (2.5 if compared and by_id[cid]["market"] == "JP" else 2) if cid in soon else 3
        why = (KINDS[kind].rstrip("が") if kind is not None else
               "発表が近いが、会社の発表は未確認" if cid in soon else "次の予定がないか、前回の発表の記録がない")
        rows.append(((rank, rank > 0 and ago <= AGAIN, cid not in soon, -scores.get(cid, 0), ev["date"] if ev else "9999", cid), by_id[cid], ev, why))
    return [r[1:] for r in sorted(rows, key=lambda r: r[0])]


def quiet(attention: dict[str, dict], path: Path = QUIET) -> set[str]:
    """個別に調べない会社。過去の予定表にも日付がない会社を調べても見つからないため（2026-12-30 yuho が選んだ）。
    よく見られる会社（注目度が高い、有名）は、直前に発表することもあるので外さない。"""
    ids = json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else []
    return {i for i in ids if attention.get(i, {}).get("level", "auto") == "auto" and not attention.get(i, {}).get("famous")}


def write_checked(ids: list[str], known: set[str], today: date, path: Path = CHECKS) -> None:
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise SystemExit(f"companies.json にない会社です: {'、'.join(unknown)}")
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    keep = {k: v for k, v in old.items() if k in known and (today - date.fromisoformat(v)).days <= AGAIN * 2}
    path.write_text(json.dumps(dict(sorted({**keep, **{i: today.isoformat() for i in ids}}.items())), indent=1) + "\n", encoding="utf-8")


def _arg(name: str) -> str | None:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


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
    if "--checked" in sys.argv:
        write_checked(sys.argv[sys.argv.index("--checked") + 1:], {c["id"] for c in companies}, today)
        return
    if "--plan" in sys.argv:
        path = _arg("--codes")
        codes = read_codes(Path(path).read_text(encoding="utf-8")) if path else {}
        attention = json.loads((ROOT / "attention.json").read_text(encoding="utf-8"))["companies"]
        checks = json.loads(CHECKS.read_text(encoding="utf-8")) if CHECKS.exists() else {}
        skip = quiet(attention)
        rows = plan(companies, data, today, codes, {k: v["score"] for k, v in attention.items()}, checks, compared=bool(path), skip=skip)
        limit = int(_arg("--limit") or 60)
        print(f"調べる相手 {len(rows)}社のうち、大事な順に{min(limit, len(rows))}社")
        for c, e, why in rows[:limit]:
            print(f"- {c['id']} {c['name']} {(e.get('approx') or e['date']) if e else '未定'}（{why}）{c['ir_url']}")
        left: dict[str, int] = {}
        for _, _, why in rows[limit:]:
            left[why] = left.get(why, 0) + 1
        print("上限で今回は回らない会社: " + ("、".join(f"{k} {v}社" for k, v in left.items()) or "なし"))
        print(f"事前に日付を知らせない見込みで、個別には調べない会社: {len(skip)}社（自動の読み取りは続く）")
        return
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
