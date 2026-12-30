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
    python -m scraper.dividends --drops    利回りが5%以上の会社と、株価の下げで利回りが高く見える会社を並べる（--new を付けると、理由を調べる番の会社だけ）
    python -m scraper.dividends --gifts [--limit 40]    優待を確かめる会社を、大事な順に並べる（ページが変わった会社、権利の日が近い会社）
    python -m scraper.dividends --gifts-seen 1234 5678  お知らせを見たが、優待を載せない・直さないと決めた会社を記録する
"""
from __future__ import annotations

import json
import sys
from calendar import monthrange
from functools import cache
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from scraper import blocked
from scraper.splits import SAME, adjust, drop_spikes, factor
from scraper.update import business_day_on_or_before

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "data" / "dividends.json"
STATS = ROOT / "docs" / "data" / "dividend_stats.json"
AUTO = ROOT / "docs" / "data" / "dividends_auto.json"   # 短信から機械で読んだ分（scraper/dividends_auto.py）
YUTAI = ROOT / "docs" / "data" / "yutai.json"           # 株主優待。会社の発表を見て手で書く
WARN = ROOT / "docs" / "data" / "dividend_warn.json"    # 株価が下がった理由を確かめた会社。手で書く
TZ = "Asia/Tokyo"
SPLIT_DAYS = 400    # 株式分割の記録を残す日数。この間に確かめた額は、分割後の1株に自動で直す

SIDE = 5            # 「前後の値動き」で見る、権利落ち日の前と後の営業日の数
TIMES = 8           # 何回前までの権利落ち日を見るか
MIN_TIMES = 4       # これより少ない回数しか記録がない会社は、値動きの絞り込みに入れない
FILL_LIMIT = 60     # 元の株価に戻るまでを追う営業日の数
CALM = 0.05         # 前後の揺れ幅の真ん中の値がこれ以下なら「値動きが小さめ」
FAST_DAYS = 10      # 戻るまでの日数の真ん中の値がこれ以下なら「戻りが早め」
RAISE_YEARS = 3     # 何年続けて増配していれば「連続増配」に入れるか
AUTO_DAYS = 200     # 短信から読んだ額を使う日数
SPECIAL = 2.5       # 前の年度の何倍までなら、機械で読んだ額をそのまま使うか（超えたら特別配当や読み違いを疑う）
PROOF = 0.04        # 利回りがこれ以上なのに会社の予想を確かめていない会社は、額を「確認中」にする（特別配当や減配の予想を見落とさないため）
HIGH = 0.05         # 利回りがこれ以上の会社には、高い理由を出す
DROP_YIELD = 0.035  # 利回りがこれ以上で、
DROP_HIGH = -0.25   # 株価がこの1年の高値からこれ以上下がり、
GIFT_DAYS = 100     # 優待は、次の権利付き最終日までの、この日数のあいだに1回確かめ直す
GIFT_YEAR = 330     # 出典のページが前の週と同じでも、この日数がたったら Claude が読み直す
WARN_DAYS = 60      # 株価が下がった理由は、この日数が過ぎたら調べ直す（四半期の決算で変わるため）
DROP_YEAR = -0.10   # 1年前と比べてもこれ以上下がっていれば「株価の下げに注意」と出す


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


def fix_split(div: dict[str, float], split: dict[str, float]) -> dict[str, float]:
    """分割と同じ日の配当が、分割前の額のまま入っていることがある。前の回と比べて分割の倍率に近いほど大きければ直す。"""
    out = dict(div)
    for d, n in split.items():
        old = [v for k, v in div.items() if k < d][-3:]
        if n >= 2 and d in out and old and out[d] > max(old) * max(n * 0.6, 1.5):
            out[d] = round(out[d] / n, 4)
    return out


def latest_year(div: dict[str, float]) -> dict[str, float]:
    """最後の権利落ち日までの約1年の配当（日にちが前後しても、同じ月の分を2回数えない）。"""
    last = date.fromisoformat(max(div)) if div else None
    return {k: div[k] for k in sorted(div) if (last - date.fromisoformat(k)).days <= 340}


def guess_when(div: dict[str, float]) -> list[str]:
    """最後の権利落ち日までの約1年の、基準日の月（月末でなければ日も）。"""
    out = []
    for k in latest_year(div):
        ex = date.fromisoformat(k)
        settle = ex + timedelta(days=1)
        while not trading_day(settle):
            settle += timedelta(days=1)
        if settle.month != ex.month or settle == business_day_on_or_before(date(ex.year, ex.month, monthrange(ex.year, ex.month)[1]), TZ):
            out.append(str(ex.month))
        else:
            out.append(f"{ex.month}-{next((d for d in (10, 15, 20, 25) if d >= settle.day), 25)}")
    return sorted(set(out), key=lambda w: int(w.partition("-")[0]))


@cache
def fiscal_ends() -> dict[str, int]:
    """会社ごとの決算の月（fiscal_end.json）。EDINET（金融庁）の提出者の一覧から作った。"""
    d = load_plain(ROOT / "fiscal_end.json").get("months", {})
    return {cid: int(m) for m, ids in d.items() for cid in ids.split()}


def guess_end(when: list[str]) -> int:
    """決算の月が書かれていない会社の見当。3月と9月なら3月、6月と12月なら12月。"""
    ms = [int(w.partition("-")[0]) for w in when]
    return next((m for m in (3, 12, 2, 1) if m in ms), max(ms))


def stats(px: list[tuple[str, float]], div: dict[str, float], end_month: int, today: date, since: int = 0) -> dict:
    ys = yearly(div, end_month, today, since)
    up, keep = streak(ys)
    evs = around(px, div)
    now = px[-1][1]
    year_ago = [v for d, v in px if d >= (today - timedelta(days=365)).isoformat()]
    s = {"price": now, "price_day": px[-1][0], "years": ys[-6:], "up": up, "keep": keep, "top": max(len(ys) - 1, 0), "times": len(evs),
         "events": [[e["ex"], e["day"], e["swing"], e["fill"]] for e in evs],
         "end": end_month, "when": guess_when(div),
         "year": round(sum(latest_year(div).values()), 3),   # この1年に出た配当
         "paid": round(sum(v for k, v in div.items() if ys and k > f"{ys[-1][0]}-{end_month:02d}-31"), 3),   # 終わっていない年度の、もう権利が落ちた分
         "chg": round(now / year_ago[0] - 1, 4), "high": round(now / max(year_ago) - 1, 4)}
    if evs:
        s["day"] = round(median(e["day"] for e in evs), 4)
        s["swing"] = round(median(e["swing"] for e in evs), 4)
    known = [e["fill"] for e in evs if e["fill"] != "wait"]
    if known:
        s["fill_n"], s["filled"] = len(known), sum(f is not None for f in known)
        mid = median(FILL_LIMIT if f is None else f for f in known)
        s["fill"] = None if mid >= FILL_LIMIT else mid
    return s


def tags(s: dict | None, earnings_first: bool, cut: bool = False) -> list[str]:
    """絞り込みの目印（利回りの線引きは、選んだ表示に合わせて docs/dividend.js が決める）。"""
    s = s or {}
    enough = s.get("times", 0) >= MIN_TIMES
    return [k for k, ok in (
        ("raise", s.get("up", 0) >= RAISE_YEARS and not cut),   # 今期に減らす予想の会社は入れない
        ("calm", enough and s["swing"] <= CALM),
        ("fast", s.get("fill_n", 0) >= MIN_TIMES and s["fill"] is not None and s["fill"] <= FAST_DAYS),
        ("first", earnings_first)) if ok]


def reason(s: dict, annual: float) -> str:
    """利回りが高い理由を、配当と株価の動きから自動で書く。"""
    past = [v for _, v in s.get("years", []) if v][-3:]
    if past and annual >= past[0] * 1.5:
        return f"年間の配当が{len(past)}年前の{annual / past[0]:.1f}倍に増えています"
    if s.get("chg", 0) <= -0.05:
        return f"株価が1年前より{abs(s['chg']) * 100:.0f}%下がっています"
    return "配当も株価も大きくは動いておらず、もともと利回りが高めの会社です"


def dropped(s: dict, rate: float | None) -> bool:
    """配当が増えたからではなく、株価が下がったために利回りが高く見えているか。"""
    return bool(rate and rate >= DROP_YIELD and s.get("high", 0) <= DROP_HIGH and s.get("chg", 0) <= DROP_YEAR)


# ---- 手で書いたデータ ----

def load(path: Path = SRC) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else {}


def close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.02, b * 0.01)


def per_share(x: dict, day: str, s: dict) -> dict:
    """day に確かめた配当の額を、いまの株価と同じ「分割後の1株」にそろえる。day より後に権利が落ちた分割の分だけ割る。"""
    n = factor(s.get("splits", []), day)
    if n == 1:
        return x
    cut = lambda v: v if v is None else round(v / n, 2)
    return {**x, **{k: cut(x[k]) for k in ("mid", "last", "total", "before", "year") if k in x},
            **({"pay": {k: cut(v) for k, v in x["pay"].items()}} if x.get("pay") else {}), "per": n}


def mixed(a: dict) -> bool:
    """分割前の短信で、中間は分割前、期末だけ分割後の額になっていそうか。"""
    return bool(a.get("per", 1) > 1 and a["mid"] and a["last"] is not None and a["last"] < a["mid"] * 0.7)


def usable(a: dict, s: dict) -> bool:
    before = dict((y, v) for y, v in s.get("years", [])).get(a["fy"] - 1, 0)
    return (a["total"] > 0 and not mixed(a) and (date.fromisoformat(s["price_day"]) - date.fromisoformat(a["day"])).days <= AUTO_DAYS
            and (close(before, a["before"]) or bool(a["mid"]) and close(s.get("paid", 0), a["mid"]))
            and a["total"] <= max(before, 1) * SPECIAL)


def merge(hand: dict, auto: dict, stats: dict, hold: list[str] | tuple = (), noplan: list[str] | tuple = ()) -> dict:
    """会社ごとの配当。手で書いた分と短信から読んだ分の新しいほうを使い、どちらもない会社は過去の配当だけを出す。

    短信の分は、書いてある前の年度の配当か、もう権利が落ちた中間配当が、Yahoo Finance の額と合ったときだけ使う
    （前の年度の額は、株式分割があると合わないことがある）。古い短信と、特別配当などで前の年度から大きく増えた分は使わない。
    hold は、直近1年の実績だと利回りが高く出すぎる会社（中間配当を始めた年など）。会社の予想を確かめるまで「確認中」と出す。
    額は、確かめた日のあとに株式分割があれば、分割後の1株にそろえる（per_share）。
    書いていなくても、実績の利回りが PROOF 以上なら同じ扱いにする。noplan は、会社が配当の予想を出していないと確かめた会社。"""
    out = {}
    for cid, s in stats.items():
        x, a = hand.get(cid), auto.get(cid)
        x, a = x and per_share(x, x["checked"], s), a and per_share(a, a["day"], s)
        if a and not usable(a, s):
            a = None
        if a and (not x or a["day"] > x["checked"]):
            y, m = a["fy"], a["end"]
            half = [w for w in s["when"] if w != str(m)]
            pay = {f"{y}-{m:02d}": a["last"]}
            if len(half) == 1 and a["mid"]:
                h = int(half[0].partition("-")[0])
                pay[f"{y - (h > m)}-{h:02d}"] = a["mid"]
            x = {**(x or {}), "when": (x or {}).get("when") or s["when"], "end": str(m), "fy": y, "pay": pay, "year": a["total"], "source": a["source"], "checked": a["day"]}
        if not x and s.get("year") and s["when"]:
            x = {"when": s["when"], "end": str(s["end"]), "pay": {}, "year": None, **({"hold": True} if cid in hold or cid not in noplan and s["year"] >= s["price"] * PROOF else {})}
        if x and x["when"]:
            out[cid] = x
    return out


def check(items: dict, companies: dict) -> list[str]:
    bad = []
    for cid, x in items.items():
        if cid not in companies:
            bad.append(f"{cid}: companies.json にありません")
        for k in ("when", "end", "source", "checked"):
            if not x.get(k):
                bad.append(f"{cid}: {k} がありません")
        if blocked.on(x.get("source")):
            bad.append(f"{cid}: 株探などの額は規約で使えません。会社の短信や配当のページで確かめます")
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


def check_yutai(items: dict, companies: dict) -> list[str]:
    bad = []
    for cid, x in items.items():
        if cid not in companies:
            bad.append(f"優待 {cid}: companies.json にありません")
        for k in ("text", "shares", "source", "checked"):
            if not x.get(k):
                bad.append(f"優待 {cid}: {k} がありません")
        if len(x.get("text", "")) > 60:
            bad.append(f"優待 {cid}: text は60字までにします")
        try:
            for w in x.get("when", []):
                record_day(2027, w)
        except ValueError:
            bad.append(f"優待 {cid}: when の書き方が違います")
        rows = x.get("rows", [])
        if any(len(row) != len(x.get("head", [])) + 1 for row in rows):
            bad.append(f"優待 {cid}: rows の列の数が head と合いません")
        if rows and (rows[0][0] != x.get("shares") or [row[0] for row in rows] != sorted({row[0] for row in rows})):
            bad.append(f"優待 {cid}: rows は shares の株数から、少ない順に書きます")
    return bad


def stale(x: dict, events: list[dict]) -> bool:
    """額を確かめたあとに、決算の発表があったか。"""
    return bool(x.get("checked")) and any(e["status"] == "done" and e["date"] > x["checked"] for e in events)


def late_dividends(div: dict[str, float], split: dict[str, float], was: dict | None, today: date) -> dict[str, float]:
    """Yahoo が株価だけを直し、過去の配当をまだ分割前の額で返しているときに、配当も割る。
    逆に、もう直してある配当を Yahoo がもう一度割って返すこともあるので、そのときは戻す（2026-12-29に4社で起きた）。
    分割は配当の額だけを見ても分からないので、前の回に計算した同じ年度の合計（なければ直近1年の合計）と比べる。"""
    if not was or not div:
        return div
    for d, n in split.items():
        mine, theirs = dict(yearly(div, was["end"], today)), dict(map(tuple, was["years"]))
        same = [y for y in theirs if theirs[y] and mine.get(y)]
        r = mine[same[-1]] / theirs[same[-1]] if same else sum(latest_year(div).values()) / was["year"] if was.get("year") else None
        if r is None or n < 1.5:
            continue
        done = factor(was.get("splits", []), "", d) / factor(was.get("splits", []), "", (date.fromisoformat(d) - timedelta(days=SAME)).isoformat())
        if r * n / done > n ** 0.5:   # 分割前の額のまま。直っていれば、この値はほぼ1になる
            div = {k: round(v / n, 4) if k <= d else v for k, v in div.items()}
        elif done > 1 and r * n / done < n ** -0.5:   # 前の回でそろえた分割で、もう一度割られている
            div = {k: round(v * n, 4) if k <= d else v for k, v in div.items()}
    return div


def keep_splits(split: dict[str, float], was: list) -> dict[str, float]:
    """前の回に見つけた分割のうち、Yahoo の記録にないものを残す（株価だけ直って、分割の記録が載らないことがあるため）。"""
    return {**{d: n for d, n in was if not any(abs((date.fromisoformat(d) - date.fromisoformat(k)).days) <= SAME for k in split)}, **split}


def fetch(companies: dict, today: date, now: datetime | None = None) -> dict:
    """日本の会社の株価と過去の配当を、まとめて取って計算する。"""
    import yfinance as yf
    from scraper.results import settled
    now = now or datetime.now(timezone.utc)
    hand, auto = load(), load_plain(AUTO)
    old = load_plain(STATS).get("companies", {})
    jp = {i: c.get("quote") or f"{i}.T" for i, c in companies.items() if c["market"] == "JP"}
    out, failed = {}, []
    since = (today - timedelta(days=365 * 6)).isoformat()
    ids = list(jp)
    for k in range(0, len(ids), 100):
        part = ids[k:k + 100]
        try:
            d = yf.download([jp[i] for i in part], period="max", auto_adjust=False, actions=True, group_by="ticker", threads=True, progress=False)
        except Exception as e:
            print(f"取れませんでした: {str(e)[:80]}")
            d = {}
        for cid in part:
            try:
                h = d[jp[cid]]
                px = [(str(a.date()), round(float(v), 2)) for a, v in h["Close"].dropna().items() if str(a.date()) >= since]
                div = {str(a.date()): round(float(v), 4) for a, v in h["Dividends"].dropna().items() if v > 0}
                split = {str(a.date()): float(v) for a, v in h["Stock Splits"].dropna().items() if 0.01 <= v <= 100}   # 桁の違う倍率は Yahoo の間違い
                recent = (today - timedelta(days=SPLIT_DAYS)).isoformat()
                listed = split
                px, div, split = adjust(drop_spikes(px), div, split, recent)
                div = late_dividends(div, {d: n for d, n in listed.items() if d >= recent and split.get(d) == n}, old.get(cid), today)
                div = fix_split(div, split)
                # 取引時間中の値は終値ではないので使わない（分割は、その日の値も見て先に直してある）
                px = [(d, round(v, 2)) for d, v in px if settled(date.fromisoformat(d), jp[cid], now)]
                if len(px) < 30 or (today - date.fromisoformat(px[-1][0])).days > 12:
                    raise ValueError("株価が古いか、足りません")
                out[cid] = company_stats(cid, px, div, hand, auto, today)
                split = keep_splits(split, old.get(cid, {}).get("splits", []))
                if out[cid] and (late := sorted([d, n] for d, n in split.items() if d >= recent)):
                    out[cid]["splits"] = late
            except Exception:   # 1社の失敗で全体を止めない。前回の結果を残す
                failed.append(cid)
                if cid in old:
                    out[cid] = old[cid]
    print(f"配当と株価の記録: {len(jp) - len(failed)}社を計算、{len(failed)}社は取れず {' '.join(failed[:10])}")
    if len(failed) > len(jp) / 2:
        raise SystemExit("半分以上の会社が取れなかったので、前回の結果を残します")
    return {k: v for k, v in out.items() if v}


def company_stats(cid: str, px: list, div: dict, hand: dict, auto: dict, today: date) -> dict | None:
    """配当を出していない会社は None。"""
    recent = {k: v for k, v in div.items() if k > (today - timedelta(days=400)).isoformat()}
    if not recent and cid not in hand:
        return None
    x = hand.get(cid, {})
    end = int(x.get("end") or auto.get(cid, {}).get("end") or fiscal_ends().get(cid) or guess_end(guess_when(div)))
    return stats(px, div, end, today, x.get("since", 0))


def warn_due(cid: str, warn: dict, seen: dict, today: date) -> bool:
    """利回りが高い理由を調べる番か。seen は、調べたが理由が見つからなかった会社と、調べた日。"""
    day = warn[cid]["checked"] if cid in warn else seen.get(cid)
    return not day or (today - date.fromisoformat(day)).days > WARN_DAYS


def gifts_due(yutai: dict, items: dict, today: date, pages: dict | None = None) -> list[tuple[date, str]]:
    """優待を確かめ直す番の会社。権利の日が近い順。
    pages（gift_pages.json）があれば、出典のページが確かめたときと同じだと機械で分かる会社は、1年に1回だけにする。"""
    from scraper.gift_watch import same_as_before
    out = []
    for cid, g in yutai.items():
        if cid in items:
            last = next_right(items[cid]["when"], today)[1]
            same = pages and same_as_before(pages, cid, g["source"], today) and (today - date.fromisoformat(g["checked"])).days <= GIFT_YEAR
            if not same and (last - today).days <= GIFT_DAYS and (last - date.fromisoformat(g["checked"])).days > GIFT_DAYS:
                out.append((last, cid))
    return sorted(out)


def split_since(s: dict | None, day: str) -> bool:
    """day のあとに株式分割の権利が落ちたか。優待の株数は会社ごとに直し方が違うので、確かめ直すまで優待込みの利回りを出さない。"""
    return factor((s or {}).get("splits", []), day) != 1


def load_hold(path: Path = SRC) -> tuple[list[str], list[str]]:
    d = load_plain(path)
    return d.get("hold", []), d.get("noplan", [])


def load_plain(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main(argv: list[str]) -> int:
    items = load()
    conf = {c["id"]: c for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    if "--check" in argv:
        yutai = load(YUTAI)
        bad = check(items, conf) + check_yutai(yutai, conf)
        print("\n".join(bad) or f"問題ありません（配当{len(items)}社、優待{len(yutai)}社）")
        return bool(bad)
    if "--todo" in argv:
        events = json.loads((ROOT / "docs" / "data" / "earnings.json").read_text(encoding="utf-8"))["events"]
        auto = load_plain(AUTO)
        for cid, x in items.items():   # 新しい短信から自動で読めた会社は、手で直さなくてよい
            x = {**x, "checked": max(x["checked"], auto.get(cid, {}).get("day", ""))}
            if stale(x, [e for e in events if e["company"] == cid]):
                print(f"{cid} {conf[cid]['name']}  確かめた日 {x['checked']}  {x['source']}")
        stats = load_plain(STATS).get("companies", {})
        for cid, g in load(YUTAI).items():
            if split_since(stats.get(cid), g["checked"]):
                print(f"{cid} {conf[cid]['name']}  確かめたあとに株式分割。優待の株数が分割後の数か確かめて、checked を直す  {g['source']}")
        for cid, x in merge(items, auto, stats, *load_hold()).items():
            if x.get("hold"):
                print(f"{cid} {conf[cid]['name']}  会社の予想が未確認（確かめたら companies に書き、hold にあれば外す。予想を出していない会社は noplan に書く）")
        return 0
    today = datetime.now(timezone(timedelta(hours=9))).date()
    if "--gifts-seen" in argv:
        from scraper import gift_watch as gw
        ids, state = argv[argv.index("--gifts-seen") + 1:], gw.load_state()
        if unknown := [x for x in ids if x not in conf]:
            raise SystemExit(f"companies.json にない会社です: {'、'.join(unknown)}")
        gw.save({**state, "seen": {**state.get("seen", {}), **{x: today.isoformat() for x in ids}}})
        return 0
    if "--gifts" in argv:
        from scraper import gift_watch as gw
        yutai, state = load(YUTAI), gw.load_state()
        limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 10_000
        changed = gw.waiting(state, yutai)
        due = [(last, cid) for last, cid in gifts_due(yutai, merge(items, load_plain(AUTO), load_plain(STATS)["companies"]), today, state) if cid not in changed]
        # 優待を載せている会社の変更を先に、次に新しく優待を始めたかもしれない会社、最後に権利の日が近い会社
        rows = [f"{cid} {conf[cid]['name']}  {'ページが変わった' if cid in yutai else '優待のお知らせ（まだ載せていない会社）'} {changed[cid]['day']}: "
                f"{' / '.join(changed[cid]['text']) or '前にあった文が多く消えた'}  {yutai[cid]['source'] if cid in yutai else conf[cid]['ir_url']}"
                for cid in sorted(changed, key=lambda x: (x not in yutai, changed[x]["day"], x))]
        rows += [f"{cid} {conf[cid]['name']}  権利付き最終日 {last}  確かめた日 {yutai[cid]['checked']}  {yutai[cid]['source']}" for last, cid in due]
        print("\n".join(rows[:limit]))
        same = sum(gw.same_as_before(state, cid, g["source"], today) for cid, g in yutai.items())
        print(f"（変わった会社 {len(changed)}、権利の日が近い会社 {len(due)}、今回は回らない会社 {max(0, len(rows) - limit)}。"
              f"機械の見張り: {state.get('read_at', 'まだ')}、優待{len(yutai)}社のうち{same}社を読めている）")
        return 0
    if "--drops" in argv:   # 株価の下げで利回りが高く見えている会社。理由を確かめて dividend_warn.json に書く
        stats, warn, seen = load_plain(STATS)["companies"], load(WARN), load_plain(WARN).get("seen", {})
        warn = {**load_plain(WARN).get("why", {}), **warn}
        out = []
        for cid, x in merge(items, load_plain(AUTO), stats, *load_hold()).items():
            s = stats.get(cid)
            rate = s and not x.get("hold") and (x.get("year") or s["year"]) / s["price"]
            if s and rate and (dropped(s, rate) or rate >= HIGH) and ("--new" not in argv or warn_due(cid, warn, seen, today)):
                out.append((-rate, f"{cid} {conf[cid]['name']}  利回り{rate:.1%}  高値から{s['high']:.0%}  1年で{s['chg']:.0%}  {'下げ' if dropped(s, rate) else ''} {'書いてある' if cid in warn else ''}"))
        print("\n".join(t for _, t in sorted(out)))
        return 0
    out = fetch(conf, today)
    STATS.write_text(json.dumps({"generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "companies": out}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
