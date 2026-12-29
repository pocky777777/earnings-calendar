"""権利落ち日カレンダーのページ（docs/dividend.html）と、会社ページに出す1枚の枠を作る。計算は scraper/dividends.py。"""
from __future__ import annotations

from calendar import monthrange
from datetime import date
from pathlib import Path

from scraper import dividends as dv, pages as p

FILE = "dividend.html"
SHOW = 30        # はじめに見せる会社の数（基準の月ごと）。残りは「もっと見る」で開く
TAX = 0.20315    # 配当にかかる税金（所得税・復興特別所得税・住民税）
FILTERS = (
    ("raise", "3年以上連続で増配", f"終わった年度の1株配当が、{dv.RAISE_YEARS}年以上続けて前の年度より増えている会社。今期に減らす予想の会社は入れていません"),
    ("calm", "前後の値動きが小さめ", f"権利落ち日の前後{dv.SIDE}営業日ずつの株価の揺れ幅が、過去の中央値で{dv.CALM * 100:.0f}%以内の会社"),
    ("fast", "株価の戻りが早め", f"権利落ちのあと元の株価に戻るまでが、過去の中央値で{dv.FAST_DAYS}営業日以内の会社"),
    ("first", "権利の前に決算", "次の権利付き最終日までに決算発表がある会社。増配や減配の発表が先に分かることがあります"),
    ("high", "利回り4%以上", "選んでいる表示の利回りが4%以上の会社"),
    ("gift", "優待あり", "株主優待の中身を、会社の発表で確かめられた会社。ここに出ていない会社にも、優待があることがあります"),
    ("safe", "注意マークを除く", "株価の下げや減配の予想で、注意マークが付いている会社を外します"),
)


def md(d: date) -> str:
    return f"{d.month}/{d.day}（{p.DOW[d.weekday()]}）"


def yen(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".") + "円"


def percent(v: float) -> str:
    return f"{v * 100:.2f}%"


def when_name(r: date) -> str:
    """基準日の呼び方。月末なら「3月末」。"""
    return f"{r.month}月末" if r.day == monthrange(r.year, r.month)[1] else f"{r.month}月{r.day}日"


class Row:
    """1社の、次の権利の日と配当と過去の記録。"""

    def __init__(self, c: dict, x: dict, s: dict | None, events: list[dict], today: date, gift: dict | None = None, warn: dict | None = None, why: dict | None = None):
        self.c, self.x, self.s, self.today, self.gift = c, x, s or {}, today, gift
        self.record, self.last, self.ex = dv.next_right(x["when"], today)
        self.stale = dv.stale(x, events)
        self.pay = x.get("pay", {}).get(f"{self.record:%Y-%m}")
        # 年間の予想は、次の基準日が入る年度のものだけを使う。なければ、この1年に出た配当
        fy = self.record.year + (self.record.month > int(x["end"]))
        self.year = x.get("year") if x.get("fy") == fy else None
        self.annual = self.year or (None if x.get("hold") else self.s.get("year")) or None
        price = self.s.get("price")
        self.rate = self.annual / price if self.annual and price else None
        self.total = None   # 配当＋優待
        if gift and gift.get("value") and self.rate and not dv.split_since(self.s, gift.get("checked", "9999")):
            n = gift["shares"]
            self.total = (self.annual * n + gift["value"]) / (price * n)
        # 会社の今期の予想を、終わった年度の実績と比べる（株式分割は調整ずみ）
        past = self.s.get("years") or []
        was = past[-1][1] if past and past[-1][0] == fy - 1 else None
        self.plan = None if not (self.year and was) else "cut" if self.year < was * 0.995 else "raise" if self.year > was * 1.005 else "same"
        nxt = p.next_event(events, today)
        self.earnings = nxt if nxt and not nxt.get("approx") and p.place(nxt) <= self.last else None
        self.drop = dv.dropped(self.s, self.rate)
        self.high = bool(self.rate and self.rate >= dv.HIGH)
        self.why = why
        self.warn = warn if self.drop or self.high else None   # 株価が戻るか利回りが下がれば、赤も自動で消える
        self.tags = dv.tags(s, bool(self.earnings), self.plan == "cut")
        if gift:
            self.tags.append("gift")
        if not (self.warn or self.drop or self.plan == "cut"):
            self.tags.append("safe")
        self.key = self.last.isoformat()

    def raise_text(self) -> str:
        up, keep, top = self.s.get("up", 0), self.s.get("keep", 0), self.s.get("top", 0)
        text = f"<b>{up}年{'以上' if up == top else ''}連続で増配</b>" if up >= 2 else f"{keep}年{'以上' if keep == top else ''}減配なし" if keep >= 2 else ""
        plan = {"cut": '<small class="dv-cut">今期は減配の予想</small>', "raise": f"<small>今期{'も' if up else 'は'}増配の予想</small>"}.get(self.plan or "", "")
        return (text + plan) or '<span class="muted">—</span>'

    def bars(self) -> str:
        """年度ごとの1株配当の小さな棒。いちばん右の薄い棒は今期の予想。"""
        ys = [v for _, v in (self.s.get("years") or [])][-5:]
        if len(ys) < 2:
            return ""
        vs = ys + ([self.year] if self.plan else [])
        top = max(vs)
        rects = "".join(f'<rect x="{i * 8}" y="{24 - max(v / top * 22, 1):.0f}" width="6" height="{max(v / top * 22, 1):.0f}"{' class="n"' if self.plan and i == len(ys) else ""}/>' for i, v in enumerate(vs))
        return f'<svg class="dv-bars" viewBox="0 0 48 24" width="48" height="24" aria-hidden="true">{rects}</svg>'

    def swing_text(self) -> str:
        return f'{self.s["swing"] * 100:.1f}%' if self.s.get("times", 0) >= dv.MIN_TIMES else '<span class="muted">記録不足</span>'

    def fill_text(self) -> str:
        if self.s.get("fill_n", 0) < dv.MIN_TIMES:
            return '<span class="muted">記録不足</span>'
        f = self.s["fill"]
        return f"{dv.FILL_LIMIT}日以上" if f is None else "当日" if f == 0 else f"{f:g}日"

    def alerts(self) -> str:
        """赤は、株価が下がった理由を記事で確かめた会社。橙は、値動きだけから自動で付けたもの。"""
        s = self.s
        if self.warn:
            return (f'<p class="dv-alert red"><b>注意</b>{p.esc(self.warn["text"])}。この1年の高値から{abs(s["high"]) * 100:.0f}%安'
                    f'<a href="{p.esc(self.warn["source"])}" target="_blank" rel="noopener">出典</a></p>')
        if self.drop:
            return f'<p class="dv-alert"><b>株価の下げ</b>この1年の高値から{abs(s["high"]) * 100:.0f}%安。利回りが高く見えています</p>'
        if self.high:
            src = f'<a href="{p.esc(self.why["source"])}" target="_blank" rel="noopener">出典</a>' if self.why else ""
            return f'<p class="dv-alert why"><b>高い理由</b>{p.esc(self.why["text"] if self.why else dv.reason(s, self.annual))}{src}</p>'
        return ""

    def html(self, late: bool, own: bool = False) -> str:
        c, s = self.c, self.s
        up = s.get("up", 0) if self.plan != "cut" else 0
        note = f' data-note="{p.esc(self.x["note"])}"' if self.x.get("note") else ""
        src = f' data-src="{p.esc(self.x["source"])}"' if self.x.get("source") else ""
        marks = f'<span class="badge b-est">{p.md(p.place(self.earnings))}に決算{"" if self.earnings["status"] == "confirmed" else "（予想）"}</span>' if self.earnings else ""
        marks += '<span class="badge b-approx">決算後の額は確認中</span>' if self.stale else ""
        name = p.INDUSTRY_NAV[c.get("industry", "chip")]["name"]
        r, t = self.rate or 0, self.total or self.rate or 0
        # 数字は、選んだ表示に合わせて docs/dividend.js が入れ替える
        year = f'{yen(self.annual)}<small>{"会社の予想" if self.year else "この1年の実績"}</small>' if self.annual else '<span class="muted">確認中</span>'
        pay = f"<small>次は{yen(self.pay)}</small>" if self.pay else ""
        gift = ""
        link = f' <a href="dividend/{p.esc(c["id"])}.html">{"優待と配当をくわしく" if self.gift else "配当をくわしく"}</a>' if own else ""
        if self.gift:
            g = self.gift
            worth = f'年{g["value"]:,}円分' if g.get("value") else "金額にできない優待"
            gift = f'<p class="dv-gift"><b>優待</b>{p.esc(g["text"])}<small>{g["shares"]:,}株・{worth}{"・" + p.esc(g["cond"]) if g.get("cond") else ""}</small>{link}</p>'
        return (f'<li{" class=late" if late else ""} data-id="{p.esc(c["id"])}" data-tags="{" ".join(self.tags)}" data-ind="{c.get("industry", "chip")}" data-r="{r:.4f}" data-t="{t:.4f}" data-up="{up}" '
                f'data-swing="{s["swing"] if s.get("times", 0) >= dv.MIN_TIMES else 9}"{src}{note}>'
                f'<div class="dv-name"><a href="c/{p.esc(c["id"])}.html">{p.esc(c["name"])}</a><span class="muted small">{p.esc(c["id"])}・{name}</span>{marks}</div>'
                f'<div class="dv-rate"><b>{percent(r) if r else "—"}</b><small></small></div>'
                f'<div class="dv-c dv-pay"><i>年間の配当</i><span>{year}{pay}</span></div>'
                f'<div class="dv-c dv-up"><i>配当の推移</i><span>{self.bars()}<span>{self.raise_text()}</span></span></div>'
                f'<div class="dv-c"><i>前後の揺れ</i><span>{self.swing_text()}</span></div>'
                f'<div class="dv-c"><i>戻るまで</i><span>{self.fill_text()}</span></div>'
                f'<button type="button" class="dv-more" aria-expanded="false">過去の記録</button>{self.alerts()}{gift}<div class="dv-past" hidden></div></li>')


def rows(data: dict, today: date, items: dict, stats: dict, gifts: dict | None = None, warns: dict | None = None, whys: dict | None = None) -> list[Row]:
    comp = {c["id"]: c for c in data["companies"]}
    ev: dict[str, list[dict]] = {}
    for e in data["events"]:
        if e["company"] in items:
            ev.setdefault(e["company"], []).append(e)
    out = [Row(comp[i], x, stats.get(i), ev.get(i, []), today, (gifts or {}).get(i), (warns or {}).get(i), (whys or {}).get(i)) for i, x in items.items() if i in comp]
    return sorted((r for r in out if r.rate or r.x.get("hold")), key=lambda r: (r.key, -(r.rate or 0), r.c["id"]))


KNOWN = "2914 1605 4452 2503 8267 3086 8306 8058 9432 7203".split()   # はじめの説明で名前を出す、よく知られた会社


def page(rs: list[Row], price_day: str, own: set[str] = frozenset()) -> str:
    groups: dict[str, list[Row]] = {}
    for r in rs:
        groups.setdefault(r.key, []).append(r)
    head = next(iter(groups.values()))
    a = head[0]
    who = "、".join(r.c["name"] for r in sorted(head, key=lambda r: KNOWN.index(r.c["id"]) if r.c["id"] in KNOWN else 99)[:3])
    word = when_name(a.record)
    answer = f"次の権利付き最終日は、{a.last.month}月{a.last.day}日（{p.DOW[a.last.weekday()]}）です。"
    lead = (f"この日の取引が終わったときに株を持っていると、{word}が基準の配当を受け取る権利が付きます（{who}など{len(head)}社）。"
            f"翌営業日の{md(a.ex)}が権利落ち日で、この日から買っても今回の配当の対象にはなりません。")

    # はじめは、いちばん近い基準日の会社だけを見せる
    tabs = "".join(f'<button type="button" class="dv-tab" data-key="{k}" aria-pressed="{"true" if i == 0 else "false"}" title="{md(g[0].last)}まで">{when_name(g[0].record)}'
                   f'<small>{len(g)}社</small></button>' for i, (k, g) in enumerate(groups.items()))
    tabs = f'<button type="button" class="dv-tab" data-key="" aria-pressed="false">すべて<small>{len(rs)}社</small></button>' + tabs
    chips = "".join(f'<button type="button" class="chip dv-chip" data-tag="{k}" aria-pressed="false">{n}</button>' for k, n, _ in FILTERS)
    inds = "".join(f'<option value="{i}">{n["name"]}</option>' for i, n in p.INDUSTRY_NAV.items() if any(r.c.get("industry", "chip") == i for r in rs))
    secs = "".join(f"""
      <section class="dv-group" data-key="{k}" aria-labelledby="d{k}"{"" if i == 0 else " hidden"}><div class="dv-head"><h2 id="d{k}">{when_name(g[0].record)}の配当</h2>
        <p><b>{md(g[0].last)}</b>権利付き最終日 <span class="dv-left" data-days-to="{k}"></span></p><p><b>{md(g[0].ex)}</b>権利落ち日</p></div>
        <div class="dv-cols" aria-hidden="true"><span>会社</span><span class="dv-rh">利回り</span><span>年間の配当</span><span>配当の推移</span><span>前後の揺れ</span><span>戻るまで</span><span></span></div>
        <ul class="dv-list">{"".join(r.html(n >= SHOW, r.c["id"] in own) for n, r in enumerate(g))}</ul>
        <button type="button" class="dv-all"{" hidden" if len(g) <= SHOW else ""}>残りの{len(g) - SHOW}社も見る</button></section>""" for i, (k, g) in enumerate(groups.items()))
    explain = "".join(f"<dt>{n}</dt><dd>{p.esc(t)}。</dd>" for _, n, t in FILTERS)
    faq = [
        ("権利付き最終日と権利落ち日の違いは？", "権利付き最終日は、その配当を受け取るために株を持っている必要がある最後の取引日です。次の営業日が権利落ち日で、配当の分だけ株価が下がりやすい日とされています。"),
        ("権利付き最終日の前の日に買えばいいですか？", "権利付き最終日の取引が終わるまでに買って、そのまま持ち越せば対象になります。株の受け渡しは買った日の2営業日後なので、基準日の当日に買っても間に合いません。"),
        ("権利落ち日に売っても配当はもらえますか？", "権利付き最終日の取引が終わったときに持っていれば、権利落ち日に売っても配当の対象です。ただし、株価が配当の額より大きく下がることもあります。"),
        ("利回りが高い株ほど得ですか？", "そうとは限りません。利回りは配当を株価で割った数字なので、業績の悪化などで株価が下がっても高くなります。減配されると、利回りも下がります。"),
        (f"{word}の権利付き最終日はいつですか？", f"{p.jp_date(a.last)}です。権利落ち日は{p.jp_date(a.ex)}です。"),
    ]
    faq_html = "".join(f"<dt>{p.esc(q)}</dt><dd>{p.esc(t)}</dd>" for q, t in faq)
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": t}} for q, t in faq]}]
    pd = date.fromisoformat(price_day) if price_day else None
    closing = f"{pd.month}/{pd.day}の終値" if pd else "直近の終値"
    body = f"""    <h1>権利落ち日カレンダー｜配当の権利はいつまで？</h1>
    <p class="answer">{answer}</p>
    <p class="lead">{p.esc(lead)}</p>
    <div class="dv-tools">
      <div class="dv-mode" role="group" aria-label="利回りの表示"><span>利回りの表示</span><div><button type="button" data-mode="r" aria-pressed="true">配当だけ</button><button type="button" data-mode="t" aria-pressed="false">配当＋優待</button><button type="button" data-mode="n" aria-pressed="false">税引き後</button></div></div>
      <div class="dv-chips" role="group" aria-label="絞り込み（重ねて使えます）">{chips}</div>
      <p class="dv-state"><span id="dv-count" role="status">{len(head)}社</span>
        <label><span class="sr-only">業種</span><select id="dv-ind"><option value="">すべての業種</option>{inds}</select></label>
        <label><span class="sr-only">並び順</span><select id="dv-sort"><option value="rate">利回りの高い順</option><option value="up">増配の年数が長い順</option><option value="swing">前後の揺れが小さい順</option></select></label></p>
      <p class="small muted" id="dv-note">利回りは{closing}で計算し、毎日更新しています。</p></div>
    <div id="dv-body">{secs}
    </div>
    <p id="dv-none" class="lead" hidden>条件に合う会社がありません。絞り込みを減らすか、「すべて」の月を選んでみてください。</p>
    <div class="company-main flat">
      <section class="panel" aria-labelledby="how-h"><div class="panel-head"><h2 id="how-h">数字と絞り込みの見方</h2></div>
        <dl class="faq"><dt>利回りの表示</dt><dd>「配当だけ」は、年間の配当を株価で割った数字です。「配当＋優待」は、優待をもらえるいちばん少ない株数を持ったときに、優待の金額も足した数字です。金額にできない優待は足していません。「税引き後」は、配当から{TAX * 100:.3f}%の税金を引いた数字です（優待は含みません）。</dd>
        <dt>年間の配当</dt><dd>「会社の予想」は今期の予想、「この1年の実績」は、会社の予想を確かめられていない会社の、直近1年に出た配当です（予想を出していない会社もあります）。</dd>
        <dt>高い理由</dt><dd>利回りが{dv.HIGH * 100:.0f}%以上の会社に付けています。出典がないものは、配当と株価の動きから自動で書いています。利回りが{dv.PROOF * 100:.0f}%以上なのに会社の予想を確かめられていない会社は、利回りを出さず「確認中」としています。</dd>
        <dt>注意マーク</dt><dd>赤の「注意」は、株価が下がった理由を記事や会社の発表で確かめた会社です。橙の「株価の下げ」は、利回りが{dv.DROP_YIELD * 100:.1f}%以上で、株価がこの1年の高値から{abs(dv.DROP_HIGH) * 100:.0f}%以上、1年前からも{abs(dv.DROP_YEAR) * 100:.0f}%以上下がっている会社に、自動で付けています。マークがなくても、配当が減ることはあります。</dd>
        {explain}
        <dt>前後の揺れ</dt><dd>権利落ち日の{dv.SIDE + 1}営業日前から{dv.SIDE}営業日後までの終値で、いちばん高い日と安い日の差です。直近{dv.TIMES}回までの中央値を出しています。</dd>
        <dt>戻るまで</dt><dd>権利落ち日から数えて、終値が権利付き最終日の終値以上になるまでの営業日数です。直近{dv.TIMES}回までの中央値で、{dv.FILL_LIMIT}営業日で戻らなかった回は「戻らなかった」と数えます。</dd>
        <dt>配当の推移</dt><dd>棒は年度ごとの1株配当で、右端の薄い棒が今期の予想です。増配の年数は過去の配当の記録から計算しています。記念配当や特別配当も含むため、会社が発表している年数と違うことがあります。「以上」は、それより前の記録がないか、決算期の変更で比べられない会社です。</dd></dl>
        <p class="note">今期の配当の予想は各社の発表、株価と過去の配当は Yahoo Finance のデータによります。配当や優待は変わることがあります。過去の値動きは、これからの値動きを約束するものではありません。</p></section>
      <section class="panel" aria-labelledby="faq-h"><div class="panel-head"><h2 id="faq-h">よくある質問</h2></div><dl class="faq">{faq_html}</dl></section>
    </div>
    <script src="dividend.js?v={p.ASSET_V}" defer></script>"""
    title = f"権利落ち日カレンダー｜{word}の権利付き最終日は{a.last.month}月{a.last.day}日｜連続増配・優待込み利回りで探せる{len(rs)}社"
    desc = f"{answer}{lead}連続増配、権利落ち日前後の値動きの小ささ、配当＋優待の利回りで比べられます。毎日更新。"
    return p.page_shell(title, desc, f"{p.SITE}{FILE}", body, depth="", jsonld=ld, industry="", switch=f"""
    <div class="industries months">
      <div class="wrap ind-row">
        <div class="ind-strip" role="group" aria-label="基準の月で選ぶ">{tabs}</div>
        <button type="button" class="ind-all" id="dv-months" aria-expanded="false">すべての月</button>
      </div>
    </div>""")


def panel(r: Row, own: bool = False) -> str:
    """会社ページの横に出す枠。own は、会社ごとの配当・優待のページがあるか。"""
    link = f'<p><a href="../dividend/{p.esc(r.c["id"])}.html">{p.esc(r.c["name"])}の{"優待の内容と" if r.gift else ""}権利落ち日をくわしく</a></p>' if own else ""
    amount = f"<p>1株 <b>{yen(r.pay)}</b>（会社の予想）{'・決算後の額は確認中' if r.stale else ''}</p>" if r.pay else ""
    rate = f"<p>利回り <b>{percent(r.rate)}</b>（{'会社の予想' if r.year else 'この1年の実績'}・{int(r.s['price_day'][5:7])}/{int(r.s['price_day'][8:])}の終値）</p>" if r.rate else ""
    up = r.s.get("up", 0)
    more = f"<p>{r.raise_text().replace('<small', '・<small')}</p>" if up >= dv.RAISE_YEARS or r.plan == "cut" else ""
    gift = f'<p>優待：{p.esc(r.gift["text"])}（{r.gift["shares"]:,}株）</p>' if r.gift else ""
    return f"""
        <section class="panel" aria-labelledby="dv-h">
          <div class="panel-head"><h2 id="dv-h">次の配当の権利</h2></div>
          <div class="next-body"><p>権利付き最終日 <b>{md(r.last)}</b><br>権利落ち日 {md(r.ex)}</p>{amount}{rate}{more}{r.alerts()}{gift}{link}
            <p class="small"><a href="../{FILE}?key={r.key}">権利落ち日カレンダーで比べる</a></p></div>
        </section>"""


def load_rows(data: dict, today: date, docs: Path) -> tuple[list[Row], str]:
    """(会社の並び, 株価の日付)"""
    f = docs / "data"
    stats = dv.load_plain(f / dv.STATS.name).get("companies", {})
    items = dv.merge(dv.load(f / dv.SRC.name), dv.load_plain(f / dv.AUTO.name), stats, *dv.load_hold(f / dv.SRC.name))
    rs = rows(data, today, items, stats, dv.load(f / dv.YUTAI.name), dv.load(f / dv.WARN.name), dv.load_plain(f / dv.WARN.name).get("why", {}))
    return rs, max((s["price_day"] for s in stats.values()), default="")


def build(rs: list[Row], price_day: str, docs: Path, own: set[str] = frozenset()) -> bool:
    if not rs:
        return False
    (docs / FILE).write_text(page(rs, price_day, own), encoding="utf-8")
    return True
