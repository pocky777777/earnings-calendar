"""会社ページの「決算後の値動きのくせ」。docs/data/results.json から計算できることだけを書く。

- 予想を上回ったときと下回ったときの、発表後の値動きの違い
- 値動きの大きさを、同じ分野の会社の平均と比べる

どれも直近8回までの記録で、記録が MIN_TIMES 回に満たない会社には出さない（たまたまの動きを「くせ」に見せないため）。
回数は必ず書く。1回ごとの値動きの棒は、すぐ上の「過去の決算と株価の反応」の表にあるので、ここでは出さない。
"""
from __future__ import annotations

from html import escape

MIN_TIMES = 4   # 値動きの記録がこれより少ない会社には出さない（比べる相手の会社も同じ）
MIN_PEERS = 5   # 比べる相手がこれより少ない分野では、平均と比べない


def size(rs: list[dict]) -> float | None:
    """決算後の値動きの大きさ（上げ下げの向きを除いた平均）。記録が少なければ None。"""
    moves = [abs(r["change"]) for r in rs if "change" in r]
    return sum(moves) / len(moves) if len(moves) >= MIN_TIMES else None


def signed(x: float) -> str:
    return f"{x * 100:+.1f}%".replace("-", "−")


def direction(rs: list[dict]) -> str:
    """「上がったのは3回、下がったのは1回」。動かなかった回があれば書き足す。"""
    up, down = sum(r["change"] > 0 for r in rs), sum(r["change"] < 0 for r in rs)
    flat = len(rs) - up - down
    return f"上がったのは{up}回、下がったのは{down}回" + (f"、変わらなかったのは{flat}回" if flat else "")


def by_forecast(rs: list[dict]) -> tuple[str, str]:
    """予想を上回ったとき・下回ったときの（文, 棒の行）。予想の分かる記録が少なければ空。"""
    known = [r for r in rs if "change" in r and r.get("eps")]
    if len(known) < MIN_TIMES:
        return "", ""
    groups = [(label, [r for r in known if r["eps"] == key]) for key, label in (("beat", "上回った"), ("miss", "下回った"))]
    text = f"市場予想と比べられる直近{len(known)}回の決算を分けてみました。"
    for label, g in groups:
        text += f"1株利益が予想を{label}のは{len(g)}回で、そのあと株価が{direction(g)}です。" if g else f"予想を{label}決算はありません。"
    avgs = [(label, len(g), sum(r["change"] for r in g) / len(g)) for label, g in groups if g]
    top = max([0.01] + [abs(a) for _, _, a in avgs])
    rows = ""
    for label, n, a in avgs:
        way = "down" if a < 0 else "up"
        rows += (f'<tr><th scope="row">{label}とき<span class="muted small">{n}回{"の平均" if n > 1 else "だけ"}</span></th>'
                 f'<td class="pr-bar"><span class="react-bar" aria-hidden="true"><i class="{way}" style="width: {abs(a) / top * 50:.0f}%"></i></span></td>'
                 f'<td class="pr-move"><b class="{way}">{signed(a)}</b></td></tr>')
    return text, rows


def against_peers(name: str, category: str, rs: list[dict], peers: list[list[dict]]) -> tuple[str, str]:
    """同じ分野の会社と比べた、値動きの大きさの（文, 棒の行）。"""
    own = size(rs)
    others = [s for s in map(size, peers) if s is not None]
    if own is None or len(others) < MIN_PEERS:
        return "", ""
    n = sum("change" in r for r in rs)
    avg = sum(others) / len(others)
    word = "より大きめ" if own > avg * 1.2 else "より小さめ" if own < avg / 1.2 else "と同じくらい"
    rank = 1 + sum(s > own for s in others)
    text = (f"決算後の値動きの大きさは直近{n}回の平均で{own * 100:.1f}%。同じ分野「{category}」のほか{len(others)}社の平均{avg * 100:.1f}%{word}で、"
            f"この会社を入れた{len(others) + 1}社の中では{rank}番目の大きさです。")
    top = max(own, avg) or 1
    rows = "".join(
        f'<tr><th scope="row">{escape(label)}<span class="muted small">{note}</span></th>'
        f'<td class="pr-bar"><span class="size-bar{cls}" aria-hidden="true"><i style="width: {v / top * 100:.0f}%"></i></span></td>'
        f'<td class="pr-move"><b>{v * 100:.1f}%</b></td></tr>'
        for label, note, v, cls in ((name, f"直近{n}回の平均", own, ""), ("同じ分野の平均", f"ほか{len(others)}社", avg, " other")))
    return text, rows


def section(name: str, category: str, rs: list[dict], peers: list[list[dict]]) -> str:
    """会社ページに入れるHTML。rs はこの会社の直近の結果、peers は同じ分野の会社それぞれの直近の結果。"""
    if size(rs) is None:
        return ""
    blocks = [("予想を上回ると、株価は上がる？", *by_forecast(rs)), ("同じ分野の会社より動きやすい？", *against_peers(name, category, rs, peers))]
    inner = "".join(f'<h3>{title}</h3><p class="sec-lead">{escape(text)}</p><table class="past-table habit"><tbody>{rows}</tbody></table>'
                    for title, text, rows in blocks if text)
    if not inner:
        return ""
    return f"""
      <section class="panel" aria-labelledby="habit-h">
        <div class="panel-head"><h2 id="habit-h">{escape(name)}の決算後の値動きのくせ</h2></div>{inner}
        <details class="note"><summary>数字の見方</summary><p>すぐ上の「過去の決算と株価の反応」に載せた、直近8回までの決算から計算しています。値動きの大きさは、上げと下げの向きを除いて平均したものです。記録が{MIN_TIMES}回に満たない会社は、比べる相手に入れていません。過去の値動きの記録で、次の決算での動きを示すものではありません。</p></details>
      </section>"""
