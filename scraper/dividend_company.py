"""会社ごとの「権利落ち日・株主優待・配当」のページ（docs/dividend/<コード>.html）。

「会社名 権利落ち日」「会社名 優待」で検索する人のためのページ。数字は scraper/dividend_page.py の Row、
優待の株数ごとの内容は docs/data/yutai.json の head / rows / note を使う。決まりは README「会社ごとの配当・優待のページ」。
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from statistics import median

from scraper import facts
from scraper import dividends as dv, pages as p
from scraper.dividend_page import FILE, Row, md, percent, when_name, yen

DIR = "dividend"
LONG = 10       # 優待がなくても、これ以上の年数を続けて増配している会社にはページを作る
PEERS = 8       # 「同じ月に権利が付く会社」に出す数


def wanted(r: Row, docs: Path) -> bool:
    """ページを作る会社か。一度作ったページは、条件から外れても消さない（検索から来た人を迷わせないため）。"""
    return bool(r.gift or r.s.get("up", 0) >= LONG or (docs / DIR / f"{r.c['id']}.html").exists())


def record_name(w: str) -> str:
    m, _, d = w.partition("-")
    return f"{m}月{d}日" if d else f"{m}月末"


def upcoming(r: Row, today: date) -> list[dict]:
    """これから約1年の権利の日。{record, last, ex, what: ["配当", "優待"]}"""
    days: dict[date, dict] = {}
    for what, whens in (("配当", r.x["when"]), ("優待", (r.gift or {}).get("when") or [])):
        for w in whens:
            rec, last, ex = dv.next_right([w], today)
            days.setdefault(rec, {"record": rec, "last": last, "ex": ex, "what": []})["what"].append(what)
    return [days[k] for k in sorted(days)]


def gift_words(r: Row) -> str:
    return f"{r.gift['shares']:,}株以上で{r.gift['text']}"


def answer_text(r: Row, days: list[dict]) -> str:
    name, a = r.c["name"], days[0]
    text = (f"{name}の次の権利落ち日は{p.jp_date(a['ex'])}です。{when_name(a['record'])}が基準の{'と'.join(a['what'])}を受け取る権利は、"
            f"前の営業日の{md(a['last'])}の取引が終わるまでに買って、持ち越した人に付きます。")
    other = next((d for d in days if "優待" in d["what"]), None)
    if r.gift and other and other is not a:
        text += f"株主優待の次の権利付き最終日は{p.jp_date(other['last'])}です。"
    return text


def day_table(days: list[dict]) -> str:
    rows = "".join(f"<tr><th scope=\"row\">{when_name(d['record'])}<small>{'・'.join(d['what'])}</small></th><td><b>{p.jp_date(d['last'])}</b></td><td>{p.jp_date(d['ex'])}</td></tr>" for d in days)
    return f'<table class="dc-table"><thead><tr><th>基準の日</th><th>権利付き最終日（この日までに買う）</th><th>権利落ち日</th></tr></thead><tbody>{rows}</tbody></table>'


def gift_table(g: dict) -> str:
    if not g.get("rows"):
        return ""
    head = "".join(f"<th>{p.esc(h)}</th>" for h in g["head"])
    rows = "".join(f'<tr><th scope="row">{n:,}株以上</th>{"".join(f"<td>{p.esc(v)}</td>" for v in vs)}</tr>' for n, *vs in g["rows"])
    return f'<table class="dc-table"><thead><tr><th>持っている株数</th>{head}</tr></thead><tbody>{rows}</tbody></table>'


def gift_section(r: Row) -> str:
    g = r.gift
    if not g:
        return ""
    when = f"基準の日は毎年{'と'.join(record_name(w) for w in g['when'])}です。" if g.get("when") else "基準の日は、会社のページで確かめてください。"
    cond = f'<p>{"" if "条件" in g["cond"] else "条件："}{p.esc(g["cond"])}。</p>' if g.get("cond") else ""
    note = f'<p>{p.esc(g["note"])}。</p>' if g.get("note") else ""
    c = date.fromisoformat(g["checked"])
    return f"""
      <section class="panel" aria-labelledby="gift-h"><div class="panel-head"><h2 id="gift-h">株主優待の内容</h2></div>
        <p class="sec-lead"><b>{p.esc(gift_words(r))}</b>。{when}</p>{gift_table(g)}
        <div class="next-body">{cond}{note}<p class="small muted">{c.year}年{c.month}月{c.day}日に<a href="{p.esc(g["source"])}" target="_blank" rel="noopener">会社のページ</a>で確かめた内容です。優待は変わったり、なくなったりすることがあります。</p></div></section>"""


def cost_section(r: Row) -> str:
    """いくらで、年にいくら受け取れるか。優待のある会社は、優待をもらえるいちばん少ない株数で数える。"""
    price = r.s.get("price")
    if not price:
        return ""
    n = r.gift["shares"] if r.gift else 100
    day = date.fromisoformat(r.s["price_day"])
    rows = [(f"{n:,}株を買う金額", f"約{price * n:,.0f}円", f"{md(day)}の終値 {yen(price)}")]
    if r.annual:
        rows.append(("年間の配当", yen(r.annual * n), f"1株 {yen(r.annual)}・{'会社の予想' if r.year else 'この1年の実績'}"))
        rows.append(("配当の利回り", percent(r.rate), "税金を引く前"))
    else:
        rows.append(("年間の配当", "確認中", "会社の予想を確かめています"))
    if r.gift and r.gift.get("value"):
        rows.append(("1年の優待", f"{r.gift['value']:,}円分", f"{n:,}株の場合"))
    if r.total:
        rows.append(("配当＋優待の利回り", percent(r.total), "優待の金額も足した数字"))
    body = "".join(f'<tr><th scope="row">{a}</th><td><b>{b}</b></td><td class="muted small">{c}</td></tr>' for a, b, c in rows)
    return f"""
      <section class="panel" aria-labelledby="cost-h"><div class="panel-head"><h2 id="cost-h">いくらで、どれだけ受け取れる？</h2></div>
        <table class="dc-table">{f'<tbody>{body}</tbody>'}</table>{r.alerts()}</section>"""


def pay_section(r: Row) -> str:
    ys = (r.s.get("years") or [])[-6:]
    if not ys:
        return ""
    cells = [(f"{y}年{r.x['end']}月期", yen(v), "") for y, v in ys]
    if r.year:
        cells.append((f"{r.x['fy']}年{r.x['end']}月期", yen(r.year), "会社の予想"))
    vs = [v for _, v in ys] + ([r.year] if r.year else [])
    top = max(vs)
    rows = "".join(f'<tr><th scope="row">{a}</th><td class="dc-bar"><i style="width: {v / top * 100:.0f}%"{" class=n" if c else ""}></i></td><td><b>{b}</b>{f"<small>{c}</small>" if c else ""}</td></tr>'
                   for (a, b, c), v in zip(cells, vs))
    up, keep = r.s.get("up", 0), r.s.get("keep", 0)
    run = f"{up}年{'以上' if up == r.s.get('top') else ''}続けて増配しています" if up >= 2 else f"{keep}年{'以上' if keep == r.s.get('top') else ''}減配していません" if keep >= 2 else ""
    plan = {"cut": "今期は減配の予想です", "raise": "今期は増配の予想です", "same": "今期は前の年度と同じ額の予想です"}.get(r.plan or "", "")
    lead = "。".join(x for x in (run and f"終わった年度までで{run}", plan) if x)
    src = f'<p class="small"><a href="{p.esc(r.x["source"])}" target="_blank" rel="noopener">配当の予想の出典</a></p>' if r.year and r.x.get("source") else ""
    note = f"<p>{p.esc(r.x['note'])}。</p>" if r.x.get("note") else ""
    stale = "<p>このあとに決算の発表があったため、いまの額を確認しています。</p>" if r.stale else ""
    return f"""
      <section class="panel" aria-labelledby="pay-h"><div class="panel-head"><h2 id="pay-h">1株の配当の推移</h2></div>
        {f'<p class="sec-lead">{lead}。</p>' if lead else ""}<table class="dc-table"><tbody>{rows}</tbody></table>
        <div class="next-body">{stale}{note}{src}<p class="small muted">年度ごとの合計で、株式分割は調整しています。記念配当や特別配当も含みます。</p></div></section>"""


def move_text(r: Row) -> str:
    s = r.s
    if s.get("times", 0) < dv.MIN_TIMES:
        return ""
    down = sum(e[1] < 0 for e in s["events"])
    text = f"直近{s['times']}回の権利落ち日のうち、株価が前の日より下がったのは{down}回でした（真ん中の値は{p.pct(s['day'])}）。"
    if s.get("fill_n", 0) >= dv.MIN_TIMES:
        f = s["fill"]
        text += f"元の株価に戻るまでは、真ん中の値で{f'{dv.FILL_LIMIT}営業日以上' if f is None else '権利落ち日の当日' if f == 0 else f'{f:g}営業日'}でした。"
    return text


def move_section(r: Row) -> str:
    if not r.s.get("events"):
        return ""

    def back(f) -> str:
        return "まだ戻っていない" if f == "wait" else f"{dv.FILL_LIMIT}日で戻らず" if f is None else "当日" if f == 0 else f"{f}営業日"
    rows = "".join(f'<tr><th scope="row">{date.fromisoformat(d):%Y/%m/%d}</th><td class="{"down" if v < 0 else "up" if v > 0 else ""}">{p.pct(v)}</td><td>{back(f)}</td></tr>' for d, v, _, f in r.s["events"])
    text = move_text(r)
    return f"""
      <section class="panel" aria-labelledby="move-h"><div class="panel-head"><h2 id="move-h">権利落ち日に株価はどう動いた？</h2></div>
        {f'<p class="sec-lead">{text}</p>' if text else ""}<table class="dc-table"><thead><tr><th>権利落ち日</th><th>その日の株価</th><th>元の株価に戻るまで</th></tr></thead><tbody>{rows}</tbody></table>
        <p class="note">前の営業日の終値と比べた値動きです。<a href="../learn/numbers.html#rights">数え方</a></p></section>"""


def faq(r: Row, days: list[dict]) -> list[tuple[str, str]]:
    name, a, g = r.c["name"], days[0], r.gift
    out = [(f"{name}の権利落ち日はいつですか？", f"次は{p.jp_date(a['ex'])}です。権利付き最終日は、その前の営業日の{p.jp_date(a['last'])}です。")]
    if g:
        d = next((d for d in days if "優待" in d["what"]), None)
        out.append((f"{name}の株主優待は何株からもらえますか？", f"{gift_words(r)}です。{'条件は「' + g['cond'] + '」です。' if g.get('cond') else ''}"))
        if d:
            out.append((f"{name}の株主優待は、いつまでに買えばもらえますか？", f"次の基準の日は{p.jp_date(d['record'])}なので、{p.jp_date(d['last'])}の取引が終わるまでに買って持ち越す必要があります。"
                        + ("保有の期間などの条件があるので、初めて買った人は、この回の対象にならないことがあります。" if g.get("cond") else "")))
    if r.annual:
        out.append((f"{name}の配当はいくらですか？", f"年間で1株{yen(r.annual)}（{'会社の予想' if r.year else 'この1年の実績'}）で、利回りは{percent(r.rate)}です。"))
    out.append(("権利落ち日に売っても、もらえますか？", "権利付き最終日の取引が終わったときに持っていれば、権利落ち日に売っても、その回の権利は残ります。ただし、続けて持つことが条件の優待は、売ると期間の数え直しになることがあります。" if g else
                "権利付き最終日の取引が終わったときに持っていれば、権利落ち日に売っても、その回の配当の対象です。"))
    return out


def head_text(r: Row, days: list[dict]) -> tuple[str, str]:
    """検索結果に出る題名と説明。前半30字に、会社名と「権利落ち日」「優待」を入れる。"""
    name, a, g = r.c["name"], days[0], r.gift
    title = f"{name}の権利落ち日はいつ？{'株主優待の内容と利回り' if g else '配当と利回り'}（{r.c['id']}）｜次は{a['ex'].year}年{a['ex'].month}月{a['ex'].day}日"
    desc = f"{name}（{r.c['id']}）の次の権利落ち日は{p.jp_date(a['ex'])}、権利付き最終日は{md(a['last'])}。"
    desc += f"株主優待は{gift_words(r)}。" if g else ""
    desc += f"配当は年{yen(r.annual)}で利回り{percent(r.rate)}。" if r.annual else ""
    return title, desc + "配当の推移と、権利落ち日の株価の動きもまとめています。毎日更新。"


def page(r: Row, peers: list[Row], nxt: dict | None, today: date, compare: str = "") -> str:
    c, name, code = r.c, r.c["name"], r.c["id"]
    days = upcoming(r, today)
    a = days[0]
    title, desc = head_text(r, days)
    topic = "権利落ち日はいつ？株主優待と配当" if r.gift else "権利落ち日はいつ？配当の利回りと推移"
    qa = faq(r, days)
    url = f"{p.SITE}{DIR}/{code}.html"
    ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "権利落ち日カレンダー", "item": f"{p.SITE}{FILE}"},
        {"@type": "ListItem", "position": 2, "name": f"{name}の権利落ち日", "item": url}]},
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": t}} for q, t in qa]}]
    qa_html = "".join(f"<dt>{p.esc(q)}</dt><dd>{p.esc(t)}</dd>" for q, t in qa)
    if nxt:
        day = nxt.get("approx") or f"{p.jp_date(p.place(nxt))}（{p.STATUS[nxt['status']][0]}）"
        earn = f"<p>次の決算発表 <b>{p.esc(day)}</b></p><p class=\"small\">配当や優待の変更は、決算と同じ日に発表されることがあります。</p>"
    else:
        earn = ""
    peer = "".join(f'<li><a href="{q.c["id"]}.html">{p.esc(q.c["name"])}</a><span class="muted small"> {p.esc(q.gift["text"]) if q.gift else "利回り" + percent(q.rate) if q.rate else ""}</span></li>' for q in peers)
    peer_html = f"""
        <section class="panel" aria-labelledby="peer-h"><div class="panel-head"><h2 id="peer-h">{when_name(r.record)}に権利が付くほかの会社</h2></div><ul class="peer-list dc-peers">{peer}</ul></section>""" if peer else ""
    body = f"""    <nav class="crumbs small"><a href="../{FILE}">権利落ち日カレンダー</a> › {p.esc(name)}</nav>
    <h1>{p.esc(name)}（{p.esc(code)}）の{topic}</h1>
    <p class="answer">{p.esc(answer_text(r, days))}</p>
    <div class="company-grid flat co">
      <div class="company-main">
      <section class="panel" aria-labelledby="day-h"><div class="panel-head"><h2 id="day-h">いつまでに買う？これからの権利の日</h2></div>{day_table(days)}</section>{gift_section(r)}{cost_section(r)}{pay_section(r)}{move_section(r)}{f"""
      <section class="panel" aria-labelledby="comp-h"><div class="panel-head"><h2 id="comp-h">ほかの会社と比べると</h2></div><p class="sec-lead">{p.esc(compare)}</p></section>""" if compare else ""}
      <section class="panel" aria-labelledby="faq-h"><div class="panel-head"><h2 id="faq-h">よくある質問</h2></div><dl class="faq">{qa_html}</dl></section>
      </div>
      <aside class="company-side">
        <section class="co-next" data-pic="{c.get('industry', 'chip')}" aria-labelledby="next-h"><h2 id="next-h">次の権利付き最終日 <span data-days-to="{a['last']}"></span></h2>
          <p class="next-date">{md(a['last'])}</p><p>権利落ち日は{md(a['ex'])}</p><p class="small">{when_name(a['record'])}が基準の{'と'.join(a['what'])}</p></section>
        <section class="panel" aria-labelledby="co-h"><div class="panel-head"><h2 id="co-h">{p.esc(name)}の決算</h2></div>
          <div class="next-body">{earn}<p class="small"><a href="../c/{p.esc(code)}.html">決算発表日と、決算後の株価の動きを見る</a></p></div></section>{peer_html}
        <section class="panel" aria-labelledby="more-h"><div class="panel-head"><h2 id="more-h">ほかの会社と比べる</h2></div>
          <div class="next-body"><p class="small"><a href="../{FILE}?key={r.key}">権利落ち日カレンダーで比べる</a></p>
            {"" if r.gift else '<p class="small">この会社に株主優待があるかは、まだ確かめていません。会社のページで確かめてください。</p>'}
            <p class="small muted">今期の配当の予想は会社の発表、株価と過去の配当は Yahoo Finance のデータによります。</p></div></section>
      </aside>
    </div>"""
    return p.page_shell(title, desc, url, body, jsonld=ld, industry="", switch="")


def pick_peers(r: Row, rs: list[Row]) -> list[Row]:
    """同じ日に権利が付く会社。同じ業種、優待のある会社を先に出す。"""
    same = [q for q in rs if q.key == r.key and q is not r]
    ind = r.c.get("industry", "chip")
    return sorted(same, key=lambda q: (q.c.get("industry", "chip") != ind, not q.gift, -(q.total or q.rate or 0), q.c["id"]))[:PEERS]


def build(rs: list[Row], nexts: dict[str, dict | None], today: date, docs: Path) -> list[str]:
    """作ったページ（docs からのパス）。"""
    (docs / DIR).mkdir(exist_ok=True)
    out = []
    moves = [e[1] for r in rs for e in r.s.get("events", []) if e[1] is not None]
    drops = median(moves) if moves else 0.0
    for r in rs:
        (docs / DIR / f"{r.c['id']}.html").write_text(page(r, pick_peers(r, rs), nexts.get(r.c["id"]), today, facts.dividend_text(r, rs, drops)), encoding="utf-8")
        out.append(f"{DIR}/{r.c['id']}.html")
    for old in (docs / DIR).glob("*.html"):   # 配当がなくなった会社や、掲載をやめた会社
        if f"{DIR}/{old.name}" not in out:
            old.unlink()
    return out
