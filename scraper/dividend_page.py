"""権利落ち日カレンダーのページ（docs/dividend.html）と、会社ページに出す1枚の枠を作る。計算は scraper/dividends.py。"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from scraper import dividends as dv, pages as p

FILE = "dividend.html"
FILTERS = (
    ("raise", "3年以上連続で増配", "終わった年度の1株配当が、3年以上続けて前の年度より増えている会社。今期に減らす予想の会社は入れていません"),
    ("calm", "前後の値動きが小さめ", f"権利落ち日の前後{dv.SIDE}営業日ずつの株価の揺れ幅が、過去の中央値で{dv.CALM * 100:.0f}%以内の会社"),
    ("fast", "株価の戻りが早め", f"権利落ちのあと元の株価に戻るまでが、過去の中央値で{dv.FAST_DAYS}営業日以内の会社"),
    ("first", "権利の前に決算", "次の権利付き最終日までに決算発表がある会社。増配や減配の発表が先に分かることがあります"),
    ("high", "利回り4%以上", "会社の予想する年間の配当を、最新の終値で割った利回りが4%以上の会社"),
)


def md(d: date) -> str:
    return f"{d.month}/{d.day}（{p.DOW[d.weekday()]}）"


def yen(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".") + "円"


def when_name(r: date) -> str:
    """基準日の呼び方。月末なら「3月末」。"""
    from calendar import monthrange
    return f"{r.month}月末" if r.day == monthrange(r.year, r.month)[1] else f"{r.month}月{r.day}日"


class Row:
    """1社の、次の権利の日と配当と過去の記録。"""

    def __init__(self, c: dict, x: dict, s: dict | None, events: list[dict], today: date):
        self.c, self.x, self.s, self.today = c, x, s or {}, today
        self.record, self.last, self.ex = dv.next_right(x["when"], today)
        self.stale = dv.stale(x, events)
        self.pay = x.get("pay", {}).get(f"{self.record:%Y-%m}")
        # 年間の予想は、次の基準日が入る年度のものだけを使う
        fy = self.record.year + (self.record.month > int(x["end"]))
        self.year = x.get("year") if x.get("fy") == fy else None
        self.fy = fy
        price = self.s.get("price")
        self.rate = self.year / price if self.year and price else None
        nxt = p.next_event(events, today)
        self.earnings = nxt if nxt and not nxt.get("approx") and p.place(nxt) <= self.last else None
        # 会社の今期の予想を、終わった年度の実績と比べる（株式分割は調整ずみ）
        past = self.s.get("years") or []
        was = past[-1][1] if past and past[-1][0] == fy - 1 else None
        self.plan = None if not (self.year and was) else "cut" if self.year < was * 0.995 else "raise" if self.year > was * 1.005 else "same"
        self.tags = dv.tags(s, self.rate, bool(self.earnings), self.plan == "cut")
        self.key = self.last.isoformat()

    def raise_text(self) -> str:
        up, keep, top = self.s.get("up", 0), self.s.get("keep", 0), self.s.get("top", 0)
        text = f"<b>{up}年{'以上' if up == top else ''}連続で増配</b>" if up >= 2 else f"{keep}年{'以上' if keep == top else ''}減配なし" if keep >= 2 else ""
        plan = {"cut": '<small class="dv-cut">今期は減配の予想</small>', "raise": "<small>今期も増配の予想</small>" if up else "<small>今期は増配の予想</small>"}.get(self.plan or "", "")
        return (text + plan) or '<span class="muted">—</span>'

    def swing_text(self) -> str:
        if self.s.get("times", 0) < dv.MIN_TIMES:
            return '<span class="muted">記録が少ない</span>'
        return f'{self.s["swing"] * 100:.1f}%'

    def fill_text(self) -> str:
        if self.s.get("fill_n", 0) < dv.MIN_TIMES:
            return '<span class="muted">記録が少ない</span>'
        f = self.s["fill"]
        return f"{dv.FILL_LIMIT}営業日以上" if f is None else "当日" if f == 0 else f"{f:g}営業日"

    def pay_text(self) -> str:
        return yen(self.pay) if self.pay else '<span class="muted">確認中</span>'

    def year_text(self) -> str:
        if not self.year:
            return '<span class="muted">確認中</span>'
        return yen(self.year) + (f'<b class="dv-rate">{self.rate * 100:.2f}%</b>' if self.rate else "")

    def html(self) -> str:
        c, s = self.c, self.s
        up = s.get("up", 0)
        note = f' data-note="{p.esc(self.x["note"])}"' if self.x.get("note") else ""
        first = f'<span class="badge b-est">{p.md(p.place(self.earnings))}に決算{"" if self.earnings["status"] == "confirmed" else "（予想）"}</span>' if self.earnings else ""
        late = '<span class="badge b-approx">決算後の額は確認中</span>' if self.stale else ""
        name = p.INDUSTRY_NAV[c.get("industry", "chip")]["name"]
        cells = (("次の配当", self.pay_text()), ("年間・利回り", self.year_text()), ("増配", self.raise_text()),
                 ("前後の揺れ", self.swing_text()), ("戻るまで", self.fill_text()))
        return (f'<li data-id="{p.esc(c["id"])}" data-tags="{" ".join(self.tags)}" data-rate="{self.rate or 0:.4f}" data-up="{up if self.plan != "cut" else 0}" data-src="{p.esc(self.x["source"])}"{note} '
                f'data-swing="{s["swing"] if s.get("times", 0) >= dv.MIN_TIMES else 9}">'
                f'<div class="dv-name"><a href="c/{p.esc(c["id"])}.html">{p.esc(c["name"])}</a><span class="muted small">{p.esc(c["id"])}・{name}</span>{first}{late}</div>'
                + "".join(f'<div class="dv-cell"><span class="dv-k">{k}</span><span>{v}</span></div>' for k, v in cells)
                + f'<button type="button" class="dv-more" aria-expanded="false">過去の記録</button><div class="dv-past" hidden></div></li>')


def rows(data: dict, today: date, items: dict, stats: dict) -> list[Row]:
    comp = {c["id"]: c for c in data["companies"]}
    ev: dict[str, list[dict]] = {}
    for e in data["events"]:
        if e["company"] in items:
            ev.setdefault(e["company"], []).append(e)
    out = [Row(comp[i], x, stats.get(i), ev.get(i, []), today) for i, x in items.items() if i in comp]
    return sorted(out, key=lambda r: (r.key, -(r.rate or 0), r.c["id"]))


def page(rs: list[Row], today: date, stats_at: str, price_day: str) -> str:
    groups: dict[str, list[Row]] = {}
    for r in rs:
        groups.setdefault(r.key, []).append(r)
    head = next(iter(groups.values()))
    a = head[0]
    who = "、".join(r.c["name"] for r in sorted(head, key=lambda r: r.c["id"] not in ("2914", "8306", "8058", "9432", "7203", "1605", "4452", "2503"))[:3])
    word = when_name(a.record)
    answer = f"次の権利付き最終日は、{a.last.month}月{a.last.day}日（{p.DOW[a.last.weekday()]}）です。"
    lead = (f"この日の取引が終わったときに株を持っていると、{word}が基準の配当を受け取る権利が付きます（{who}など{len(head)}社）。"
            f"翌営業日の{md(a.ex)}が権利落ち日で、この日から買っても今回の配当の対象にはなりません。")

    tabs = "".join(f'<button type="button" class="dv-tab" data-key="{k}" aria-pressed="false"><b>{when_name(g[0].record)}</b>'
                   f'<span>{md(g[0].last)}まで</span><small>{len(g)}社</small></button>' for k, g in groups.items())
    chips = "".join(f'<button type="button" class="chip dv-chip" data-tag="{k}" aria-pressed="false" title="{p.esc(t)}">{n}<small>{sum(k in r.tags for r in rs)}</small></button>' for k, n, t in FILTERS)
    secs = "".join(f"""
      <section class="dv-group" data-key="{k}" aria-labelledby="d{k}"><div class="dv-head"><h2 id="d{k}">{when_name(g[0].record)}の配当</h2>
        <p><b>{md(g[0].last)}</b>権利付き最終日 <span class="dv-left" data-days-to="{k}"></span></p><p><b>{md(g[0].ex)}</b>権利落ち日</p></div>
        <div class="dv-cols" aria-hidden="true"><span>会社</span><span>次の配当<small>1株</small></span><span>年間・利回り<small>会社の予想</small></span><span>増配</span><span>前後の揺れ<small>過去の中央値</small></span><span>戻るまで<small>過去の中央値</small></span><span></span></div>
        <ul class="dv-list">{"".join(r.html() for r in g)}</ul></section>""" for k, g in groups.items())
    explain = "".join(f"<dt>{n}</dt><dd>{p.esc(t)}。</dd>" for _, n, t in FILTERS)
    faq = [
        ("権利付き最終日と権利落ち日の違いは？", "権利付き最終日は、その配当を受け取るために株を持っている必要がある最後の取引日です。次の営業日が権利落ち日で、配当の分だけ株価が下がりやすい日とされています。"),
        ("権利付き最終日の前の日に買えばいいですか？", "権利付き最終日の取引が終わるまでに買って、そのまま持ち越せば対象になります。株の受け渡しは買った日の2営業日後なので、基準日の当日に買っても間に合いません。"),
        ("権利落ち日に売っても配当はもらえますか？", "権利付き最終日の取引が終わったときに持っていれば、権利落ち日に売っても配当の対象です。ただし、株価が配当の額より大きく下がることもあります。"),
        (f"{word}の権利付き最終日はいつですか？", f"{p.jp_date(a.last)}です。権利落ち日は{p.jp_date(a.ex)}です。"),
    ]
    faq_html = "".join(f"<dt>{p.esc(q)}</dt><dd>{p.esc(t)}</dd>" for q, t in faq)
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": t}} for q, t in faq]}]
    pd = date.fromisoformat(price_day) if price_day else None
    body = f"""    <h1>権利落ち日カレンダー｜配当の権利はいつまで？</h1>
    <p class="answer">{answer}</p>
    <p class="lead">{p.esc(lead)}</p>
    <div class="dv-tabs" role="group" aria-label="基準の月で選ぶ">{tabs}</div>
    <div class="dv-tools"><p class="dv-tools-h" id="dv-f">絞り込み<span class="muted small">いくつでも重ねられます</span></p>
      <div class="dv-chips" role="group" aria-labelledby="dv-f">{chips}</div>
      <p class="dv-state"><span id="dv-count" role="status">{len(rs)}社</span>
        <label>並び順 <select id="dv-sort"><option value="rate">利回りの高い順</option><option value="up">増配の年数が長い順</option><option value="swing">前後の揺れが小さい順</option></select></label></p></div>
    <div id="dv-body">{secs}
    </div>
    <p id="dv-none" class="lead" hidden>条件に合う会社がありません。絞り込みを減らしてみてください。</p>
    <div class="company-main flat">
      <section class="panel" aria-labelledby="how-h"><div class="panel-head"><h2 id="how-h">絞り込みと数字の見方</h2></div>
        <dl class="faq">{explain}
        <dt>前後の揺れ</dt><dd>権利落ち日の{dv.SIDE + 1}営業日前から{dv.SIDE}営業日後までの終値で、いちばん高い日と安い日の差です。直近{dv.TIMES}回までの中央値を出しています。</dd>
        <dt>戻るまで</dt><dd>権利落ち日から数えて、終値が権利付き最終日の終値以上になるまでの営業日数です。直近{dv.TIMES}回までの中央値で、{dv.FILL_LIMIT}営業日で戻らなかった回は「戻らなかった」と数えます。</dd>
        <dt>増配の年数</dt><dd>過去の配当の記録から計算した、終わった年度の数です。記念配当や特別配当も含むため、会社が発表している連続増配の年数と違うことがあります。「以上」は、それより前の記録がないか、決算期の変更で比べられない会社です。</dd></dl>
        <p class="note">配当の額は各社の発表、株価と過去の配当は Yahoo Finance のデータによります（株価は{f"{pd.month}/{pd.day}" if pd else "直近"}の終値）。配当の予想は変わることがあります。過去の値動きは、これからの値動きを約束するものではありません。</p></section>
      <section class="panel" aria-labelledby="faq-h"><div class="panel-head"><h2 id="faq-h">よくある質問</h2></div><dl class="faq">{faq_html}</dl></section>
    </div>
    <script src="dividend.js?v={p.ASSET_V}" defer></script>"""
    title = f"権利落ち日カレンダー｜{word}の権利付き最終日は{a.last.month}月{a.last.day}日｜連続増配・利回りで探せる配当株{len(rs)}社"
    desc = f"{answer}{lead}連続増配、権利落ち日前後の値動きの小ささ、株価の戻りの早さで絞り込めます。毎日更新。"
    return p.page_shell(title, desc, f"{p.SITE}{FILE}", body, depth="", jsonld=ld, industry="")


def panel(r: Row) -> str:
    """会社ページの横に出す枠。"""
    amount = f"<p>1株 <b>{yen(r.pay)}</b>（会社の予想）{'・決算後の額は確認中' if r.stale else ''}</p>" if r.pay else ""
    up = r.s.get("up", 0)
    more = f"<p>{r.raise_text().replace('<small', '・<small')}</p>" if up >= dv.RAISE_YEARS or r.plan == "cut" else ""
    return f"""
        <section class="panel" aria-labelledby="dv-h">
          <div class="panel-head"><h2 id="dv-h">次の配当の権利</h2></div>
          <div class="next-body"><p>権利付き最終日 <b>{md(r.last)}</b><br>権利落ち日 {md(r.ex)}</p>{amount}{more}
            <p class="small"><a href="../{FILE}">権利落ち日カレンダーで比べる</a></p></div>
        </section>"""


def load_rows(data: dict, today: date, docs: Path) -> tuple[list[Row], dict]:
    items = dv.load(docs / "data" / dv.SRC.name)
    path = docs / "data" / dv.STATS.name
    st = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"companies": {}}
    return (rows(data, today, items, st["companies"]) if items else []), st


def build(rs: list[Row], st: dict, today: date, docs: Path) -> bool:
    if not rs:
        return False
    days = [s["price_day"] for s in st["companies"].values() if s.get("price_day")]
    (docs / FILE).write_text(page(rs, today, st.get("generated_at", ""), max(days, default="")), encoding="utf-8")
    return True
