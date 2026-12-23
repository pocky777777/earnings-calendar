"""過去の決算発表日が少ない会社に、Yahoo Finance の記録から過去の発表日を足す。

会社ページの「過去の決算と株価の反応」を全社でそろえるためのもの。IRページからは
次回の予定しか取れない会社が多く、過去の日付が1〜2回分しかない会社がある。

- 足すのは「発表済み（done）」の決算だけ。未来の予定には触らない。
- すでにある発表日の前後20日以内の日付は、同じ決算とみなして足さない。
- 足した行には backfill: "yahoo" を付け、出典は会社のIRページにする。

使い方（GitHub Actions の「過去の決算日を補う」から手動で動かす）:
    python -m scraper.backfill
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from scraper.results import quote_symbol
from scraper.update import set_jst

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "companies.json"
DATA = ROOT / "docs" / "data" / "earnings.json"

YEARS = 2          # さかのぼる年数
WANT = 6           # この数より少ない会社だけ足す
SAME = 20          # この日数以内は同じ決算とみなす


def fetch_dates(symbol: str) -> list[datetime]:
    import yfinance as yf
    df = yf.Ticker(symbol).get_earnings_dates(limit=16)
    if df is None or df.empty:
        return []
    return [ts.to_pydatetime() for ts in df.index]


def add_past(events: list[dict], company: dict, found: list[datetime], today: date) -> list[dict]:
    """found（Yahoo の発表日時）のうち、まだない過去の決算を events に足して返す（足した分だけ）。"""
    cid = company["id"]
    tz = ZoneInfo(company["tz"])
    since = today - timedelta(days=365 * YEARS)
    have = [date.fromisoformat(e["date"]) for e in events if e["company"] == cid and e["status"] != "estimated"]
    added = []
    for ts in sorted(found):
        d = (ts.astimezone(tz) if ts.tzinfo else ts).date()
        if not (since <= d < today):
            continue
        if any(abs((d - h).days) <= SAME for h in have):
            continue
        ev = {
            "company": cid,
            "date": d.isoformat(),
            "time": None,
            "tz": company["tz"],
            "label": None,
            "status": "done",
            "approx": None,
            "source": company["ir_url"],
            "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "jst": None,
            "backfill": "yahoo",
        }
        set_jst(ev, company)
        added.append(ev)
        have.append(d)
    return added


def run(data: dict, companies: list[dict], today: date, fetch=fetch_dates, pause: float = 1.0) -> int:
    since = today - timedelta(days=365 * YEARS)
    total = 0
    for c in companies:
        if c.get("backfill") is False:   # Yahoo の日付が発表日ではなく報告書の提出日になる会社
            continue
        symbol = quote_symbol(c)
        if not symbol:
            continue
        n = sum(1 for e in data["events"] if e["company"] == c["id"] and e["status"] == "done"
                and date.fromisoformat(e["date"]) >= since)
        if n >= WANT:
            continue
        try:
            found = fetch(symbol)
        except Exception as e:
            print(f"  {c['id']} ({symbol}): 取得に失敗 {e}", file=sys.stderr)
            continue
        added = add_past(data["events"], c, found, today)
        data["events"].extend(added)
        total += len(added)
        print(f"  {c['id']} ({symbol}): {n}件 → {len(added)}件追加 {[e['date'] for e in added]}")
        time.sleep(pause)
    data["events"].sort(key=lambda e: (e["date"], e["company"]))
    return total


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    companies = json.loads(CONFIG.read_text(encoding="utf-8"))["companies"]
    today = datetime.now(ZoneInfo("Asia/Tokyo")).date()
    total = run(data, companies, today)
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"過去の決算日を {total} 件足しました")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
