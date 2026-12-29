"""株式分割で、株価と配当の「1株」がそろわなくなるのを直す計算。

日本の会社の分割は、効力が出る日の数日前の権利落ち日に、株価だけが先に下がる（2027-01-01の分割なら2026-12-29）。
Yahoo Finance が過去の株価と配当を直すのは遅れることがあり、その間は「分割後の株価 ÷ 分割前の配当」で利回りが何倍にも見え、
値動きも −50% や −67% になってしまう。そこで、1日で半分以下になる動きを分割とみなして、前の日までの株価と配当を直す。
東京市場は値幅の制限があり、200円以上の株が1日でここまで下がることはないので、暴落と取り違えない。
"""
from __future__ import annotations

from datetime import date, timedelta

FALL = 1.7        # 前の日の終値が、その日の何倍以上なら分割を疑うか
NEAR = 0.15       # 整数の倍率（2、3、5…）と、これより離れていれば分割とみなさない
MIN_PRICE = 200   # これより安い株は、値幅の制限の中でも半分になることがあるので、Yahoo に分割の記録があるときだけ直す
SPIKE = 5         # 前の日と次の日の両方の何倍以上なら、株価の間違いとみなすか
SAME = 10         # Yahoo の分割の日付が、株価の下がった日とこの日数まで違っても、同じ分割とみなす


def _days(a: str, b: str) -> int:
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def drop_spikes(px: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """1日だけ桁の違う、間違った株価を除く。最後の日は、前の日とだけ比べる。"""
    out: list[tuple[str, float]] = []
    for i, (d, v) in enumerate(px):
        near = ([out[-1][1]] if out else []) + ([px[i + 1][1]] if i + 1 < len(px) else [])
        if out and all(v > n * SPIKE for n in near):
            continue
        out.append((d, v))
    return out


def unadjusted(px: list[tuple[str, float]], known: dict[str, float], since: str) -> dict[str, float]:
    """まだ過去の株価に反映されていない分割。{権利落ち日: 倍率}。known は Yahoo の分割の記録。"""
    out = {}
    for (_, was), (d, now) in zip(px, px[1:]):
        if d < since or was < now * FALL:
            continue
        n = round(was / now)
        listed = any(_days(d, k) <= SAME and abs(v / n - 1) < 0.01 for k, v in known.items())
        if abs(was / now / n - 1) <= NEAR and (was >= MIN_PRICE or listed):
            out[d] = float(n)
    return out


def factor(splits, after: str, until: str = "9999") -> float:
    """after の日より後、until の日までに権利が落ちた分割の倍率をかけ合わせる。"""
    f = 1.0
    for d, n in splits:
        if after < d <= until:
            f *= n
    return f


def adjust(px: list[tuple[str, float]], div: dict[str, float], known: dict[str, float], since: str) -> tuple[list[tuple[str, float]], dict[str, float], dict[str, float]]:
    """(株価, 配当, 分割の記録) を、いちばん新しい分割のあとの1株にそろえる。権利落ち日が分割と同じ配当は、分割前の株数に出る。"""
    new = unadjusted(px, known, since)
    if not new:
        return px, div, dict(known)
    items = sorted(new.items())
    px = [(d, round(v / factor(items, d), 4)) for d, v in px]
    before = lambda d: (date.fromisoformat(d) - timedelta(days=1)).isoformat()   # 分割と同じ日の配当も割る
    div = {d: round(v / factor(items, before(d)), 4) for d, v in div.items()}
    rest = {k: v for k, v in known.items() if not any(_days(d, k) <= SAME for d in new)}
    return px, div, {**rest, **new}
