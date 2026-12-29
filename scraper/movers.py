"""いま動いている業種を選ぶ。結果は docs/data/movers.json に書き、画面では docs/movers.js が読む。

業種ごとに、載せている会社の真ん中の値（中央値）を2つ出す。1社だけの急騰・急落に引っ張られないため。
- 市場平均との差: 直近5営業日の値動き − 同じ期間のその国の株価指数の値動き
- 売買代金: 直近5営業日の1日平均 ÷ その前の20営業日の真ん中の日（ふだんの何倍か）。
  ふだんを平均にすると、決算などで1日だけ膨らんだ日に引っ張られて、ほとんどの週が1倍を割ってしまう。

市場平均との差がはっきりしている業種を、「差 × 売買代金の増え方」の大きい順に最大3つ選ぶ（pick）。
そのうち売買代金がふだんより増えている業種には money を付け、画面で強調する。
差の小さい業種しかなければ、無理に選ばない。値動きの事実だけを出し、良し悪しや売り買いの判断は書かない。

株価は Yahoo Finance から yfinance で取る。半分以上の会社が取れなかったときは前回の結果を残す。

使い方:
    python -m scraper.movers
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from statistics import median

from scraper.results import CONFIG, ROOT, quote_symbol, settled
from scraper.splits import adjust

OUT = ROOT / "docs" / "data" / "movers.json"

DAYS = 5            # 直近の営業日の数
USUAL = 20          # 「ふだん」とみなす、その前の営業日の数
STALE_DAYS = 10     # 最後の取引がこれより古い会社（売買停止など）は使わない
MIN_SHARE = 0.5     # 業種の会社のうち、これより少ない割合しか取れなければその業種は出さない
TOP = 3
MIN_TURNOVER = 1.2  # 売買代金がふだんの何倍からを「増えている」とみなすか
STOCKS = 5          # 1日で大きく動いた会社を、上げ下げそれぞれ何社まで残すか（注目銘柄のページで使う）
MIN_DAY = 0.03      # 1日の値動きがこれより小さい会社は「大きく動いた」とみなさない
MIN_DIFF = 0.01     # 市場平均との差がこれより小さい業種は「動いている」とみなさない

# 市場平均として比べる相手。Yahoo の銘柄コードの末尾で見分け、ここにない欧州の取引所は STOXX 600 と比べる
EUROPE = "^STOXX"
BENCHMARKS = {
    "": "SPY",         # S&P500 に連動するETF
    ".T": "1306.T",    # TOPIX に連動するETF（指数そのものは Yahoo にない）
    ".F": "1306.T",    # 福岡証券取引所
    ".HK": "^HSI",
    ".TW": "^TWII",
    ".KS": "^KS11",
    ".KQ": "^KQ11",
    ".SS": "000001.SS",
    ".SZ": "399001.SZ",
    ".TO": "^GSPTSE",
}

Bars = dict[date, tuple[float, float]]   # 日付 → (終値, 売買代金)


def suffix_of(symbol: str) -> str:
    return symbol[symbol.rfind("."):] if "." in symbol else ""


def benchmark_of(symbol: str) -> str:
    return BENCHMARKS.get(suffix_of(symbol), EUROPE)


def change(bars: Bars, start: date, end: date) -> float | None:
    """start から end までの値動き。その日に取引がなければ、直前の終値を使う。"""
    a = max((d for d in bars if d <= start), default=None)
    b = max((d for d in bars if d <= end), default=None)
    return bars[b][0] / bars[a][0] - 1 if a and b else None


def measure(symbol: str, bars: Bars, bench: Bars, now: datetime) -> dict | None:
    """1社の、市場平均との差と売買代金の増え方。日数が足りない・古いときは None。"""
    days = [d for d in sorted(bars) if settled(d, symbol, now)]   # 取引中の日は使わない
    if len(days) < DAYS + USUAL or now.date() - days[-1] > timedelta(days=STALE_DAYS):
        return None
    start, end = days[-DAYS - 1], days[-1]
    ret, market = change(bars, start, end), change(bench, start, end)
    usual = median(bars[d][1] for d in days[-DAYS - USUAL:-DAYS])
    if market is None or not usual:
        return None
    return {"ret": ret, "diff": ret - market, "turnover": sum(bars[d][1] for d in days[-DAYS:]) / DAYS / usual, "end": end,
            "day": change(bars, days[-2], end)}


def members(companies: list[dict], industry: str) -> list[dict]:
    return [c for c in companies if c.get("industry", "chip") == industry or industry in c.get("also", {})]


def summarize(industries: list[dict], companies: list[dict], measured: dict[str, dict]) -> list[dict]:
    """業種ごとの中央値。measured は会社の id → measure() の結果。"""
    out = []
    for ind in industries:
        cos = [c for c in members(companies, ind["id"]) if quote_symbol(c)]
        ms = [measured[c["id"]] for c in cos if c["id"] in measured]
        if not ms or len(ms) < len(cos) * MIN_SHARE:
            continue
        row = {k: round(median(m[k] for m in ms), 4) for k in ("ret", "diff", "turnover")}
        out.append({"id": ind["id"], "name": ind["name"], "companies": len(ms), **row, "money": row["turnover"] >= MIN_TURNOVER})
    return out


def pick(rows: list[dict]) -> list[str]:
    """いま動いている業種の id（動きの大きい順）。並びは「市場平均との差 × 売買代金の増え方」。"""
    hot = [r for r in rows if abs(r["diff"]) >= MIN_DIFF]
    return [r["id"] for r in sorted(hot, key=lambda r: -abs(r["diff"]) * r["turnover"])[:TOP]]


def big_moves(measured: dict[str, dict], now: datetime) -> dict[str, list[dict]]:
    """最後の取引日に大きく動いた会社。休場などで何日も前の値動きになる会社は使わない。"""
    rows = [{"id": i, "change": round(m["day"], 4), "day": m["end"].isoformat()} for i, m in measured.items()
            if abs(m["day"]) >= MIN_DAY and now.date() - m["end"] <= timedelta(days=4)]
    return {"up": sorted((r for r in rows if r["change"] > 0), key=lambda r: -r["change"])[:STOCKS],
            "down": sorted((r for r in rows if r["change"] < 0), key=lambda r: r["change"])[:STOCKS]}


def run(config: dict, bars: dict[str, Bars], now: datetime) -> dict | None:
    """movers.json の中身。半分以上の会社が取れなかったら None。"""
    companies = [c for c in config["companies"] if quote_symbol(c)]
    measured = {}
    for c in companies:
        s = quote_symbol(c)
        m = measure(s, bars.get(s, {}), bars.get(benchmark_of(s), {}), now)
        if m:
            measured[c["id"]] = m
    if len(measured) < len(companies) * MIN_SHARE:
        return None
    rows = summarize(config["industries"], companies, measured)
    last = {k: max((measured[c["id"]]["end"] for c in companies if c["id"] in measured and suffix_of(quote_symbol(c)) == suf), default=None)
            for k, suf in (("jp", ".T"), ("us", ""))}
    return {
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_day": {k: d.isoformat() for k, d in last.items() if d},   # どの日の終値まで入っているか
        "top": pick(rows),
        "industries": rows,
        "stocks": big_moves(measured, now),
    }


def after_split(rows: Bars) -> Bars:
    """Yahoo の過去の株価に株式分割がまだ反映されていない日本の会社を、分割後の株価にそろえる。売買代金は変わらない。"""
    px = [(d.isoformat(), v) for d, (v, _) in sorted(rows.items())]
    fixed, _, new = adjust(px, {}, {}, px[0][0])
    return {date.fromisoformat(d): (v, rows[date.fromisoformat(d)][1]) for d, v in fixed} if new else rows


def fetch_bars(symbols: list[str], period: str = "3mo", adjust: bool = True) -> dict[str, Bars]:
    import yfinance as yf
    out: dict[str, Bars] = {}
    for i in range(0, len(symbols), 100):
        part = symbols[i:i + 100]
        df = yf.download(part, period=period, interval="1d", auto_adjust=adjust, group_by="ticker", threads=4, progress=False)
        for s in part:
            if s not in df.columns.get_level_values(0):
                continue
            rows = {ts.date(): (float(c), float(c) * float(v)) for ts, c, v in zip(df.index, df[s]["Close"], df[s]["Volume"])
                    if not math.isnan(c) and not math.isnan(v)}
            if rows:
                out[s] = after_split(rows) if suffix_of(s) in (".T", ".F") else rows
    return out


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    symbols = {s for c in config["companies"] if (s := quote_symbol(c))}
    bars = fetch_bars(sorted(symbols | {benchmark_of(s) for s in symbols}))
    out = run(config, bars, datetime.now(timezone.utc))
    if not out:
        print("株価が半分も取れなかったので、前回の結果を残します", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    try:   # 会社ごとの注目度。同じ株価を使うので続けて付ける
        from scraper import attention
        attention.write(config["companies"], bars, datetime.now(timezone.utc))
    except Exception as e:   # 失敗しても業種の動きは出す（注目度は前回のまま）
        print(f"注目度を付けられませんでした: {e!r}", file=sys.stderr)
    for r in out["industries"]:
        mark = f"{out['top'].index(r['id']) + 1}位" if r["id"] in out["top"] else "  "
        print(f"  {mark} {r['name']}: 市場平均との差 {r['diff']:+.1%}、値動き {r['ret']:+.1%}、売買代金 {r['turnover']:.2f}倍（{r['companies']}社）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
