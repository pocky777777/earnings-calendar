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

from scraper import guide_art as art
from scraper import drug_news
from scraper.pages import BRAND, INDUSTRY_NAV, JST, SITE, badge, esc, jp_date, page_shell, place, section_url

SOURCE = Path(__file__).resolve().parent.parent / "drug_guides.json"
FOLDER = "drug"
KINDS = {"company": ("会社の発表", "b-conf"), "guess": ("当サイトの推測", "b-est"), "done": ("済み", "b-done")}
TEXTS = ("id", "what", "stage", "stage_note", "drug", "heading", "lead", "money", "vs", "checked")
LISTS = ("points", "art", "facts", "when", "about", "partner", "profit", "risk", "faq", "sources")
ROW = {"stage": "今の段階", "next": "次の節目", "partner": "提携先", "price": "1人あたりの値段", "peak": "ピーク時の売上の見込み", "cash": "現金"}
BENCH = "4588"   # 比べる物差しにする会社（治験から承認・発売まで進んだオンコリス）
STALE = 45
STALE_OTHERS = 14   # 段階だけの会社


def load(path: Path = SOURCE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else []


def load_others(path: Path = SOURCE) -> list[dict]:
    """くわしい解説はないが、今の段階だけを絵で見せる会社。"""
    return json.loads(path.read_text(encoding="utf-8")).get("others", []) if path.exists() else []


def stage_data(items: list[dict], others: list[dict]) -> dict[str, dict]:
    """会社ごとの、中心の薬の今の段階。会社一覧・会社ページ・カレンダーの詳細で使う。"""
    rows = [{"id": g["id"], "drug": _short_drug(g), "what": g["what"], "stage": g["stage"], "note": g["stage_note"], "next": g["row"]["next"],
             "sold": g["sold"], "page": url(g)} for g in items] + others
    return {x["id"]: {k: x.get(k) for k in ("drug", "what", "stage", "note", "next", "sold", "page", "source", "source_name")} for x in rows}


def other_problems(others: list[dict], items: list[dict], ids: set[str]) -> list[str]:
    out, guided = [], {g["id"] for g in items}
    for x in others:
        k = x.get("id", "?")
        if k not in ids or k in guided:
            out.append(f"{k}: companies.json に無いか、くわしい解説がある会社です")
        if miss := [f for f in ("drug", "what", "stage", "note", "next", "source", "source_name", "checked") if not x.get(f)]:
            out.append(f"{k}: 書いていない項目 {miss}")
        elif x["stage"] not in art.STAGES or not re.match(r"https?://", x["source"]):
            out.append(f"{k}: stage か source")
    return out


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
        if g["stage"] not in art.STAGES:
            out.append(f"{k}: stage は {'/'.join(art.STAGES)} のどれか")
        if len(g["art"]) != 3 or any(n not in art.ICONS for n, _ in g["art"]):
            out.append(f"{k}: art は [絵の名前, 説明] を3つ（絵は scraper/guide_art.py の ICONS）")
        if any(not 0 <= r[1] <= c["max"] for c in g.get("charts", []) for r in c["rows"]):
            out.append(f"{k}: charts の数が max を超えています")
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


def _short(texts: list[str]) -> str:
    """最初の段落だけ見せて、残りはたたむ。"""
    return _ps(texts[:1]) + (f'<details class="more"><summary>もっとくわしく</summary>{_ps(texts[1:])}</details>' if texts[1:] else "")


def _events(rows: list[list[str]]) -> str:
    return '<ul class="ms-list">' + "".join(
        f'<li><p class="ms-when">{esc(t)} <span class="badge {KINDS[k][1]}">{KINDS[k][0]}</span></p>'
        f'<p class="ms-title">{esc(what)}</p><p class="small">{"推測の理由：" if k == "guess" else ""}{esc(why)}</p></li>' for t, what, why, k in rows) + "</ul>"


def _points(g: dict) -> str:
    return '<dl class="points">' + "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in g["points"]) + "</dl>"


def _short_drug(g: dict) -> str:
    return re.split("（", g["drug"])[0]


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
    ahead, done = [w for w in g["when"] if w[3] != "done"], [w for w in g["when"] if w[3] == "done"]
    when = _events(ahead) + (f'<details class="more"><summary>これまでの歩み（{len(done)}件）</summary>{_events(done)}</details>' if done else "")
    e = g["effect"]
    effect = (f'<p>{esc(e["intro"])}</p>{"".join(art.chart(c) for c in g.get("charts", []))}<table class="status-table guide-effect"><tbody>'
              + "".join(f'<tr><th scope="row">{esc(a)}</th><td>{esc(b)}</td></tr>' for a, b in e["rows"])
              + f'</tbody></table><p><b>読むときの注意：</b>{esc(e["note"])}</p>')
    calc = f'<p class="guide-calc">{esc(g["calc"])}</p>' if g.get("calc") else ""
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in g["faq"])
    sources = "".join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{esc(n)}</a></li>' for n, u in g["sources"])
    toc = "".join(f'<li><a href="#{i}">{esc(t)}</a></li>' for i, t in (
        ("sum", "3つのポイント"), ("when", "治験・承認はいつ？"), ("about", "どんな薬？"), ("effect", "効果は？"), ("partner", "提携先は？"),
        ("profit", "売上と利益の見込みは？"), ("risk", "気をつけたい点"), ("vs", "ほかの会社との比較"), ("faq", "よくある質問")))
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
      <div class="company-main">{drug_news.company_panel(drug_news.load(), g["id"], datetime.now(JST).date())}{_panel("sum", "3つのポイント", _points(g) + '<h3 class="ms-sub">今どこまで進んでいる？</h3>' + art.steps(g["stage"], g["stage_note"]))}
{_panel("when", f"{name}の治験・承認はいつ？", when)}
{_panel("about", f"{drug}はどんな薬？", art.flow(g["art"]) + _short(g["about"]) + f'<dl class="guide-facts">{facts}</dl>')}
{_panel("effect", f"{drug}の効果は？", effect)}
{_panel("partner", f"{name}の提携先は？", _short(g["partner"]))}
{_panel("profit", "売上と利益はどれくらい見込まれる？", _ps(g["profit"][:1]) + calc + f"<p>{esc(g['money'])}</p>" + (f'<details class="more"><summary>もっとくわしく</summary>{_ps(g["profit"][1:])}</details>' if g["profit"][1:] else ""))}
{_panel("risk", "気をつけたい点", "<ul>" + "".join(f"<li>{esc(r)}</li>" for r in g["risk"]) + "</ul>")}
{_panel("vs", versus, f"<p>{esc(g['vs'])}</p>" + table)}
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
    cards = "".join(f"""
      <article class="panel guide-card" id="g-{g["id"]}"><span class="art-pic">{art.icon(g["art"][-1][0])}</span>
        <div><h3><a href="{url(g)}">{esc(names[g["id"]])}「{esc(_short_drug(g))}」</a></h3><p class="card-stage"><span class="badge b-ms">{esc(g["row"]["stage"])}</span></p>{_points(g)}</div>
      </article>""" for g in items)
    board = '<dl class="stage-board">' + "".join(
        f'<div{"" if mine else " class=empty"}><dt><span class="stage-pic">{art.stage_icon(art.ROAD[art.position(s)][0])}</span>{s}</dt><dd>{"".join(mine) or "—"}</dd></div>' for s in reversed(art.STAGES)
        for mine in [[f'<a href="{url(g)}">{esc(names[g["id"]])}<span>{esc(_short_drug(g))}</span></a>' for g in items if g["stage"] == s]]) + "</dl>"
    title = f"バイオ株の治験結果はいつ？薬の効果・提携先・売上の見込みを{len(items)}社で比較｜{BRAND}"
    desc = f"{'、'.join(names[g['id']] for g in items)}の薬の効果、治験の結果と承認の時期、提携先、売上の見込みを、やさしい言葉で比較・解説しています。"
    body = f"""    <nav class="crumbs small"><a href="./{nav["home"]}">カレンダー</a> › {nav["guide"]}</nav>
    <h1>バイオ株の治験はいつ？薬の効果と売上の見込みを比較</h1>
    <p class="lead">国内のバイオ{len(items)}社の、どんな薬か、治験の結果や承認はいつか、どこと提携しているか、どれくらいの売上が見込まれるかをまとめています。社名を押すと、くわしい解説が開きます。</p>
    <div class="guide">{_panel("board", "どこまで進んでいる？", board + '<p class="small">上にあるほど発売に近い段階です。会社ごとに、中心の薬の今の位置を示しています。</p>')}
      <h2 class="cards-h">1社ずつの3つのポイント</h2>
      <div class="guide-cards">{cards}
      </div>
      <section class="panel"><details class="more wide"><summary>{len(items)}社を表で比べる</summary><div class="next-body">{compare_table(items, names, "")}<p class="small">売上の見込みは、国の資料と会社の試算で前提が違うため、そのまま大きさを比べられません。</p></div></details></section>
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
    items, others = load(), load_others()
    cfg = json.loads((SOURCE.parent / "companies.json").read_text(encoding="utf-8"))
    ids = {c["id"] for c in cfg["companies"]}
    if bad := problems(items, ids) + other_problems(others, items, ids):
        print("\n".join(bad))
        return 1
    if "--todo" in argv:
        today = datetime.now(JST).date()
        for g in items:
            if today - date.fromisoformat(g["checked"]) > timedelta(days=STALE):
                print(f"見直す: {g['id']} {g['drug']}（{g['checked']}）")
        for x in others:
            if today - date.fromisoformat(x["checked"]) > timedelta(days=STALE_OTHERS):
                print(f"段階（others）を見直す: {x['id']} {x['drug']} 今は{x['stage']}（{x['checked']}）")
        return 0
    print(f"OK: 解説{len(items)}社、段階だけ{len(others)}社")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
