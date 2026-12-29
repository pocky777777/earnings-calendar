"""株価の目安（scraper/valuation.py）のもとになる数字を Yahoo Finance から集める。

予想（アナリストの平均）・年と四半期の業績・週ごとの株価を、計算する前の形のまま会社ごとに残す。
取れなかった会社は、前回の数字をそのまま残す。

使い方: python -m scraper.valuation_fetch --shard 1/8 --out 1.json [--only "7203 NVDA"]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scraper.results import quote_symbol

ROOT = Path(__file__).resolve().parent.parent
INFO = ("currency", "financialCurrency", "trailingEps", "epsCurrentYear", "forwardEps", "sharesOutstanding",
        "lastFiscalYearEnd", "mostRecentQuarter", "bookValue", "quoteType")
LINES = {"Diluted EPS": "eps", "Basic EPS": "beps", "Net Income Common Stockholders": "ni", "Diluted Average Shares": "sh",
         "Total Revenue": "rev", "Operating Income": "op"}


def num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else float(f"{x:.6g}")


def table(df) -> dict:
    """損益計算書を {決算日: {eps, ni, ...}} に。"""
    out: dict[str, dict] = {}
    if df is None or df.empty:
        return out
    for line, key in LINES.items():
        if line in df.index:
            for day, v in df.loc[line].items():
                if num(v) is not None:
                    out.setdefault(day.date().isoformat(), {})[key] = num(v)
    return out


def estimate(df) -> dict:
    if df is None or df.empty:
        return {}
    return {str(i): {k: num(v) for k, v in row.items() if num(v) is not None} for i, row in df.iterrows()}


def reported(t) -> dict:
    """発表日ごとの、アナリストの予想と同じ数え方の1株利益（米国の会社は、決算書の1株利益と数え方が違う）。"""
    df = t.get_earnings_dates(limit=28)
    if df is None or df.empty:
        return {}
    return {d.date().isoformat(): num(v) for d, v in df["Reported EPS"].items() if num(v) is not None}


def one(symbol: str) -> dict:
    import yfinance as yf
    t = yf.Ticker(symbol)
    info = t.info
    out = {"symbol": symbol, "info": {k: info.get(k) for k in INFO if info.get(k) is not None}}
    h = t.history(period="5y", interval="1wk", auto_adjust=False)
    if info.get("regularMarketTime") and info.get("exchangeTimezoneName"):   # 週の株価の日付は月曜なので、いまの株価の日付は別に取る
        out["day"] = datetime.fromtimestamp(info["regularMarketTime"], ZoneInfo(info["exchangeTimezoneName"])).date().isoformat()
    out["px"] = [[d.date().isoformat(), num(v)] for d, v in h["Close"].items() if num(v)]
    out["splits"] = {d.date().isoformat(): num(v) for d, v in h["Stock Splits"].items() if num(v)}
    for key, get in (("eps", lambda: estimate(t.earnings_estimate)), ("rev", lambda: estimate(t.revenue_estimate)),
                     ("trend", lambda: estimate(t.eps_trend)), ("said", lambda: reported(t)), ("year", lambda: table(t.income_stmt)), ("quarter", lambda: table(t.quarterly_income_stmt))):
        try:
            out[key] = get()
        except Exception as e:   # 予想がない会社では失敗することがある
            out[key] = {}
            out.setdefault("errors", []).append(f"{key}: {str(e)[:80]}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="1/1")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pause", type=float, default=0.5)
    a = ap.parse_args()
    companies = json.loads((ROOT / "companies.json").read_text())["companies"]
    only = set(a.only.split())
    companies = [c for c in companies if quote_symbol(c) and (not only or c["id"] in only)]
    i, n = map(int, a.shard.split("/"))
    out, bad = {}, 0
    for c in companies[i - 1::n]:
        for wait in (0, 20, 60):
            time.sleep(wait)
            try:
                out[c["id"]] = one(quote_symbol(c))
                break
            except Exception as e:
                msg = f"{c['id']}: {type(e).__name__} {str(e)[:100]}"
                if "Rate" not in type(e).__name__:
                    break
        if c["id"] not in out:
            bad += 1
            print("  取れない", msg, file=sys.stderr)
        time.sleep(a.pause)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"取れた {len(out)}社、取れない {bad}社")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
