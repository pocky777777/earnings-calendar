"""株価の目安（弱気・普通・強気）を、1株利益と「ふだんのPER」のかけ算で出す。

  目安の株価 ＝ これから1年の1株利益（アナリスト予想の平均） × その会社のふだんのPER

- ふだんのPER: 過去の週ごとに「その週の株価 ÷ そこから1年の1株利益」を出し、並べたときの下から25%・真ん中・75%を、
  弱気・普通・強気に使う。1株利益は3つとも同じにし、変えるのはPERだけ（読む人が電卓で確かめられるように）。
- 「これから1年」は、いまの年度と次の年度の予想を、残りの日数で混ぜたもの。過去の週も同じ混ぜ方にそろえる。
- 予想がない会社は、直近1年の実績の1株利益と、実績でのふだんのPERで計算し、画面に「実績で計算」と書く。
- あてにならない計算は載せず、理由（WHY）を残す。赤字、記録が短い、利益の数え方が予想と過去で合わない、分割の直後など。
- 売り買いを勧める言葉（買い・売り・割安・お買い得など）は使わない。

使い方: python -m scraper.valuation 生データ.json.gz 出力.json
"""
from __future__ import annotations

import gzip
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_WEEKS = 78        # ふだんのPERを決めるのに要る週の数（約1年半）
MIN_SHARE = 0.6       # 調べた週のうち、黒字でPERが出せる週の割合
MAX_SPREAD = 3.0      # 強気のPERが弱気のPERの何倍を超えたら「ふだん」が決まらないとみなすか
MAX_GAP = 2.5         # 普通の株価が、いまの株価の何倍（または何分の1）を超えたら載せないか
MAX_JUMP = {"ahead": 4.0, "past": 2.0}   # 計算に使う1株利益が、前の年度の実績の何倍（または何分の1）を超えたら載せないか
MAX_PER = 150         # いまのPERがこれを超えたら載せない
SAME_BASE = 0.2       # 前の年度の1株利益が、予想側と過去側でこれより違えば、数え方が違うとみなす
SPLIT_DAYS = 100      # 分割からこの日数は、予想が新しい1株に直っていないことがある
LAG = 50              # 決算日から、その年度の実績が知られるまでの日数
STALE = 14            # 株価がこの日数より古ければ載せない
WHY = {
    "loss": "これから1年の利益が赤字の見込みのため",
    "high": "いまの株価が1年分の利益の150倍を超えていて、PERでは測りにくいため",
    "short": "黒字の年の記録が短く、ふだんのPERが決められないため",
    "wide": "過去のPERの幅が広すぎて、ふだんのPERが決められないため",
    "base": "予想と過去の実績で、1株利益の数え方が合わないため",
    "jump": "利益が前の年度から大きく変わる見込みで、過去のPERが当てはまらないため",
    "far": "計算した株価がいまの株価から大きく離れ、目安にならないため",
    "split": "株式分割の直後で、1株利益の予想がまだ直っていないことがあるため",
    "none": "株価か1株利益のデータが取れないため",
}


def quantile(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)


def back(d: date, years: int = 1) -> date:
    """決算日を年でずらす（月末はそのまま月末に）。"""
    last = (d + timedelta(days=1)).day == 1
    if last:
        n = date(d.year - years, d.month, 1) + timedelta(days=31)
        return n.replace(day=1) - timedelta(days=1)
    return d - timedelta(days=round(365.25 * years))


def year_eps(raw: dict) -> dict[date, float]:
    """年度の終わりの日 → その年度の1株利益。

    米国などの会社は、アナリストの予想と決算書で1株利益の数え方が違うことがある。決算書の値と、発表された四半期の値の合計のうち、
    予想側の「前の年度の実績」に近いほうを使う。日本株は決算書だけを使う。
    """
    ends = sorted(date.fromisoformat(k) for k in raw.get("year", {}))
    book = {}
    for d in ends:
        v = raw["year"][d.isoformat()]
        if v.get("eps", v.get("beps")) is not None:
            book[d] = v.get("eps", v.get("beps"))
    if raw["symbol"].endswith((".T", ".F")):
        return book
    if raw["info"].get("currency") != raw["info"].get("financialCurrency"):
        book = {}
    said = sorted((date.fromisoformat(k), v) for k, v in raw.get("said", {}).items())
    told = {}
    for end in ends:
        four = [v for d, v in said if end - timedelta(days=265) < d <= end + timedelta(days=90)]
        if len(four) == 4:
            told[end] = sum(four)
    old = raw.get("eps", {}).get("0y", {}).get("yearAgoEps")
    if old is not None and len(told) >= 2 and ends[-1] not in told and max(told) == ends[-2]:
        told[ends[-1]] = old   # 最後の四半期の記録だけが遅れている
    ok = [x for x in (told, book) if len(x) >= 2 and max(x) == ends[-1]]
    if not ok:
        return {}
    return min(ok, key=lambda x: abs(x[ends[-1]] - old)) if old is not None else ok[-1]


def ahead_eps(day: date, eps: dict[date, float]) -> float | None:
    """day から1年間の1株利益。day の入る年度と次の年度を、残りの日数で混ぜる。"""
    now = next((e for e in sorted(eps) if e >= day), None)
    if now is None or (now - day).days > 370:
        return None
    nxt = next((e for e in sorted(eps) if 330 < (e - now).days < 400), None)
    left = min(1.0, (now - day).days / 365)
    if nxt is None:
        return None
    return eps[now] * left + eps[nxt] * (1 - left)


def past_eps(day: date, eps: dict[date, float]) -> float | None:
    """day に知られている、いちばん新しい年度の1株利益。"""
    known = [e for e in eps if 0 <= (day - e).days - LAG <= 400]
    return eps[max(known)] if known else None


def growth(new, old):
    return round(new / old - 1, 4) if new is not None and old and old > 0 else None


def business(raw: dict) -> dict:
    """直近の四半期の業績（前の年の同じ四半期と比べる）と、いまの四半期の予想。"""
    out: dict = {}
    qs = {date.fromisoformat(k): v for k, v in raw.get("quarter", {}).items()}
    if qs:
        end = max(qs)
        old = next((v for d, v in qs.items() if 350 <= (end - d).days <= 380), {})
        now = qs[end]
        last = {"end": end.isoformat()}
        for k in ("rev", "op", "ni"):
            if now.get(k) is not None:
                last[k] = now[k]
                if old.get(k) is not None:
                    last[k + "_old"] = old[k]
                    if growth(now[k], old[k]) is not None:
                        last[k + "_yoy"] = growth(now[k], old[k])
        if len(last) > 1:
            out["last"] = last
    e, r = raw.get("eps", {}).get("0q", {}), raw.get("rev", {}).get("0q", {})
    nxt = {}
    if e.get("avg") is not None:
        nxt.update({"eps": e["avg"], "low": e.get("low"), "high": e.get("high"), "n": int(e.get("numberOfAnalysts") or 0), "eps_old": e.get("yearAgoEps")})
    if r.get("avg") is not None:
        nxt["rev"] = r["avg"]
        # 前の年の売上は、予想側の値が決算書と合わないことがあるので、決算書の値と比べる
        same = next((v.get("rev") for d, v in qs.items() if qs and 260 <= (max(qs) - d).days <= 290), None)
        if same:
            nxt["rev_old"] = same
            nxt["rev_yoy"] = growth(r["avg"], same)
    if nxt:
        out["next"] = {k: v for k, v in nxt.items() if v is not None}
        if qs:
            out["next"]["end"] = quarter_after(max(qs)).isoformat()
    return out


def quarter_after(d: date) -> date:
    m = d.month + 3
    y, m = d.year + (m - 1) // 12, (m - 1) % 12 + 1
    if (d + timedelta(days=1)).day == 1:   # 月末
        return (date(y, m, 1) + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    return d + timedelta(days=91)


def price_guide(raw: dict, today: date) -> dict:
    """{'price', 'eps', 'per', 'pers', 'prices', 'basis'} か {'price', 'why'}。"""
    px = [(date.fromisoformat(d), v) for d, v in raw.get("px", [])]
    if not px or (today - px[-1][0]).days > STALE:
        return {"why": "none"}
    price = px[-1][1]
    head = {"price": price, "cur": raw["info"].get("currency")}
    eps = year_eps(raw)
    est0, est1 = (raw.get("eps", {}).get(k, {}) for k in ("0y", "+1y"))
    if not eps:
        return {**head, "why": "base" if raw["info"].get("currency") != raw["info"].get("financialCurrency") else "none"}
    end = max(eps)
    recent = [d for d in raw.get("splits", {}) if (today - date.fromisoformat(d)).days < SPLIT_DAYS]
    if est0.get("avg") is not None and est1.get("avg") is not None:
        basis = "ahead"
        if recent:
            return {**head, "why": "split"}
        old = est0.get("yearAgoEps")
        if old is None or abs(old - eps[end]) > SAME_BASE * max(abs(old), abs(eps[end])):
            return {**head, "why": "base"}
        now, nxt = back(end, -1), back(end, -2)
        if today > now + timedelta(days=100):
            return {**head, "why": "none"}
        full = {**eps, now: est0["avg"], nxt: est1["avg"]}
        get = lambda d: ahead_eps(d, full)
        weeks = [(d, v) for d, v in px if d <= end]
        mine = get(today) if today <= now else est1["avg"]
        n = int(est0.get("numberOfAnalysts") or 0)
    else:
        basis, n = "past", 0
        get = lambda d: past_eps(d, eps)
        weeks = px
        mine = raw["info"].get("trailingEps")
        if recent and (mine is None or abs(mine / (eps[end] or 1) - 1) > 0.4):
            return {**head, "why": "split"}
    if mine is None:
        return {**head, "why": "none"}
    if mine <= 0:
        return {**head, "why": "loss"}
    if price / mine > MAX_PER:
        return {**head, "why": "high"}
    all_weeks = [(v, get(d)) for d, v in weeks]
    all_weeks = [(v, e) for v, e in all_weeks if e is not None]
    pers = [v / e for v, e in all_weeks if e > 0]
    if len(pers) < MIN_WEEKS or len(pers) < MIN_SHARE * len(all_weeks):
        return {**head, "why": "short"}
    if eps[end] <= 0 or not 1 / MAX_JUMP[basis] <= mine / eps[end] <= MAX_JUMP[basis]:
        return {**head, "why": "jump"}
    q = [quantile(pers, x) for x in (0.25, 0.5, 0.75)]
    if q[2] / q[0] > MAX_SPREAD:
        return {**head, "why": "wide"}
    if not 1 / MAX_GAP <= q[1] * mine / price <= MAX_GAP:
        return {**head, "why": "far"}
    per = [round(x, 1) for x in q]
    out = {**head, "basis": basis, "eps": round(mine, 4), "per": round(price / mine, 1), "pers": per,
           "prices": [round(x * mine, 4) for x in per], "weeks": len(pers), "last_eps": round(eps[end], 4), "end": end.isoformat()}
    if n:
        out["n"] = n
    return out


def zone(g: dict) -> str | None:
    """いまの株価が3つの目安のどこにいるか。"""
    if "prices" not in g:
        return None
    lo, mid, hi = g["prices"]
    p = g["price"]
    return "under" if p < lo else "low" if p < mid else "high" if p <= hi else "over"


def build(raws: dict[str, dict], today: date) -> dict:
    out = {}
    for cid, raw in raws.items():
        g = price_guide(raw, today)
        if zone(g):
            g["zone"] = zone(g)
        g.update(business(raw))
        g["day"] = raw["px"][-1][0] if raw.get("px") else None
        out[cid] = g
    return out


def main() -> int:
    src, dst = sys.argv[1:3]
    raws = json.load(gzip.open(src))
    data = {"generated_at": date.today().isoformat(), "companies": build(raws, date.today())}
    Path(dst).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
