"""会社のサイトから決算日を読めないときに、Yahoo Finance の決算予定日で補う。

Yahoo の予定には「会社が発表した日付か、Yahoo の見込みか」の印（isEarningsDateEstimate）が付いている。
見込みではない日付だけを「確定」として使う。2026-12-23 に、会社の発表で確定していた47社と比べて全部同じ日だった
（見込みの日付は1日〜数週間ずれるものが多かったので使わない）。

- 会社のページや manual_dates.json で同じ決算の確定日が分かっていれば、そちらを使う。
- 会社が「2月上旬」のように時期だけ出しているときは、その時期に入る日付だけを使う。
- Yahoo が日付を取り消したり変えたりしたら、次の更新で直る。取りに行けなかった日は前回のまま残す。
- 発表が終わった直後の日付は、「発表済み」の記録として足す（次の予想の計算に使う）。
- companies.json が "backfill": false の会社（Yahoo の日付が発表日と違う）と、"yahoo": false の会社
  （会社が「目安」としている日付を Yahoo が確定と出す）には使わない。
"""
from __future__ import annotations

import sys
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

SAME = 45          # この日数以内の予定は同じ決算とみなす
AHEAD = 100        # これより先の日付は使わない
PAST = 30          # 発表済みとして足すのは、この日数以内のもの
FIELDS = ("earningsTimestampStart", "earningsTimestamp", "isEarningsDateEstimate")


def page(symbol: str) -> str:
    return f"https://finance.yahoo.com/quote/{symbol}/"


def usable(company: dict) -> bool:
    from .results import quote_symbol
    return bool(quote_symbol(company)) and company.get("backfill") is not False and company.get("yahoo") is not False


def fetch_all(companies: list[dict], pause: float = 0.3) -> dict[str, dict]:
    """会社の id → Yahoo の予定。取れなかった会社は入れない。"""
    import yfinance as yf

    from .results import quote_symbol
    out, errors = {}, 0
    for c in companies:
        if not usable(c):
            continue
        symbol = quote_symbol(c)
        try:
            info = yf.Ticker(symbol).info
            out[c["id"]] = {"symbol": symbol, **{k: info.get(k) for k in FIELDS}}
        except Exception as e:   # 1社取れなくても続ける
            errors += 1
            print(f"  Yahoo {c['id']} ({symbol}): {str(e)[:100]}", file=sys.stderr)
            if errors >= 20 and not out:   # Yahoo が止まっているときに粘らない
                break
        time.sleep(pause)
    print(f"Yahoo の予定: {len(out)}社")
    return out


def _fits(approx: str, d: date) -> bool:
    """「2月上旬」に d が入るか（読めない書き方なら入らないとみなす）。"""
    part = "上旬" if d.day <= 10 else "中旬" if d.day <= 20 else "下旬"
    return approx == f"{d.month}月{part}"


def _confirmed(company: dict, quote: dict) -> date | None:
    """Yahoo が確定としている日付（見込みなら None）。"""
    ts = quote.get("earningsTimestampStart") or quote.get("earningsTimestamp")
    if not ts or quote.get("isEarningsDateEstimate") is not False:
        return None
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(ZoneInfo(company["tz"])).date()


def conflict(events: list[dict], company: dict, quote: dict, today: date) -> str | None:
    """サイトの確定日と、同じ決算についての Yahoo の確定日が違うとき、Yahoo の日付を返す。"""
    d = _confirmed(company, quote)
    if not d or d < today:
        return None
    near = [e for e in events if e["company"] == company["id"] and e["status"] == "confirmed"
            and abs((date.fromisoformat(e["date"]) - d).days) <= SAME]
    if not near or any(e["date"] == d.isoformat() or (e.get("approx") and _fits(e["approx"], d)) for e in near):
        return None
    return d.isoformat()


def apply(events: list[dict], company: dict, quote: dict, today: date, now: str) -> list[dict]:
    cid = company["id"]
    mine = [e for e in events if e["company"] == cid]
    # 前回 Yahoo から入れた予定はいったん外して、今日の答えで入れ直す
    events = [e for e in events if not (e["company"] == cid and e.get("via") == "yahoo" and e["status"] == "confirmed")]
    d = _confirmed(company, quote)
    if d is None:
        return events
    if not today - timedelta(days=PAST) <= d <= today + timedelta(days=AHEAD):
        return events
    near = [e for e in events if e["company"] == cid and e["status"] != "estimated"
            and abs((date.fromisoformat(e["date"]) - d).days) <= SAME]
    if any(not (e["status"] == "confirmed" and e.get("approx") and _fits(e["approx"], d)) for e in near):
        return events   # 会社の発表で分かっている（または発表済みの）決算
    label = next((e.get("label") for e in near if e.get("label")), None)
    old = next((e for e in mine if e.get("via") == "yahoo" and e["date"] == d.isoformat()), None)
    from .update import set_jst
    ev = {"company": cid, "date": d.isoformat(), "time": None, "tz": company["tz"], "label": label,
          "status": "confirmed" if d >= today else "done", "approx": None, "source": page(quote["symbol"]),
          "checked_at": now, "via": "yahoo"}
    if old and old.get("label"):
        ev["label"] = old["label"]
    set_jst(ev, company)
    return [e for e in events if e not in near] + [ev]
