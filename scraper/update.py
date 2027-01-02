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
import unicodedata
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from . import blocked, fetch, yahoo
from .extract import Candidate, extract_candidates, find_follow_links, html_to_lines
from .schedule import extract_schedule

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
                read = extract_schedule if src.get("style") == "calendar" else extract_candidates
                args = (today,) if src.get("style") == "calendar" else (company["lang"], today)
                found = read(html_to_lines(page), *args, date_line=src.get("date_line", "before"))
                per_page.append((url, found))
            cands, used = pick_candidates(per_page, src.get("follow"))
            if cands and src.get("next_only"):
                future = [c for c in cands if c.scheduled and c.date >= today]
                note = "次の決算日はまだ載っていません" if not future else f"次の決算日を{len(future)}件取得"
                return future, used, note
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
    - 取れなかった場合は既存の予定をそのまま残す（Yahoo の予定日も残す。過去の決算日を手で書いた会社で消えないように）"""
    cid, tz = company["id"], company["tz"]
    mine = [e for e in events if e["company"] == cid and (e["status"] != "estimated" or e.get("via") == "yahoo")]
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
        ev.pop("via", None)
        ev.pop("basis", None)
        by_date[key] = ev

    for ev in by_date.values():
        if ev["status"] == "confirmed" and date.fromisoformat(ev["date"]) < today:
            ev["status"] = "done"
        set_jst(ev, company)

    return others + sorted(by_date.values(), key=lambda e: e["date"])


QUARTER = 45   # この日数以内の予定は、同じ決算の予定とみなす


def _days(ev: dict, d: date) -> int:
    return abs((date.fromisoformat(ev["date"]) - d).days)


def pick_next(cands: list[Candidate], done: list[date], today: date) -> list[Candidate]:
    """予定表から読んだこれからの日付のうち、いつもの決算の時期に合うものだけを、1回の決算につき1つ選ぶ。
    説明会や決算期末など、決算ではない日付が混ざるページがあるため、前年同期（52週後）の前後3週間に限る。"""
    if not done:   # 過去の決算日が分からない会社は、いちばん近い日付だけを使う
        return sorted(cands, key=lambda c: c.date)[:1]
    expected = [d + timedelta(days=364 * n) for d in done for n in (1, 2)]
    expected = [d for d in expected if d >= today - timedelta(days=21)]
    step = max(done) + timedelta(days=91)
    if not any(abs((d - step).days) <= QUARTER for d in expected):
        expected.append(step)
    best: dict[date, Candidate] = {}
    for c in cands:
        near = min(expected, key=lambda d: abs((d - c.date).days))
        if abs((near - c.date).days) > 21:
            continue
        if near not in best or abs((near - c.date).days) < abs((near - best[near].date).days):
            best[near] = c
    out: list[Candidate] = []
    for c in sorted(best.values(), key=lambda c: c.date):
        if not out or (c.date - out[-1].date).days > QUARTER:
            out.append(c)
    return out


def merge_next(events: list[dict], company: dict, cands: list[Candidate], today: date, now: str) -> list[dict]:
    """"next_only" の会社: これからの予定だけを足す。人が確かめて manual_dates.json に書いた予定があれば、そちらを残す。"""
    cid = company["id"]
    done = [date.fromisoformat(e["date"]) for e in events if e["company"] == cid and e["status"] == "done"]
    for c in pick_next(cands, done, today):
        same = [e for e in events if e["company"] == cid and e["status"] == "confirmed" and _days(e, c.date) <= QUARTER]
        kept = [e for e in same if e.get("via") == "manual"]
        if kept:
            if all(e["date"] != c.date.isoformat() for e in kept):
                print(f"    [確認] {company['name']}: 手で書いた {kept[0]['date']} と会社のページの {c.date} が違います")
            continue
        old = next((e for e in same if e["date"] == c.date.isoformat()), {})
        events = [e for e in events if e not in same]
        ev = {"company": cid, "date": c.date.isoformat(), "time": c.time or old.get("time"), "tz": c.tz or company["tz"],
              "label": c.label or old.get("label"), "status": "confirmed", "approx": c.approx,
              "source": c.context, "checked_at": now}
        set_jst(ev, company)
        events.append(ev)
    return events


def close_passed(events: list[dict], company: dict, today: date) -> None:
    """日付が過ぎた確定の予定を「発表済み」にする（会社のページもYahooも読めなかった日のため）。"""
    for e in events:
        open_ = e["status"] == "confirmed" or (e["status"] == "estimated" and e.get("via") == "yahoo")
        if e["company"] == company["id"] and open_ and date.fromisoformat(e["date"]) < today:
            e["status"] = "done"
            e.pop("basis", None)


GAP = 60         # 前回の発表からこの日数以内の「次の決算」は、前年の同じころにも発表がなければ読み違いとみなす


def plausible(d: date, done: list[date]) -> bool:
    """会社のページから読んだこれからの日付が、次の決算の日付としてありえるか。
    お知らせの掲載日や説明会など、決算ではない日付を「確定」と出さないための最後の確認。"""
    past = [x for x in done if x < d]
    if not past or (d - max(past)).days > GAP:
        return True
    # 通期の決算が遅く、次の四半期がすぐ来る会社（3月下旬と5月上旬など）は、前年も同じころに発表している
    return any(abs((x + timedelta(days=364) - d).days) <= 21 for x in past if x != max(past))


QUARTERS = {"一": 1, "二": 2, "三": 3, "四": 4}


def old_label(label: str | None, d: date) -> bool:
    """「2026年3月期 第3四半期」のような行の日付を、1年あとの日付と読んでいないか。
    年の書いていない前年度の予定表を、これからの予定と取り違えるのを防ぐ。決算は期末から半年以上あとには出ない。"""
    text = unicodedata.normalize("NFKC", label or "")
    fy = re.search(r"(20\d\d)年(\d{1,2})月期", text)
    if not fy:
        return False
    q = re.search(r"第([1-4一二三四])四半期", text)
    n = (QUARTERS.get(q[1]) or int(q[1])) if q else 2 if re.search(r"中間|半期", text) else 4
    months = int(fy[1]) * 12 + int(fy[2]) - (4 - n) * 3
    return d.year * 12 + d.month - months > 8


def drop_old_year(events: list[dict], company: dict) -> list[dict]:
    """前の年度の予定表から読んだ「確定」を消す（手で書いた日付は残す）。同じページの、年度の書いていない日付も信じない。"""
    mine = [e for e in events if e["company"] == company["id"] and e["status"] == "confirmed" and not e.get("via")]
    old = [e for e in mine if old_label(e.get("label"), date.fromisoformat(e["date"]))]
    if not old:
        return events
    pages = {e.get("source") for e in old}
    print(f"    [確認] {company['name']}: 前の年度の予定表の日付なので使いません {', '.join(e['date'] for e in old)}")
    return [e for e in events if not any(e is x for x in old)
            and not (any(e is x for x in mine) and not e.get("label") and e.get("source") in pages)]


def drop_unwritten(events: list[dict], cid: str, written: list[Candidate]) -> list[dict]:
    """manual_dates.json から消した日付が、前のデータの「確定」として残らないようにする。"""
    days = {c.date.isoformat() for c in written}
    return [e for e in events if not (e["company"] == cid and e.get("via") == "manual" and e["status"] == "confirmed" and e["date"] not in days)]


def drop_misread(events: list[dict], company: dict, cands: list[Candidate], today: date) -> tuple[list[dict], list[Candidate]]:
    """ありえない日付を、新しく読んだ候補と、前に読んで残っている予定の両方から外す（手で書いた日付とYahooの日付は対象外）。"""
    cid = company["id"]
    done = [date.fromisoformat(e["date"]) for e in events if e["company"] == cid and e["status"] == "done"]
    done += [c.date for c in cands if c.date < today]
    ahead = [c for c in cands if c.date >= today and c.scheduled]
    pages = {c.context for c in ahead if old_label(c.label, c.date)}   # 前の年度の予定表
    stale = {c.date for c in ahead if old_label(c.label, c.date) or (not c.label and c.context in pages)}
    if stale:
        print(f"    [確認] {company['name']}: 前の年度の予定表の日付なので使いません {', '.join(map(str, sorted(stale)))}")
        cands = [c for c in cands if c.date not in stale]
    bad = {c.date for c in cands if c.date >= today and c.scheduled and not plausible(c.date, done)}
    for d in sorted(bad):
        print(f"    [確認] {company['name']}: {d} は前回の決算から近すぎるので使いません")
    keep = [e for e in events if not (e["company"] == cid and e["status"] == "confirmed" and not e.get("via")
                                      and not plausible(date.fromisoformat(e["date"]), done))]
    return keep, [c for c in cands if c.date not in bad]


# 取引所の休みに当たる推定日は、前の営業日にずらす。旧正月など毎年動く祝日は holidays の暦で調べる
HOLIDAY_COUNTRY = {"Asia/Tokyo": "JP", "Asia/Seoul": "KR", "Asia/Hong_Kong": "HK", "Asia/Shanghai": "CN", "Asia/Taipei": "TW"}
JP_EXCHANGE_HOLIDAYS = {(1, 2), (1, 3), (12, 31)}   # 祝日ではないが、東証が休みの日


@lru_cache(maxsize=None)
def _calendar(tz: str):
    import holidays
    if tz in HOLIDAY_COUNTRY:
        return holidays.country_holidays(HOLIDAY_COUNTRY[tz])
    if tz.startswith("America/"):
        return holidays.financial_holidays("NYSE")
    return {}   # 欧州は国ごとに違うので、土日だけを見る


def business_day_on_or_before(d: date, tz: str) -> date:
    while d.weekday() >= 5 or d in _calendar(tz) or (tz == "Asia/Tokyo" and (d.month, d.day) in JP_EXCHANGE_HOLIDAYS):
        d -= timedelta(days=1)
    return d


def estimate(events: list[dict], company: dict, today: date) -> list[dict]:
    """確定した次回予定が無い会社に、過去の実績から「推定」の日付を1つ付ける。"""
    cid = company["id"]
    events = [e for e in events if not (e["company"] == cid and e["status"] == "estimated" and e.get("via") != "yahoo")]
    confirmed = [date.fromisoformat(e["date"]) for e in events if e["company"] == cid and e["status"] == "confirmed"]
    # 会社の日付が分かったら、同じ決算の Yahoo の予想は消す
    events = [e for e in events if not (e["company"] == cid and e["status"] == "estimated" and any(_days(e, d) <= QUARTER for d in confirmed))]
    mine = [e for e in events if e["company"] == cid]
    # irregular は、事故などで例年より大きく遅れた発表の日。次の年の目安には使わない
    history = sorted(date.fromisoformat(e["date"]) for e in mine
                     if e["status"] == "done" and e["date"] not in company.get("irregular", []))
    if not history or company.get("estimate") is False:   # 上場したばかりなどで、目安を出せない会社は「未定」のままにする
        return events
    target = history[-1] + timedelta(days=91)
    # 3か月後の目安が先に過ぎても、前年同期の日がこれからなら、次の四半期へは進めない（年始に発表するハイデイ日高など）
    while target < today and not any(abs((d + timedelta(days=364) - target).days) <= 25 and d + timedelta(days=364) >= today
                                     for d in history):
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
    yahoo_days = [date.fromisoformat(e["date"]) for e in mine if e["status"] == "estimated"]
    if any(d <= target + timedelta(days=QUARTER) for d in yahoo_days):
        return events   # Yahoo の予定日のほうが、前年からの推定より近い
    # 確定があれば推定は出さない。ただし、さらに先の四半期だけが発表されているときは、手前の決算を推定で残す
    if confirmed and (min(confirmed) <= target + timedelta(days=QUARTER) or not basis.startswith("前年同期")):
        return events
    moved = business_day_on_or_before(target, company["tz"])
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
        if blocked.on(row.get("source")):
            continue   # 規約で使わないと決めた出どころ（scraper/blocked.py）
        if row.get("press"):
            continue   # 報道で確かめた日付は「確定」にしない（load_press）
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


def load_press(path: Path = MANUAL) -> dict[str, list[dict]]:
    """manual_dates.json のうち、報道の記事で確かめた日付（"press": 媒体の名前 がある行）。"""
    out: dict[str, list[dict]] = {}
    for row in json.loads(path.read_text(encoding="utf-8")).get("dates", []) if path.exists() else []:
        if row.get("press") and not blocked.on(row.get("source")):
            out.setdefault(row["company"], []).append(row)
    return out


def apply_press(events: list[dict], company: dict, rows: list[dict], today: date, now: str) -> list[dict]:
    """報道で確かめた日付を入れる。会社の発表が見つかれば必ずそちらを使い、Yahoo や前年からの予想よりは優先する。"""
    cid = company["id"]
    events = [e for e in events if not (e["company"] == cid and e.get("via") == "press" and e["status"] != "done")]
    for row in rows:
        d = date.fromisoformat(row["date"])
        near = [e for e in events if e["company"] == cid and _days(e, d) <= QUARTER]
        if any(e["status"] != "estimated" for e in near):
            continue   # 会社の発表で分かっている（または発表済みの）決算
        events = [e for e in events if e not in near]
        ev = {"company": cid, "date": row["date"], "time": row.get("time"), "tz": row.get("tz") or company["tz"],
              "label": row.get("label"), "status": "estimated" if d >= today else "done", "approx": None,
              "source": row["source"], "checked_at": now, "via": "press", "press": row["press"]}
        set_jst(ev, company)
        events.append(ev)
    return events


def run(dry_run: bool = False, today: date | None = None, offline: bool = False) -> int:
    today = today or datetime.now(JST).date()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    data = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {"events": [], "status": {}}
    events, status = data.get("events", []), data.get("status", {})

    events = [e for e in events if not blocked.on(e.get("source"))]   # 前のデータに残っている分も消す
    manual, press = load_manual(), load_press()
    failures = 0
    quotes = {} if offline else yahoo.fetch_all(config["companies"])
    for company in config["companies"]:
        cid = company["id"]
        written = manual.get(cid, [])
        events = drop_unwritten(events, cid, written)
        if written:   # 人が会社の発表で確かめて書いた日付
            events = merge(events, company, written, today, now)
            days = {c.date.isoformat() for c in written}
            for e in events:
                if e["company"] == cid and e["date"] in days:
                    e["via"] = "manual"
        if not offline:   # offline は会社の設定と手入力だけを反映する（どこにも取りに行かない）
            prev = status.get(cid, {})
            if company.get("manual"):
                # 会社のサイトが自動取得を断っている会社には取りに行かない
                st = {"ok": True, "message": "会社のサイトは自動で読めません", "last_success": prev.get("last_success")}
            else:
                try:
                    cands, used, msg = collect(company, today)
                    events, cands = drop_misread(events, company, cands, today)
                    next_only = all(src.get("next_only") for src in company["sources"])
                    events = (merge_next if next_only else merge)(events, company, cands, today, now)
                    st = {"ok": True, "message": msg, "source": used, "last_success": now}
                    print(f"[OK]   {company['name']}: {msg} " + ", ".join(
                        f"{c.date}{'' if c.scheduled else '(実績)'}" for c in cands))
                except fetch.FetchError as e:
                    failures += 1
                    st = {"ok": False, "message": str(e), "last_success": prev.get("last_success")}
                    print(f"[FAIL] {company['name']}: {e}", file=sys.stderr)
            close_passed(events, company, today)
            if cid in quotes:
                events = yahoo.apply(events, company, quotes[cid], today, now)
                st["yahoo"] = True   # Yahoo の予定も見に行けた
                other = yahoo.conflict(events, company, quotes[cid], today)
                if other:   # 会社の日付を優先するが、日程の変更や読み違いかもしれないので todo に出す
                    st["yahoo_differs"] = other
                    print(f"    [確認] {company['name']}: Yahoo の確定日 {other} と違います")
                if company.get("manual"):
                    st["last_success"] = now
            elif company.get("manual") and yahoo.usable(company):
                st["ok"] = False
                st["message"] += "。Yahoo Finance の予定も取れませんでした"
            elif company.get("manual"):
                st["ok"] = None
                st["message"] += "。会社の発表を週2回確かめています"
            status[cid] = {**st, "checked_at": now}
        events = drop_old_year(events, company)
        events = estimate(events, company, today)
        events = apply_press(events, company, press.get(cid, []), today, now)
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
