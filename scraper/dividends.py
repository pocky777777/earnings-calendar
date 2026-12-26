"""権利落ち日カレンダー（docs/dividend.html）。いつまでに買えば配当の権利が付くかと、過去の権利落ち日前後の値動き。

- 配当の額: docs/data/dividends.json に、会社の発表で確かめたものだけを手で書く（README「権利落ち日カレンダー」）。
- 過去の記録: docs/data/dividend_stats.json。過去の配当と株価（Yahoo Finance）から自動で計算する。手で直さない。
- 権利付き最終日は、基準日と東京市場の休みから計算する（受け渡しは2営業日後）。

確かめたあとに決算の発表があった会社は、額が変わっているかもしれないので「決算後の額は確認中」と出す。
利回り・増配の年数・値動きは事実だけを出し、売り買いは勧めない。

使い方:
    python -m scraper.dividends            過去の配当と株価を取り直して計算する（1日1回、更新の中で動く）
    python -m scraper.dividends --check    手で書いた分の形を点検する
    python -m scraper.dividends --todo     額を確かめ直す会社を並べる
"""
from __future__ import annotations

import json
import sys
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from scraper.update import business_day_on_or_before

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "data" / "dividends.json"
STATS = ROOT / "docs" / "data" / "dividend_stats.json"
TZ = "Asia/Tokyo"

SIDE = 5            # 「前後の値動き」で見る、権利落ち日の前と後の営業日の数
TIMES = 8           # 何回前までの権利落ち日を見るか
MIN_TIMES = 4       # これより少ない回数しか記録がない会社は、値動きの絞り込みに入れない
FILL_LIMIT = 60     # 元の株価に戻るまでを追う営業日の数
CALM = 0.05         # 前後の揺れ幅の真ん中の値がこれ以下なら「値動きが小さめ」
FAST_DAYS = 10      # 戻るまでの日数の真ん中の値がこれ以下なら「戻りが早め」
RAISE_YEARS = 3     # 何年続けて増配していれば「連続増配」に入れるか
HIGH_YIELD = 0.04


# ---- 日付 ----

def trading_day(d: date) -> bool:
    return business_day_on_or_before(d, TZ) == d


def before(d: date, n: int = 1) -> date:
    """d より n 営業日前。"""
    for _ in range(n):
        d = business_day_on_or_before(d - timedelta(days=1), TZ)
    return d


def rights(record: date) -> tuple[date, date]:
    """(権利付き最終日, 権利落ち日)。基準日が休みなら、その前の営業日までに受け渡しが済む必要がある。"""
    settle = business_day_on_or_before(record, TZ)
    ex = before(settle)
    return before(ex), ex


def record_day(year: int, when: str) -> date:
    """when は "3"（月末）か "2-20"（日にち）。"""
    m, _, d = when.partition("-")
    return date(year, int(m), int(d) if d else monthrange(year, int(m))[1])


def next_right(when: list[str], today: date) -> tuple[date, date, date]:
    """権利付き最終日が今日以降の、いちばん近い (基準日, 権利付き最終日, 権利落ち日)。"""
    return min((r, *rights(r)) for y in (today.year, today.year + 1) for w in when
               if rights(r := record_day(y, w))[0] >= today)


# ---- 過去の配当と株価から計算する ----

def yearly(div: dict[str, float], end_month: int, today: date, since: int = 0) -> list[tuple[int, float]]:
    """終わった年度ごとの1株配当の合計（株式分割は調整ずみ）。年度は決算期の年で数える。"""
    out: dict[int, float] = {}
    for k, v in div.items():
        d = date.fromisoformat(k)
        fy = d.year + (d.month > end_month)
        out[fy] = out.get(fy, 0) + v
    last = today.year if (today.month, today.day) > (end_month, monthrange(today.year, end_month)[1]) else today.year - 1
    years = [y for y in sorted(out) if since <= y <= last]
    # 途中の年が抜けていたら、その前は数えない
    run: list[tuple[int, float]] = []
    for y in years:
        if run and y != run[-1][0] + 1:
            run = []
        run.append((y, round(out[y], 3)))
    return run


def streak(years: list[tuple[int, float]]) -> tuple[int, int]:
    """(続けて増配した年数, 続けて減配していない年数)。端数の調整で出る小さな差は同じ額とみなす。"""
    up = keep = 0
    growing = True
    for (_, was), (_, now) in zip(reversed(years[:-1]), reversed(years[1:])):
        if now < was * 0.995:
            break
        keep += 1
        growing = growing and now > was * 1.005
        up += growing
    return up, keep


def around(px: list[tuple[str, float]], div: dict[str, float]) -> list[dict]:
    """権利落ち日ごとの値動き。新しい順。"""
    at = {d: i for i, (d, _) in enumerate(px)}
    out = []
    for d in sorted(div, reverse=True):
        i = at.get(d)
        if i is None or i < SIDE + 1 or i + SIDE >= len(px):
            continue
        base = px[i - 1][1]   # 権利付き最終日の終値
        window = [v for _, v in px[i - 1 - SIDE:i + SIDE + 1]]
        after = [v for _, v in px[i:i + FILL_LIMIT]]
        fill = next((n for n, v in enumerate(after) if v >= base), None)
        if fill is None and len(after) < FILL_LIMIT:
            fill = "wait"   # まだ追っているところ
        out.append({"ex": d, "day": round(px[i][1] / base - 1, 4), "div": round(div[d] / base, 4),
                    "swing": round((max(window) - min(window)) / base, 4), "fill": fill})
        if len(out) == TIMES:
            break
    return out


def stats(px: list[tuple[str, float]], div: dict[str, float], end_month: int, today: date, since: int = 0) -> dict:
    ys = yearly(div, end_month, today, since)
    up, keep = streak(ys)
    evs = around(px, div)
    s = {"price": px[-1][1], "price_day": px[-1][0], "years": ys[-6:], "up": up, "keep": keep, "top": max(len(ys) - 1, 0), "times": len(evs), "events": evs}
    if evs:
        s["day"] = round(median(e["day"] for e in evs), 4)
        s["swing"] = round(median(e["swing"] for e in evs), 4)
    known = [e["fill"] for e in evs if e["fill"] != "wait"]
    if known:
        s["fill_n"], s["filled"] = len(known), sum(f is not None for f in known)
        mid = median(FILL_LIMIT if f is None else f for f in known)
        s["fill"] = None if mid >= FILL_LIMIT else mid
    return s


def tags(s: dict | None, y: float | None, earnings_first: bool, cut: bool = False) -> list[str]:
    """絞り込みの目印。"""
    s = s or {}
    enough = s.get("times", 0) >= MIN_TIMES
    return [k for k, ok in (
        ("raise", s.get("up", 0) >= RAISE_YEARS and not cut),   # 今期に減らす予想の会社は入れない
        ("calm", enough and s["swing"] <= CALM),
        ("fast", s.get("fill_n", 0) >= MIN_TIMES and s["fill"] is not None and s["fill"] <= FAST_DAYS),
        ("first", earnings_first),
        ("high", (y or 0) >= HIGH_YIELD)) if ok]


# ---- 手で書いたデータ ----

def load(path: Path = SRC) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else {}


def check(items: dict, companies: dict) -> list[str]:
    bad = []
    for cid, x in items.items():
        if cid not in companies:
            bad.append(f"{cid}: companies.json にありません")
        for k in ("when", "end", "source", "checked"):
            if not x.get(k):
                bad.append(f"{cid}: {k} がありません")
        if not str(x.get("source", "")).startswith("https://"):
            bad.append(f"{cid}: source は https:// で始まるURLにします")
        try:
            date.fromisoformat(x["checked"])
            for w in x["when"]:
                record_day(2027, w)
        except (KeyError, ValueError) as e:
            bad.append(f"{cid}: 日付の書き方が違います（{e}）")
        parts = [v for k, v in x.get("pay", {}).items() if v is not None and k[:4]]
        if x.get("year") and x.get("pay") and len(parts) == len(x["when"]) and abs(sum(parts) - x["year"]) > 0.02:
            bad.append(f"{cid}: 1回ごとの額の合計 {sum(parts)} と年間 {x['year']} が合いません")
    return bad


def stale(x: dict, events: list[dict]) -> bool:
    """額を確かめたあとに、決算の発表があったか。"""
    return any(e["status"] == "done" and e["date"] > x["checked"] for e in events)


def fetch(items: dict, today: date) -> dict:
    import yfinance as yf
    old = json.loads(STATS.read_text(encoding="utf-8")).get("companies", {}) if STATS.exists() else {}
    out, failed = {}, []
    since = (today - timedelta(days=365 * 6)).isoformat()
    for cid, x in items.items():
        try:
            h = yf.Ticker(f"{cid}.T").history(period="max", auto_adjust=False, actions=True)
            px = [(str(k.date()), round(float(v), 2)) for k, v in h["Close"].dropna().items() if str(k.date()) >= since]
            div = {str(k.date()): round(float(v), 4) for k, v in h["Dividends"].items() if v > 0}
            if len(px) < 30 or (today - date.fromisoformat(px[-1][0])).days > 12:
                raise ValueError("株価が古いか、足りません")
            out[cid] = stats(px, div, int(x["end"]), today, x.get("since", 0))
        except Exception as e:   # 1社の失敗で全体を止めない。前回の結果を残す
            failed.append(f"{cid}（{str(e)[:40]}）")
            if cid in old:
                out[cid] = old[cid]
    print(f"配当と株価の記録: {len(items) - len(failed)}社を計算、{len(failed)}社は取れず {' '.join(failed[:10])}")
    if len(failed) > len(items) / 2 and old:
        raise SystemExit("半分以上の会社が取れなかったので、前回の結果を残します")
    return out


def main(argv: list[str]) -> int:
    items = load()
    conf = {c["id"]: c for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    if "--check" in argv:
        bad = check(items, conf)
        print("\n".join(bad) or f"問題ありません（{len(items)}社）")
        return bool(bad)
    if "--todo" in argv:
        events = json.loads((ROOT / "docs" / "data" / "earnings.json").read_text(encoding="utf-8"))["events"]
        for cid, x in items.items():
            if stale(x, [e for e in events if e["company"] == cid]):
                print(f"{cid} {conf[cid]['name']}  確かめた日 {x['checked']}  {x['source']}")
        return 0
    today = datetime.now(timezone(timedelta(hours=9))).date()
    out = fetch(items, today)
    STATS.write_text(json.dumps({"generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "companies": out}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
