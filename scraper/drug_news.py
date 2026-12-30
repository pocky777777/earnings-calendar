"""創薬の会社の重要な発表（drug_news.json）を、創薬ニュースのページ・会社のページ・薬の解説の上に出す。

ニュースの媒体が取り上げない会社の発表は、見出しの自動収集（news.py）では拾えない。そのため、解説のある会社の発表は
scraper/bio_ir.py が見出しを集め、定期タスクが株価に大きく関わるものだけを選んで、ここに書く。
点検: python -m scraper.drug_news --check
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from scraper.pages import JST, ROOT, esc, jp_date

SOURCE = ROOT / "drug_news.json"
KINDS = ("提携", "治験", "申請・承認", "資金", "業績", "薬の販売", "そのほか")
TONES = {"up": "前進", "down": "遅れ・悪化", "flat": ""}
ON_NEWS = 14      # ニュースのページに出す日数
ON_COMPANY = 45   # 会社のページのいちばん上に出す日数。過ぎたら「これまでの重要な発表」へ


def load(path: Path = SOURCE) -> list[dict]:
    items = json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else []
    return sorted(items, key=lambda x: (x["day"], x["level"]), reverse=True)


def problems(items: list[dict], ids: set[str], today: date) -> list[str]:
    out = []
    for x in items:
        k = f"{x.get('company')} {x.get('day')}"
        if x.get("company") not in ids:
            out.append(f"{k}: companies.json に無い会社です")
        try:
            if date.fromisoformat(x["day"]) > today:
                out.append(f"{k}: day が未来です")
        except (KeyError, ValueError):
            out.append(f"{k}: day は 2026-12-25 の形で書いてください")
        if x.get("level") not in (2, 3) or x.get("kind") not in KINDS or x.get("tone") not in TONES:
            out.append(f"{k}: level は 3か2、kind は {'・'.join(KINDS)}、tone は {'・'.join(TONES)}")
        if not 8 <= len(x.get("title", "")) <= 40:
            out.append(f"{k}: title は8〜40字（いま{len(x.get('title', ''))}字）")
        if not 40 <= len(x.get("body", "")) <= 200:
            out.append(f"{k}: body は40〜200字（いま{len(x.get('body', ''))}字）")
        if not x.get("links") or any(not a.get("source") or not re.match(r"https?://", a.get("url", "")) for a in x["links"]):
            out.append(f"{k}: links に名前とURLが要ります")
    return out


def recent(items: list[dict], today: date, days: int) -> list[dict]:
    return [x for x in items if timedelta(0) <= today - date.fromisoformat(x["day"]) <= timedelta(days=days)]


def _li(x: dict, name: str = "", root: str = "") -> str:
    """発表1件。name を渡すと会社名も出す（ニュースのページ）。"""
    tone = TONES[x["tone"]]
    links = "、".join(f'<a href="{esc(a["url"])}" target="_blank" rel="noopener">{esc(a["source"])}</a>' for a in x["links"])
    who = f'<a class="dn-co" href="{root}c/{esc(x["company"])}.html">{esc(name)}<span>{esc(x["company"])}</span></a>' if name else ""
    return (f'<li class="dn {"dn-big" if x["level"] == 3 else ""}" data-tone="{x["tone"]}">'
            f'<p class="dn-top">{"<span class=" + chr(34) + "badge imp-3" + chr(34) + ">重要</span>" if x["level"] == 3 else ""}<time datetime="{x["day"]}">{jp_date(date.fromisoformat(x["day"])).split("年", 1)[1]}</time>'
            f'<span>{esc(x["kind"])}</span>{f"<b>{tone}</b>" if tone else ""}</p>{who}'
            f'<h3>{esc(x["title"])}</h3><p class="dn-body">{esc(x["body"])}</p>'
            + (f'<p class="dn-stock"><b>株価</b>{esc(x["stock"])}</p>' if x.get("stock") else "")
            + f'<p class="dn-src">出典：{links}</p></li>')


def news_panel(items: list[dict], names: dict[str, str], today: date) -> str:
    """創薬ニュースのいちばん上。大きな発表を先に、残りはたたむ。"""
    mine = [x for x in recent(items, today, ON_NEWS) if x["company"] in names]
    if not mine:
        return ""
    big = [x for x in mine if x["level"] == 3]
    rest = [x for x in mine if x["level"] != 3]
    first, more = (big, rest) if big else (rest[:3], rest[3:])
    row = lambda v: "".join(_li(x, names[x["company"]]) for x in v)
    fold = f'<details class="dn-more"><summary>そのほかの発表（{len(more)}件）</summary><ul class="dn-list">{row(more)}</ul></details>' if more else ""
    return f"""
      <section class="panel dn-panel" aria-labelledby="dn-h">
        <div class="panel-head"><h2 id="dn-h">会社の重要な発表</h2><span class="muted small">この2週間</span></div>
        <ul class="dn-list">{row(first)}</ul>{fold}
        <p class="note"><a href="bio-guide.html">薬の解説がある国内の会社</a>の発表のうち、株価に大きく関わりそうなものを選んでいます。確認は平日の夕方です。</p>
      </section>"""


def company_panel(items: list[dict], cid: str, today: date) -> str:
    """会社のページと薬の解説の上。新しいものは大きく、古いものはたたむ。"""
    mine = [x for x in items if x["company"] == cid and x["day"] <= today.isoformat()]
    if not mine:
        return ""
    new = recent(mine, today, ON_COMPANY)
    old = [x for x in mine if x not in new]
    row = lambda v: f'<ul class="dn-list">{"".join(map(_li, v))}</ul>'
    fold = f'<details class="dn-more"><summary>これまでの重要な発表（{len(old)}件）</summary>{row(old)}</details>' if old else ""
    return f"""
      <section class="panel dn-panel" aria-labelledby="dn-h">
        <div class="panel-head"><h2 id="dn-h">重要な発表</h2></div>{row(new) if new else ""}{fold}
      </section>"""


def main(argv: list[str]) -> int:
    ids = {c["id"] for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    items = load()
    if bad := problems(items, ids, datetime.now(JST).date()):
        print("\n".join(bad))
        return 1
    print(f"OK: 重要な発表 {len(items)}件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
