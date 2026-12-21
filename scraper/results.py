"""発表済みの決算について「株価がどう反応したか」と「市場予想を上回ったか」を集める。

カレンダーで好決算かどうかをひと目で分かるようにするためのデータで、docs/data/results.json に書く。

- 株価の反応: 発表の直前の終値から、発表を織り込んだ最初の終値までの値動き（%）。
    ・取引時間の前に発表 → 前日の終値 → 当日の終値
    ・取引時間の後に発表（時刻が分からないときもこちら）→ 当日の終値 → 翌営業日の終値
    ・取引時間中に発表 → 前日の終値 → 翌営業日の終値（発表後の動きを1日分すべて含めるため）
  +3%以上を「好感」、-3%以下を「失望」、その間を「反応小」とする。
- 市場予想との比較: 1株利益（EPS）の実績が市場予想を上回ったか（取れる会社だけ。主に米国株）。

株価と予想は Yahoo Finance から yfinance で取る。取れなかった会社は前回の結果をそのまま残す。

使い方:
    python -m scraper.results
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "companies.json"
DATA = ROOT / "docs" / "data" / "earnings.json"
OUT = ROOT / "docs" / "data" / "results.json"

GOOD = 0.03    # +3%以上で「好感」
BAD = -0.03    # -3%以下で「失望」
LOOKBACK_DAYS = 730   # これより古い決算は取り直さない

# 取引所ごとの時刻帯と取引時間（現地）。Yahoo の銘柄コードの末尾で見分ける。
EXCHANGES = {
    ".T": ("Asia/Tokyo", "09:00", "15:30"),
    ".HK": ("Asia/Hong_Kong", "09:30", "16:00"),
    ".TW": ("Asia/Taipei", "09:00", "13:30"),
    ".KS": ("Asia/Seoul", "09:00", "15:30"),
    ".AS": ("Europe/Amsterdam", "09:00", "17:30"),
    ".DE": ("Europe/Berlin", "09:00", "17:30"),
    ".PA": ("Europe/Paris", "09:00", "17:30"),
    "": ("America/New_York", "09:30", "16:00"),
}


def quote_symbol(c: dict) -> str | None:
    """Yahoo Finance の銘柄コード。companies.json の quote があればそれ（null なら株価を取らない）。"""
    if "quote" in c:
        return c["quote"]
    if c["market"] == "JP":
        return f"{c['id']}.T"
    return c["id"]


def exchange_of(symbol: str) -> tuple[ZoneInfo, dtime, dtime]:
    suffix = symbol[symbol.rfind("."):] if "." in symbol else ""
    tz, op, cl = EXCHANGES.get(suffix, EXCHANGES[""])
    return ZoneInfo(tz), dtime.fromisoformat(op), dtime.fromisoformat(cl)


def announced_at(ev: dict, company: dict) -> datetime | date:
    """発表の日時（時刻が分からなければ日付だけ）。"""
    if ev.get("jst"):
        return datetime.fromisoformat(ev["jst"]).replace(tzinfo=ZoneInfo("Asia/Tokyo"))
    if ev.get("time"):
        tz = ZoneInfo(ev.get("tz") or company["tz"])
        return datetime.fromisoformat(f"{ev['date']}T{ev['time']}").replace(tzinfo=tz)
    return date.fromisoformat(ev["date"])


def reaction_days(when: datetime | date, symbol: str, days: list[date]) -> tuple[date, date] | None:
    """(基準の日, 反応を見る日)。days は取引のあった日（古い順）。"""
    tz, op, cl = exchange_of(symbol)
    if isinstance(when, datetime):
        local = when.astimezone(tz)
        d, t = local.date(), local.time()
        phase = "before" if t < op else "after" if t >= cl else "during"
    else:
        d, phase = when, "after"
    if phase == "before":
        react = next((x for x in days if x >= d), None)
        base = max((x for x in days if react and x < react), default=None)
    elif phase == "after":
        react = next((x for x in days if x > d), None)
        base = max((x for x in days if x <= d), default=None)
    else:
        react = next((x for x in days if x > d), None)
        base = max((x for x in days if x < d), default=None)
    if not react or not base:
        return None
    return base, react


def verdict(change: float) -> str:
    return "good" if change >= GOOD else "bad" if change <= BAD else "flat"


def settled(react: date, symbol: str, now: datetime) -> bool:
    """反応を見る日の取引が終わっているか（取引中の値を使わないため）。"""
    tz, _, cl = exchange_of(symbol)
    local = now.astimezone(tz)
    return react < local.date() or (react == local.date() and local.time() >= (datetime.combine(react, cl) + timedelta(minutes=30)).time())


def compute(ev: dict, company: dict, symbol: str, closes: dict[date, float], eps: list[dict], now: datetime) -> dict | None:
    days = sorted(closes)
    when = announced_at(ev, company)
    pair = reaction_days(when, symbol, days)
    if not pair:
        return None
    base, react = pair
    if not settled(react, symbol, now):
        return None
    change = closes[react] / closes[base] - 1
    out = {
        "company": ev["company"],
        "date": ev["date"],
        "symbol": symbol,
        "base_date": base.isoformat(),
        "react_date": react.isoformat(),
        "change": round(change, 4),
        "verdict": verdict(change),
    }
    # 市場予想との比較（発表日の前後3日以内の記録を使う）
    d = when.date() if isinstance(when, datetime) else when
    near = [e for e in eps if abs((e["date"] - date.fromisoformat(ev["date"])).days) <= 3 or abs((e["date"] - d).days) <= 3]
    if near and near[0].get("surprise") is not None:
        s = near[0]["surprise"]
        out["eps_surprise"] = round(s, 1)
        out["eps"] = "beat" if s > 0 else "miss" if s < 0 else "inline"
    return out


# ---------- Yahoo Finance から取る ----------
def fetch_closes(symbol: str) -> dict[date, float]:
    import yfinance as yf
    df = yf.Ticker(symbol).history(period="3y", interval="1d", auto_adjust=True)
    if df is None or df.empty:
        return {}
    return {ts.date(): float(v) for ts, v in df["Close"].dropna().items()}


def fetch_eps(symbol: str) -> list[dict]:
    import math
    import yfinance as yf
    try:
        df = yf.Ticker(symbol).get_earnings_dates(limit=16)
    except Exception as e:  # 予想は取れなくても株価の反応だけで出す
        print(f"  {symbol}: 予想の取得に失敗 {e}", file=sys.stderr)
        return []
    if df is None or df.empty:
        return []
    out = []
    for ts, row in df.iterrows():
        s = row.get("Surprise(%)")
        if s is None or (isinstance(s, float) and math.isnan(s)):
            continue
        out.append({"date": ts.date(), "surprise": float(s)})
    return out


def run(data: dict, companies: list[dict], previous: dict, now: datetime,
        fetch_closes=fetch_closes, fetch_eps=fetch_eps, pause: float = 1.0) -> dict:
    by_id = {c["id"]: c for c in companies}
    results = dict(previous.get("results", {}))
    since = now.date() - timedelta(days=LOOKBACK_DAYS)
    todo: dict[str, list[dict]] = {}
    for ev in data["events"]:
        if ev["status"] != "done" or ev["company"] not in by_id or date.fromisoformat(ev["date"]) < since:
            continue
        todo.setdefault(ev["company"], []).append(ev)
    done_keys = {f"{e['company']}|{e['date']}" for e in data["events"] if e["status"] == "done"}

    for cid, evs in todo.items():
        c = by_id[cid]
        symbol = quote_symbol(c)
        if not symbol:
            continue
        # 一度出た結果は変わらないので、まだ結果のない決算がある会社だけ取りに行く
        if all(f"{cid}|{e['date']}" in results for e in evs):
            continue
        try:
            closes = fetch_closes(symbol)
        except Exception as e:
            print(f"  {cid} ({symbol}): 株価の取得に失敗 {e}", file=sys.stderr)
            continue
        if not closes:
            print(f"  {cid} ({symbol}): 株価がありません", file=sys.stderr)
            continue
        eps = fetch_eps(symbol) if c["market"] != "JP" else []
        n = 0
        for ev in evs:
            key = f"{cid}|{ev['date']}"
            if key in results:
                continue
            r = compute(ev, c, symbol, closes, eps, now)
            if r:
                results[key] = r
                n += 1
        print(f"  {cid} ({symbol}): {n}件追加")
        time.sleep(pause)

    # 発表済みの一覧から消えた決算（日付の訂正など）は消す
    results = {k: v for k, v in sorted(results.items()) if k in done_keys}
    return {
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "thresholds": {"good": GOOD, "bad": BAD},
        "results": results,
    }


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    companies = json.loads(CONFIG.read_text(encoding="utf-8"))["companies"]
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    out = run(data, companies, previous, datetime.now(timezone.utc))
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"決算の結果を書き出しました: {len(out['results'])}件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
