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
MEAN = {"under": "過去のほとんどの時期より低いPERです。", "low": "ふだんより低めのPERです。", "high": "ふだんより高めのPERです。", "over": "過去のほとんどの時期より高いPERです。"}


def load(docs: Path) -> dict[str, dict]:
    path = docs / "data" / DATA
    return json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else {}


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


def quarter(iso: str) -> str:
    """決算日 → 「2026年7〜9月」"""
    d = date.fromisoformat(iso)
    if d.day <= 7:   # 52週で区切る会社は、月の初めに終わることがある
        d = date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 1)
    a = (d.month - 3) % 12 + 1
    return f"{d.year}年{a}〜{d.month}月" if a < d.month else f"{d.year - 1}年{a}月〜{d.year}年{d.month}月"


def scale(g: dict) -> str:
    """弱気〜強気の帯の上に、いまの株価の位置を出す。"""
    lo, mid, hi = map(rough, g["prices"])
    pad = max(hi - lo, abs(g["price"] - mid), mid * 0.02) * 0.35
    a, b = min(lo, g["price"]) - pad, max(hi, g["price"]) + pad
    at = lambda v: f"{(v - a) / (b - a) * 100:.1f}%"
    return (f'<div class="nd-scale" aria-hidden="true"><i class="nd-band" style="left:{at(lo)};right:{100 - (hi - a) / (b - a) * 100:.1f}%"></i>'
            f'<i class="nd-mid" style="left:{at(mid)}"></i><b class="nd-now" style="left:{at(g["price"])}"><span>いま</span></b></div>')


def cards(g: dict) -> str:
    out = ""
    for name, v, per, gap in zip(NAMES, g["prices"], g["pers"], gaps(g)):
        out += (f'<li{" class=mid" if name == "普通" else ""}><span>{name}</span><strong>{about(v, g["cur"])}</strong>'
                f'<small>PER {per}倍</small><small>いまの株価から <b class="{way(gap)}">{sign(gap)}</b></small></li>')
    return f'<ul class="nd-cards">{out}</ul>'


def basis_text(g: dict) -> str:
    if g["basis"] == "past":
        return "直近1年の1株利益（実績。アナリストの予想がないため）"
    n = g.get("n", 0)
    return "これから1年の1株利益（アナリスト" + (f"{n}人" if n else "") + ("の予想）" if n == 1 else "の予想の平均）")


def per_text(g: dict) -> str:
    if g.get("peers"):
        return f"この会社は過去のPERの幅が広いか記録が短いため、同じ分野の{g['peers']}社のいまのPERを使っています。"
    return f"ふだんのPERは、過去の約{g['weeks'] / 52:.0f}年分の週ごとの株価から計算しています。"


def care(g: dict) -> str:
    """利益が急に変わる会社に付ける注意の印。"""
    if g.get("surge"):
        last = f"（前の年度の実績の約{g['eps'] / g['last_eps']:.2g}倍）" if g["basis"] == "ahead" and g.get("last_eps", 0) > 0 and g["eps"] / g["last_eps"] >= 1.2 else ""
        head, why = "利益が急増", f"{'これから1年の1株利益の予想' if g['basis'] == 'ahead' else '直近1年の1株利益'}は、過去の真ん中の水準の約{g['surge']:g}倍{last}です。この利益が続くかどうかの見方しだいで、株価は目安より下にも上にも大きく振れやすくなります。"
    elif g.get("back"):
        head, why = "利益が急に戻る予想", "前の年度は赤字か、ごくわずかな利益でした。予想どおりに戻るかどうかで、株価は目安より下にも上にも大きく振れやすくなります。"
    else:
        return ""
    return f'<p class="nd-care"><b><span aria-hidden="true">⚠</span> 注意：{head}</b>{why}</p>'


def answer(name: str, g: dict) -> str:
    lo, mid, hi = (about(x, g["cur"]) for x in g["prices"])
    return f"{name}の株価の目安は、弱気で{lo}、普通で{mid}、強気で{hi}です。いまの株価{money(g['price'], g['cur'])}は{ZONES[g['zone']]}で、{(MEAN_PEER if g.get('peers') else MEAN)[g['zone']]}"


def business(g: dict, cur: str) -> str:
    """今の業績と、次の3か月の見通し。"""
    rows = ""
    last, nxt = g.get("last"), g.get("next")

    def row(head: str, value: str, yoy: float | None, note: str = "") -> str:
        move = f'<b class="{way(yoy)}">{sign(yoy)}</b>' if yoy is not None else (f'<span class="muted small">{note}</span>' if note else "—")
        return f"<tr><th>{head}</th><td>{value}</td><td>{move}</td></tr>"

    def turned(new: float, old: float | None) -> str:
        if old is None:
            return ""
        return "黒字になった" if old <= 0 < new else "赤字が続く" if old <= 0 else ""

    if last:
        body = "".join(row(word, big(last[k], cur), last.get(k + "_yoy"), turned(last[k], last.get(k + "_old"))) for k, word in (("rev", "売上"), ("op", "営業利益"), ("ni", "純利益")) if k in last)
        rows += f'<div><h3>いまの業績<small>{quarter(last["end"])}の実績</small></h3><table><thead><tr><th></th><td>金額</td><td>前の年の同じ時期と比べて</td></tr></thead><tbody>{body}</tbody></table></div>'
    if nxt:
        body = row("売上", big(nxt["rev"], cur), nxt.get("rev_yoy")) if "rev" in nxt else ""
        if "eps" in nxt:
            old = nxt.get("eps_old")
            yoy = nxt["eps"] / old - 1 if old and old > 0 else None
            body += row("1株利益", money(nxt["eps"], g["cur"]).replace("-", "−"), yoy, turned(nxt["eps"], old))
        who = f"アナリスト{nxt['n']}人の予想" if nxt.get("n") else "アナリストの予想"
        span = f'<p class="small muted">1株利益の予想の幅は {money(nxt["low"], g["cur"])}〜{money(nxt["high"], g["cur"])}（{who}）。</p>'.replace("-", "−") if nxt.get("low") is not None and nxt.get("high") is not None and nxt["low"] < nxt["high"] else f'<p class="small muted">{who}です。</p>'
        when = quarter(nxt["end"]) if "end" in nxt else "次の四半期"
        rows += f'<div><h3>次の3か月の見通し<small>{when}の予想</small></h3><table><thead><tr><th></th><td>予想</td><td>前の年の同じ時期と比べて</td></tr></thead><tbody>{body}</tbody></table>{span}</div>'
    elif last:
        rows += '<div><h3>次の3か月の見通し</h3><p class="small">3か月ごとの予想を出しているアナリストが見つからないため、載せていません。</p></div>'
    return f'<div class="nd-biz">{rows}</div>' if rows else ""


# 過去のデータで試した結果（2026-12-30に計算。条件は README「株価の目安」）。計算のしかたを変えたら、試し直して書きかえる
TESTED = ("2025年12月末の時点で日本株 約2,070社を同じ考え方で計算し、1年後の株価と比べました。弱気から強気の間に入ったのは30%です。"
          "「普通」と1年後の株価の差は、真ん中の会社で24%でした。「株価は変わらない」と考えた場合の13%より大きく、1年後の株価を当てる力はほとんどありません。"
          "当時のアナリストの予想が手元にないため、この確認は実績の1株利益で行いました。予想を使う計算は確かめられていません。")

HELP = ("「普通」は、この会社の過去のPERを低い順に並べた真ん中の値、「弱気」は下から4分の1、「強気」は上から4分の1の値を使って計算した株価です。"
        "1株利益はどれも同じで、変えているのはPERだけです。過去のPERから決められない会社は、同じ分野の会社のいまのPERを同じように並べて使います。PERは、株価が1株利益の何年分かを表す数字です。"
        "過去のPERが当てはまらないとき（利益が急に変わる、金利や業界の見られ方が変わるなど）は、目安から大きく外れます。"
        "株価の予想ではなく、過去のPERに当てはめるといくらになるかを見る数字です。これからの株価を約束するものでも、売り買いをすすめるものでもありません。投資の判断はご自身でお願いします。")


def section(c: dict, g: dict | None) -> str:
    """会社ページに入れる部分。"""
    if not g or ("prices" not in g and not g.get("last") and not g.get("next")):
        return ""
    name, cur = c["name"], g.get("cur") or "JPY"
    fin = g.get("fin") or cur
    if "prices" in g:
        d = date.fromisoformat(g["day"])
        main = f"""<p class="sec-lead">{p.esc(answer(name, g))}</p>{care(g)}{scale(g)}{cards(g)}
        <p class="nd-formula"><span>計算のしかた（普通）</span>{basis_text(g)} <b>{money(g["eps"], cur)}</b> × {"同じ分野のPER" if g.get("peers") else "ふだんのPER"} <b>{g["pers"][1]}倍</b> ＝ <b>約{about(g["prices"][1], cur)}</b></p>
        <p class="small muted">いまの株価は{d.month}/{d.day}時点の{money(g["price"], cur)}、いまのPERは{g["per"]}倍。{per_text(g)}</p>"""
    else:
        main = f'<p class="sec-lead">{p.esc(name)}の株価の目安は、計算していません。{WHY[g["why"]]}です。</p>'
    return f"""
      <section class="panel nd" aria-labelledby="nedan-h">
        <div class="panel-head"><h2 id="nedan-h">{p.esc(name)}の業績と株価の目安</h2></div>{main}{business(g, fin)}
        <details class="note"><summary>数字の見方と注意</summary><p>{HELP}</p><p>{TESTED}</p><p>株価・業績・予想は Yahoo Finance のデータによります。</p></details>
        <p class="small"><a href="../{FILE}">株価の目安で、ほかの会社を探す</a></p>
      </section>"""


def flash_block(c: dict, g: dict | None) -> str:
    """決算速報に入れる短い部分。"""
    if not g or "prices" not in g:
        return ""
    d = date.fromisoformat(g["day"])
    return (f'<section class="panel nd"><div class="panel-head"><h2>株価の目安</h2><span class="muted small">{d.month}/{d.day}の株価で計算</span></div>'
            f'<p class="sec-lead">{p.esc(answer(c["name"], g))}</p>{care(g)}{scale(g)}{cards(g)}'
            f'<p class="small muted">{basis_text(g)}に、{"同じ分野の会社のPER" if g.get("peers") else "過去のPER"}をかけた計算です。売り買いをすすめるものではありません。<a href="../c/{p.esc(c["id"])}.html#nedan-h">計算のしかたを見る</a></p></section>')


TAGS = (("soon", "2週間以内に決算"), ("rev", "いまの売上が増えている"), ("nrev", "次の3か月は増収の予想"), ("neps", "次の3か月は増益の予想"),
        ("up", "予想が3か月前より上がった"), ("streak", "3年続けて増益"), ("roe", "ROE 10%以上"), ("div", "3年以上の連続増配"), ("gift", "株主優待あり"), ("top", "1年の高値に近い"))
# 目的から選ぶ。（題名, 説明, 位置, 条件）
GOALS = (("次の決算に期待がかかる会社", "決算が近く、増益の予想", "", "soon neps"),
         ("利益が伸びて、PERは低め", "3年続けて増益でROEも10%以上なのに、いまの株価は普通の目安より下", "under low", "streak roe"),
         ("予想が上がっている会社", "アナリストが1株利益の予想を引き上げた", "", "up neps"),
         ("増配と増益が続く会社", "3年以上の連続増配で、利益も3年続けて増加", "", "div streak"),
         ("優待があって、PERは低め", "株主優待があり、いまの株価は普通の目安より下", "under low", "gift"))


def tags(g: dict, up: int, gift: bool) -> list[str]:
    n = g.get("next", {})
    old = n.get("eps_old")
    return [k for k, ok in (("rev", (g.get("last", {}).get("rev_yoy") or 0) > 0), ("nrev", (n.get("rev_yoy") or 0) > 0), ("neps", bool(old and old > 0 and n.get("eps", 0) > old)),
                            ("up", g.get("revised", 0) >= 0.01), ("streak", g.get("streak", 0) >= 3), ("roe", g.get("roe", 0) >= 0.1),
                            ("div", up >= 3), ("gift", gift), ("top", bool(g.get("top")) and g["price"] >= g["top"] * 0.95)) if ok]


def rows(data: dict, vals: dict[str, dict], score: dict[str, dict], nexts: dict | None = None, ups: dict | None = None, gifts=()) -> list[list]:
    """探すページが読む行。注目度の高い順。"""
    out = []
    for c in data["companies"]:
        g = vals.get(c["id"])
        if not g or "prices" not in g:
            continue
        inds = [c.get("industry", "chip"), *(c.get("also") or {})]
        n = g.get("next", {})
        old = n.get("eps_old")
        grow = round(n["eps"] / old - 1, 3) if "eps" in n and old and old > 0 else None
        out.append([c["id"], c["name"], c["market"], inds, money(g["price"], g["cur"]), [about(x, g["cur"]) for x in g["prices"]],
                    [round(x, 3) for x in gaps(g)], g["per"], g["zone"], round(g.get("last", {}).get("rev_yoy"), 3) if g.get("last", {}).get("rev_yoy") is not None else None,
                    round(n["rev_yoy"], 3) if n.get("rev_yoy") is not None else None, grow, int(g["basis"] == "ahead") + 2 * bool(g.get("peers")) + 4 * bool(g.get("surge")) + 8 * bool(g.get("back")), score.get(c["id"], {}).get("score", 0),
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
    jp = sum(r[2] == "JP" for r in rs)
    d = date.fromisoformat(day)
    body = f"""    <h1>株価の目安で銘柄を探す</h1>
    <p class="answer">1株利益と、その会社のふだんのPERから、弱気・普通・強気の3つの株価を計算しました。</p>
    <p class="lead">日本株{jp:,}社と、米国株・海外株{len(rs) - jp:,}社を計算しました。株価の予想ではありません。いまの株価の位置と業績で絞り込めます。株価は{d.month}/{d.day}時点です。</p>
    <div class="dv-tools">
      <div class="nd-pick"><h2>目的から選ぶ</h2><ul class="nd-goals">{goals}</ul></div>
      <div class="nd-pick"><h2>いまの株価の位置</h2><div class="dv-chips" role="group" aria-label="いまの株価の位置">{zones}</div></div>
      <details class="nd-pick nd-more"><summary>業績・配当などの条件を重ねる</summary><div class="dv-chips" role="group" aria-label="業績・配当などの条件">{tag_chips}</div></details>
      <p class="dv-state"><span id="nd-count" role="status">{jp:,}社</span>
        <label><span class="sr-only">市場</span><select id="nd-market"><option value="JP" selected>日本株</option><option value="">すべての市場</option><option value="US">米国株</option><option value="INTL">海外株</option></select></label>
        <label><span class="sr-only">業種</span><select id="nd-ind"><option value="">すべての業種</option>{inds}</select></label>
        <label><span class="sr-only">並び順</span><select id="nd-sort"><option value="score">注目度の高い順</option><option value="gap">普通の目安がいまの株価より高い順</option><option value="gapdown">普通の目安がいまの株価より低い順</option><option value="per">PERの低い順</option><option value="rev">いまの売上の伸びが大きい順</option></select></label></p></div>
    <div class="nd-cols" aria-hidden="true"><span>会社</span><span>いまの株価</span><span>弱気・普通・強気</span><span>普通の目安との差</span><span>売上（前の年と比べて）</span></div>
    <ul class="nd-list" id="nd-list"></ul>
    <p id="nd-none" class="lead" hidden>条件に合う会社がありません。絞り込みを減らしてみてください。</p>
    <button type="button" class="dv-all" id="nd-more" hidden>続きを見る</button>
    <noscript><p>この一覧を見るには JavaScript が必要です。</p></noscript>
    <div class="company-main flat"><section class="panel" aria-labelledby="how-h"><div class="panel-head"><h2 id="how-h">計算のしかたと注意</h2></div>
      <dl class="faq"><dt>目安の株価</dt><dd>これから1年の1株利益（アナリストの予想の平均）に、その会社のふだんのPERをかけた数字です。予想がない会社は直近1年の実績で計算し、「実績で計算」と書いています。</dd>
      <dt>弱気・普通・強気</dt><dd>{HELP}</dd>
      <dt>どれくらい当たるのか</dt><dd>{TESTED}</dd>
      <dt>⚠の印</dt><dd>これから1年の利益が過去の真ん中の2倍以上になる会社（利益が急増）と、赤字やごくわずかな利益から戻る予想の会社に付けています。利益が続くかどうかの見方しだいで、株価が目安より下にも上にも大きく振れやすい会社です。</dd>
      <dt>条件の意味</dt><dd>「3年続けて増益」は、直近4年度の純利益が毎年増えた会社です。「ROE」は、直近1年の1株利益を1株あたりの純資産で割った数字です。「予想が上がった」は、今の年度の1株利益の予想の平均が3か月前より1%以上高い会社、「1年の高値に近い」は、この1年の高値から5%以内の会社です。決算の日付は予想のことがあります。</dd>
      <dt>載っていない会社</dt><dd>赤字が続く見込みの会社、予想がなく利益が大きく変わった会社、予想と決算書で1株利益の数え方が違う会社、過去のPERの幅が広すぎる会社、株式分割の直後の会社などは、計算しても目安にならないため載せていません（{total - len(rs):,}社）。理由は会社のページに書いています。</dd></dl>
      <p class="note">株価・業績・予想は Yahoo Finance のデータによります。</p></section></div>
    <script src="nedan.js?v={p.ASSET_V}" defer></script>"""
    return p.page_shell(f"株価の目安で銘柄を探す｜弱気・普通・強気の日本株{jp:,}社｜{p.BRAND}",
                        f"1株利益とふだんのPERから、弱気・普通・強気の3つの株価の目安を計算。日本株{jp:,}社を中心に、いまの株価の位置や業績で絞り込めます。",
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
    (docs / FILE).write_text(page(rs, len(data["companies"]), day), encoding="utf-8")
    return FILE
