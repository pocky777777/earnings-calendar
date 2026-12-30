"""株価の目安（弱気・普通・強気）を、1株利益と「ふだんのPER」のかけ算で出す。

  目安の株価 ＝ これから1年の1株利益（アナリスト予想の平均） × その会社のふだんのPER

- ふだんのPER: 過去の週ごとに「その週の株価 ÷ そこから1年の1株利益」を出し、並べたときの下から25%・真ん中・75%を、
  弱気・普通・強気に使う。1株利益は3つとも同じにし、変えるのはPERだけ（読む人が電卓で確かめられるように）。
- 「これから1年」は、いまの年度と次の年度の予想を、残りの日数で混ぜたもの。過去の週も同じ混ぜ方にそろえる。
- 予想がない会社は、直近1年の実績の1株利益と、実績でのふだんのPERで計算し、画面に「実績で計算」と書く。
- ふだんのPERが決められない会社は、同じ市場・同じ分野の6社以上のいまのPERで計算し、そう書く（by_peers）。
- それでも決められない会社は second() で、直近1年のPER（市場の見方が変わった会社）か、1株あたりの売上 × ふだんのPSR
  （赤字・利益がごくわずか・一時的な利益の会社）で計算し、そうした理由を画面に書く。
- 株式分割の直後は、決算書や予想の1株の数字が分割の前のままのことがある。株数と比べて unsplit() で直す。
- 予想と決算書で1株利益の数え方が違う会社は、予想側の数え方（前の年度の実績・今年度・次の年度）だけで計算する。
- 予想で利益が急に増える会社（surge）と、赤字などから戻る会社（back）は、計算したうえで注意の印を付ける。
- あてにならない計算は載せず、理由（WHY）を残す。赤字、記録が短い、利益の数え方が予想と過去で合わない、分割の直後など。
- 売り買いを勧める言葉（買い・売り・割安・お買い得など）は使わない。

使い方:
    python -m scraper.valuation 生データ.json.gz docs/data/valuation.json   … 週1回の全社の計算（.github/workflows/valuation.yml）
    python -m scraper.valuation --daily   … 毎日の株価と、発表したばかりの会社（update.yml）
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HISTORY = "valuation_px.json"
MIN_WEEKS = 78        # ふだんのPERを決めるのに要る週の数（約1年半）
MIN_SHARE = 0.6       # 調べた週のうち、黒字でPERが出せる週の割合
MAX_SPREAD = 3.0      # 強気のPERが弱気のPERの何倍を超えたら「ふだん」が決まらないとみなすか
MAX_GAP = 2.5         # 普通の株価が、いまの株価の何倍（または何分の1）を超えたら載せないか
MAX_JUMP = {"ahead": 4.0, "past": 2.0}   # 計算に使う1株利益が、前の年度の実績の何倍（または何分の1）を超えたら載せないか
SURGE = 2.0           # これから1年の1株利益が、過去の真ん中の何倍以上なら「利益が急増」の注意を付けるか
MIN_PER = 3           # 予想がない会社で、いまのPERがこれより低いと、一時的な利益が入っていることが多いので載せない
MAX_PER = 150         # いまのPERがこれを超えたら載せない
NEW_WEEKS = 52        # 株価の記録がこれより短い会社は、上場から日が浅いとみて計算しない
YEAR = 52             # 直近1年の週の数
OK_YEAR = 40          # 直近1年のうち、倍率が出せる週がこれだけあれば使う
MAX_YEAR_SPREAD = 4.0 # 直近1年の倍率で計算するときの、強気÷弱気の上限
SAME_BASE = 0.2       # 前の年度の1株利益が、予想側と過去側でこれより違えば、数え方が違うとみなす
SPLIT_DAYS = 40       # 分割からこの日数は、予想が新しい1株に直っていないことがある
NEAR_TRAIL = 1.7      # 日本株で前の年度の実績が合わないとき、予想が直近1年の実績のこの倍率の中なら、同じ数え方とみなす
DAILY_MAX = 450       # 毎日の更新で業績を取り直す会社の数の上限（残りは週1回の全社の更新で直る）
MIN_PEERS = 6         # 同じ分野のPERを使うのに要る会社の数
LAG = 50              # 決算日から、その年度の実績が知られるまでの日数
STALE = 14            # 株価がこの日数より古ければ載せない
WHY = {
    "loss": "利益が赤字で、売上からも決められないため",
    "high": "いまの株価が1年分の利益の150倍を超えていて、PERでは測りにくいため",
    "low": "いまの株価が1年分の利益の3倍に届かず、一時的な利益が入っていることがあるため",
    "short": "黒字の年の記録が短く、ふだんのPERが決められないため",
    "wide": "過去のPERの幅が広すぎて、ふだんのPERが決められないため",
    "base": "予想と過去の実績で、1株利益の数え方が合わないため",
    "jump": "利益が前の年度から大きく変わっていて、過去のPERが当てはまらないため",
    "far": "過去のPERや売上から計算した株価が、どれもいまの株価から大きく離れるため",
    "split": "株式分割か併合があったばかりで、1株の数字を取り直しているため",
    "new": "上場から日が浅く、過去の株価のデータが足りないため",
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


def nearest(vs: list[float], ref: float | None, by: float) -> float:
    """vs をまとめて by で割るべきなら by、そのままでよければ 1（分割の前の1株で書かれた数字を見分ける。ref に近いほう）。"""
    vs = [v for v in vs if ref and v * ref > 0]
    return min((1, by), key=lambda k: sum(abs(math.log(v / k / ref)) for v in vs)) if vs else 1


def unsplit(raw: dict, today: date) -> dict:
    """分割・併合から日が浅い会社の、1株の数字を、いまの1株にそろえる。"""
    new = {d: f for d, f in raw.get("splits", {}).items() if (today - date.fromisoformat(d)).days < SPLIT_DAYS and 0.01 <= f <= 100 and f != 1}
    if not new or not raw.get("year"):
        return raw
    by = math.prod(new.values())
    raw = {**raw, "info": dict(raw["info"]), "year": {k: dict(v) for k, v in raw["year"].items()}, "eps": {k: dict(v) for k, v in raw.get("eps", {}).items()}}
    last = raw["year"][max(raw["year"])]
    now, sh = raw["info"].get("sharesOutstanding"), last.get("sh")
    if now and sh and abs(math.log(sh * by / now)) < abs(math.log(sh / now)):
        for v in raw["year"].values():
            for k in ("eps", "beps"):
                if v.get(k) is not None:
                    v[k] /= by
            if v.get("sh"):
                v["sh"] *= by
    ref = last.get("eps", last.get("beps"))
    q = [v.get("ni") for _, v in sorted(raw.get("quarter", {}).items())[-4:]]
    trail = raw["info"].get("trailingEps")
    if now and len(q) == 4 and None not in q:   # 四半期の純利益の合計 ÷ いまの株数なら、分割の前後で迷わない
        trail = sum(q) / now
    elif trail is not None:
        trail /= nearest([trail], ref, by)
    if trail is not None:
        raw["info"]["trailingEps"] = trail
    mean = math.sqrt(ref * trail) if ref and trail and ref > 0 and trail > 0 else ref
    e0, e1 = raw["eps"].get("0y", {}), raw["eps"].get("+1y", {})
    if e0.get("yearAgoEps") is not None:
        e0["yearAgoEps"] /= nearest([e0["yearAgoEps"]], ref, by)
    k = nearest([e["avg"] for e in (e0, e1) if "avg" in e], mean, by)
    for e in (e0, e1):
        if "avg" in e:
            e["avg"] /= k
    return raw


def smooth(raw: dict) -> dict:
    """分割・併合の前の株価が、前の1株のまま残っている会社を直す（データ元で直っていないことがある）。"""
    px = raw.get("px", [])
    for d, f in sorted(raw.get("splits", {}).items(), reverse=True):
        before, after = [v for w, v in px if w < d][-1:], [v for w, v in px if w >= d][:1]
        if 0.01 <= f <= 100 and abs(math.log(f)) > 0.33 and before and after and abs(math.log(before[0] / after[0] / f)) < 0.2:
            px = [[w, v / f if w < d else v] for w, v in px]
    return {**raw, "px": px}


def price_guide(raw: dict, today: date) -> dict:
    """{'price', 'eps', 'per', 'pers', 'prices', 'basis'} か {'price', 'why'}。"""
    px = [(date.fromisoformat(d), v) for d, v in raw.get("px", [])]
    if not px or (today - px[-1][0]).days > STALE or any(not 0.01 <= f <= 100 for f in raw.get("splits", {}).values()):
        return {"why": "none"}
    price = px[-1][1]
    head = {"price": price, "cur": raw["info"].get("currency")}
    if len(px) < NEW_WEEKS:
        return {**head, "why": "new"}
    same_cur = raw["info"].get("currency") == raw["info"].get("financialCurrency")
    eps = year_eps(raw)
    est0, est1 = (raw.get("eps", {}).get(k, {}) for k in ("0y", "+1y"))
    if not eps:
        return {**head, "why": "none" if same_cur else "base"}
    if any((today - date.fromisoformat(d)).days < SPLIT_DAYS for d in raw.get("splits", {})):
        head["split"] = 1
    end, need = max(eps), MIN_WEEKS
    if est0.get("avg") is not None and est1.get("avg") is not None:
        basis = "ahead"
        old = est0.get("yearAgoEps")
        if today > back(end, -1) + timedelta(days=45) and old is not None:   # 年度が終わり、決算書のデータだけがまだ古い
            end = back(end, -1)
            eps = {**eps, end: old}
        if old is None or abs(old - eps[end]) > SAME_BASE * max(abs(old), abs(eps[end])):
            trail = raw["info"].get("trailingEps")   # 日本株は予想も実績も決算書の純利益。予想側の「前の年度」だけが古いことがある
            if not raw["symbol"].endswith((".T", ".F")) or not trail or trail <= 0 or not 1 / NEAR_TRAIL <= est0["avg"] / trail <= NEAR_TRAIL:
                if old is None or not same_cur:
                    return {**head, "why": "base"}
                eps, need = {end: old}, NEW_WEEKS   # 予想側の数え方だけで計算する。記録は1年半ほどになる
                head["said"] = 1
        now, nxt = back(end, -1), back(end, -2)
        if today > now + timedelta(days=100):
            return {**head, "why": "none"}
        full = {**eps, now: est0["avg"], nxt: est1["avg"]}
        get = lambda d: ahead_eps(d, full)
        mine = get(today) if today <= now else est1["avg"]
        n = int(est0.get("numberOfAnalysts") or 0)
    else:
        basis, n = "past", 0
        get = lambda d: past_eps(d, eps)
        mine = raw["info"].get("trailingEps")
    if mine is None:
        return {**head, "why": "none"}
    if mine <= 0:
        return {**head, "why": "loss"}
    if price / mine > MAX_PER:
        return {**head, "why": "high"}
    up = basis == "ahead" and mine > eps[end]   # 予想で利益が急に増える会社や、赤字から戻る会社は、注意の印を付けて出す
    if not up and (eps[end] <= 0 or not 1 / MAX_JUMP[basis] <= mine / eps[end] <= MAX_JUMP[basis]):
        return {**head, "why": "jump"}
    if price / mine < MIN_PER and basis == "past":
        return {**head, "why": "low"}
    head.update(basis=basis, eps=round(mine, 4), per=round(price / mine, 1), last_eps=round(eps[end], 4), end=end.isoformat())
    if n:
        head["n"] = n
    all_weeks = [(d, v, e) for d, v in px if (e := get(d)) is not None]   # 今日までの週を全部使う（最近の見られ方の変化を落とさない）
    pers = [v / e for _, v, e in all_weeks if e > 0]
    head["year"] = [round(v / e, 2) for _, v, e in all_weeks[-YEAR:] if e > 0]   # 直近1年のPER（second で使い、保存はしない）
    usual = quantile([e for d, _, e in all_weeks if d <= end and e > 0] or [mine], 0.5)
    if mine >= SURGE * usual:
        head["surge"] = round(mine / usual, 1)
    elif basis == "ahead" and mine > MAX_JUMP[basis] * max(eps[end], 0):
        head["back"] = 1   # 前の年度が赤字か、ごくわずかな利益だった
    if len(pers) < need or len(pers) < MIN_SHARE * len(all_weeks):
        return {**head, "why": "short"}
    q = [quantile(pers, x) for x in (0.25, 0.5, 0.75)]
    if q[2] / q[0] > MAX_SPREAD:
        return {**head, "why": "wide"}
    if not near(q[1] * mine, price):
        return {**head, "why": "far", "usual": round(q[1], 1)}
    return {**head, **three(q, mine), "weeks": len(pers)}


def near(guide: float, price: float) -> bool:
    return 1 / MAX_GAP <= guide / price <= MAX_GAP


def sales(raw: dict, today: date) -> tuple[float, bool, list[float]] | None:
    """(1株あたりの売上, 予想かどうか, 過去の週ごとのPSR)。PSR ＝ 株価 ÷ 1株あたりの1年の売上。"""
    info, shares = raw["info"], raw["info"].get("sharesOutstanding")
    if info.get("currency") != info.get("financialCurrency") or not shares:
        return None
    past = raw.get("year", {}).get(max(raw.get("year", {}), default=""), {}).get("sh")
    if past and any(abs(math.log(shares / past / k)) < 0.04 for n in (2, 3, 4, 5, 10) for k in (n, 1 / n)):
        shares = past   # 分割の記録がないのに、発行済みの株数だけが分割の前か後の数になっている
    each = {}
    for k, v in raw.get("year", {}).items():
        sh = v.get("sh") or (v["ni"] / v["eps"] if v.get("ni") and v.get("eps") else None)
        if (v.get("rev") or 0) > 0 and sh and sh > 0:
            each[date.fromisoformat(k)] = v["rev"] / sh
    if not each:
        return None
    end = max(each)
    est = [raw.get("rev", {}).get(k, {}).get("avg") for k in ("0y", "+1y")]
    last = raw["year"][end.isoformat()]["rev"]
    if all(est) and 0.4 <= est[0] / last <= 4 and today <= back(end, -1):
        full = {**each, back(end, -1): est[0] / shares, back(end, -2): est[1] / shares}
        get, ahead = lambda d: ahead_eps(d, full), True
        mine = get(today)
    else:
        get, ahead = lambda d: past_eps(d, each), False
        q = sorted(raw.get("quarter", {}).items())[-4:]
        rev = [v.get("rev") for _, v in q]
        whole = len(q) == 4 and all(rev) and 260 <= (date.fromisoformat(q[-1][0]) - date.fromisoformat(q[0][0])).days <= 290
        mine = sum(rev) / shares if whole else get(today)
    if not mine or mine <= 0:
        return None
    return mine, ahead, [v / e for d, v in raw["px"] if (e := get(date.fromisoformat(d))) and e > 0]


def second(raw: dict, g: dict, today: date) -> None:
    """ふだんのPERで計算できなかった会社を、別のやり方で計算する。理由は how に残し、画面に書く。"""
    why, price = g.get("why"), g.get("price")
    if why in (None, "none", "new", "split") or not price:
        return
    cut = lambda xs: [quantile(xs, x) for x in (0.25, 0.5, 0.75)]
    year = g.get("year", [])
    if g.get("eps") and len(year) >= OK_YEAR:   # 市場の見方が変わった会社は、直近1年のPERを使う
        q = cut(year)
        if q[2] / q[0] <= MAX_SPREAD and near(q[1] * g["eps"], price):
            del g["why"]
            g.update(three(q, g["eps"]), how=why, weeks=len(year))
            return
    x = sales(raw, today)
    if not x:
        return
    mine, ahead, all_ = x
    for part, most in ((all_, MAX_SPREAD), (all_[-2 * YEAR:], MAX_SPREAD), (all_[-YEAR:], MAX_YEAR_SPREAD)):
        if len(part) < OK_YEAR:
            continue
        q = cut(part)
        if q[2] / q[0] <= most and near(q[1] * mine, price):
            del g["why"]
            psr = [float(f"{v:.3g}") for v in q]
            g.update(sales=round(mine, 4), sahead=int(ahead), psr=float(f"{price / mine:.3g}"), pers=psr, prices=[round(v * mine, 4) for v in psr], how=why, weeks=len(part))
            for k in ("surge", "back", "said"):
                g.pop(k, None)
            return


def three(q: list[float], eps: float) -> dict:
    per = [round(x, 1) for x in q]
    return {"pers": per, "prices": [round(x * eps, 4) for x in per]}


def by_peers(out: dict[str, dict], kind: dict[str, tuple], others: dict[str, dict]) -> None:
    """ふだんのPERが決められない会社（幅が広い・記録が短い）を、同じ市場・同じ分野の会社のいまのPERで計算する。"""
    groups: dict[tuple, list] = {}
    for cid, g in {**others, **out}.items():   # others は、今回は取り直していない会社
        if g.get("per") and cid in kind:
            groups.setdefault(kind[cid], []).append((cid, g["per"]))
    for cid, g in out.items():
        if g.get("why") not in ("wide", "short", "far") or not g.get("eps") or cid not in kind:
            continue
        pers = [x for i, x in groups[kind[cid]] if i != cid]
        if len(pers) < MIN_PEERS:
            continue
        q = [quantile(pers, x) for x in (0.25, 0.5, 0.75)]
        if q[2] / q[0] > MAX_SPREAD or not 1 / MAX_GAP <= q[1] * g["eps"] / g["price"] <= MAX_GAP:
            continue
        del g["why"]
        g.update(three(q, g["eps"]), peers=len(pers))


def zone(g: dict) -> str | None:
    """いまの株価が3つの目安のどこにいるか。"""
    if "prices" not in g:
        return None
    lo, mid, hi = g["prices"]
    p = g["price"]
    return "under" if p < lo else "low" if p < mid else "high" if p <= hi else "over"


def build(raws: dict[str, dict], today: date, companies: list[dict] = (), others: dict | None = None) -> dict:
    raws = {cid: smooth(unsplit(raw, today)) for cid, raw in raws.items()}
    out = {cid: price_guide(raw, today) for cid, raw in raws.items()}
    by_peers(out, {c["id"]: (c["market"], c["category"]) for c in companies}, others or {})
    for cid, raw in raws.items():
        g = out[cid]
        second(raw, g, today)
        g.pop("year", None)
        if zone(g):
            g["zone"] = zone(g)
        g.update(business(raw))
        g.update(traits(raw))
        if raw["info"].get("financialCurrency") not in (None, raw["info"].get("currency")):
            g["fin"] = raw["info"]["financialCurrency"]   # 業績の通貨が株価と違う会社
        g["day"] = raw.get("day") or (raw["px"][-1][0] if raw.get("px") else None)
    return out


def traits(raw: dict) -> dict:
    """銘柄を探すときの条件に使う数字。"""
    out = {}
    ni = [v["ni"] for _, v in sorted(raw.get("year", {}).items()) if v.get("ni") is not None]
    n = 0
    for old, new in reversed(list(zip(ni, ni[1:]))):
        if not 0 < old < new:
            break
        n += 1
    out["streak"] = n   # 何年続けて純利益が増えたか（記録は4年度分まで）
    info = raw["info"]
    if info.get("trailingEps") and (info.get("bookValue") or 0) > 0 and info.get("financialCurrency") == info.get("currency"):
        out["roe"] = round(info["trailingEps"] / info["bookValue"], 3)
    t = raw.get("trend", {}).get("0y", {})
    if t.get("current") is not None and (t.get("90daysAgo") or 0) > 0:
        out["revised"] = round(t["current"] / t["90daysAgo"] - 1, 3)   # 3か月前と比べた、今の年度の1株利益の予想
    year = [v for _, v in raw.get("px", [])[-52:]]
    if len(year) >= 50:
        out["top"] = max(year)   # 1年の高値（週の終値）
    return out


def reprice(g: dict, day: str, price: float) -> None:
    """1株利益とふだんのPERはそのままで、いまの株価と、その位置だけを新しくする。"""
    if not g.get("price") or day < (g.get("day") or ""):
        return
    if not 1 / 1.6 < price / g["price"] < 1.6 and "prices" in g:   # 分割かもしれない。次に業績を取り直すまで出さない
        for k in ("pers", "prices", "zone", "peers", "weeks", "sales", "psr", "how"):
            g.pop(k, None)
        g["why"] = "split"
        g.update(day=day, price=price)
        return
    g.update(day=day, price=price)
    if g.get("top"):
        g["top"] = max(g["top"], price)
    if g.get("eps"):
        g["per"] = round(price / g["eps"], 1)
    if g.get("sales"):
        g["psr"] = float(f"{price / g['sales']:.3g}")
    if zone(g):
        g["zone"] = zone(g)


def closes(symbols: list[str]) -> dict[str, tuple[str, float]]:
    """銘柄コード → (日付, いちばん新しい終値)。まとめて取る。"""
    import yfinance as yf
    out = {}
    for i in range(0, len(symbols), 200):
        try:
            df = yf.download(symbols[i:i + 200], period="7d", interval="1d", auto_adjust=False, progress=False, threads=4)["Close"]
        except Exception as e:   # 一部が取れなくても続ける
            print(f"  株価の取得に失敗: {str(e)[:100]}", file=sys.stderr)
            continue
        for s in df.columns:
            x = df[s].dropna()
            if len(x):
                out[s] = (x.index[-1].date().isoformat(), float(f"{x.iloc[-1]:.6g}"))
    return out


def daily() -> int:
    """毎日の更新。全社の株価と、決算を発表したばかりの会社の業績・予想だけを新しくする。"""
    from scraper.results import quote_symbol
    from scraper.valuation_fetch import one
    path = ROOT / "docs" / "data" / "valuation.json"
    if not path.exists():
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    companies = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]
    symbol = {c["id"]: quote_symbol(c) for c in companies if quote_symbol(c)}
    vals = {i: g for i, g in data["companies"].items() if i in symbol}
    got = closes(sorted({symbol[i] for i in vals}))
    for i, g in vals.items():
        if symbol[i] in got:
            reprice(g, *got[symbol[i]])
    today = date.today()
    events = json.loads((ROOT / "docs" / "data" / "earnings.json").read_text(encoding="utf-8"))["events"]
    fresh = {e["company"] for e in events if 0 <= (today - date.fromisoformat(e["date"])).days <= 3} & set(symbol)
    fresh |= {i for i in symbol if i not in vals or vals[i].get("why") == "split"}   # 足したばかりの会社と、分割されたばかりの会社
    raws = {}
    for i in sorted(fresh)[:DAILY_MAX]:
        try:
            raws[i] = one(symbol[i])
        except Exception as e:
            print(f"  {i}: {str(e)[:100]}", file=sys.stderr)
    vals.update(build(raws, today, companies, vals))
    save(path, vals, today)
    save_history(raws, today, set(symbol))
    print(f"株価を新しくした会社 {len(got)}、業績を取り直した会社 {len(raws)}")
    return 0


def save(path: Path, vals: dict[str, dict], today: date) -> None:
    rows = ",\n".join(f"{json.dumps(i)}:{json.dumps(g, ensure_ascii=False, separators=(',', ':'))}" for i, g in vals.items())
    path.write_text(f'{{"generated_at":"{today.isoformat()}","companies":{{\n{rows}\n}}}}\n', encoding="utf-8")


def save_history(raws: dict[str, dict], today: date, ids) -> None:
    """グラフに使う、直近1年の週ごとの株価。取り直していない会社は前回のまま。"""
    path = ROOT / "docs" / "data" / HISTORY
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    new = {i: [float(f"{v:.4g}") for _, v in smooth(raw)["px"][-YEAR - 1:]] for i, raw in raws.items()}
    rows = ",\n".join(f"{json.dumps(i)}:{json.dumps(v, separators=(',', ':'))}" for i, v in {**old, **new}.items() if i in ids)
    path.write_text("{\n" + rows + "\n}\n", encoding="utf-8")


def main() -> int:
    if sys.argv[1:] == ["--daily"]:
        return daily()
    src, dst = sys.argv[1:3]
    raws = json.load(gzip.open(src))
    companies = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]
    if len(raws) < len(companies) * 0.7:
        print(f"取れた会社が少なすぎるので、前回のまま残します（{len(raws)}社）", file=sys.stderr)
        return 1
    path = Path(dst)
    old = json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else {}
    ids = {c["id"] for c in companies}
    vals = {**{i: g for i, g in old.items() if i in ids}, **build(raws, date.today(), companies)}   # 取れなかった会社は前回のまま
    save(path, vals, date.today())
    save_history(raws, date.today(), ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
