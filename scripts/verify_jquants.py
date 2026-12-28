"""IRページから集めた日本株の決算日を、J-Quants の「決算発表予定日」と突き合わせて正誤を確かめる。

これは自分のPCで動かす確認用の道具です。
- J-Quants のデータは規約上そのまま公開できないため、結果（verify_report.md）はコミット・公開しないこと
  （.gitignore 済み）。サイトに載せるデータは引き続き各社IRページから取る。
- APIキーは環境変数 JQUANTS_API_KEY から読む。画面やファイルには出さない。

使い方（PowerShell）:
    $env:JQUANTS_API_KEY = "ダッシュボードで発行したAPIキー"
    python scripts/verify_jquants.py

定期点検での食い違い探し（このファイルだけで動く。結果をファイルに残さない）:
    python verify_jquants.py --codes --env-file .env [--days 45]
- 予定日ごとに全社分をまとめて取るので、会社が何千社でも数分で終わり、日本株は全社が毎回照合される
  （サイトの予想が遠い会社や、サイトに次の予定がない会社も漏れない）。
- 公開サイトの決算日を読み、J-Quants と違う会社のコードと種類だけを出す。J-Quants の日付は出さない。
- サイトに載せる日付は、必ず会社の発表で確かめたものにする。確かめられなければ、サイトの日付は変えない。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data" / "earnings.json"
REPORT = ROOT / "verify_report.md"
API = "https://api.jquants.com/v2/fins/earnings-date"
PAST_DAYS = 14   # この日数前までに発表したはずの会社も見る
QUARTER_DAYS = 45   # 定期点検では、大きくずれた予想も拾うため広めに見る
NEAR_DAYS = 20   # 同じ四半期の決算とみなす日数の幅


def fetch_rows(params: dict, api_key: str) -> list[dict]:
    """条件に合う公表履歴をすべて取る。混んでいる（429）ときは待ってやり直す。"""
    rows, key = [], None
    while True:
        query = {**params, **({"pagination_key": key} if key else {})}
        for wait in (20, 60, 0):
            r = requests.get(API, headers={"x-api-key": api_key}, params=query, timeout=30)
            if r.status_code != 429 or not wait:
                break
            time.sleep(wait)
        if r.status_code != 200:
            raise RuntimeError(f"{'・'.join(params)}: HTTP {r.status_code} {r.text[:200]}")
        body = r.json()
        rows += body.get("data", [])
        key = body.get("pagination_key")
        if not key:
            return rows
        time.sleep(1)


def fetch_earnings_dates(code: str, api_key: str) -> list[dict]:
    """1銘柄の決算発表予定日の公表履歴（変更・未定を含む）をすべて取る。"""
    return fetch_rows({"code": code}, api_key)


def latest_schedule(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """(決算期末, 四半期) ごとに、最後に公表された予定日のレコードを返す（日程変更を反映するため）。"""
    best: dict[tuple[str, str], dict] = {}
    for r in sorted(rows, key=lambda r: r.get("PubDate", "")):
        best[(r.get("FYE", ""), r.get("FQName", ""))] = r
    return best


def compare(events: list[dict], schedule: dict[tuple[str, str], dict], today: date) -> list[dict]:
    """カレンダーの1社分のイベントと J-Quants の予定日を突き合わせ、行ごとの判定を返す。"""
    jq = []  # (日付 or None, 四半期, 公表日)
    for (fye, fq), r in schedule.items():
        sch = r.get("SchDate") or ""
        jq.append((date.fromisoformat(sch) if sch else None, f"{fq}（{fye}期末）", r.get("PubDate", "")))
    jq_dates = [d for d, _, _ in jq if d]
    results, used = [], set()

    for ev in sorted(events, key=lambda e: e["date"]):
        d = date.fromisoformat(ev["date"])
        near = sorted((abs((j - d).days), j) for j in jq_dates if abs((j - d).days) <= NEAR_DAYS)
        kind = ("推定" if ev["status"] == "estimated" else
                "時期のみ" if ev.get("approx") else
                "予定" if ev["status"] == "confirmed" else "実績")
        row = {"date": ev["date"], "kind": kind, "approx": ev.get("approx"), "jq": None, "result": ""}
        if not near:
            row["result"] = "照合なし（J-Quantsに該当する決算が見つからない）"
        else:
            j = near[0][1]
            used.add(j)
            row["jq"] = j.isoformat()
            if kind == "推定":
                row["result"] = ("推定が的中" if j == d else
                                 f"会社発表あり → {j.isoformat()}（IRページから取れていない可能性）"
                                 if j >= today else f"推定とずれ（実際は {j.isoformat()}）")
            elif kind == "時期のみ":
                row["result"] = f"会社は日付を発表済み → {j.isoformat()}" if j != d else "一致"
            else:
                row["result"] = "✅ 一致" if j == d else f"❌ 不一致（J-Quants: {j.isoformat()}）"
        results.append(row)

    # J-Quants にあるのにカレンダーに無い「これからの予定日」
    for d, fq, pub in jq:
        if d and d >= today and d not in used:
            results.append({"date": "—", "kind": "未掲載", "approx": None, "jq": d.isoformat(),
                            "result": f"⚠ カレンダーに無い予定日 {d.isoformat()} {fq}（{pub}公表）"})
    # 未定に変更されたもの
    for d, fq, pub in jq:
        if d is None:
            results.append({"date": "—", "kind": "未定", "approx": None, "jq": "未定",
                            "result": f"J-Quantsでは {fq} が「未定」（{pub}公表）"})
    return results


def jq_code(cid: str) -> str:
    # J-Quants は5桁（末尾0）で返す。4桁でも指定できるが、そろえておく
    return cid + "0" if len(cid) == 4 else cid


SITE = "https://hitokuchi-kessan.com/data/earnings.json"


def key_from(path: str | None) -> str:
    """環境変数か .env から APIキーを読む。値は画面に出さない。"""
    if os.environ.get("JQUANTS_API_KEY", "").strip():
        return os.environ["JQUANTS_API_KEY"].strip()
    if path and Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "JQUANTS_API_KEY":
                return value.strip().strip("\"'")
    return ""


def differs(event: dict, schedule: dict[tuple[str, str], dict]) -> str | None:
    """これからの予定が J-Quants と違うとき、その種類。J-Quants の日付は返さない。"""
    here = date.fromisoformat(event["date"])
    days = [date.fromisoformat(r["SchDate"]) for r in schedule.values() if r.get("SchDate")]
    near = [d for d in days if abs((d - here).days) <= QUARTER_DAYS]
    if not near or here in near:
        return None   # 該当なしか、同じ日
    if event.get("approx"):
        return "時期だけの表示だが、日付が決まっている見込み"
    return "確定の日付が違う" if event["status"] == "confirmed" else "予想の日付が違う"


ORDER = ("確定の日付が違う", "もう発表した見込みだが、サイトに記録がない", "サイトに予定がないが、日付が決まっている見込み",
         "予想の日付が違う", "時期だけの表示だが、日付が決まっている見込み")


def judge(events: list[dict], schedule: dict[tuple[str, str], dict], today: date, limit: date) -> str | None:
    """1社の予定全体を J-Quants と見比べ、違いの種類を返す。J-Quants の日付は返さない。
    events はその会社のサイトの予定（発表済みも含む）。"""
    days = sorted(date.fromisoformat(r["SchDate"]) for r in schedule.values() if r.get("SchDate"))
    near = lambda d, es: [e for e in es if abs((date.fromisoformat(e["date"]) - d).days) <= QUARTER_DAYS]
    done = [e for e in events if e["status"] == "done"]
    coming = [e for e in events if e["status"] != "done"]
    kinds = set()   # 違いが2つ以上ある会社は、いちばん大事なものを出す
    for d in days:
        if today - timedelta(days=PAST_DAYS) <= d < today and not any(
                abs((date.fromisoformat(e["date"]) - d).days) <= 7 for e in done):
            kinds.add(ORDER[1])
        elif today <= d <= limit:
            mine = near(d, coming)
            kinds.add(differs(min(mine, key=lambda e: abs((date.fromisoformat(e["date"]) - d).days)), schedule) if mine else ORDER[2])
    # サイトの予定は近いのに、J-Quants では別の日になっている（ずれて期間の外に出た）会社
    kinds |= {differs(e, schedule) for e in coming if today.isoformat() <= e["date"] <= limit.isoformat()}
    return next((k for k in ORDER if k in kinds), None)


def print_codes(api_key: str, days: int) -> int:
    today = datetime.now(ZoneInfo("Asia/Tokyo")).date()
    data = requests.get(SITE, timeout=60).json()
    limit = today + timedelta(days=days)
    japan = {c["id"]: c["name"] for c in data["companies"] if c["market"] == "JP"}
    events: dict[str, list[dict]] = defaultdict(list)
    for e in data["events"]:
        if e["company"] in japan:
            events[e["company"]].append(e)
    rows: dict[str, list[dict]] = defaultdict(list)
    failed = 0
    for n in range(-PAST_DAYS, days + 1):   # 予定日ごとに、全社分をまとめて取る
        d = today + timedelta(days=n)
        if d.weekday() >= 5:
            continue
        try:
            for r in fetch_rows({"scheduled_date": d.isoformat()}, api_key):
                rows[r.get("Code", "")].append(r)
        except Exception as err:  # noqa: BLE001  1日の失敗で全体を止めない
            failed += 1
            print(f"取得エラー: {str(err)[:40]}", file=sys.stderr)
            if failed >= 5 and not rows:   # 契約の対象外やキーの間違い
                return 2
        time.sleep(1)
    found: dict[str, list[str]] = defaultdict(list)
    covered = 0
    soon = lambda es: any(e["status"] != "done" and today.isoformat() <= e["date"] <= limit.isoformat() for e in es)
    for cid in japan:
        mine = rows.get(jq_code(cid), [])
        covered += bool(mine)
        if not mine or not judge(events[cid], latest_schedule(mine), today, limit):
            continue   # 予定日がまだ公表されていないか、サイトと同じ
        try:   # 日程が変わった会社は古い公表が混ざるので、違うと出た会社だけ、その会社の履歴で確かめ直す
            kind = judge(events[cid], latest_schedule(fetch_earnings_dates(jq_code(cid), api_key)), today, limit)
        except Exception as err:  # noqa: BLE001
            failed += 1
            print(f"取得エラー: {str(err)[:40]}", file=sys.stderr)
            continue
        time.sleep(1)
        if kind:
            found[kind].append(cid)
    for kind in ORDER:
        for cid in found[kind]:
            print(f"{cid} {japan[cid]}: {kind}")
    waiting = sum(1 for cid in japan if not rows.get(jq_code(cid)) and soon(events[cid]))
    # 「確定」なのに比べられなかった会社は、違いなしと取り違えないように出す
    unseen = [cid for cid in japan if not rows.get(jq_code(cid)) and any(
        e["status"] == "confirmed" and today.isoformat() <= e["date"] <= (today + timedelta(days=14)).isoformat() for e in events[cid])]
    if unseen:
        print(f"14日以内の「確定」で、照合できなかった会社（{len(unseen)}社）: {'、'.join(unseen)}")
    print(f"日本株 {len(japan)}社を照合。予定日が公表済み {covered}社、うち違い {sum(map(len, found.values()))}社。"
          f"{days}日以内の見込みだが、まだ公表がない {waiting}社。取得エラー {failed}")
    return 0 if rows else 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", action="store_true", help="食い違う会社のコードと種類だけを出す")
    ap.add_argument("--days", type=int, default=45)
    ap.add_argument("--env-file")
    args = ap.parse_args()
    if args.codes:
        key = key_from(args.env_file)
        if not key:
            print("JQUANTS_API_KEY が見つかりません", file=sys.stderr)
            return 2
        return print_codes(key, args.days)
    api_key = os.environ.get("JQUANTS_API_KEY", "").strip()
    if not api_key:
        print("環境変数 JQUANTS_API_KEY を設定してください（スクリプトの先頭のコメント参照）", file=sys.stderr)
        return 2
    today = datetime.now(ZoneInfo("Asia/Tokyo")).date()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    by_company = defaultdict(list)
    for ev in data["events"]:
        by_company[ev["company"]].append(ev)

    lines = [f"# 決算日の照合結果（{today}・J-Quants /v2/fins/earnings-date）", "",
             "※ J-Quantsのデータを含むため公開しないこと。米国株はJ-Quantsに無いので対象外。", ""]
    totals = defaultdict(int)
    for c in data["companies"]:
        if c["market"] != "JP":
            continue
        try:
            rows = fetch_earnings_dates(jq_code(c["id"]), api_key)
        except Exception as e:  # noqa: BLE001  1社の失敗で全体を止めない
            lines += [f"## {c['name']}（{c['id']}）", f"取得エラー: {e}", ""]
            totals["取得エラー"] += 1
            continue
        res = compare(by_company[c["id"]], latest_schedule(rows), today)
        lines += [f"## {c['name']}（{c['id']}）", "", "| カレンダー | 種類 | J-Quants | 判定 |", "|---|---|---|---|"]
        for r in res:
            shown = f"{r['date']}（{r['approx']}）" if r["approx"] else r["date"]
            lines.append(f"| {shown} | {r['kind']} | {r['jq'] or '—'} | {r['result']} |")
            key = ("一致" if r["result"].startswith(("✅", "推定が的中", "一致")) else
                   "不一致" if r["result"].startswith("❌") else
                   "要確認" if r["result"].startswith(("⚠", "会社発表あり", "会社は日付")) else "その他")
            totals[key] += 1
        lines.append("")
        issues = " / ".join(r["result"] for r in res if not r["result"].startswith(("✅", "推定が的中")))
        print(f"{c['name']:12} {issues or 'すべて一致'}")
        time.sleep(1)  # レート制限に配慮

    summary = "、".join(f"{k} {v}件" for k, v in totals.items())
    lines[3:3] = [f"**集計: {summary}**", ""]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n集計: {summary}\n詳しい結果: {REPORT.relative_to(ROOT)}")
    return 1 if totals["不一致"] else 0


if __name__ == "__main__":
    sys.exit(main())
