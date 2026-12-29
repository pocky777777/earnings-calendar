"""決算速報のページ（docs/flash/<会社>-<発表日>.html）を作る。

原稿は docs/data/flash/<会社>-<発表日（現地）>.json（1決算につき1つ）。発表の朝に 定期タスクが書く。
見た目はここで決め、原稿には数字と短い文だけを書く。◎○△× は、3つの指標のうち市場予想を上回った数で決める。
翌日の終値は、毎晩の results.json に入ると自動で書き足される。

使い方:
    python -m scraper.flash --check   原稿の形を点検する
    python -m scraper.pages           ページを作る（ほかのページと一緒に）
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

from scraper import pages as P

SRC = P.DOCS / "data" / "flash"
MARKS = {3: ("◎", "3つとも予想超え"), 2: ("○", "3つのうち2つが予想超え"), 1: ("△", "予想超えは1つだけ"), 0: ("×", "予想超えはなし")}
TEXT = ("company", "date", "published", "period", "lead", "view")


def beats(d: dict) -> int:
    return sum(m["actual"] > m["estimate"] for m in d["metrics"])


def check(d: dict, name: str, company_ids: set[str]) -> list[str]:
    """原稿の誤りを文にして返す。空なら問題なし。"""
    bad = [f"{k} がありません" for k in TEXT if not isinstance(d.get(k), str) or not d[k].strip()]
    if bad:
        return bad
    if name != f"{d['company']}-{d['date']}":
        bad.append(f"ファイル名が「{d['company']}-{d['date']}」ではありません")
    if d["company"] not in company_ids:
        bad.append(f"companies.json にない会社です: {d['company']}")
    for k in ("date", "published"):
        try:
            date.fromisoformat(d[k])
        except ValueError:
            bad.append(f"{k} は YYYY-MM-DD で書いてください")
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if not (isinstance(d.get("headline"), list) and 1 <= len(d["headline"]) <= 2 and all(isinstance(h, str) and 0 < len(h) <= 16 for h in d["headline"])):
        bad.append("headline は16字までの行を1〜2行")
    ms = d.get("metrics") or []
    if len(ms) != 3:
        bad.append("metrics は3つ（売上・1株利益・次の売上見通し）")
    for m in ms:
        if not all(num(m.get(k)) for k in ("actual", "estimate")) or not m.get("estimate"):
            bad.append(f"metrics の actual と estimate は0以外の数字: {m.get('name')}")
        if ("low" in m) != ("high" in m) or ("low" in m and not (num(m["low"]) and num(m["high"]) and m["low"] <= m["high"] and m.get("band"))):
            bad.append(f"見通しの幅は low・high・band をそろえる: {m.get('name')}")
    a = d.get("after")
    if a is not None and not all(num(a.get(k)) for k in ("pct", "from", "to")):
        bad.append("after は pct・from・to の数字（取れなければ after ごと省く）")
    elif a and abs((a["to"] / a["from"] - 1) * 100 - a["pct"]) > 0.15:
        bad.append("after の pct が from・to と合いません")
    for k, n in (("reasons", 3), ("good", 3), ("watch", 3)):
        if not (isinstance(d.get(k), list) and 1 <= len(d[k]) <= n and all(isinstance(x, list) and len(x) == 2 for x in d[k])):
            bad.append(f"{k} は [見出し, 説明] を1〜{n}個")
    if not all(j.get("id") in company_ids and j.get("role") and j.get("text") for j in d.get("japan") or [{}]):
        bad.append("japan は companies.json にある会社の id・role・text")
    if not d.get("sources") or not all(s[1].startswith("https://") for s in d["sources"]):
        bad.append("sources は [名前, https のURL]")
    return bad


def load(src: Path) -> list[dict]:
    return sorted((json.loads(p.read_text(encoding="utf-8")) for p in src.glob("*.json")), key=lambda d: (d["date"], d["company"]), reverse=True)


def key(d: dict) -> str:
    return f"{d['company']}-{d['date']}"


def signed(x: float, digits: int = 1) -> str:
    return ("+" if x > 0 else "−" if x < 0 else "±") + f"{abs(x):,.{digits}f}%"


def num(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def metric(m: dict) -> str:
    esc = P.esc
    act, est = m["actual"], m["estimate"]
    vals = [act, est] + ([m["low"], m["high"]] if "low" in m else [])
    lo, hi = min(vals), max(vals)
    pad = (hi - lo or abs(act) * .02) * .22
    pos = lambda v: (v - lo + pad) / (hi - lo + 2 * pad) * 100
    d = (act - est) / abs(est) * 100
    a, e = m.get("show") or num(act), m.get("show_estimate") or num(est)
    cls = "u" if d > 0 else "d"
    band = f'<i class="band" style="left:{pos(m["low"]):.1f}%;width:{pos(m["high"]) - pos(m["low"]):.1f}%"></i>' if "low" in m else ""
    note = f'<p class="bd">{esc(m["band"])}</p>' if "low" in m else ""
    return f"""<div class="mt"><div class="mt-h"><h3>{esc(m["name"])}</h3><p><strong>{esc(a)}</strong>{esc(m["unit"])}</p><span class="pill {cls}">予想より {signed(d)}</span></div>
<div class="rg" role="img" aria-label="{esc(m["name"])}：結果 {esc(a)}、市場予想 {esc(e)}">{band}<i class="gap{"" if d > 0 else " dn"}" style="left:{min(pos(est), pos(act)):.1f}%;width:{abs(pos(act) - pos(est)):.1f}%"></i>
<i class="est" style="left:{pos(est):.1f}%"></i><i class="act" style="left:{pos(act):.1f}%"></i>
<span class="le" style="left:{pos(est):.1f}%">予想 {esc(e)}</span><span class="la" style="left:{pos(act):.1f}%">{esc(m.get("word") or "結果")} {esc(a)}</span></div>{note}</div>"""


def history(d: dict, results: dict, move: float | None) -> tuple[str, str]:
    """これまでの決算の「予想を超えた幅」と「そのあとの株価」。(グラフ, まとめの文)。記録が少なければ空。"""
    rs = sorted((r for r in results.values() if r["company"] == d["company"] and r["date"] < d["date"]
                 and r.get("eps_actual") is not None and abs(r.get("eps_estimate") or 0) >= .05 and "change" in r), key=lambda r: r["date"])[-7:]
    if len(rs) < 3 or move is None:
        return "", ""
    eps = d["metrics"][1]
    rows = [(f"{r['date'][2:4]}/{int(r['date'][5:7])}", (r["eps_actual"] - r["eps_estimate"]) / abs(r["eps_estimate"]) * 100, r["change"] * 100) for r in rs]
    rows.append(("今回", (eps["actual"] - eps["estimate"]) / abs(eps["estimate"]) * 100, move))
    top, wide = max(abs(r[1]) for r in rows) or 1, max(abs(r[2]) for r in rows) or 1
    cols = "".join(
        f'<div class="hc{" now" if i == len(rows) - 1 else ""}"><div class="h1"><b>{signed(s, 0)}</b><i class="{"" if s >= 0 else "neg"}" style="height:{abs(s) / top * 74:.0f}px"></i></div>'
        f'<span class="hx">{q}</span><div class="h2 {"up" if c > 0 else "dn"}"><i style="height:{abs(c) / wide * 40:.0f}px"></i><b>{signed(c, 0)}</b></div></div>'
        for i, (q, s, c) in enumerate(rows))
    over = [r for r in rows if r[1] > 0]
    text = (f"この{len(rows)}回のうち、1株利益が予想を超えたのは{len(over)}回。そのうち<b>{sum(r[2] < 0 for r in over)}回は、株価が下がっています</b>。"
            if over else f"この{len(rows)}回は、1株利益が予想を超えたことがありません。")
    return cols, text


def flash_page(d: dict, company: dict, names: dict[str, str], results: dict, guide: dict | None = None) -> str:
    from scraper import nedan   # nedan.py も pages.py の部品を使うので、ここで読む
    esc, site = P.esc, P.SITE
    settled = results.get(f"{d['company']}|{d['date']}", {}).get("change")
    after = d.get("after")
    move = settled * 100 if settled is not None else after["pct"] if after else None
    n = beats(d)
    mark, mark_text = MARKS[n]
    pub = date.fromisoformat(d["published"])
    day = f"{pub.month}/{pub.day}（{P.DOW[pub.weekday()]}）"
    title_line = "、".join(h.rstrip("、。") for h in d["headline"])

    if move is None:
        price = '<div><span>株価</span><strong class="pc">—</strong><b>まだ動きが出ていません</b></div>'
    else:
        if settled is not None:
            label, sub = "株価（翌日の終値）", f"発表の朝の時間外は {signed(after['pct'])}" if after else "発表直前の終値から"
        else:
            label, sub = "株価（時間外）", f"{num(after['from'])} → {num(after['to'])}{esc(after.get('unit') or 'ドル')}"
        price = f'<div><span>{label}</span><strong class="pc {"up" if move > 0 else "dn"}">{signed(move)}</strong><b>{sub}</b></div>'

    band = any("low" in m for m in d["metrics"])
    legend = ('<p class="lg"><span><i class="k1"></i>結果</span><span><i class="k2"></i>市場予想</span>'
              + ('<span><i class="k3"></i>会社の見通しの幅</span>' if band else "") + "</p>")
    take = f'<p class="take">{esc(d["take"])}</p>' if d.get("take") else ""
    cols, hist_text = history(d, results, move)
    if move is None:
        why_title = "決算の受け止め"
    else:
        why_title = ("予想を超えたのに、なぜ下がった？" if n == 3 and move < 0 else "予想に届かなかったのに、なぜ上がった？" if n == 0 and move > 0
                     else "なぜ株価は下がった？" if move < 0 else "なぜ株価は上がった？" if move > 0 else "株価が動かなかった理由")
    reasons = "".join(f"<li><b>{esc(t)}</b>{esc(x)}</li>" for t, x in d["reasons"])
    chart = (f'<div class="hist"><p class="hl">1株利益が予想を超えた幅</p><div class="hcs" style="grid-template-columns:repeat({cols.count("hx")},minmax(0,1fr))">{cols}</div>'
             f'<p class="hl b">決算のあとの株価（{"翌日の終値" if settled is not None else "翌日の終値。今回は時間外"}）</p></div>') if cols else ""

    grow = ""
    rev, seg = d.get("revenue"), d.get("segments")
    if rev:
        top = max(v for _, v in rev["rows"])
        bars = "".join(f'<div class="{"now" if i == len(rev["rows"]) - 1 else ""}"><b>{num(v)}</b><i style="height:{v / top * 130:.0f}px"></i><span>{esc(q)}</span></div>'
                       for i, (q, v) in enumerate(rev["rows"]))
        left = f'<div><h3>売上（{esc(rev["unit"])}）</h3><div class="cols">{bars}</div></div>'
        right = ""
        if seg:
            stop = max(r["value"] for r in seg["rows"])
            right = (f'<div><h3>{esc(seg["title"])}</h3>' + "".join(
                f'<div class="sg"><span>{esc(r["name"])}</span><div><i class="{"now" if r.get("main") else ""}" style="width:{max(r["value"], 0) / stop * 100:.0f}%"></i></div>'
                f'<b>{num(r["value"])}</b><em>{signed(r["growth"], 0) if r.get("growth") is not None else ""}</em></div>' for r in seg["rows"])
                + (f'<p class="small muted">{esc(seg["note"])}</p>' if seg.get("note") else "") + "</div>")
        table = ""
        if d.get("table"):
            heads = "".join(f"<th>{esc(h)}</th>" for h in d["table"]["heads"])
            body = "".join(f"<tr><th>{esc(r[0])}</th><td><b>{esc(r[1])}</b></td>" + "".join(f"<td>{esc(x)}</td>" for x in r[2:]) + "</tr>" for r in d["table"]["rows"])
            table = f'<details><summary>くわしい数字を表で見る</summary><div class="tw"><table><thead><tr><th></th>{heads}</tr></thead><tbody>{body}</tbody></table></div></details>'
        grow = f'<section class="panel"><div class="panel-head"><h2>売上の中身</h2></div><div class="grow">{left}{right}</div>{table}</section>'

    points = lambda rows: "".join(f"<li><b>{esc(t)}</b>{esc(x)}</li>" for t, x in rows)
    japan = "".join(f'<a href="../c/{esc(j["id"])}.html"><span><b>{esc(names[j["id"]])}</b><small>{esc(j["id"])}</small></span><em>{esc(j["role"])}</em><p>{esc(j["text"])}</p></a>' for j in d.get("japan") or [])
    japan = f'<section class="panel"><div class="panel-head"><h2>日本株、ここに注目</h2></div><div class="jps">{japan}</div></section>' if japan else ""
    terms = "".join(f"<dt>{esc(t)}</dt><dd>{esc(x)}</dd>" for t, x in d.get("terms") or [])
    terms = f"<details><summary>言葉のメモ</summary><dl>{terms}</dl></details>" if terms else ""
    sources = " ・ ".join(f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(t)}</a>' for t, u in d["sources"])
    follow = "" if settled is not None else "翌日の終値は、出しだいこのページに書き足します。"

    industry = company.get("industry", "chip")
    body = f"""<div class="sk">
<nav class="crumbs small"><a href="../{P.INDUSTRY_NAV[industry]["home"]}">カレンダー</a> › <a href="../{P.section_url("analysis.html", industry)}">決算の解説</a> › {esc(company["name"])}の決算速報</nav>
<section class="hero"><div class="ht"><p><span class="tag">決算速報</span>{day}朝</p>
<p class="co">{esc(company["name"])}<small>{esc(company["id"])} ・ {esc(d["period"])}</small></p><h1>{"<br>".join(esc(h) for h in d["headline"])}</h1><p class="hs">{esc(d["lead"])}</p></div>
<div class="vd"><div><span>決算</span><strong class="mk{"" if n >= 2 else " low"}">{mark}</strong><b>{mark_text}</b></div>{price}</div></section>
<section class="panel"><div class="panel-head"><h2>{"市場予想を、どれだけ超えた？" if n == 3 else "市場予想とくらべると"}</h2>{legend}</div><div class="mts">{"".join(metric(m) for m in d["metrics"])}</div>{take}</section>
<section class="panel"><div class="panel-head"><h2>{why_title}</h2><span class="muted small">考えられる理由</span></div><div class="why"{"" if chart else ' style="grid-template-columns:minmax(0,1fr)"'}>{chart}<ol>{reasons}</ol></div>{f'<p class="take">{hist_text}</p>' if hist_text else ""}</section>
{grow}
<div class="gb"><section class="g"><h2>良かった点</h2><ul>{points(d["good"])}</ul></section><section class="w"><h2>気になる点</h2><ul>{points(d["watch"])}</ul></section></div>
{japan}
{nedan.flash_block(company, guide)}
<section class="op"><h2>ひとことの見方</h2><p>{esc(d["view"])}</p></section>
<section class="panel more">{terms}<details><summary>出典と注意</summary><p>{sources}{" ・ " + esc(d["source_note"]) if d.get("source_note") else ""} ・ 過去の市場予想と値動きは Yahoo Finance のデータから計算。</p>
<p>◎○△×は、上の3つの数字のうち、市場予想を上回った数で決めています（3つ＝◎、2つ＝○、1つ＝△、0＝×）。株を買う・売るの評価ではありません。</p>
<p>日本株は同じ分野の会社の例で、必ずそう動くという意味ではありません。投資の助言ではありません。</p></details></section>
<p class="small next">{follow}<a href="../c/{esc(company["id"])}.html">{esc(company["name"])}の次回の決算日と過去の決算</a></p>
</div>"""
    title = f"{company['name']}決算速報（{pub.year}年{pub.month}月{pub.day}日）｜{title_line}｜{P.BRAND}"
    page = P.page_shell(title, f"{company['name']}（{company['id']}）の{d['period']}の決算速報。{d['lead']}", f"{site}flash/{key(d)}.html", body, industry=industry)
    return page.replace("</head>", f'  <link rel="stylesheet" href="../flash.css?v={P.ASSET_V}">\n</head>', 1)


def build(data: dict, results: dict, docs: Path, vals: dict | None = None) -> list[dict]:
    """速報のページと、カレンダーが読む一覧（docs/data/flash.json）を書き出す。新しい順の原稿を返す。"""
    companies = {c["id"]: c for c in data["companies"]}
    items = [d for d in load(docs / "data" / "flash") if d["company"] in companies]
    if not items:
        return []
    names = {i: c["name"] for i, c in companies.items()}
    out = docs / "flash"
    out.mkdir(exist_ok=True)
    for d in items:
        (out / f"{key(d)}.html").write_text(flash_page(d, companies[d["company"]], names, results, (vals or {}).get(d["company"])), encoding="utf-8")
    keep = {key(d) for d in items}
    for old in out.glob("*.html"):
        if old.stem not in keep:
            old.unlink()
    index = {f"{d['company']}|{d['date']}": f"flash/{key(d)}.html" for d in items}
    (docs / "data" / "flash.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return items


def main() -> int:
    if sys.argv[1:] != ["--check"]:
        print(__doc__)
        return 2
    raw = json.loads((P.ROOT / "companies.json").read_text(encoding="utf-8"))
    ids = {c["id"] for c in (raw["companies"] if isinstance(raw, dict) else raw)}
    ng = 0
    for p in sorted(SRC.glob("*.json")):
        for msg in check(json.loads(p.read_text(encoding="utf-8")), p.stem, ids):
            ng += 1
            print(f"{p.name}: {msg}")
    print("問題なし" if not ng else f"{ng}件の誤りがあります")
    return 1 if ng else 0


if __name__ == "__main__":
    raise SystemExit(main())
