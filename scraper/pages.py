"""会社ごとの決算発表日のページ（docs/c/<id>.html）と、その一覧・サイトマップを作る。

カレンダー本体（docs/index.html）は JavaScript で表示するので、検索エンジンには中身が伝わりにくい。
そこで、毎晩の更新のあとに会社ごとの「◯◯の決算発表日」という普通の HTML ページを書き出し、
「会社名 決算発表日」のような検索で見つけてもらえるようにする。データは earnings.json だけを使う。

使い方:
    python -m scraper.pages
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
DATA = DOCS / "data" / "earnings.json"
RESULTS = DOCS / "data" / "results.json"   # 発表済みの決算への株価の反応（scraper/results.py が作る）
OUT = DOCS / "c"
SITE = "https://pocky777777.github.io/earnings-calendar/"
BRAND = "ひとくち決算カレンダー"
YOUTUBE = "https://www.youtube.com/@hitokuchi_kessan"
ANALYSIS = "https://claude.ai/artifact/DJkHWzc3LVTn6HLE9SoQKw"   # 決算の解説（毎週更新のartifact版）
JST = ZoneInfo("Asia/Tokyo")
DOW = "月火水木金土日"

# 業界マップと同じ分野の説明（docs/app.js の CAT_INFO と合わせる）
CAT_DESC = {
    "AIの買い手": "データセンターに投資する側。設備投資の見通しが、ほかの分野の需要の目安になります。",
    "AIサーバー・ネットワーク": "サーバーを組み立て、つなぐ会社。買い手の投資が最初に売上になる分野です。",
    "光・電線": "サーバー同士や建物をつなぐ光ファイバーと電線の会社です。",
    "電力・冷却": "データセンターの電源と冷却設備の会社です。",
    "AI半導体": "GPUや専用チップを設計・製造する会社です。",
    "メモリ・素材": "HBMなどのメモリと、ウエハーや化学材料の会社です。",
    "製造装置": "チップを作る・検査する装置の会社。日本企業が強い分野です。",
    "基板・電子部品": "チップを載せる基板と、その材料・部品の会社です。",
}

# 市場の表示名。INTL は米国・日本以外（中国・台湾・韓国・欧州など）の会社
MARKET_NAME = {"JP": "日本株", "US": "米国株", "INTL": "海外株"}

STATUS = {
    "confirmed": ("確定", "b-conf", "会社が発表した日付です。"),
    "estimated": ("予想", "b-est", "会社がまだ日程を出していないため、過去の発表日から出した目安です。会社が発表すると自動で置き換わります。"),
    "done": ("発表済み", "b-done", ""),
}


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def jp_date(d: date) -> str:
    return f"{d.year}年{d.month}月{d.day}日（{DOW[d.weekday()]}）"


def place(ev: dict) -> date:
    """カレンダーに置く日付。時刻が分かっていれば日本時間の日付、なければ現地の日付。"""
    return date.fromisoformat((ev.get("jst") or ev["date"])[:10])


def jst_time(ev: dict) -> str:
    """日本時間の時刻。会社が時刻を出していないときは、いつもの時刻から出した目安なので「頃（例年）」と添える。"""
    t = (ev.get("jst") or "")[11:16]
    if not t:
        return ""
    t = str(int(t[:2])) + t[2:]
    return f"{t}頃（例年の時刻）" if ev.get("jst_guess") else t


def when_text(ev: dict, company: dict) -> str:
    """「2027年1月27日（水）15:30」のような表示。海外の会社は日本時間を書き、現地の日付も添える。"""
    if ev.get("approx"):
        return esc(ev["approx"])
    d = place(ev)
    t = jst_time(ev)
    s = jp_date(d) + (f" {t}" if t else "")
    if company["market"] != "JP":
        local = date.fromisoformat(ev["date"])
        s += "（日本時間）" if t else ""
        s += f"<br><span class=\"muted small\">現地 {local.month}月{local.day}日{(' ' + ev['time']) if ev.get('time') else ''}</span>"
    return s


def badge(ev: dict) -> str:
    if ev.get("approx") and ev["status"] != "done":
        return '<span class="badge b-approx">時期のみ</span>'
    label, cls, _ = STATUS[ev["status"]]
    return f'<span class="badge {cls}">{label}</span>'


VERDICT = {"good": ("好感", "b-up"), "bad": ("失望", "b-down"), "flat": ("反応小", "b-flat")}
EPS_TEXT = {"beat": "予想を上回る", "miss": "予想を下回る", "inline": "予想どおり"}


def pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def result_badge(r: dict) -> str:
    label, cls = VERDICT[r["verdict"]]
    arrow = "▲" if r["change"] > 0 else "▼" if r["change"] < 0 else ""
    return f'<span class="badge {cls}">{label} {arrow}{abs(r["change"]) * 100:.1f}%</span>'


def reaction_summary(name: str, rs: list[dict]) -> str:
    """過去の決算のあとの値動きを1〜2文で。rs は新しい順。"""
    if not rs:
        return ""
    n = len(rs)
    up = sum(r["change"] > 0 for r in rs)
    avg = sum(abs(r["change"]) for r in rs) / n
    big = max(rs, key=lambda r: abs(r["change"]))
    bd = date.fromisoformat(big["react_date"])
    s = (f"{name}の株価は、直近{n}回の決算発表のあと{up}回上がり、{n - up}回下がりました。"
         f"上げ下げの大きさは平均{avg * 100:.1f}%で、いちばん大きく動いたのは{bd.year}年{bd.month}月{bd.day}日の{pct(big['change'])}です。")
    beats = [r for r in rs if r.get("eps")]
    if beats:
        b = sum(r["eps"] == "beat" for r in beats)
        s += f"1株利益は{len(beats)}回のうち{b}回で市場予想を上回りました。"
    return s


def next_event(events: list[dict], today: date) -> dict | None:
    future = [e for e in events if e["status"] != "done" and place(e) >= today]
    return min(future, key=place) if future else None


def page_shell(title: str, description: str, canonical: str, body: str, depth: str = "../") -> str:
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{esc(canonical)}">
  <link rel="icon" href="{depth}favicon.svg" type="image/svg+xml">
  <meta name="theme-color" content="#12306e">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="{BRAND}">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(canonical)}">
  <meta property="og:image" content="{SITE}og.png">
  <meta property="og:locale" content="ja_JP">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="stylesheet" href="{depth}style.css">
  <script src="{depth}analytics.js" defer></script>
</head>
<body>
  <header class="site-header">
    <div class="wrap header-row">
      <a class="brand" href="{depth}">
        <span class="brand-name">{BRAND}</span>
        <span class="brand-sub">AI半導体・データセンター関連の決算予定日</span>
      </a>
      <nav class="tabs" aria-label="ページの移動">
        <a href="{depth}#week">週間</a>
        <a href="{depth}#month">月間</a>
        <a href="{depth}#map">業界マップ</a>
        <a href="{depth}c/">会社一覧</a>
        <a href="{YOUTUBE}" class="yt-link" target="_blank" rel="noopener">YouTube</a>
      </nav>
    </div>
  </header>
  <main class="wrap main company-page">
{body}
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <p>日付は各社のIRページから毎晩自動で取得しています（一部の会社は会社の発表を確認して手入力）。会社の都合で変わることがあるので、最終確認は出典でお願いします。投資の助言ではありません。</p>
      <p><a href="{YOUTUBE}" target="_blank" rel="noopener">YouTube「ひとくち決算」</a>で、決算から見る値動きを短い動画で解説しています。</p>
      <p>決算の中身と日本株への影響は<a href="{ANALYSIS}" target="_blank" rel="noopener">決算の解説ページ</a>にまとめています（毎週月曜更新）。</p>
    </div>
  </footer>
</body>
</html>
"""


def company_page(c: dict, events: list[dict], peers: list[tuple[dict, dict | None]], today: date, generated: str,
                 results: dict | None = None) -> str:
    results = results or {}
    code = c["id"]
    name = c["name"]
    nxt = next_event(events, today)
    past = sorted([e for e in events if e["status"] == "done" or place(e) < today], key=place, reverse=True)
    market = MARKET_NAME.get(c["market"], "日本株")
    res = {e["date"]: results[f"{code}|{e['date']}"] for e in past if f"{code}|{e['date']}" in results}
    recent = [res[e["date"]] for e in past if e["date"] in res][:8]
    summary = reaction_summary(name, recent)
    move = f"過去の決算では株価が平均{sum(abs(r['change']) for r in recent) / len(recent) * 100:.1f}%動いています。" if len(recent) >= 2 else ""

    # 検索結果で目に入るのはタイトルの前半（約30字）なので、「会社名・決算発表日・次回の日付」を先頭に置く。
    # 米国株は「米国株」「日本時間」で探す人が多いので、その言葉をタイトルと説明に入れる。
    us = c["market"] != "JP"   # 米国株と海外株（中国・台湾・韓国・欧州など）
    en = c.get("name_en") or ""
    alias = f"{en}・{code}" if us and en and en != name else code
    if nxt:
        head_date = nxt.get("approx") or jp_date(place(nxt)).split("（")[0]
        state = "時期のみ発表" if nxt.get("approx") else STATUS[nxt["status"]][0]
        t = jst_time(nxt) if not nxt.get("approx") else ""
        if us:
            # 日付は日本時間（時刻が出ていなければいつもの発表時刻から出した日本の日付。place() を参照）
            tz = "・日本時間" if nxt.get("jst") else ""
            title = f"{name}（{code}）の決算発表日｜次回は{head_date}（{state}{tz}）｜{market} 決算スケジュール"
            when = f"日本時間で{head_date} {t}" if t else f"現地の日付で{head_date}"
            desc = (f"{name}（{alias}）の次回の決算発表日は{when}（{state}）。"
                    f"{move}{market}・{c['category']}の決算スケジュールを、過去の発表日と株価の反応、同じ分野の会社の予定と一緒にまとめています。毎晩更新。")
        else:
            title = f"{name}（{code}）の決算発表日｜次回は{head_date}（{state}）｜{BRAND}"
            desc = (f"{name}（{code}）の次回の決算発表日は{head_date}{(' ' + t) if t else ''}（{state}）。"
                    f"{move}{c['category']}の{market}。過去の決算発表日と株価の反応、同じ分野の会社の予定もまとめています。毎晩更新。")
    else:
        title = f"{name}（{code}）の決算発表日｜{market + ' 決算スケジュール' if us else BRAND}"
        desc = f"{name}（{alias}）の決算発表日。{c['category']}の{market}。"

    # 次回の決算
    if nxt:
        note = STATUS[nxt["status"]][2]
        if nxt.get("approx"):
            note = "会社が時期だけを発表しています。日付が決まると自動で置き換わります。"
        basis = f'<p class="muted small">推定の根拠：{esc(nxt["basis"])}</p>' if nxt.get("basis") else ""
        if recent:
            r0 = recent[0]
            basis += (f'<p class="small">前回の決算のあとの株価：{result_badge(r0)}'
                      f'{("（1株利益は" + EPS_TEXT[r0["eps"]] + "）") if r0.get("eps") else ""}</p>')
        src_label = "IRページで確認する" if nxt["status"] == "estimated" else "出典（会社の発表）"
        next_html = f"""
      <section class="panel next-box" aria-labelledby="next-h">
        <div class="panel-head"><h2 id="next-h">次回の決算発表</h2>{badge(nxt)}</div>
        <div class="next-body">
          <p class="next-date">{when_text(nxt, c)}</p>
          <p class="muted small">{esc(nxt.get("label") or "")}</p>
          <p>{esc(note)}</p>
          {basis}
          <p><a href="{esc(nxt.get("source") or c["ir_url"])}" target="_blank" rel="noopener">{src_label}</a></p>
        </div>
      </section>"""
    else:
        next_html = """
      <section class="panel next-box"><div class="next-body"><p>次回の決算発表日はまだ分かっていません。</p></div></section>"""

    def reaction_cell(e: dict) -> str:
        r = res.get(e["date"])
        if not r:
            return "—"
        b, a = date.fromisoformat(r["base_date"]), date.fromisoformat(r["react_date"])
        return f'{result_badge(r)}<br><span class="muted small">{b.month}/{b.day}→{a.month}/{a.day}の終値</span>'

    rows = "".join(
        f"<tr><td>{jp_date(place(e))}</td><td>{esc(e.get('label') or '—')}</td>"
        f"<td>{reaction_cell(e)}</td>"
        f"<td>{EPS_TEXT[res[e['date']]['eps']] if res.get(e['date'], {}).get('eps') else '—'}</td>"
        f"<td>{('<a href=\"' + esc(e['source']) + '\" target=\"_blank\" rel=\"noopener\">出典</a>') if e.get('source') else '—'}</td></tr>"
        for e in past[:8]
    )
    summary_html = f'<p class="note-body">{esc(summary)}</p>' if summary else ""
    past_html = f"""
      <section class="panel" aria-labelledby="past-h">
        <div class="panel-head"><h2 id="past-h">過去の決算と株価の反応</h2></div>{summary_html}
        <div class="scroll-x"><table class="status-table"><thead><tr><th>発表日</th><th>決算</th><th>発表後の株価</th><th>1株利益（市場予想比）</th><th>出典</th></tr></thead>
        <tbody>{rows or '<tr><td colspan="5">まだ記録がありません</td></tr>'}</tbody></table></div>
        <p class="note">発表後の株価は、発表の直前の終値から発表を織り込んだ最初の終値までの値動きです。+3%以上を「好感」、-3%以下を「失望」としています。株価と市場予想は Yahoo Finance のデータから計算しています。</p>
      </section>"""

    peer_rows = "".join(
        f'<li><a href="{esc(p["id"])}.html">{esc(p["name"])}</a>'
        f'<span class="muted small">{(" " + (e.get("approx") or jp_date(place(e)))) if e else " 未定"}</span></li>'
        for p, e in peers
    )
    body = f"""    <nav class="crumbs small"><a href="../">カレンダー</a> › <a href="./">会社一覧</a> › {esc(name)}</nav>
    <h1>{esc(name)}（{esc(code)}）の決算発表日</h1>
    <p class="lead">{esc(c["name_en"])} ・ {market} ・ {esc(c["category"])}{"（業界をけん引する会社）" if c.get("role") == "leader" else ""}</p>
    <div class="company-grid">
      <div class="company-main">{next_html}
{past_html}
      </div>
      <aside class="company-side">
        <section class="panel" aria-labelledby="about-h">
          <div class="panel-head"><h2 id="about-h">{esc(name)}について</h2></div>
          <div class="next-body"><p>{esc(c.get("about") or "")}</p></div>
        </section>
        <section class="panel" aria-labelledby="cat-h">
          <div class="panel-head"><h2 id="cat-h">{esc(c["category"])}</h2></div>
          <div class="next-body">
            <p>{esc(CAT_DESC.get(c["category"], ""))}</p>
            <p class="small"><a href="../#map">業界マップで流れを見る</a></p>
          </div>
        </section>
        <section class="panel" aria-labelledby="peer-h">
          <div class="panel-head"><h2 id="peer-h">同じ分野の会社の次回</h2></div>
          <ul class="peer-list">{peer_rows}</ul>
        </section>
        <section class="panel">
          <div class="next-body">
            <p class="small"><a href="{esc(c["ir_url"])}" target="_blank" rel="noopener">{esc(name)}のIRページ</a></p>
            <p class="small muted">このページの更新：{esc(generated)}（日本時間）</p>
          </div>
        </section>
      </aside>
    </div>"""
    return page_shell(title, desc, f"{SITE}c/{code}.html", body)


def index_page(data: dict, nexts: dict[str, dict | None], generated: str) -> str:
    groups = []
    for cat in data["categories"]:
        items = [c for c in data["companies"] if c["category"] == cat]
        lis = "".join(
            f'<li><a href="{esc(c["id"])}.html">{esc(c["name"])}<span class="muted small">（{esc(c["id"])}）</span></a>'
            f'<span class="small">{(nexts[c["id"]].get("approx") or jp_date(place(nexts[c["id"]]))) if nexts[c["id"]] else "未定"}'
            f'{(" " + badge(nexts[c["id"]])) if nexts[c["id"]] else ""}</span></li>'
            for c in items
        )
        groups.append(f"""
      <section class="panel" aria-labelledby="g-{esc(cat)}">
        <div class="panel-head"><h2 id="g-{esc(cat)}">{esc(cat)}</h2><span class="muted small">{len(items)}社</span></div>
        <ul class="peer-list">{lis}</ul>
      </section>""")
    body = f"""    <nav class="crumbs small"><a href="../">カレンダー</a> › 会社一覧</nav>
    <h1>会社ごとの決算発表日</h1>
    <p class="lead">AI半導体・データセンター関連の日米と海外{len(data["companies"])}社の、次回の決算発表日の一覧です（{esc(generated)} 時点）。</p>
    <div class="index-grid">{"".join(groups)}
    </div>"""
    n = len(data["companies"])
    return page_shell(f"米国株・日本株・海外株の決算スケジュール 会社別一覧（AI半導体・データセンター{n}社）｜{BRAND}",
                      f"エヌビディアやマイクロンなど米国株と、東京エレクトロンやアドバンテストなど日本株、アリババやサムスンなど海外株、AI半導体・データセンター関連{n}社の決算発表日を会社ごとにまとめています。海外の会社も日本時間で表示。",
                      f"{SITE}c/", body)


def sitemap(company_ids: list[str], lastmod: str) -> str:
    urls = [SITE, f"{SITE}c/"] + [f"{SITE}c/{cid}.html" for cid in company_ids]
    items = "\n".join(f"  <url>\n    <loc>{esc(u)}</loc>\n    <lastmod>{lastmod}</lastmod>\n  </url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}\n</urlset>\n'


def build(data: dict, today: date, out: Path = OUT, docs: Path = DOCS, results: dict | None = None) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    gen_at = data.get("generated_at")
    if gen_at:
        g = datetime.fromisoformat(gen_at.replace("Z", "+00:00")).astimezone(JST)
        generated = f"{g.year}年{g.month}月{g.day}日 {g:%H:%M}"   # Windows でも動くよう %-m は使わない
    else:
        generated = f"{today.year}年{today.month}月{today.day}日"
    by_company: dict[str, list[dict]] = {}
    for e in data["events"]:
        by_company.setdefault(e["company"], []).append(e)
    nexts = {c["id"]: next_event(by_company.get(c["id"], []), today) for c in data["companies"]}

    written = []
    ids = []
    for c in data["companies"]:
        peers = [(p, nexts[p["id"]]) for p in data["companies"] if p["category"] == c["category"] and p["id"] != c["id"]]
        peers.sort(key=lambda pe: place(pe[1]) if pe[1] else date.max)
        path = out / f"{c['id']}.html"
        path.write_text(company_page(c, by_company.get(c["id"], []), peers, today, generated, results), encoding="utf-8")
        written.append(path)
        ids.append(c["id"])
    (out / "index.html").write_text(index_page(data, nexts, generated), encoding="utf-8")
    written.append(out / "index.html")
    # 掲載をやめた会社の古いページを消す
    for old in out.glob("*.html"):
        if old.stem not in ids and old.name != "index.html":
            old.unlink()
    (docs / "sitemap.xml").write_text(sitemap(ids, today.isoformat()), encoding="utf-8")
    return written


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    today = datetime.now(JST).date()
    results = json.loads(RESULTS.read_text(encoding="utf-8")).get("results", {}) if RESULTS.exists() else {}
    written = build(data, today, results=results)
    print(f"会社ごとのページを書き出しました: {len(written)} ファイル")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
