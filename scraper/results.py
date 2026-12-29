"""発表済みの決算について「市場予想を上回ったか」と「株価がどう動いたか」を集める。

カレンダーで好決算かどうかをひと目で分かるようにするためのデータで、docs/data/results.json に書く。

- 市場予想との比較: 1株利益（EPS）の実績が市場予想を上回ったか。上回れば「好決算」とする。
  予想が取れない決算は判定しない（株価の動きで代わりに決めることはしない）。
- 株価の動き: 発表の直前の終値から、発表を織り込んだ最初の終値までの値動き（%）。
    ・取引時間の前に発表 → 前日の終値 → 当日の終値
    ・取引時間の後に発表（時刻が分からないときもこちら）→ 当日の終値 → 翌営業日の終値
    ・取引時間中に発表 → 前日の終値 → 翌営業日の終値（発表後の動きを1日分すべて含めるため）
  数字だけを事実として残し、良し悪しは付けない。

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

from scraper.splits import adjust

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "companies.json"
DATA = ROOT / "docs" / "data" / "earnings.json"
OUT = ROOT / "docs" / "data" / "results.json"

LOOKBACK_DAYS = 730   # これより古い決算は取り直さない
EPS_RETRY_DAYS = 14   # 予想との比較は発表から遅れて載ることがあるので、この日数のあいだは取り直す

# 取引所ごとの時刻帯と取引時間（現地）。Yahoo の銘柄コードの末尾で見分ける。
EXCHANGES = {
    ".T": ("Asia/Tokyo", "09:00", "15:30"),
    ".HK": ("Asia/Hong_Kong", "09:30", "16:00"),
    ".TW": ("Asia/Taipei", "09:00", "13:30"),
    ".KS": ("Asia/Seoul", "09:00", "15:30"),
    ".AS": ("Europe/Amsterdam", "09:00", "17:30"),
    ".DE": ("Europe/Berlin", "09:00", "17:30"),
    ".PA": ("Europe/Paris", "09:00", "17:30"),
    ".KQ": ("Asia/Seoul", "09:00", "15:30"),
    ".SS": ("Asia/Shanghai", "09:30", "15:00"),
    ".SZ": ("Asia/Shanghai", "09:30", "15:00"),
    ".SW": ("Europe/Zurich", "09:00", "17:30"),
    ".OL": ("Europe/Oslo", "09:00", "16:20"),
    ".WA": ("Europe/Warsaw", "09:00", "17:00"),
    ".ST": ("Europe/Stockholm", "09:00", "17:30"),
    ".L": ("Europe/London", "08:00", "16:30"),
    ".MI": ("Europe/Rome", "09:00", "17:30"),
    ".TO": ("America/Toronto", "09:30", "16:00"),
    ".MC": ("Europe/Madrid", "09:00", "17:30"),
    ".CO": ("Europe/Copenhagen", "09:00", "17:00"),
    ".HE": ("Europe/Helsinki", "10:00", "18:30"),
    ".AX": ("Australia/Sydney", "10:00", "16:00"),
    ".BR": ("Europe/Brussels", "09:00", "17:30"),
    ".SI": ("Asia/Singapore", "09:00", "17:00"),
    ".F": ("Asia/Tokyo", "09:00", "15:30"),   # 福岡証券取引所（Yahoo ではフランクフルトも .F。ドイツの会社は .DE を使う）
    ".VI": ("Europe/Vienna", "09:00", "17:30"),
    ".NS": ("Asia/Kolkata", "09:15", "15:30"),
    ".IS": ("Europe/Istanbul", "10:00", "18:00"),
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


def settled(react: date, symbol: str, now: datetime) -> bool:
    """反応を見る日の取引が終わっているか（取引中の値を使わないため）。"""
    tz, _, cl = exchange_of(symbol)
    local = now.astimezone(tz)
    return react < local.date() or (react == local.date() and local.time() >= (datetime.combine(react, cl) + timedelta(minutes=30)).time())


def compute(ev: dict, company: dict, symbol: str, closes: dict[date, float], eps: list[dict] | None, now: datetime) -> dict | None:
    """株価の動き（change）と予想との比較（eps）。どちらもまだなら None。
    eps が None（取得に失敗）なら "eps" を書かず、次回また取りに行く。空のリストなら "eps": None（予想なし）。"""
    days = sorted(closes)
    when = announced_at(ev, company)
    out = {"company": ev["company"], "date": ev["date"], "symbol": symbol}
    pair = reaction_days(when, symbol, days)
    if pair and settled(pair[1], symbol, now):
        base, react = pair
        out |= {"base_date": base.isoformat(), "react_date": react.isoformat(),
                "change": round(closes[react] / closes[base] - 1, 4)}
    if eps is None:
        return out if "change" in out else None
    # 市場予想との比較（いちばん近い記録を使う。Yahoo の発表日は数日ずれることがあり、次の四半期とは約90日離れているので10日まで許す）
    d = when.date() if isinstance(when, datetime) else when
    gap = lambda e: min(abs((e["date"] - date.fromisoformat(ev["date"])).days), abs((e["date"] - d).days))
    near = min((e for e in eps if gap(e) <= 10), key=gap, default=None)
    out["eps"] = None
    if near:
        a, f = near["actual"], near["estimate"]
        out |= {"eps": "beat" if a > f else "miss" if a < f else "inline", "eps_actual": a, "eps_estimate": f}
    return out if "change" in out or out["eps"] else None


# ---------- Yahoo Finance から取る ----------
def fetch_closes(symbol: str) -> dict[date, float]:
    import yfinance as yf
    df = yf.Ticker(symbol).history(period="3y", interval="1d", auto_adjust=True)
    if df is None or df.empty:
        return {}
    px = [(str(ts.date()), float(v)) for ts, v in df["Close"].dropna().items()]
    if symbol.endswith((".T", ".F")) and px:   # 株式分割がまだ反映されていない過去の株価をそろえる
        px = adjust(px, {}, {}, (date.today() - timedelta(days=400)).isoformat())[0]
    return {date.fromisoformat(d): v for d, v in px}


def fetch_eps(symbol: str) -> list[dict] | None:
    import math
    import yfinance as yf
    try:
        df = yf.Ticker(symbol).get_earnings_dates(limit=16)
    except Exception as e:  # 予想は取れなくても株価の動きだけ残す。次回また取りに行く
        print(f"  {symbol}: 予想の取得に失敗 {e}", file=sys.stderr)
        return None
    if df is None or df.empty:
        return []
    out = []
    for ts, row in df.iterrows():
        a, f = row.get("Reported EPS"), row.get("EPS Estimate")
        if a is None or f is None or math.isnan(a) or math.isnan(f):
            continue
        out.append({"date": ts.date(), "actual": round(float(a), 2), "estimate": round(float(f), 2)})
    return out


def run(data: dict, companies: list[dict], previous: dict, now: datetime,
        fetch_closes=fetch_closes, fetch_eps=fetch_eps, pause: float = 1.0) -> dict:
    by_id = {c["id"]: c for c in companies}
    # verdict（株価で決めた好感・失望）は 2026-12-22 にやめたので、古いデータからも消す
    results = {k: {x: y for x, y in v.items() if x not in ("verdict", "eps_surprise")} for k, v in previous.get("results", {}).items()}

    def finished(key: str, day: str) -> bool:
        """もう取りに行かなくてよいか。"""
        r = results.get(key)
        if not r or "change" not in r or "eps" not in r:
            return False
        if r["eps"]:
            return "eps_actual" in r
        return now.date() - date.fromisoformat(day) > timedelta(days=EPS_RETRY_DAYS)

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
        # 一度出た結果は変わらないので、まだ結果のそろっていない決算がある会社だけ取りに行く
        if all(finished(f"{cid}|{e['date']}", e["date"]) for e in evs):
            continue
        try:
            closes = fetch_closes(symbol)
        except Exception as e:
            print(f"  {cid} ({symbol}): 株価の取得に失敗 {e}", file=sys.stderr)
            continue
        if not closes:
            print(f"  {cid} ({symbol}): 株価がありません", file=sys.stderr)
            continue
        eps = fetch_eps(symbol)
        n = 0
        for ev in evs:
            key = f"{cid}|{ev['date']}"
            if finished(key, ev["date"]):
                continue
            r = compute(ev, c, symbol, closes, eps, now)
            if r:
                results[key] = results.get(key, {}) | r
                n += 1
        print(f"  {cid} ({symbol}): {n}件更新")
        time.sleep(pause)

    # 発表済みの一覧から消えた決算（日付の訂正など）は消す
    results = {k: v for k, v in sorted(results.items()) if k in done_keys}
    return {
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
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
