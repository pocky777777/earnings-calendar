"""株価の目安（弱気・普通・強気）を、会社が国に出した決算書類の数字だけで計算する。日本株だけ。

  目安の株価 ＝ 直近1年の1株利益（実績） × その会社のふだんのPER

- ふだんのPER: 有価証券報告書に会社が書いている、過去5年度の年度末のPER（株価収益率）。低い順に並べた下から25%・真ん中・75%を、
  弱気・普通・強気に使う。1株利益は3つとも同じ（読む人が電卓で確かめられるように）。
- 直近1年の1株利益 ＝ 前の年度 − 前の年度の上半期 ＋ 今の年度の上半期。3つとも、同じ半期報告書に載っている数字なので、分割の前と後は混ざらない。
  半期報告書がまだない会社は、前の年度の1株利益。
- PERで決められない会社は、同じ分野の会社のいまのPER、自分の過去のPSR（株価が1株あたりの売上の何倍か）、同じ分野のPSRの順に試し、理由を書く。
- アナリストの予想も、過去の株価の移り変わりも使わない（2026-12-30 運営者の決定）。Yahoo Finance から取るのは、いまの株価と分割の記録だけ。
- 売り買いを勧める言葉（買い・売り・割安・お買い得など）は使わない。

使い方: python -m scraper.valuation   … edinet.json（scraper/edinet.py）といまの株価から docs/data/valuation.json を作り直す。毎日の更新で動く
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YEARS = ("Prior4Year", "Prior3Year", "Prior2Year", "Prior1Year", "CurrentYear")
MIN_YEARS = 3       # ふだんのPER・PSRを決めるのに要る年度の数
MAX_SPREAD = 3.0    # 強気の倍率が弱気の何倍を超えたら「ふだん」が決まらないとみなすか
MIN_SIDE = 0.1      # 弱気・強気を、普通から少なくともどれだけ離すか
MAX_GAP = 2.5       # 普通の株価が、いまの株価の何倍（または何分の1）を超えたら載せないか
MAX_PER = 150       # いまのPERがこれを超えたら、PERでは計算しない
MIN_PER = 3         # いまのPERがこれより低いと、一時的な利益が入っていることが多いので、PERでは計算しない
SURGE = 2.0         # 直近1年の純利益が、過去5年度の真ん中の何倍以上なら「利益が急増」の注意を付けるか
MIN_PEERS = 6       # 同じ分野の倍率を使うのに要る会社の数
STALE = 14          # 株価がこの日数より古ければ載せない
OLD = 560           # いちばん新しい決算がこの日数より古い会社は、計算しない
WHY = {
    "loss": "利益が赤字で、売上からも決められないため",
    "high": "いまの株価が1年分の利益の150倍を超えていて、PERでは測りにくいため",
    "low": "いまの株価が1年分の利益の3倍に届かず、一時的な利益が入っていることがあるため",
    "short": "PERが書かれている年度が足りず、ふだんのPERが決められないため",
    "wide": "過去のPERの幅が広すぎて、ふだんのPERが決められないため",
    "far": "過去のPERや売上から計算した株価が、どれもいまの株価から大きく離れるため",
    "split": "株式分割か併合があったばかりで、1株の数字を確かめているため",
    "none": "決算書類か株価のデータが取れないため",
}


def quantile(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)


def cut(xs: list[float]) -> list[float]:
    """弱気・普通・強気の倍率。自分の過去（5年度まで）は、低いほう2つの平均・真ん中・高いほう2つの平均。会社が多い同じ分野は、下から25%・真ん中・75%。

    3つがほとんど同じになる会社があるので、弱気と強気は、普通から少なくとも MIN_SIDE は離す。
    """
    xs = sorted(xs)
    n = 1 if len(xs) < 4 else 2
    lo, mid, hi = (quantile(xs, x) for x in (0.25, 0.5, 0.75)) if len(xs) > len(YEARS) else (sum(xs[:n]) / n, quantile(xs, 0.5), sum(xs[-n:]) / n)
    return [min(lo, mid * (1 - MIN_SIDE)), mid, max(hi, mid * (1 + MIN_SIDE))]


def half_end(fy: str) -> date:
    """年度の終わりの日 → その年度の上半期の終わりの日。"""
    d = date.fromisoformat(fy)
    y, m = (d.year, d.month - 6) if d.month > 6 else (d.year - 1, d.month + 6)
    if (d + timedelta(days=1)).day > 1:   # 20日締めなど
        return date(y, m, d.day)
    return (date(y, m, 1) + timedelta(days=31)).replace(day=1) - timedelta(days=1)


def rolling(doc: dict, item: str) -> float | None:
    """直近1年の数字を、半期報告書だけから出す（前の年度 − 前の上半期 ＋ 今の上半期）。"""
    x = doc.get("half", {}).get(item, {})
    parts = [x.get(k) for k in ("Prior1YearDuration", "Prior1InterimDuration", "InterimDuration")]
    return parts[0] - parts[1] + parts[2] if None not in parts else None


def mixed(half: dict) -> float | None:
    """半期報告書の3つの期間で株数（純利益 ÷ 1株利益）がけた違いのとき（書類の1株利益の書き間違いなど）、いちばん新しい期間の株数。"""
    ns = [half["ni"][k] / e for k in ("InterimDuration", "Prior1InterimDuration", "Prior1YearDuration")
          if abs(e := half.get("eps", {}).get(k) or 0) >= 1 and half.get("ni", {}).get(k) and half["ni"][k] * e > 0]
    return ns[0] if len(ns) > 1 and max(ns) / min(ns) > 5 else None


def shares(doc: dict) -> float | None:
    """計算に使う1株の数字と同じ数え方の株数（純利益 ÷ 1株利益）。1株利益がいちばん大きい期間を使う（丸めの影響が小さい）。"""
    h, y = doc.get("half", {}), doc.get("year", {})
    use = h if rolling(doc, "eps") is not None else y
    if use is h and (n := mixed(h)):
        return n
    ok = [k for k in ("InterimDuration", "Prior1YearDuration", "CurrentYearDuration") if use.get("eps", {}).get(k) and use.get("ni", {}).get(k)
          and (use is h or k == "CurrentYearDuration")]
    if not ok:
        return None
    k = max(ok, key=lambda k: abs(use["eps"][k]))
    n = use["ni"][k] / use["eps"][k]
    return n if n > 0 and abs(use["eps"][k]) >= 0.2 else None


def psrs(doc: dict) -> list[float]:
    """過去の年度末のPSR。黒字の年度は PER×純利益÷売上。赤字の年度はPERがないので、株主総利回りの動きを使って隣の年度から出す。"""
    y = doc.get("year", {})
    per, ni, rev, eps, tsr = (y.get(k, {}) for k in ("per", "ni", "rev", "eps", "tsr"))
    out, base = {}, None
    for k in YEARS:
        d = k + "Duration"
        if per.get(d, 0) > 0 and ni.get(d, 0) > 0 and rev.get(d, 0) > 0:
            out[k] = per[d] * ni[d] / rev[d]
            base = k
    if not base or len(out) == len(YEARS):
        return list(out.values())
    each = lambda k: rev[k + "Duration"] / (ni[k + "Duration"] / eps[k + "Duration"])   # 1株あたりの売上
    for k in YEARS:
        d, t = k + "Duration", k + "Instant"
        if k in out or not all((ni.get(d), eps.get(d), rev.get(d, 0) > 0, tsr.get(t), tsr.get(base + "Instant"), eps.get(base + "Duration"))):
            continue
        ratio = each(base) / each(k)
        if ratio > 0 and 1 / 3 < ratio < 3:   # 分割の前と後が混ざっているかもしれない年度は使わない
            out[k] = out[base] * tsr[t] / tsr[base + "Instant"] * ratio
    return list(out.values())


def growth(new, old):
    return round(new / old - 1, 4) if new is not None and old and old > 0 else None


def business(doc: dict) -> dict:
    """いちばん新しい決算書類の業績（前の年の同じ時期と比べる）。"""
    y, h = doc.get("year", {}), doc.get("half", {})
    use, now, old = (h, "InterimDuration", "Prior1InterimDuration") if "InterimDuration" in {**h.get("ni", {}), **h.get("rev", {})} else (y, "CurrentYearDuration", "Prior1YearDuration")
    fy = use.get("fy") or use.get("end")
    if not fy:
        return {}
    last = {"end": (half_end(fy) if use is h else date.fromisoformat(fy)).isoformat(), "span": "half" if use is h else "year"}
    for k in ("rev", "op", "ni"):
        a, b = use.get(k, {}).get(now), use.get(k, {}).get(old)
        if a is not None:
            last[k] = a
            if b is not None:
                last[k + "_old"] = b
                if growth(a, b) is not None:
                    last[k + "_yoy"] = growth(a, b)
    return {"last": last} if len(last) > 2 else {}


def traits(doc: dict, eps: float | None) -> dict:
    """銘柄を探すときの条件に使う数字。"""
    out, y = {}, doc.get("year", {})
    ni = [y.get("ni", {}).get(k + "Duration") for k in YEARS]
    n = 0
    for old, new in reversed(list(zip(ni, ni[1:]))):
        if old is None or new is None or not 0 < old < new:
            break
        n += 1
    out["streak"] = n
    bps, e = y.get("bps", {}).get("CurrentYearInstant"), y.get("eps", {}).get("CurrentYearDuration")
    if bps and e and bps > 0:
        out["roe"] = round(e / bps, 3)
    return out


def start(doc: dict, quote: dict | None, today: date) -> dict:
    """倍率を決める前の数字。{'price', 'eps', 'per', 'psr' …} か、計算できない理由。"""
    y = doc.get("year", {})
    if not quote or not y.get("eps") or (today - date.fromisoformat(y["end"])).days > OLD:
        return {"why": "none", **({"price": quote["price"], "day": quote["day"]} if quote else {}), "cur": "JPY"}
    g = {"price": quote["price"], "cur": "JPY", "day": quote["day"]}
    eps, rev, sh = rolling(doc, "eps"), rolling(doc, "rev"), shares(doc)
    g["span"] = "half" if eps is not None else "year"
    if eps is not None and mixed(doc["half"]) and rolling(doc, "ni") is not None:
        eps = rolling(doc, "ni") / mixed(doc["half"])
    if eps is None:
        eps, rev = y["eps"].get("CurrentYearDuration"), y.get("rev", {}).get("CurrentYearDuration")
    # 書類が出たあとの分割・併合。1株の数字をいまの株数に直す
    use = doc["half"] if g["span"] == "half" else y
    end = half_end(use["fy"]) if g["span"] == "half" and use.get("fy") else date.fromisoformat(use.get("fy") or use["end"])
    filed = date.fromisoformat(use["filed"]) if use.get("filed") else end + timedelta(days=45 if g["span"] == "half" else 90)
    by, h = 1, doc.get("half", {})
    later = h["ni"]["InterimDuration"] / h["eps"]["InterimDuration"] if g["span"] == "year" and h.get("ni", {}).get("InterimDuration") and h.get("eps", {}).get("InterimDuration") else None
    for d, f in quote.get("splits", {}).items():
        d = date.fromisoformat(d)
        if d > end and 0.01 <= f <= 100:   # 決算日から提出までの分割は、書類の数字に入っているのがふつう。あとの書類の株数で分かるときは、それで決める
            if d > filed or (later and sh and later > 0 and abs(math.log(later / sh / f)) < 0.2):
                by *= f
    if by != 1:
        g["split"] = 1
        eps, sh = eps / by if eps is not None else None, sh * by if sh else None
    if eps is None:
        return {**g, "why": "none"}
    if quote.get("odd"):
        return {**g, "why": "split"}
    g["eps"] = round(eps, 4)
    if eps > 0:
        g["per"] = round(g["price"] / eps, 1)
    if rev and rev > 0 and sh:
        g["sps"] = rev / sh
        g["ps"] = g["price"] / g["sps"]
    ni = [v for k in YEARS if (v := y.get("ni", {}).get(k + "Duration")) is not None]
    now = rolling(doc, "ni") if g["span"] == "half" else ni[-1] if ni else None
    usual = quantile(ni, 0.5) if len(ni) >= MIN_YEARS else None
    if now and now > 0 and usual and usual > 0 and now >= SURGE * usual:
        g["surge"] = round(now / usual, 1)
    elif now and now > 0 and ni and ni[-1] <= 0:
        g["back"] = 1
    return g


def near(guide: float, price: float) -> bool:
    return 1 / MAX_GAP <= guide / price <= MAX_GAP


def price_it(g: dict, q: list[float], sales: bool = False) -> None:
    """倍率3つから、株価3つを入れる。"""
    q = [float(f"{x:.3g}") if sales else round(x, 1) for x in q]
    base = g["sps"] if sales else g["eps"]
    g.update(pers=q, prices=[round(x * base, 4) for x in q])
    if sales:
        g.update(sales=round(base, 4), psr=float(f"{g['ps']:.3g}"))
        for k in ("surge", "back"):
            g.pop(k, None)


def usable(q: list[float], base: float, price: float) -> bool:
    return q[0] > 0 and q[2] / q[0] <= MAX_SPREAD and near(q[1] * base, price)


def build(docs: dict[str, dict], quotes: dict[str, dict], companies: list[dict], today: date) -> dict[str, dict]:
    out = {c["id"]: start(docs.get(c["id"], {}), quotes.get(c["id"]), today) for c in companies}
    kind = {c["id"]: c["category"] for c in companies}
    groups: dict[str, dict[str, list]] = {}
    for i, g in out.items():
        for k in ("per", "ps"):
            if g.get(k) and (k == "ps" or MIN_PER <= g[k] <= MAX_PER):
                groups.setdefault(kind[i], {}).setdefault(k, []).append((i, g[k]))
    for i, g in out.items():
        if g.get("why"):
            continue
        doc, price, eps = docs[i], g["price"], g["eps"]
        pers = [v for k in YEARS if (v := doc["year"].get("per", {}).get(k + "Duration", 0)) > 0]
        why = "loss" if eps <= 0 else "high" if price / eps > MAX_PER else "low" if price / eps < MIN_PER else "short" if len(pers) < MIN_YEARS else None
        if not why:
            q = cut(pers)
            why = "wide" if q[2] / q[0] > MAX_SPREAD else None if near(q[1] * eps, price) else "far"
            if why == "far":
                g["usual"] = round(q[1], 1)
        peers = lambda k: [v for j, v in groups.get(kind[i], {}).get(k, []) if j != i]
        if not why:
            price_it(g, q)
            g["years"] = len(pers)
        elif why in ("short", "wide", "far") and len(p := peers("per")) >= MIN_PEERS and usable(cut(p), eps, price):
            price_it(g, cut(p))
            g.update(how=why, peers=len(p))
        elif g.get("sps") and len(p := psrs(doc)) >= MIN_YEARS and usable(cut(p), g["sps"], price):
            price_it(g, cut(p), sales=True)
            g.update(how=why, years=len(p))
        elif g.get("sps") and len(p := peers("ps")) >= MIN_PEERS and usable(cut(p), g["sps"], price):
            price_it(g, cut(p), sales=True)
            g.update(how=why, peers=len(p))
        else:
            g["why"] = why
        g.update(traits(doc, eps))
    for i, g in out.items():
        g.update(business(docs.get(i, {})))
        for k in ("sps", "ps"):
            g.pop(k, None)
        if "prices" in g:
            g["zone"] = zone(g)
    return out


def zone(g: dict) -> str:
    """いまの株価が3つの目安のどこにいるか。"""
    lo, mid, hi = g["prices"]
    p = g["price"]
    return "under" if p < lo else "low" if p < mid else "high" if p <= hi else "over"


def quotes(ids: list[str], old: dict[str, dict]) -> dict[str, dict]:
    """会社のコード → いまの株価・その日付・この1年の分割。過去の株価は使わず、残しもしない。"""
    import yfinance as yf
    out = {}
    for i in range(0, len(ids), 200):
        part = ids[i:i + 200]
        try:
            df = yf.download([x + ".T" for x in part], period="1y", interval="1d", auto_adjust=False, actions=True, progress=False, threads=4)
        except Exception as e:   # 一部が取れなくても続ける
            print(f"  株価の取得に失敗: {str(e)[:100]}", file=sys.stderr)
            continue
        for x in part:
            if ("Close", x + ".T") not in df.columns or not len(c := df["Close"][x + ".T"].dropna()):
                continue
            sp = df["Stock Splits"][x + ".T"].dropna() if "Stock Splits" in df.columns.get_level_values(0) else []
            out[x] = {"price": float(f"{c.iloc[-1]:.6g}"), "day": c.index[-1].date().isoformat(), "splits": {d.date().isoformat(): float(v) for d, v in sp.items() if v} if len(sp) else {}}
    return merge(out, old)


def merge(new: dict[str, dict], old: dict[str, dict]) -> dict[str, dict]:
    """取れなかった会社は前の株価を使う。記録にない分割らしい動き（1日で半分など）は、数字を確かめるまで計算しない。"""
    for i, g in old.items():
        if not g.get("price"):
            continue
        if i not in new:
            new[i] = {"price": g["price"], "day": g["day"], "splits": g.get("splits", {})}
        elif not 1 / 1.6 < new[i]["price"] / g["price"] < 1.6 and new[i]["day"] > g["day"] and not any(d > g["day"] for d in new[i]["splits"]):
            new[i]["odd"] = 1
    return new


def save(path: Path, vals: dict[str, dict], today: date) -> None:
    rows = ",\n".join(f"{json.dumps(i)}:{json.dumps(g, ensure_ascii=False, separators=(',', ':'))}" for i, g in vals.items())
    path.write_text(f'{{"generated_at":"{today.isoformat()}","companies":{{\n{rows}\n}}}}\n', encoding="utf-8")


def main() -> int:
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))["companies"] if p.exists() else {}
    path = ROOT / "docs" / "data" / "valuation.json"
    companies = [c for c in read(ROOT / "companies.json") if c["market"] == "JP"]
    docs, old = read(ROOT / "edinet.json"), read(path)
    today = date.today()
    got = {i: q for i, q in quotes([c["id"] for c in companies], old).items() if (today - date.fromisoformat(q["day"])).days <= STALE}
    vals = build(docs, got, companies, today)
    for i, g in vals.items():
        if got.get(i, {}).get("splits"):
            g["splits"] = got[i]["splits"]
    n, before = (sum("prices" in g for g in x.values()) for x in (vals, old))
    if n < before * 0.7 and "--force" not in sys.argv:
        print(f"計算できた会社が急に減ったので、前回のまま残します（{before}社から{n}社）", file=sys.stderr)
        return 0
    save(path, vals, today)
    print(f"株価の目安: {n}社（全{len(companies)}社、書類のある会社 {len(docs)}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
