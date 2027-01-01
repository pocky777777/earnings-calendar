"""会社ごとのページに入れる、その会社だけの記録（売上と利益の5期分、発表日のくせ、配当のほかの会社との比較）。

どれも手元のデータから計算できることだけを書き、比べた会社の数と期間を必ず書く。足りないときは何も出さない。
良い・悪いの評価や、売り買いを勧める言葉は書かない。計算のしかたの説明は docs/learn/numbers.html にまとめる。
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
YEARS = ("Prior4Year", "Prior3Year", "Prior2Year", "Prior1Year", "CurrentYear")
AGO = ("4期前", "3期前", "2期前", "1期前")
MIN_TERMS = 2    # 売上と利益の表を出すのに要る期の数
MIN_PEERS = 5    # 比べる相手がこれより少ないときは比べない
JUMP = 3.0       # 隣の期と売上がこの倍率より変わっていたら、数え方が変わった可能性を書く
SAME_SEASON = 25  # 前の年の同じ時期の発表とみなす日数のずれ
DOW = "月火水木金土日"
EDINET = '<a href="https://disclosure2.edinet-fsa.go.jp/" rel="noopener">EDINET</a>'


def load(path: Path = ROOT / "edinet.json") -> dict[str, dict]:
    """会社の id → {fy, rev: [古い順], ni: [古い順]}。最新の期から続けて2期以上（最大5期）、売上と純利益がそろう会社だけ。"""
    if not path.exists():
        return {}
    out = {}
    for cid, doc in json.loads(path.read_text(encoding="utf-8"))["companies"].items():
        y = doc.get("year") or {}
        rev, ni = ([y.get(k, {}).get(f"{n}Duration") for n in YEARS] for k in ("rev", "ni"))
        n = 0   # 最新の期からさかのぼって、両方の数字がある期の数（上場したばかりの会社は少ない）
        while n < 5 and (rev[4 - n] or 0) > 0 and ni[4 - n] is not None:
            n += 1
        if n < MIN_TERMS or not y.get("fy"):
            continue
        out[cid] = {"fy": y["fy"], "rev": rev[-n:], "ni": ni[-n:]}
    return out


def yen(v: float) -> str:
    """円を、兆・億・百万の読みやすい形に。"""
    a, s = abs(v), "−" if v < 0 else ""
    if a >= 1e12:
        return f"{s}{a / 1e12:,.2f}兆円"
    if a >= 1e10:
        return f"{s}{a / 1e8:,.0f}億円"
    return f"{s}{a / 1e8:,.1f}億円" if a >= 1e8 else f"{s}{a / 1e6:,.0f}百万円"


def margin(g: dict) -> float:
    return g["ni"][-1] / g["rev"][-1]


def growth(g: dict) -> float:
    return g["rev"][-1] / g["rev"][0]


def growth_text(name: str, category: str, g: dict, peers: list[dict]) -> str:
    fy = date.fromisoformat(g["fy"])
    rev, ni = g["rev"], g["ni"]
    n = len(rev)
    up = sum(b > a for a, b in zip(ni, ni[1:]))
    red = sum(x < 0 for x in ni)
    best = max(range(n), key=lambda i: ni[i])
    when = ("最新の期", *reversed(AGO))[n - 1 - best]
    text = (f"{name}の売上高は、最新の{fy.year}年{fy.month}月期が{yen(rev[-1])}で、{n - 1}期前の{yen(rev[0])}の{growth(g):.2f}倍です。"
            f"純利益は{yen(ni[-1])}で、")
    if n > 2:
        text += f"前の期より増えたのは{n - 1}回のうち{up}回{f'、赤字だった期は{n}期のうち{red}回' if red else ''}です。"
    else:
        text += f"前の期は{yen(ni[0])}でした。"
    text += f"純利益がいちばん多かったのは{when}です。" if max(ni) > 0 and n > 2 else ""
    if len(peers) >= MIN_PEERS:
        mid, own = median(map(margin, peers)), margin(g)
        word = "上回っています" if own > mid else "下回っています"
        text += (f"売上のうち純利益として残った割合は{own * 100:.1f}%".replace("-", "−")
                 + f"で、同じ分野「{category}」のほか{len(peers)}社の真ん中の値{mid * 100:.1f}%".replace("-", "−")
                 + f"を{word}。")
    same = [p for p in peers if len(p["rev"]) == n]   # 伸びは、同じ期の数どうしで比べる
    if len(same) >= MIN_PEERS:
        rank = 1 + sum(growth(p) > growth(g) for p in same)
        text += f"{n - 1}期の売上の伸びは、数字がそろう同じ分野の{len(same) + 1}社の中で{rank}番目です。"
    return text


def growth_section(name: str, category: str, g: dict | None, peers: list[dict], bank: bool = False) -> str:
    """売上と純利益の5期分の表。"""
    if not g:
        return ""
    fy = date.fromisoformat(g["fy"])
    top = max(g["rev"])
    rows = "".join(
        f'<tr><th scope="row">{label}</th><td class="dc-bar"><i style="width: {r / top * 100:.0f}%"></i></td><td><b>{yen(r)}</b></td><td>{yen(n)}</td><td>{f"{n / r * 100:.1f}%".replace("-", "−")}</td></tr>'
        for label, r, n in zip((*AGO[5 - len(g["rev"]):], f"{fy.year}年{fy.month}月期"), g["rev"], g["ni"]))
    jump = any(max(a, b) / min(a, b) > JUMP for a, b in zip(g["rev"], g["rev"][1:]))
    note = "売上が大きく変わった期があります。合併や会計の方法、決算期の変更で、前の期と単純に比べられないことがあります。" if jump else ""
    note += "銀行や保険などの会社では、売上高の代わりに経常収益や営業収益の数字を載せています。" if bank else ""
    return f"""
      <section class="panel" aria-labelledby="grow-h">
        <div class="panel-head"><h2 id="grow-h">{escape(name)}の売上と利益の{len(g["rev"])}期分</h2></div><p class="sec-lead">{escape(growth_text(name, category, g, peers))}</p>
        <div class="scroll-x"><table class="dc-table grow"><thead><tr><th>期</th><th class="dc-bar"></th><th>売上高</th><th>純利益</th><th>純利益の割合</th></tr></thead><tbody>{rows}</tbody></table></div>
        <p class="note">{note}有価証券報告書（出典：{EDINET}）の数字から作成。</p>
      </section>"""


def seasons(days: list[date]) -> list[list[date]]:
    """発表日を、1年のうちの同じ時期ごとにまとめる（古い順）。"""
    groups: list[list[date]] = []
    for d in sorted(days):
        for g in groups:
            gap = abs((d.replace(year=2000) if (d.month, d.day) != (2, 29) else date(2000, 2, 29)).timetuple().tm_yday - g[-1].replace(year=2000).timetuple().tm_yday)
            if min(gap, 366 - gap) <= SAME_SEASON and d - g[-1] > timedelta(days=200):
                g.append(d)
                break
        else:
            groups.append([d])
    return groups


def shift(g: list[date]) -> int:
    """同じ時期の発表が、年によって何日ずれたか。"""
    n = [d.replace(year=2000).timetuple().tm_yday for d in g]
    gap = max(n) - min(n)
    return min(gap, 366 - gap)


def days_section(name: str, category: str, days: list[date], nxt: date | None, sure: bool, same_day: int, same_cat: list[str]) -> str:
    """発表日のくせ。days は終わった決算の発表日（日本の日付）、same_day は次の予定日に発表するほかの会社の数。"""
    days = sorted(set(days))
    text = []
    dow, n = Counter(d.weekday() for d in days).most_common(1)[0] if days else (0, 0)
    if len(days) < 3:   # 上場したばかりの会社や、発表日をさかのぼれない会社
        was = "と".join(f"{d.year}年{d.month}月{d.day}日（{DOW[d.weekday()]}）" for d in days)
        text.append(f"当サイトで確かめられた{name}の決算の発表日は、{was}です。" if days else f"{name}の過去の決算の発表日は、まだ確かめられていません。")
    elif n * 2 >= len(days):
        text.append(f"{name}の決算は、記録のある{len(days)}回のうち{n}回が{DOW[dow]}曜日の発表でした。")
    groups = [g for g in seasons(days) if len(g) >= 2]
    if groups:
        gap = max(map(shift, groups))
        text.append(f"同じ時期の発表日を前の年と比べると、ずれは{'ありません' if gap == 0 else f'いちばん大きくて{gap}日'}{'' if gap == 0 else 'です'}。")
    if nxt and same_day:
        also = f"同じ分野では{'、'.join(same_cat[:3])}{'など' + str(len(same_cat)) + '社' if len(same_cat) > 3 else ''}も同じ日です。" if same_cat else f"同じ分野「{category}」で同じ日に発表する会社は、いまのところありません。"
        text.append(f"次の{'予定日' if sure else '予想日'}の{nxt.month}月{nxt.day}日は、当サイトに載せている会社のうち、ほかに{same_day}社の発表が重なる見込みです。{also}")
    if not text or (not days and len(text) < 2):
        return ""
    rows = "".join(f'<tr><th scope="row">{g[-1].month}月ごろ</th><td>{"、".join(f"{d.year}年{d.month}月{d.day}日（{DOW[d.weekday()]}）" for d in g[-3:])}</td></tr>'
                   for g in sorted(groups, key=lambda g: (g[-1].month, g[-1].day)))
    table = f'<table class="dc-table"><thead><tr><th>時期</th><th>これまでの発表日</th></tr></thead><tbody>{rows}</tbody></table>' if rows else ""
    return f"""
      <section class="panel" aria-labelledby="days-h">
        <div class="panel-head"><h2 id="days-h">{escape(name)}の{"決算は、いつも何日ごろ？" if len(days) >= 3 else "決算の発表日の記録"}</h2></div><p class="sec-lead">{escape("".join(text))}</p>{table}
      </section>"""


def peer_section(name: str, category: str, own: int, peers: list[tuple[str, list[dict]]]) -> str:
    """値動きの記録が少ない会社に出す、同じ分野の会社の記録。own はこの会社の記録の回数、peers は（会社の名前, 直近の結果）。"""
    rs = [(who, r) for who, v in peers for r in v if "change" in r]
    firms = len({who for who, _ in rs})
    if firms < MIN_PEERS or len(rs) < 15:
        return ""
    moves = [r["change"] for _, r in rs]
    who, big = max(rs, key=lambda x: abs(x[1]["change"]))
    d = date.fromisoformat(big["react_date"])
    text = (f"{name}の決算後の値動きは、記録が{f'まだ{own}回しか' if own else 'まだ'}ありません。代わりに、同じ分野「{category}」のほか{firms}社の直近の決算{len(rs)}回を数えると、"
            f"発表のあとに上がったのは{sum(x > 0 for x in moves) / len(moves) * 100:.0f}%、値動きの大きさは真ん中の値で{median(map(abs, moves)) * 100:.1f}%でした。"
            + f"いちばん大きく動いたのは、{d.year}年{d.month}月{d.day}日の{who}（{big['change'] * 100:+.1f}%）です。".replace("-", "−"))
    return f"""
      <section class="panel" aria-labelledby="mate-h">
        <div class="panel-head"><h2 id="mate-h">同じ分野の会社は、決算でどのくらい動く？</h2></div><p class="sec-lead">{escape(text)}</p>
        <p class="note">過去の記録で、次の決算での動きを示すものではありません。<a href="../learn/numbers.html#habit">数え方</a></p>
      </section>"""


def dividend_text(r, rows: list, drops: float) -> str:
    """配当・優待のページの、ほかの会社との比較。rows は同じページを作る会社全部、drops は全部の会社の権利落ち日の値動きの真ん中の値。"""
    name, out = r.c["name"], []
    same = [q for q in rows if q.key == r.key and q.rate]
    ind = [q for q in rows if q.c.get("industry", "chip") == r.c.get("industry", "chip") and q.rate]
    if r.rate and len(same) >= 10:
        rank = 1 + sum(q.rate > r.rate for q in same)
        mid = median(q.rate for q in same)
        out.append(f"{name}の配当の利回り{r.rate * 100:.2f}%は、同じ月に権利が付く{len(same)}社の中で高いほうから{rank}番目です（真ん中の値は{mid * 100:.2f}%）。")
    if r.rate and len(ind) >= 10:
        rank = 1 + sum(q.rate > r.rate for q in ind)
        out.append(f"同じ業種の{len(ind)}社の中では{rank}番目です。")
    up = r.s.get("up", 0)
    runs = [q.s.get("up", 0) for q in rows if q.s.get("years")]
    if up >= 2 and runs:
        out.append(f"{up}年続けて増配している会社は、{len(runs)}社のうち{sum(x >= up for x in runs)}社です（{up}年より長い会社も含みます）。")
    ev = [e[1] for e in r.s.get("events", []) if e[1] is not None]
    if len(ev) >= 4:
        own = median(ev)
        word = "大きく" if own < drops - 0.003 else "小さく" if own > drops + 0.003 else ""
        out.append(f"権利落ち日の値動きの真ん中の値は{own * 100:+.1f}%で、配当のページがある会社全体の{drops * 100:+.1f}%".replace("-", "−")
                   + (f"より下げ方が{word}なっています。" if word else "とほぼ同じです。"))
    return "".join(out)
