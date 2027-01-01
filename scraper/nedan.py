"""「株価の目安」の見せ方。会社ページ・決算速報に入れる部分と、銘柄を探すページ（docs/nedan.html）。計算は scraper/valuation.py。

売り買いを勧める言葉は使わない（tests/test_valuation.py が見る）。計算できない会社は、その理由を書く。
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path

from scraper import pages as p
from scraper.valuation import WHY

FILE = "nedan.html"
DATA = "valuation.json"
UNIT = {"JPY": "円", "USD": "ドル", "EUR": "ユーロ", "KRW": "ウォン", "TWD": "台湾ドル", "HKD": "香港ドル", "CNY": "元", "GBp": "ペンス", "GBP": "ポンド",
        "CHF": "フラン", "SEK": "クローナ", "NOK": "クローネ", "DKK": "クローネ", "CAD": "カナダドル", "AUD": "豪ドル", "PLN": "ズロチ", "INR": "ルピー", "SGD": "シンガポールドル", "TRY": "リラ"}
NAMES = ("弱気", "普通", "強気")
ZONES = {"under": "弱気の目安より下", "low": "弱気と普通のあいだ", "high": "普通と強気のあいだ", "over": "強気の目安より上"}
MEAN_PEER = {"under": "同じ分野の会社と比べて低いPERです。", "low": "同じ分野の中では低めのPERです。", "high": "同じ分野の中では高めのPERです。", "over": "同じ分野の会社と比べて高いPERです。"}
MEAN = {"under": "過去の年度末と比べて低いPERです。", "low": "過去の年度末と比べて低めのPERです。", "high": "過去の年度末と比べて高めのPERです。", "over": "過去の年度末と比べて高いPERです。"}
SOURCE = ('業績とPERは、各社が国に出した有価証券報告書・半期報告書（出典：<a href="https://disclosure2.edinet-fsa.go.jp/" rel="noopener">EDINET</a>（金融庁）。'
          '<a href="https://www.digital.go.jp/resources/open_data/public_data_license_v1.0" rel="noopener">公共データ利用規約（第1.0版）</a>）の数字を加工して作成しています。いまの株価は Yahoo Finance によります。')


def load(docs: Path) -> dict[str, dict]:
    path = docs / "data" / DATA
    vals = json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else {}
    return vals


def money(v: float, cur: str) -> str:
    """いまの株価や1株利益。"""
    s = f"{v:,.0f}" if cur in ("JPY", "KRW") and abs(v) >= 1000 else f"{v:,.1f}" if abs(v) >= 1000 else f"{v:,.2f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".") if cur in ("JPY", "KRW") else s
    return s + UNIT.get(cur, " " + cur)


def rough(v: float) -> float:
    """目安の株価は上から3けたに丸める（細かい数字は、確かさを大きく見せてしまうため）。"""
    return float(f"{v:.3g}")


def about(v: float, cur: str) -> str:
    v = rough(v)
    return f"{v:,.0f}{UNIT.get(cur, ' ' + cur)}" if v >= 100 or v == int(v) else f"{v:,.4g}{UNIT.get(cur, ' ' + cur)}"


def sign(x: float) -> str:
    return f"{x * 100:+.0f}%".replace("-", "−") if abs(x) >= 0.1 else f"{x * 100:+.1f}%".replace("-", "−")


def way(x: float) -> str:
    return "up" if x > 0 else "down" if x < 0 else ""


def gaps(g: dict) -> list[float]:
    return [rough(x) / g["price"] - 1 for x in g["prices"]]


def big(v: float, cur: str) -> str:
    """売上や利益の大きな金額。"""
    a, unit = abs(v), UNIT.get(cur, " " + cur)
    for size, word in ((1e12, "兆"), (1e8, "億"), (1e4, "万")):
        if a >= size:
            x = v / size
            return (f"{x:,.0f}" if abs(x) >= 100 else f"{x:,.1f}" if abs(x) >= 10 else f"{x:,.2f}").replace("-", "−") + word + unit
    return f"{v:,.0f}".replace("-", "−") + unit


def quarter(last: dict) -> str:
    """{'end', 'span'} → 「2026年4〜9月」（上半期）か「2025年4月〜2026年3月」（1年）"""
    d = date.fromisoformat(last["end"])
    if d.day <= 7:   # 月の初めに終わる会社
        d = date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 1)
    n = 6 if last["span"] == "half" else 12
    a = (d.month - n) % 12 + 1
    return f"{d.year}年{a}〜{d.month}月" if a < d.month else f"{d.year - 1}年{a}月〜{d.year}年{d.month}月"


def unit(g: dict) -> str:
    return "PSR" if g.get("sales") else "PER"


def times(v: float, g: dict) -> str:
    return f"{v:g}倍" if g.get("sales") else f"{v:.1f}倍"


def bar(g: dict) -> str:
    """弱気から強気までの横のグラフ。上に「いま」、下に3つの目安。株価の移り変わりは、データの利用条件のため出さない。"""
    marks = [rough(v) for v in g["prices"]]
    lo, hi = min([g["price"], *marks]), max([g["price"], *marks])
    room = max(hi - lo, hi * 0.02) * 0.1
    at = lambda v: round((v - lo + room) / (hi - lo + 2 * room) * 100, 1)
    now, (a, b, c) = at(g["price"]), map(at, marks)
    dots = "".join(f'<i class="nd-d{k}" style="left:{x}%"></i>' for k, x in zip("abc", (a, b, c)))
    names = "".join(f'<li class="nd-t{k}"><span>{n}</span><b>{about(v, g["cur"])}</b><small>{sign(gap)}</small></li>' for k, n, v, gap in zip("abc", NAMES, g["prices"], gaps(g)))
    side = " l" if now < 16 else " r" if now > 84 else ""
    return f"""<div class="nd-bar" aria-hidden="true"><b class="nd-pin{side}" style="left:{now}%">いま {money(g["price"], g["cur"])}</b>
      <span class="nd-fill" style="left:{a}%;right:{round(100 - c, 1)}%"></span>{dots}<b class="nd-here" style="left:{now}%"></b></div><ul class="nd-to">{names}</ul>"""


def card(g: dict) -> str:
    """紺の枠。普通の目安を大きく出し、下に横のグラフを置く。"""
    gap = gaps(g)[1]
    return f"""<div class="nd-card"><div class="nd-top"><p><span>普通の目安</span><strong>{about(g["prices"][1], g["cur"])}</strong></p>
      <p><span>いまの株価 {money(g["price"], g["cur"])}</span><b>普通の目安まで {sign(gap)}</b></p><em>{ZONES[g["zone"]]}</em></div>{bar(g)}</div>"""


def ladder(g: dict) -> str:
    """強気から弱気まで、いまの株価もまぜて高い順に並べた表。"""
    now = g["psr"] if g.get("sales") else g["per"]
    rows = [(rough(v), n, times(m, g), about(v, g["cur"]), sign(gap), k) for n, v, m, gap, k in zip(NAMES, g["prices"], g["pers"], gaps(g), "abc")]
    rows.append((g["price"], "いま", times(now, g), money(g["price"], g["cur"]), "—", "now"))
    rows.sort(key=lambda r: -r[0])
    body = "".join(f'<tr class="nd-r{k}"><th scope="row">{n}</th><td>{m}</td><td><b>{v}</b></td><td>{x}</td></tr>' for _, n, m, v, x, k in rows)
    return f'<table class="nd-ladder"><thead><tr><th></th><td>{unit(g)}</td><td>株価</td><td>いまとの差</td></tr></thead><tbody>{body}</tbody></table>'


def basis_text(g: dict) -> str:
    return ("1株あたりの" if g.get("sales") else "") + ("直近1年" if g["span"] == "half" else "前の年度") + ("の売上" if g.get("sales") else "の1株利益") + "（会社の決算書類の実績）"


def per_text(g: dict) -> str:
    if g.get("peers"):
        return f"倍率は、同じ分野の{g['peers']}社のいまの{unit(g)}から計算しています。"
    return f"ふだんの{unit(g)}は、有価証券報告書にある過去{g['years']}年度の年度末の数字から計算しています。"


def reason(g: dict) -> str:
    """いつもと違う計算をした会社の、その理由。"""
    how = g.get("how")
    far = f"いまのPERは{g.get('per')}倍で、過去5年度の真ん中の{g.get('usual')}倍から大きく離れています。市場の見方が、過去と変わった可能性があります。"
    first = {"loss": "直近1年の利益が赤字で、PERが使えません。", "high": "利益がごくわずかで、PERが150倍を超えています。", "low": "いまのPERが3倍より低く、一時的な利益が入っている可能性があります。",
             "short": "赤字の年度があるなどの理由で、過去のPERが足りません。", "wide": "過去のPERの幅が広すぎて、ふだんの値が決まりません。", "far": far}
    then = ("利益の代わりに売上を使い、" if g.get("sales") else "") + ("同じ分野の会社の" if g.get("peers") else "この会社の過去の") + ("PSR（株価が1株あたりの売上の何倍か）" if g.get("sales") else "PER") + "で計算しました。"
    out = first[how] + "そこで、" + then if how else ""
    if g.get("split"):
        out += "決算書類が出たあとに株式の分割か併合があったため、1株の数字をいまの株数に直して計算しています。"
    return f'<p class="nd-why"><b>この会社の計算について</b>{out}</p>' if out else ""


def care(g: dict) -> str:
    """利益が急に変わった会社に付ける注意の印。"""
    if g.get("surge"):
        head, why = "利益が急増", f"直近1年の純利益は、過去5年度の真ん中の約{g['surge']:g}倍です。この利益が続くかどうかの見方しだいで、株価は目安より下にも上にも大きく振れやすくなります。"
    elif g.get("back"):
        head, why = "赤字から黒字に", "前の年度は赤字でした。黒字が続くかどうかの見方しだいで、株価は目安より下にも上にも大きく振れやすくなります。"
    elif g.get("how") == "loss":
        if g.get("last", {}).get("span") == "half" and g["last"].get("ni", 0) > 0:
            why = "直近1年を合計すると赤字ですが、いちばん新しい半期は黒字です。黒字が続くかどうかの見方しだいで、株価は目安より下にも上にも大きく振れやすくなります。"
            return f'<p class="nd-care"><b><span aria-hidden="true">⚠</span> 注意：直近1年は赤字</b>{why}</p>'
        head, why = "赤字", "いつ黒字になるかの見方しだいで、株価は目安より下にも上にも大きく振れやすくなります。"
    else:
        return ""
    return f'<p class="nd-care"><b><span aria-hidden="true">⚠</span> 注意：{head}</b>{why}</p>'


def answer(name: str, g: dict) -> str:
    lo, mid, hi = (about(x, g["cur"]) for x in g["prices"])
    mean = (MEAN_PEER if g.get("peers") else MEAN)[g["zone"]].replace("PER", unit(g))
    return f"{name}の株価の目安は、弱気で{lo}、普通で{mid}、強気で{hi}です。いまの株価{money(g['price'], g['cur'])}は{ZONES[g['zone']]}で、{mean}"


def business(g: dict) -> str:
    """いちばん新しい決算書類の業績。"""
    last = g.get("last")
    if not last:
        return ""

    def turned(new: float, old: float | None) -> str:
        return "" if old is None or old > 0 else "黒字になった" if new > 0 else "赤字が続く"

    body = ""
    for k, word in (("rev", "売上"), ("op", "営業利益"), ("ni", "純利益")):
        if k in last:
            yoy, note = last.get(k + "_yoy"), turned(last[k], last.get(k + "_old"))
            if last[k] <= 0 < last.get(k + "_old", 0):
                yoy, note = None, "赤字になった"
            move = f'<b class="{way(yoy)}">{sign(yoy)}</b>' if yoy is not None else f'<span class="muted small">{note}</span>' if note else "—"
            body += f"<tr><th>{word}</th><td>{big(last[k], 'JPY')}</td><td>{move}</td></tr>"
    return f'<div class="nd-biz one"><div><h3>いまの業績<small>{quarter(last)}の実績</small></h3><table><thead><tr><th></th><td>金額</td><td>前の年の同じ時期と比べて</td></tr></thead><tbody>{body}</tbody></table></div></div>'


# 過去のデータで試した結果（2026-12-30に計算。条件は README「株価の目安」）。計算のしかたを変えたら、試し直して書きかえる
TESTED = ("2025年12月末の時点で日本株 約2,440社を同じ考え方で計算し、1年後の株価と比べました。弱気から強気の間に入ったのは36%です。"
          "「普通」と1年後の株価の差は、真ん中の会社で29%でした。「株価は変わらない」と考えた場合の14%より大きく、1年後の株価を当てる力はほとんどありません。"
          "この確認では、直近1年ではなく、その時点で発表されていた前の年度の1株利益と、それまでの4年度分のPERを使いました。")

HELP = ("「普通」は、有価証券報告書に書かれている過去5年度のPER（年度末の株価で会社が計算したもの）の真ん中の値、「弱気」は低いほう2つの平均、「強気」は高いほう2つの平均を使って計算した株価です。差がとても小さい会社は、普通から1割ずつ離しています。"
        "1株利益はどれも同じで、変えているのはPERだけです。過去のPERから決められない会社は、同じ分野の会社のいまのPER（低い順に並べた下から4分の1・真ん中・上から4分の1）を、赤字の会社などは売上（PSR）を使います。PERは、株価が1株利益の何年分かを表す数字です。会社やアナリストの予想は使っていません。"
        "過去のPERが当てはまらないとき（利益が急に変わる、金利や業界の見られ方が変わるなど）は、目安から大きく外れます。"
        "株価の予想ではなく、過去のPERに当てはめるといくらになるかを見る数字です。これからの株価を約束するものでも、売り買いをすすめるものでもありません。投資の判断はご自身でお願いします。")


def section(c: dict, g: dict | None) -> str:
    """会社ページに入れる部分。"""
    if not g or ("prices" not in g and not g.get("last")):
        return ""
    name, cur = c["name"], g.get("cur") or "JPY"
    if "prices" in g:
        d = date.fromisoformat(g["day"])
        main = f"""{card(g)}<p class="nd-lead">{p.esc(answer(name, g))}</p>{care(g)}{reason(g)}
        <h3 class="nd-h3">計算の中身</h3>{ladder(g)}
        <p class="nd-formula">{basis_text(g)} <b>{money(g.get("sales") or g["eps"], cur)}</b> × {("同じ分野の" if g.get("peers") else "ふだんの") + unit(g)} <b>{times(g["pers"][1], g)}</b> ＝ 普通の目安 <b>約{about(g["prices"][1], cur)}</b></p>
        <p class="small muted">株価は{d.month}/{d.day}時点。{per_text(g)}</p>"""
    else:
        main = f'<p class="sec-lead">{p.esc(name)}の株価の目安は、計算していません。{WHY[g["why"]]}です。</p>'
    return f"""
      <section class="panel nd" aria-labelledby="nedan-h">
        <div class="panel-head"><h2 id="nedan-h">{p.esc(name)}の業績と株価の目安</h2></div>{main}{business(g)}
        <p class="note">過去のPERに当てはめた数字で、株価の予想ではありません。過去のデータで試すと、1年後の株価を当てる力はほとんどありませんでした。<a href="../learn/numbers.html#nedan">計算のしかたと、試した結果</a>（業績とPERは<a href="https://disclosure2.edinet-fsa.go.jp/" rel="noopener">EDINET</a>の数字を加工、株価は Yahoo Finance）</p>
        <p class="small"><a href="../{FILE}">株価の目安で、ほかの会社を探す</a></p>
      </section>"""


def flash_block(c: dict, g: dict | None) -> str:
    """決算速報に入れる短い部分。"""
    if not g or "prices" not in g:
        return ""
    d = date.fromisoformat(g["day"])
    return (f'<section class="panel nd"><div class="panel-head"><h2>株価の目安</h2><span class="muted small">{d.month}/{d.day}の株価で計算</span></div>'
            f'{card(g)}<p class="nd-lead">{p.esc(answer(c["name"], g))}</p>{care(g)}'
            f'<p class="small muted">{basis_text(g)}に、{("同じ分野の会社の" if g.get("peers") else "過去の") + unit(g)}をかけた計算です。売り買いをすすめるものではありません。<a href="../c/{p.esc(c["id"])}.html#nedan-h">計算のしかたを見る</a></p></section>')


TAGS = (("soon", "2週間以内に決算"), ("rev", "売上が増えている"), ("op", "営業利益が増えている"), ("ni", "純利益が増えている"),
        ("streak", "3年続けて増益"), ("roe", "ROE 10%以上"), ("div", "3年以上の連続増配"), ("gift", "株主優待あり"))
# 目的から選ぶ。（題名, 説明, 位置, 条件）
GOALS = (("次の決算が近く、利益が伸びている会社", "2週間以内に決算があり、直近の純利益が前の年より増加", "", "soon ni"),
         ("利益が伸びて、株価は目安より下", "3年続けて増益でROEも10%以上なのに、いまの株価は普通の目安より下", "under low", "streak roe"),
         ("売上も営業利益も増えている会社", "直近の決算で、前の年の同じ時期より両方が増加", "", "rev op"),
         ("増配と増益が続く会社", "3年以上の連続増配で、利益も3年続けて増加", "", "div streak"),
         ("優待があって、株価は目安より下", "株主優待があり、いまの株価は普通の目安より下", "under low", "gift"))


def tags(g: dict, up: int, gift: bool) -> list[str]:
    last = g.get("last", {})
    return [k for k, ok in (*((x, (last.get(x + "_yoy") or 0) > 0 and last.get(x, 0) > 0) for x in ("rev", "op", "ni")),
                            ("streak", g.get("streak", 0) >= 3), ("roe", g.get("roe", 0) >= 0.1), ("div", up >= 3), ("gift", gift)) if ok]


def rows(data: dict, vals: dict[str, dict], score: dict[str, dict], nexts: dict | None = None, ups: dict | None = None, gifts=()) -> list[list]:
    """探すページが読む行。注目度の高い順。"""
    out = []
    for c in data["companies"]:
        g = vals.get(c["id"])
        if not g or "prices" not in g:
            continue
        inds = [c.get("industry", "chip"), *(c.get("also") or {})]
        last = g.get("last", {})
        yoy = lambda k: round(last[k + "_yoy"], 3) if last.get(k + "_yoy") is not None and last[k] > 0 else None
        out.append([c["id"], c["name"], c["market"], inds, money(g["price"], g["cur"]), [about(x, g["cur"]) for x in g["prices"]],
                    [round(x, 3) for x in gaps(g)], g["psr"] if g.get("sales") else g["per"], g["zone"], yoy("rev"), yoy("op"), yoy("ni"),
                    2 * bool(g.get("peers")) + 4 * bool(g.get("surge")) + 8 * bool(g.get("back")) + 16 * (g.get("how") == "loss") + 32 * bool(g.get("sales")), score.get(c["id"], {}).get("score", 0),
                    " ".join(tags(g, (ups or {}).get(c["id"], 0), c["id"] in gifts)), p.place(e).isoformat() if (e := (nexts or {}).get(c["id"])) and not e.get("approx") else ""])
    out.sort(key=lambda r: (-r[13], r[0]))
    return out


def page(rs: list[list], total: int, day: str) -> str:
    chip = lambda kind, key, word: f'<button type="button" class="chip dv-chip" data-{kind}="{key}" aria-pressed="false">{word}</button>'
    zones = "".join(chip("zone", k, v) for k, v in ZONES.items())
    tag_chips = "".join(chip("tag", k, v) for k, v in TAGS if k == "soon" or any(k in r[14].split() for r in rs))
    has = {k for r in rs for k in r[14].split()} | {"soon"}
    goals = "".join(f'<li><button type="button" data-z="{z}" data-f="{f}" aria-pressed="false"><b>{t}</b><small>{x}</small></button></li>' for t, x, z, f in GOALS if set(f.split()) <= has)
    inds = "".join(f'<option value="{i}">{n["name"]}</option>' for i, n in p.INDUSTRY_NAV.items() if any(i in r[3] for r in rs))
    d = date.fromisoformat(day)
    body = f"""    <h1>株価の目安で銘柄を探す</h1>
    <p class="answer">会社が発表した1株利益と、その会社のふだんのPERから、弱気・普通・強気の3つの株価を計算しました。</p>
    <p class="lead">日本株{len(rs):,}社を計算しました。株価の予想ではありません。いまの株価の位置と業績で絞り込めます。株価は{d.month}/{d.day}時点です。</p>
    <div class="dv-tools">
      <div class="nd-pick"><h2>目的から選ぶ</h2><ul class="nd-goals">{goals}</ul></div>
      <div class="nd-pick"><h2>いまの株価の位置</h2><div class="dv-chips" role="group" aria-label="いまの株価の位置">{zones}</div></div>
      <details class="nd-pick nd-more"><summary>業績・配当などの条件を重ねる</summary><div class="dv-chips" role="group" aria-label="業績・配当などの条件">{tag_chips}</div></details>
      <p class="dv-state"><span id="nd-count" role="status">{len(rs):,}社</span>
        <label><span class="sr-only">業種</span><select id="nd-ind"><option value="">すべての業種</option>{inds}</select></label>
        <label><span class="sr-only">並び順</span><select id="nd-sort"><option value="score">注目度の高い順</option><option value="gap">普通の目安がいまの株価より高い順</option><option value="gapdown">普通の目安がいまの株価より低い順</option><option value="per">PERの低い順</option><option value="rev">売上の伸びが大きい順</option></select></label></p></div>
    <div class="nd-cols" aria-hidden="true"><span>会社</span><span>いまの株価</span><span>弱気・普通・強気</span><span>普通の目安との差</span><span>売上と営業利益（前の年と比べて）</span></div>
    <ul class="nd-list" id="nd-list"></ul>
    <p id="nd-none" class="lead" hidden>条件に合う会社がありません。絞り込みを減らしてみてください。</p>
    <button type="button" class="dv-all" id="nd-more" hidden>続きを見る</button>
    <noscript><p>この一覧を見るには JavaScript が必要です。</p></noscript>
    <div class="company-main flat"><section class="panel" aria-labelledby="how-h"><div class="panel-head"><h2 id="how-h">計算のしかたと注意</h2></div>
      <dl class="faq"><dt>目安の株価</dt><dd>直近1年の1株利益に、その会社のふだんのPERをかけた数字です。どちらも、会社が国に出した有価証券報告書と半期報告書の数字を使っています。会社やアナリストの予想は使っていないので、これから利益が大きく変わる会社では目安が合わなくなります。</dd>
      <dt>弱気・普通・強気</dt><dd>{HELP}</dd>
      <dt>どれくらい当たるのか</dt><dd>{TESTED}</dd>
      <dt>⚠の印</dt><dd>直近1年の純利益が過去5年度の真ん中の2倍以上の会社（利益が急増）と、赤字から黒字になった会社、赤字の会社に付けています。利益が続くかどうかの見方しだいで、株価が目安より下にも上にも大きく振れやすい会社です。</dd>
      <dt>条件の意味</dt><dd>売上や利益が「増えている」は、いちばん新しい決算書類（半期か年度）を前の年の同じ時期と比べています。「3年続けて増益」は、直近4年度の純利益が毎年増えた会社です。「ROE」は、前の年度の1株利益を1株あたりの純資産で割った数字です。決算の日付は予想のことがあります。</dd>
      <dt>「売上で計算」の印</dt><dd>赤字の会社や、利益がごくわずかな会社、一時的な利益が入っていそうな会社です。PERが使えないため、1株あたりの売上に、その会社か同じ分野の会社のPSR（株価が1株あたりの売上の何倍か）をかけています。</dd>
      <dt>載っていない会社</dt><dd>上場から日が浅く決算書類が足りない会社や、どの計算でもいまの株価から大きく離れる会社などです（日本株{total - len(rs):,}社）。理由は会社のページに書いています。米国株・海外株は、同じ形の決算書類がないため計算していません。</dd></dl>
      <p class="note">{SOURCE}</p></section></div>
    <script src="nedan.js?v={p.ASSET_V}" defer></script>"""
    return p.page_shell(f"株価の目安で銘柄を探す｜弱気・普通・強気の日本株{len(rs):,}社｜{p.BRAND}",
                        f"会社が発表した1株利益とふだんのPERから、弱気・普通・強気の3つの株価の目安を計算。日本株{len(rs):,}社を、いまの株価の位置や業績で絞り込めます。",
                        f"{p.SITE}{FILE}", body, depth="", industry="")


def build(data: dict, vals: dict[str, dict], docs: Path, nexts: dict | None = None) -> str | None:
    if not vals:
        return None
    att = p.ROOT / "attention.json"
    read = lambda name: json.loads((docs / "data" / name).read_text(encoding="utf-8")) if (docs / "data" / name).exists() else {}
    ups = {i: s.get("up") or 0 for i, s in read("dividend_stats.json").get("companies", {}).items()}
    gifts = read("yutai.json")
    rs = rows(data, vals, json.loads(att.read_text(encoding="utf-8"))["companies"] if att.exists() else {}, nexts, ups, gifts.get("companies", gifts))
    if not rs:
        return None
    day = Counter(g["day"] for g in vals.values() if "prices" in g).most_common(1)[0][0]
    (docs / "data" / "nedan.json").write_text(json.dumps(rs, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (docs / FILE).write_text(page(rs, sum(c["market"] == "JP" for c in data["companies"]), day), encoding="utf-8")
    return FILE
