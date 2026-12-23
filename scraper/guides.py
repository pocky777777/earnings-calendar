"""創薬の銘柄ごとのくわしい解説（薬・治験の時期・提携先・見込まれる売上・ほかの会社との比較）。

元の文章は drug_guides.json に手で書く。scraper/pages.py が docs/drug/<会社>.html と一覧（docs/bio-guide.html）にする。
時期は、会社の発表（company）、当サイトの推測（guess。why に根拠を必ず書く）、終わったこと（done）を分けて書く。

使い方:
    python -m scraper.guides --check   # 書き方の点検
    python -m scraper.guides --todo    # 長く見直していない解説を並べる
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from scraper.pages import BRAND, INDUSTRY_NAV, JST, SITE, badge, esc, jp_date, page_shell, place, section_url

SOURCE = Path(__file__).resolve().parent.parent / "drug_guides.json"
FOLDER = "drug"
KINDS = {"company": ("会社の発表", "b-conf"), "guess": ("当サイトの推測", "b-est"), "done": ("済み", "b-done")}
TEXTS = ("id", "drug", "heading", "lead", "money", "vs", "checked")
LISTS = ("facts", "when", "about", "partner", "profit", "risk", "faq", "sources")
ROW = {"stage": "今の段階", "next": "次の節目", "partner": "提携先", "price": "1人あたりの値段", "peak": "ピーク時の売上の見込み", "cash": "現金"}
BENCH = "4588"   # 比べる物差しにする会社（治験から承認・発売まで進んだオンコリス）
STALE = 45


def load(path: Path = SOURCE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else []


def url(g: dict) -> str:
    return f"{FOLDER}/{g['id']}.html"


def problems(items: list[dict], ids: set[str]) -> list[str]:
    out = []
    for g in items:
        k = g.get("id", "?")
        if k not in ids:
            out.append(f"{k}: companies.json に無い会社です")
        if miss := [x for x in TEXTS + LISTS if not g.get(x)] + [x for x in ROW if not g.get("row", {}).get(x)]:
            out.append(f"{k}: 書いていない項目 {miss}")
            continue
        for w in g["when"]:
            if len(w) != 4 or w[3] not in KINDS or not w[2]:
                out.append(f"{k}: when は [時期, できごと, 説明・根拠, {'/'.join(KINDS)}]: {w[:2]}")
        if not g["effect"].get("rows") or not g["effect"].get("note"):
            out.append(f"{k}: effect には rows と、読むときの注意（note）が要ります")
        if bad := [s for s in g["sources"] if not re.match(r"https?://", s[1])]:
            out.append(f"{k}: 出典のURL {bad}")
        try:
            date.fromisoformat(g["checked"])
        except ValueError:
            out.append(f"{k}: checked の日付")
    if len({g.get("id") for g in items}) != len(items):
        out.append("同じ会社の解説が2つあります")
    return out


def _ps(texts: list[str]) -> str:
    return "".join(f"<p>{esc(t)}</p>" for t in texts)


def _panel(n: str, title: str, body: str, side: str = "") -> str:
    return f"""
      <section class="panel" aria-labelledby="{n}">
        <div class="panel-head"><h2 id="{n}">{esc(title)}</h2>{side}</div>
        <div class="next-body">{body}</div>
      </section>"""


def compare_table(items: list[dict], names: dict[str, str], depth: str, here: str = "") -> str:
    """会社どうしの比較表。here はいま見ている会社（色を付ける）。"""
    rows = "".join(
        f'<tr{" class=" + chr(34) + "is-here" + chr(34) if g["id"] == here else ""}>'
        f'<th scope="row"><a href="{depth}{url(g)}">{esc(names[g["id"]])}</a><br><span class="muted small">{esc(g["drug"])}</span></th>'
        + "".join(f"<td>{esc(g['row'][k])}</td>" for k in ROW) + "</tr>" for g in items)
    head = "".join(f"<th>{t}</th>" for t in ROW.values())
    return f'<div class="scroll-x"><table class="status-table guide-table"><thead><tr><th>会社と薬</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>'


def versus_table(g: dict, bench: dict, names: dict[str, str]) -> str:
    """物差しの会社と2社だけを並べる表。スマホでも横に動かさずに読める。"""
    head = "".join(f'<th scope="col">{esc(names[x["id"]])}<br><span class="muted small">{esc(re.split("（", x["drug"])[0])}</span></th>' for x in (g, bench))
    rows = "".join(f'<tr><th scope="row">{t}</th><td>{esc(g["row"][k])}</td><td>{esc(bench["row"][k])}</td></tr>' for k, t in ROW.items())
    return f'<table class="status-table guide-versus"><thead><tr><th></th>{head}</tr></thead><tbody>{rows}</tbody></table>'


def _checked(g: dict) -> str:
    return jp_date(date.fromisoformat(g["checked"])).split("（")[0]


NOTE = ("治験の結果や会社の見込みを紹介するページです。承認前の薬の効果や安全性は確かめられていません。治療のことは医師に相談してください。"
        "「当サイトの推測」は会社の発表ではなく、公表されている情報から考えた目安です。投資の助言ではありません。")


def guide_page(g: dict, items: list[dict], names: dict[str, str], nxt: dict | None, industry: str = "bio") -> str:
    name, nav = names[g["id"]], INDUSTRY_NAV[industry]
    drug = re.split("（", g["drug"])[0]
    facts = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in g["facts"])
    when = "".join(
        f'<li><p class="ms-when">{esc(t)} <span class="badge {KINDS[k][1]}">{KINDS[k][0]}</span></p>'
        f'<p class="ms-title">{esc(what)}</p><p class="small">{"推測の理由：" if k == "guess" else ""}{esc(why)}</p></li>' for t, what, why, k in g["when"])
    e = g["effect"]
    effect = (f'<p>{esc(e["intro"])}</p><table class="status-table guide-effect"><tbody>'
              + "".join(f'<tr><th scope="row">{esc(a)}</th><td>{esc(b)}</td></tr>' for a, b in e["rows"])
              + f'</tbody></table><p><b>読むときの注意：</b>{esc(e["note"])}</p>')
    calc = f'<p class="guide-calc">{esc(g["calc"])}</p>' if g.get("calc") else ""
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in g["faq"])
    sources = "".join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{esc(n)}</a></li>' for n, u in g["sources"])
    toc = "".join(f'<li><a href="#{i}">{esc(t)}</a></li>' for i, t in (
        ("when", "治験・承認はいつ？"), ("about", "どんな薬？"), ("effect", "効果は？"), ("partner", "提携先は？"),
        ("profit", "売上と利益の見込みは？"), ("vs", "ほかの会社との比較"), ("risk", "気をつけたい点"), ("faq", "よくある質問")))
    earn = (f'<p>{esc(nxt.get("approx") or jp_date(place(nxt)))} {badge(nxt)}</p>' if nxt else "<p>まだ分かっていません。</p>")
    title = f"{name}（{g['id']}）の{g['heading']}｜{BRAND}"
    bench = next((x for x in items if x["id"] == BENCH and x is not g), None)
    versus = "オンコリスとの比較" if bench else "ほかのバイオ株との比較"
    table = versus_table(g, bench, names) if bench else compare_table(items, names, "../", g["id"])
    table += f'<p class="small"><a href="../{section_url("guide.html", industry)}">{len(items)}社をまとめて比べる</a></p>'
    body = f"""    <nav class="crumbs small"><a href="../{nav["home"]}">カレンダー</a> › <a href="../{section_url("guide.html", industry)}">{nav["guide"]}</a> › {esc(name)}</nav>
    <h1>{esc(name)}（{esc(g["id"])}）の{esc(g["heading"])}</h1>
    <p class="lead">{esc(g["lead"])}</p>
    <p class="muted small">{_checked(g)}時点の情報です。</p>
    <div class="company-grid guide">
      <div class="company-main">{_panel("facts-h", "まとめ", f'<dl class="guide-facts">{facts}</dl>')}
{_panel("when", f"{name}の治験・承認はいつ？", f'<ul class="ms-list">{when}</ul>')}
{_panel("about", f"{drug}はどんな薬？", _ps(g["about"]))}
{_panel("effect", f"{drug}の効果は？", effect)}
{_panel("partner", f"{name}の提携先は？", _ps(g["partner"]))}
{_panel("profit", "売上と利益はどれくらい見込まれる？", _ps(g["profit"]) + calc + f"<p>{esc(g['money'])}</p>")}
{_panel("vs", versus, f"<p>{esc(g['vs'])}</p>" + table)}
{_panel("risk", "気をつけたい点", "<ul>" + "".join(f"<li>{esc(r)}</li>" for r in g["risk"]) + "</ul>")}
{_panel("faq", "よくある質問", f'<dl class="faq">{faq}</dl>')}
      <section class="panel"><p class="note">{NOTE}</p><details class="note"><summary>出典（{len(g["sources"])}件）</summary><ul>{sources}</ul></details></section>
      </div>
      <aside class="company-side">
        <section class="panel"><div class="panel-head"><h2>目次</h2></div><ul class="peer-list">{toc}</ul></section>
        <section class="panel"><div class="panel-head"><h2>次回の決算発表</h2></div><div class="next-body">{earn}
          <p class="small"><a href="../c/{esc(g["id"])}.html">決算日と、決算のあとの株価の動き</a></p></div></section>
        <section class="panel"><div class="panel-head"><h2>ほかの会社の解説</h2></div><ul class="peer-list">{"".join(f'<li><a href="{esc(x["id"])}.html">{esc(names[x["id"]])}</a><span class="muted small">{esc(re.split("（", x["drug"])[0])}</span></li>' for x in items if x is not g)}</ul></section>
        <section class="panel"><div class="next-body"><p class="small"><a href="../{section_url("pipeline.html", industry)}">製薬・バイオ各社の申請・承認の予定</a></p></div></section>
      </aside>
    </div>"""
    jsonld = [
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, "item": SITE + u} for i, (n, u) in enumerate(
                [("カレンダー", nav["home"]), (nav["guide"], section_url("guide.html", industry)), (name, url(g))], 1)]},
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in g["faq"]]}]
    return page_shell(title, g["lead"], SITE + url(g), body, jsonld=jsonld, industry=industry)


def index_page(items: list[dict], names: dict[str, str], industry: str = "bio") -> str:
    """解説の一覧と比較表（docs/bio-guide.html）。"""
    nav = INDUSTRY_NAV[industry]
    cards = "".join(_panel(f"g-{g['id']}", names[g["id"]] + "の" + g["heading"],
                           f'<p>{esc(g["lead"])}</p><p><a href="{url(g)}">{esc(names[g["id"]])}の解説を読む</a></p>') for g in items)
    title = f"バイオ株の治験結果はいつ？薬の効果・提携先・売上の見込みを{len(items)}社で比較｜{BRAND}"
    desc = f"{'、'.join(names[g['id']] for g in items)}の薬の効果、治験の結果と承認の時期、提携先、売上の見込みを、やさしい言葉で比較・解説しています。"
    body = f"""    <nav class="crumbs small"><a href="./{nav["home"]}">カレンダー</a> › {nav["guide"]}</nav>
    <h1>バイオ株の治験はいつ？薬の効果と売上の見込みを比較</h1>
    <p class="lead">国内のバイオ{len(items)}社の、どんな薬か、治験の結果や承認はいつか、どこと提携しているか、どれくらいの売上が見込まれるかを1社ずつまとめています。2026年に承認・発売まで進んだオンコリスを物差しにして比べています。</p>
    <div class="company-main guide">{_panel("cmp", f"{len(items)}社の比較", compare_table(items, names, "") + '<p class="small">売上の見込みは、国の資料と会社の試算で前提が違うため、そのまま大きさを比べられません。</p>')}
{cards}
      <section class="panel"><p class="note">{NOTE}</p></section>
    </div>"""
    return page_shell(title, desc, SITE + section_url("guide.html", industry), body, depth="", industry=industry)


def build(items: list[dict], names: dict[str, str], nexts: dict[str, dict | None], docs: Path, industry: str = "bio") -> list[str]:
    """ページを書き出して、トップからの場所を返す。解説をやめた会社のページは消す。"""
    folder = docs / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    items = [g for g in items if g["id"] in names]
    out = {url(g): guide_page(g, items, names, nexts.get(g["id"]), industry) for g in items}
    out[section_url("guide.html", industry)] = index_page(items, names, industry)
    for p, html in out.items():
        (docs / p).write_text(html, encoding="utf-8")
    for old in folder.glob("*.html"):
        if f"{FOLDER}/{old.name}" not in out:
            old.unlink()
    return list(out)


def main(argv: list[str]) -> int:
    items = load()
    cfg = json.loads((SOURCE.parent / "companies.json").read_text(encoding="utf-8"))
    if bad := problems(items, {c["id"] for c in cfg["companies"]}):
        print("\n".join(bad))
        return 1
    if "--todo" in argv:
        today = datetime.now(JST).date()
        for g in items:
            if today - date.fromisoformat(g["checked"]) > timedelta(days=STALE):
                print(f"見直す: {g['id']} {g['drug']}（{g['checked']}）")
        return 0
    print(f"OK: {len(items)}社")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
