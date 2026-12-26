"""会社ごとの「注目度」（0〜100）を付ける。決算のまとめを厚くする会社を選ぶための、このサイト独自の値。

結果はリポジトリの attention.json に書く（docs/ の外なので、画面には出ない）。
株価は scraper/movers.py が集めたものを使い、movers.py が続けて動かす。

点の内訳（WEIGHTS）。知名度のほかは、全社の中での順位（0〜1）に配点をかける。
- react  決算での動きやすさ: 過去の決算（直近8回まで）で株価が動いた幅の真ん中の値
- trade  売買の多さ: 1日の売買代金の真ん中の値。日本・米国・そのほかの中でそれぞれ比べる
- theme  テーマの勢い: 同じ分類の会社の、20営業日の市場平均との差と、売買代金の増え方（それぞれ真ん中の値）
- move   その株のいまの動き: 5営業日の市場平均との差の大きさ（上げ下げは問わない）と、売買代金の増え方
- famous 知名度: よく検索される主な会社（kessan.py の FAMOUS）

値は「注目されやすさ」で、良い会社かどうかや、買いどきかどうかではない。

使い方:
    python -m scraper.attention 2027-02-12   その日（日本時間）に決算を発表する会社を、注目度の高い順に出す
"""
from __future__ import annotations

import json
import sys
from bisect import bisect_left, bisect_right
from datetime import date, datetime, timezone
from statistics import median

from scraper.results import DATA, OUT as RESULTS, ROOT, quote_symbol

OUT = ROOT / "attention.json"

WEIGHTS = {"react": 25, "trade": 35, "theme": 20, "move": 5, "famous": 15}
DEEP = 70           # この点以上は、理由まで踏み込んだまとめを Claude が書く
COMMENT = 60        # この点以上は、自動のまとめに Claude がひとことを足す
PAST = 8            # 決算での動きやすさに使う、直近の決算の回数
MIN_PAST = 3        # これより少ない会社は、同じ分類の会社の真ん中の値を使う
THEME_DAYS = 20
MIN_THEME = 3       # 分類の会社がこれより少なければ、業種全体で見る

# 売買代金を円にそろえるための、おおよその値（1通貨が何円か）。順位を付けるだけなので、細かい変動は追わない
YEN = {"": 155, ".T": 1, ".F": 1, ".HK": 20, ".TW": 4.8, ".KS": 0.11, ".KQ": 0.11, ".SS": 21, ".SZ": 21, ".TO": 112,
       ".L": 2.0, ".SW": 190, ".OL": 15, ".ST": 16, ".CO": 24, ".WA": 42, ".AX": 102, ".SI": 120, ".NS": 1.8, ".IS": 3.5}   # ロンドンはペンス
EURO = 180          # 上にない欧州の取引所


def rank(values: dict[str, float]) -> dict[str, float]:
    """小さいほうから何番目かを 0〜1 で。同じ値は同じ順位にする。"""
    order = sorted(values.values())
    n = len(order)
    return {k: (bisect_left(order, v) + bisect_right(order, v)) / 2 / n for k, v in values.items()}


def themes_of(c: dict) -> list[tuple[str, str]]:
    return [(c.get("industry", "chip"), c["category"]), *c.get("also", {}).items()]


def by_theme(companies: list[dict], values: dict[str, float]) -> dict[tuple[str, str], float]:
    """分類ごとの真ん中の値。会社の少ない分類は業種全体の値にする。"""
    small, large = {}, {}
    for c in companies:
        if c["id"] in values:
            for t in themes_of(c):
                small.setdefault(t, []).append(values[c["id"]])
                large.setdefault(t[0], []).append(values[c["id"]])
    return {t: median(v if len(v) >= MIN_THEME else large[t[0]]) for t, v in small.items()}


def reactions(results: dict) -> dict[str, float]:
    past: dict[str, list[tuple[str, float]]] = {}
    for r in results.values():
        if "change" in r:
            past.setdefault(r["company"], []).append((r["date"], abs(r["change"])))
    return {c: median(x for _, x in sorted(v)[-PAST:]) for c, v in past.items() if len(v) >= MIN_PAST}


def level(score: float) -> str:
    return "deep" if score >= DEEP else "comment" if score >= COMMENT else "auto"


def build(companies: list[dict], stats: dict[str, dict], results: dict, famous: list[str], previous: dict, now: datetime) -> dict:
    """attention.json の中身。stats は会社の id → {diff20, diff5, turnover, yen}。株価が取れなかった会社は前回の値を残す。"""
    cos = [c for c in companies if c["id"] in stats]
    react = reactions(results)
    usual = by_theme(companies, react)
    middle = median(react.values()) if react else 0.0
    react = {c["id"]: react.get(c["id"], usual.get(themes_of(c)[0], middle)) for c in cos}
    get = lambda key: {c["id"]: stats[c["id"]][key] for c in cos}
    trade = {}
    for market in {c["market"] for c in cos}:
        trade |= rank({c["id"]: stats[c["id"]]["yen"] for c in cos if c["market"] == market})
    strong, busy = rank(by_theme(cos, get("diff20"))), rank(by_theme(cos, get("turnover")))
    heat = {t: (strong[t] + busy[t]) / 2 for t in strong}
    swing, crowd = rank({k: abs(v) for k, v in get("diff5").items()}), rank(get("turnover"))
    parts = {
        "react": rank(react),
        "trade": trade,
        "theme": rank({c["id"]: max(heat[t] for t in themes_of(c)) for c in cos}),
        "move": rank({c["id"]: swing[c["id"]] + crowd[c["id"]] for c in cos}),
        "famous": {c["id"]: float(c["id"] in famous) for c in cos},
    }
    out = {}
    for c in companies:
        i = c["id"]
        if i in stats:
            pts = {k: round(parts[k][i] * w, 1) for k, w in WEIGHTS.items()}
            score = round(sum(pts.values()))
            out[i] = {"score": score, "level": level(score), **pts}
        elif i in previous:
            out[i] = {**previous[i], "level": level(previous[i]["score"])}
    return {"generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "lines": {"deep": DEEP, "comment": COMMENT}, "companies": out}


def stats_of(companies: list[dict], bars: dict, now: datetime) -> dict[str, dict]:
    from scraper import movers as mv
    out = {}
    for c in companies:
        s = quote_symbol(c)
        if not s:
            continue
        own, bench = bars.get(s, {}), bars.get(mv.benchmark_of(s), {})
        m = mv.measure(s, own, bench, now)
        if not m:
            continue
        days = [d for d in sorted(own) if d <= m["end"]]
        start = days[max(0, len(days) - 1 - THEME_DAYS)]
        market = mv.change(bench, start, m["end"])
        if market is None:
            continue
        out[c["id"]] = {"diff20": mv.change(own, start, m["end"]) - market, "diff5": m["diff"], "turnover": m["turnover"],
                        "yen": median(own[d][1] for d in days[-mv.USUAL:]) * YEN.get(mv.suffix_of(s), EURO)}
    return out


def write(companies: list[dict], bars: dict, now: datetime) -> dict:
    from scraper.kessan import FAMOUS
    previous = json.loads(OUT.read_text(encoding="utf-8"))["companies"] if OUT.exists() else {}
    results = json.loads(RESULTS.read_text(encoding="utf-8"))["results"]
    out = build(companies, stats_of(companies, bars, now), results, FAMOUS, previous, now)
    rows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in out["companies"].items())   # 1社1行
    OUT.write_text(f'{{"generated_at": "{out["generated_at"]}", "lines": {json.dumps(out["lines"])}, "companies": {{\n{rows}\n}}}}\n', encoding="utf-8")
    return out


def on_day(day: date) -> list[dict]:
    """その日（日本時間）に決算を発表する会社。注目度の高い順。値がまだない会社は最後に 0 点で入れる。"""
    from scraper.pages import place
    data = json.loads(DATA.read_text(encoding="utf-8"))
    names = {c["id"]: c for c in data["companies"]}
    scores = json.loads(OUT.read_text(encoding="utf-8"))["companies"]
    ids = dict.fromkeys(e["company"] for e in data["events"] if not e.get("approx") and place(e) == day)
    rows = [{"id": i, "name": names[i]["name"], "market": names[i]["market"], **scores.get(i, {"score": 0, "level": "auto"})} for i in ids]
    return sorted(rows, key=lambda r: -r["score"])


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    for r in on_day(date.fromisoformat(sys.argv[1])):
        print(f"{r['score']:3} {r['level']:7} {r['market']:4} {r['id']} {r['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
