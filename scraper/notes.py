"""会社ページの独自の解説（次の決算の見どころ・前回の決算で株価が動いた理由・よくある質問）。

元の文章は company_notes.json に手で書く。書き方は README「会社ごとの解説」。
after は「どの決算のあとに書いたか」。その会社の次の決算が発表されると、見どころは古くなるので自動で消え、
株価の理由は日付つきの見出しで残る。株価の動きの数字は docs/data/results.json から出すので、手では書かない。

使い方:
    python -m scraper.notes --check   # 書き方の点検
    python -m scraper.notes --todo    # 次の決算が出て、書き直しがいる解説を並べる
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "company_notes.json"
KINDS = ("fact", "guess")   # fact: 会社の発表か報道に理由が書いてある。guess: 当サイトの推測（why に根拠を必ず書く）
SMALL = 0.01                # 値動きがこれより小さければ「あまり動かなかった理由」とする


def load(path: Path = SOURCE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else []


def _pairs(x: object, low: int, high: int) -> bool:
    return isinstance(x, list) and low <= len(x) <= high and all(isinstance(p, list) and len(p) == 2 and all(p) for p in x)


def _is_date(s: object) -> bool:
    try:
        return bool(date.fromisoformat(str(s)))
    except ValueError:
        return False


def problems(items: list[dict], ids: set[str], done: set[tuple[str, str]], guided: set[str] = frozenset()) -> list[str]:
    """書き方の間違い。done は発表済みの決算の (会社, 日付)、guided は drug_guides.json にくわしい解説がある会社。"""
    out = []
    for n in items:
        k = n.get("id", "?")
        if k not in ids or k in guided:
            out.append(f"{k}: companies.json に無いか、drug_guides.json に解説がある会社です")
        if (k, n.get("after")) not in done:
            out.append(f"{k}: after は発表済みの決算の日付（earnings.json の date）")
        if not _is_date(n.get("checked")):
            out.append(f"{k}: checked は確かめた日（YYYY-MM-DD）")
        if not _pairs(n.get("watch"), 2, 4):
            out.append(f"{k}: watch は [見出し, 説明] を2〜4つ")
        if not _pairs(n.get("faq"), 1, 4):
            out.append(f"{k}: faq は [質問, 答え] を1〜4つ")
        r = n.get("reason") or {}
        if r.get("kind") not in KINDS or not r.get("text"):
            out.append(f"{k}: reason には text と kind（{'/'.join(KINDS)}）")
        elif r["kind"] == "guess" and not r.get("why"):
            out.append(f"{k}: 推測（guess）には why に根拠を書く")
        if not _pairs(n.get("sources"), 1, 9) or not all(re.match(r"https?://", u) for _, u in n["sources"]):
            out.append(f"{k}: sources は [名前, URL] を1つ以上")
    if len({n.get("id") for n in items}) != len(items):
        out.append("同じ会社の解説が2つあります")
    return out


def _day(iso: str, year: bool = True) -> str:
    d = date.fromisoformat(iso)
    return (f"{d.year}年" if year else "") + f"{d.month}月{d.day}日"


def section(name: str, n: dict | None, last: str | None, result: dict | None) -> str:
    """会社ページに入れるHTML。last は最後に発表された決算の日付、result は after の決算のあとの値動き。"""
    if not n:
        return ""
    fresh = not last or last <= n["after"]
    html = ""
    if fresh:
        points = "".join(f'<h3>{escape(t)}</h3><p class="sec-lead">{escape(x)}</p>' for t, x in n["watch"])
        html += f"""
      <section class="panel" aria-labelledby="watch-h">
        <div class="panel-head"><h2 id="watch-h">{escape(name)}の次の決算の見どころ</h2></div>{points}
      </section>"""
    r, move, word = n["reason"], "", "動いた"
    if result and "change" in result:
        c = result["change"]
        word = "あまり動かなかった" if abs(c) < SMALL else "上がった" if c > 0 else "下がった"
        move = (f'<p class="sec-lead">{_day(n["after"])}に発表した決算の前後で、株価は{_day(result["base_date"], False)}の終値から'
                f'{_day(result["react_date"], False)}の終値までに{f"{c * 100:+.1f}%".replace("-", "−")}動きました。</p>')
    when = "前回の決算" if fresh else f"{_day(n['after'])}の決算"
    why = f'<p class="small"><span class="badge b-est">当サイトの推測</span> 推測の理由：{escape(r["why"])}</p>' if r["kind"] == "guess" else ""
    sources = "".join(f'<li><a href="{escape(u)}" target="_blank" rel="noopener">{escape(t)}</a></li>' for t, u in n["sources"])
    return html + f"""
      <section class="panel" aria-labelledby="reason-h">
        <div class="panel-head"><h2 id="reason-h">{when}で株価が{word}理由</h2></div>{move}<p class="sec-lead">{escape(r["text"])}</p>{why}
        <details class="note"><summary>出典と確かめた日</summary><p>{_day(n["checked"])}に確かめた内容です。投資を勧めるものではありません。</p><ul>{sources}</ul></details>
      </section>"""


def main(argv: list[str]) -> int:
    items = load()
    ids = {c["id"] for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    events = json.loads((ROOT / "docs" / "data" / "earnings.json").read_text(encoding="utf-8"))["events"]
    done = {(e["company"], e["date"]) for e in events if e["status"] == "done"}
    guided = {g["id"] for g in json.loads((ROOT / "drug_guides.json").read_text(encoding="utf-8"))["items"]}
    if bad := problems(items, ids, done, guided):
        print("\n".join(bad))
        return 1
    if "--todo" in argv:
        for n in items:
            if (last := max(d for c, d in done if c == n["id"])) > n["after"]:
                print(f"書き直す: {n['id']}（{n['after']} の決算のあとに書いた。{last} に次の決算）")
        return 0
    print(f"OK: 解説{len(items)}社")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
