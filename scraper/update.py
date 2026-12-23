"""決算予定日を各社IRページから集めて docs/data/earnings.json を更新する。

使い方:
    python -m scraper.update            # 取得して更新
    python -m scraper.update --dry-run  # 取得結果を表示するだけ（ファイルは書かない）
    python -m scraper.update --offline  # 会社を足したとき、取りに行かずに設定だけ反映する
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import fetch
from .extract import Candidate, extract_candidates, find_follow_links, html_to_lines

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "companies.json"
DATA = ROOT / "docs" / "data" / "earnings.json"
MANUAL = ROOT / "manual_dates.json"   # 自動取得を断っている会社の日付を手で書くファイル
JST = ZoneInfo("Asia/Tokyo")


# ---------- 取得 ----------

def collect(company: dict, today: date) -> tuple[list[Candidate], str, str]:
    """sources を順に試し、(候補, 使ったURL, メッセージ) を返す。全部失敗したら FetchError。"""
    errors = []
    for src in company["sources"]:
        try:
            html = fetch.get(src["url"], render=src.get("render", False), tls_legacy=src.get("tls_legacy", False))
            pages = [(src["url"], html)]
            if src.get("follow"):
                # 一覧ページは表示が必要でも、記事ページ自体は普通のHTMLで読めることが多い
                for link in find_follow_links(html, src["follow"], src["url"]):
                    try:
                        pages.append((link, fetch.get(link, render=src.get("render_follow", False),
                                                      tls_legacy=src.get("tls_legacy", False))))
                    except fetch.FetchError as e:
                        # 記事が1本読めなくても、他の記事や一覧ページで続ける
                        print(f"    記事を読めませんでした: {e}", file=sys.stderr)
            per_page: list[tuple[str, list[Candidate]]] = []
            for url, page in pages:
                found = extract_candidates(html_to_lines(page), company["lang"], today,
                                           date_line=src.get("date_line", "before"))
                per_page.append((url, found))
            cands, used = pick_candidates(per_page, src.get("follow"))
            if cands:
                return cands, used, f"{len(cands)}件の日付を取得"
            errors.append(f"{src['url']}: 決算の日付が見つかりません")
        except fetch.FetchError as e:
            errors.append(str(e))
    raise fetch.FetchError(" / ".join(errors))


# ---------- データの合成（ネットワークなしでテストできる部分） ----------

def pick_candidates(per_page: list[tuple[str, list[Candidate]]], follow: str | None) -> tuple[list[Candidate], str]:
    """ページごとの候補から、使う候補と出典URLを選ぶ。per_page の先頭は一覧ページ。
    follow がある場合、一覧ページに並ぶ「◯◯ Sets Conference Call」などの見出しの日付は
    記事の掲載日であって決算日ではない。そこで記事ページから日付が取れたら記事の分だけを使い、
    取れなかったときだけ、見出し（follow に一致する行）を除いた一覧ページの日付を使う。"""
    list_url, list_cands = per_page[0]
    if follow:
        articles = [(u, cs) for u, cs in per_page[1:] if cs]
        if articles:
            chosen = [(u, c) for u, cs in articles for c in cs]
            used = articles[0][0]
        else:
            rx = re.compile(follow, re.I)
            chosen = [(list_url, c) for c in list_cands if not rx.search(c.context)]
            used = list_url
    else:
        chosen = [(list_url, c) for c in list_cands]
        used = list_url
    for url, c in chosen:
        c.context = url  # どのページから取れたかを出典として残す
    return [c for _, c in chosen], used



def to_jst(d: str, t: str | None, tz: str) -> str | None:
    if not t:
        return None
    local = datetime.fromisoformat(f"{d}T{t}").replace(tzinfo=ZoneInfo(tz))
    return local.astimezone(JST).strftime("%Y-%m-%dT%H:%M")


def set_jst(ev: dict, company: dict) -> None:
    """予定に日本時間（jst）を付ける。サイトは日付も時刻もすべて日本時間で表示するため。
    - 時刻が発表されていればそれを日本時間に直す
    - 海外の会社で時刻が出ていなければ、いつもの発表時刻（companies.json の usual_time）で直し、
      jst_guess を立てる（米国の引け後の決算は日本では翌朝になるので、現地の日付のままだと1日ずれる）
    - 「1月下旬」のような時期だけの予定と、日本の会社で時刻が無いものは jst なし（日付はそのまま日本の日付）"""
    ev.pop("jst_guess", None)
    ev["jst"] = to_jst(ev["date"], ev.get("time"), ev.get("tz") or company["tz"])
    if ev["jst"] or ev.get("approx") or not company.get("usual_time"):
        return
    ev["jst"] = to_jst(ev["date"], company["usual_time"], company["tz"])
    ev["jst_guess"] = True


def merge(events: list[dict], company: dict, cands: list[Candidate], today: date, now: str) -> list[dict]:
    """1社分の取得結果を既存のイベントに混ぜる。
    - 過去の日付は「実績(done)」として履歴に残す（消さない）
    - 未来の予定が新しく取れたら、その会社の未来の予定はそれで置き換える（日程変更に対応）
    - 取れなかった場合は既存の予定をそのまま残す"""
    cid, tz = company["id"], company["tz"]
    mine = [e for e in events if e["company"] == cid and e["status"] != "estimated"]
    others = [e for e in events if e["company"] != cid]
    by_date = {e["date"]: e for e in mine}

    future_new = {c.date.isoformat(): c for c in cands if c.date >= today and c.scheduled}
    if future_new:
        by_date = {k: v for k, v in by_date.items() if date.fromisoformat(k) < today or k in future_new}

    for c in cands:
        key = c.date.isoformat()
        if c.date >= today and not c.scheduled:
            continue
        ev = by_date.get(key, {"company": cid, "date": key})
        ev.update({
            "time": c.time or ev.get("time"),
            # 時刻に「PT」「ET」などが添えてあればそれを使う（会社の所在地と違うことがある）
            "tz": c.tz or ev.get("tz") or tz,
            "label": c.label or ev.get("label"),
            "status": "confirmed" if c.date >= today else "done",
            "approx": c.approx,
            "source": c.context or ev.get("source"),
            "checked_at": now,
        })
        by_date[key] = ev

    for ev in by_date.values():
        if ev["status"] == "confirmed" and date.fromisoformat(ev["date"]) < today:
            ev["status"] = "done"
        set_jst(ev, company)

    return others + sorted(by_date.values(), key=lambda e: e["date"])


# 日付が毎年同じ日本の祝日（推定日がここに当たったら前の営業日にずらす）
JP_FIXED_HOLIDAYS = {(1, 1), (1, 2), (1, 3), (2, 11), (2, 23), (4, 29), (5, 3), (5, 4), (5, 5),
                     (8, 11), (11, 3), (11, 23), (12, 31)}


def business_day_on_or_before(d: date, market: str) -> date:
    while d.weekday() >= 5 or (market == "JP" and (d.month, d.day) in JP_FIXED_HOLIDAYS):
        d -= timedelta(days=1)
    return d


def estimate(events: list[dict], company: dict, today: date) -> list[dict]:
    """確定した次回予定が無い会社に、過去の実績から「推定」の日付を1つ付ける。"""
    cid = company["id"]
    events = [e for e in events if not (e["company"] == cid and e["status"] == "estimated")]
    mine = [e for e in events if e["company"] == cid]
    if any(e["status"] == "confirmed" for e in mine):
        return events
    history = sorted(date.fromisoformat(e["date"]) for e in mine if e["status"] == "done")
    if not history or company.get("estimate") is False:   # 上場したばかりなどで、目安を出せない会社は「未定」のままにする
        return events
    target = history[-1] + timedelta(days=91)
    while target < today:
        target += timedelta(days=91)
    basis = "前回の決算から約3か月ごとと推定"
    for d in history:
        same_q = d + timedelta(days=364)  # 52週後＝前年と同じ曜日
        if abs((same_q - target).days) <= 25 and same_q >= today:
            target, basis = same_q, f"前年同期（{d.isoformat()}）と同じ時期と推定"
    if basis.startswith("前回"):
        # 通期の決算だけ遅く出す会社（中国の会社に多い）は、3か月後ではなく前年の通期決算と同じころになる
        late = [d for d in history if 25 < (d + timedelta(days=364) - target).days <= company.get("late_days", 60)]
        if late:
            target, basis = late[-1] + timedelta(days=364), f"前年同期（{late[-1].isoformat()}）と同じ時期と推定"
    moved = business_day_on_or_before(target, company.get("market", "JP"))
    if moved != target and moved >= today:
        target, basis = moved, basis + "（休日を避けて前の営業日に）"
    ev = {
        "company": cid, "date": target.isoformat(), "time": None, "tz": company["tz"], "jst": None,
        "label": None, "status": "estimated", "basis": basis, "source": company["ir_url"],
        "checked_at": None,
    }
    set_jst(ev, company)
    events.append(ev)
    return events


# ---------- メイン ----------

def load_manual(path: Path = MANUAL) -> dict[str, list[Candidate]]:
    """manual_dates.json を読んで、会社ごとの候補にする。
    会社が発表した日付を、出典（プレスリリースなど）のURLと一緒に人が書き足すファイル。"""
    if not path.exists():
        return {}
    out: dict[str, list[Candidate]] = {}
    for row in json.loads(path.read_text(encoding="utf-8")).get("dates", []):
        out.setdefault(row["company"], []).append(Candidate(
            date=date.fromisoformat(row["date"]),
            time=row.get("time"),
            tz=row.get("tz"),
            label=row.get("label"),
            approx=row.get("approx"),
            context=row.get("source", ""),
            primary=True,
        ))
    return out


def run(dry_run: bool = False, today: date | None = None, offline: bool = False) -> int:
    today = today or datetime.now(JST).date()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    data = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {"events": [], "status": {}}
    events, status = data.get("events", []), data.get("status", {})

    manual = load_manual()
    failures = 0
    for company in config["companies"]:
        cid = company["id"]
        if company.get("manual"):
            # 自動取得を断っている会社には取りに行かない。手で書いた日付だけを使う
            cands = manual.get(cid, [])
            if cands:
                events = merge(events, company, cands, today, now)
            status[cid] = {"ok": True, "manual": True, "checked_at": now,
                           "message": f"手入力（manual_dates.json）{len(cands)}件",
                           "last_success": status.get(cid, {}).get("last_success")}
            print(f"[手入力] {company['name']}: {len(cands)}件")
            events = estimate(events, company, today)
            continue
        if offline:   # 会社の設定だけを反映する（どこにも取りに行かない）
            events = estimate(events, company, today)
            continue
        try:
            cands, used, msg = collect(company, today)
            events = merge(events, company, cands, today, now)
            status[cid] = {"ok": True, "message": msg, "source": used, "checked_at": now,
                           "last_success": now}
            print(f"[OK]   {company['name']}: " + ", ".join(
                f"{c.date}{'' if c.scheduled else '(実績)'}" for c in cands))
        except fetch.FetchError as e:
            failures += 1
            prev = status.get(cid, {})
            status[cid] = {"ok": False, "message": str(e), "checked_at": now,
                           "last_success": prev.get("last_success")}
            print(f"[FAIL] {company['name']}: {e}", file=sys.stderr)
        events = estimate(events, company, today)
    fetch.close()

    # 設定から外した会社のデータは残さない
    ids = {c["id"] for c in config["companies"]}
    events = [e for e in events if e["company"] in ids]
    # 取得に失敗した会社の前回の予定や、昔の書式の予定にも、日本時間を付け直す
    by_id = {c["id"]: c for c in config["companies"]}
    for ev in events:
        set_jst(ev, by_id[ev["company"]])
    status = {k: v for k, v in status.items() if k in ids}

    out = {
        "generated_at": data.get("generated_at", now) if offline else now,
        "categories": config.get("categories", []),
        "industries": config.get("industries", []),
        "companies": [{k: v for k, v in c.items() if k not in ("sources", "lang", "manual_reason")}
                      for c in config["companies"]],
        "events": sorted(events, key=lambda e: (e["date"], e["company"])),
        "status": status,
    }
    if dry_run:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"更新しました: {DATA.relative_to(ROOT)}（失敗 {failures} 社）")
    # 全社失敗のときだけ異常終了にする（1社の失敗でサイト更新を止めない）
    return 1 if failures == len(config["companies"]) else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--offline", action="store_true", help="IRページに取りに行かず、companies.json と manual_dates.json の変更だけを反映する")
    args = ap.parse_args()
    sys.exit(run(args.dry_run, offline=args.offline))
