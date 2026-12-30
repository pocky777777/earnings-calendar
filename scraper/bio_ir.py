"""解説のある創薬の会社（drug_guides.json）のお知らせのページから、新しい見出しを集める。

会社が発表してもニュースの媒体が取り上げないことがあるため、GitHub Actions（news.yml）がニュースと同じ間隔で読む。
ここで集めるのは「いつ・題名・リンク」だけで、サイトには出さない。重要なものを選んで drug_news.json に書くのは定期タスク。
robots.txt で禁止されたページと、取得を断るサイトは読まない。

使い方: python -m scraper.bio_ir            お知らせのページを読み、bio_ir.json に足す
        python -m scraper.bio_ir --todo     まだ確かめていない発表と、機械で読めない会社を出す
        python -m scraper.bio_ir --seen 記号 記号 …   --todo に出た発表を、確かめ終わったことにする
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from . import fetch
from .update import JST, ROOT

STATE = ROOT / "bio_ir.json"
SEEN = ROOT / "bio_ir_seen.json"   # 確かめ終わった発表。書くのは定期タスクだけなので、Actions の書き込みとぶつからない
KEEP = 45        # この日数より古い発表は持たない
STALE = 2        # この日数読めていない会社は、人の目で確かめる
# 会社ごとのお知らせのページ。2つ目は、JavaScript で表示しているか
PAGES = {
    "4587": ("https://www.peptidream.com/ir/", False),
    "4588": ("https://www.oncolys.com/jp/ir/", True),
    "219A": ("https://heartseed.jp/ir/", True),
    "4565": ("https://investors.nxera.life/jp/news", True),
    "4592": ("https://www.sanbio.com/ir/", True),
    "4593": ("https://www.healios.co.jp/ir/", True),
    "4894": ("https://cuorips.co.jp/", True),
    "4599": ("https://stemrim.com/investors/", False),
    "4884": ("https://www.kringle-pharma.com/ir_info/", True),
    "4563": ("https://www.anges.co.jp/news/", False),
    "4575": ("https://www.canbas.co.jp/ir/news", True),
    "190A": ("https://www.chordiatherapeutics.com/ir/", False),
}
DAY = re.compile(r"(20\d\d)\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})\s*日?")
KIND = re.compile(r"^(?:適時開示|IRニュース|IR資料|IR情報|研究開発情報|ＰＤＲ|PR情報|PR|お知らせ|決算短信|ニュースリリース|プレスリリース|メディア掲載|メディア|広報ブログ|PDR|NEW)\s+")
TAIL = re.compile(r"\s*(?:PDF|URL|NEW|HTML|[（(][\d,.]+\s*[KM]B[）)])\s*$", re.I)
# 株価に関わらない、決まった手続きや行事の知らせ。--todo に出さない
ROUTINE = re.compile(r"休業|年末年始の営業|譲渡制限付株式|月間行使状況|議決権行使結果|アーカイブ|インタビュー記事|対談動画|メディアに?掲載|メディアで紹介|テレビ放映|ブログ|セミナー|説明会|説明動画|プレゼンテーション資料|の振り返り|有価証券報告書|半期報告書|アナリストレポート|決算説明資料|決算短信|インフォグラフィック")


def tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" 　|")
    while (new := TAIL.sub("", KIND.sub("", text))) != text:
        text = new.strip()
    return text


def releases(html: str, base: str) -> list[dict]:
    """日付の付いた見出し。日付の文字から外側へたどり、題名が入ったいちばん小さい囲みを1件とみなす。"""
    soup = BeautifulSoup(html, "html.parser")
    for x in soup(["script", "style", "noscript"]):
        x.decompose()
    out: dict[tuple[str, str], dict] = {}
    for node in soup.find_all(string=DAY):
        box = node.parent
        for _ in range(6):
            if box is None or box.name in ("body", "html", "[document]"):
                break
            text = box.get_text(" ")
            days = DAY.findall(text)
            title = tidy(DAY.sub(" ", text, count=1))
            if len(days) > 1 and len({*days}) > 1 and len(title) > 200:
                break   # 一覧ごと囲んでしまった
            if len(title) >= 8:
                try:
                    day = date(*map(int, days[0])).isoformat()
                except ValueError:
                    break
                a = box if box.name == "a" else box.find("a", href=True) or box.find_parent("a")
                href = urljoin(base, a["href"]) if a is not None and a.get("href") else base
                out.setdefault((day, title[:120]), {"day": day, "title": title[:120], "url": href})
                break
            box = box.parent
    return sorted(out.values(), key=lambda x: x["day"], reverse=True)


def merge(old: list[dict], new: list[dict], today: date) -> list[dict]:
    since = (today - timedelta(days=KEEP)).isoformat()
    by = {(x["day"], x["title"]): x for x in [*new, *old] if since <= x["day"] <= (today + timedelta(days=1)).isoformat()}
    return sorted(by.values(), key=lambda x: (x["day"], x["title"]), reverse=True)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def key(cid: str, x: dict) -> str:
    return f"{cid}|{x['day']}|{x['title']}"


def mark(cid: str, x: dict) -> str:
    return hashlib.sha1(key(cid, x).encode()).hexdigest()[:6]


def waiting(state: dict, seen: set[str]) -> list[tuple[str, dict]]:
    return [(cid, x) for cid, s in state.items() for x in s["items"] if key(cid, x) not in seen and not ROUTINE.search(x["title"])]


def unread(state: dict, today: date) -> list[str]:
    """このごろ機械で読めていない会社。"""
    return [cid for cid in PAGES if (today - date.fromisoformat(state.get(cid, {}).get("read", "2000-01-01"))).days > STALE]


def collect(today: date) -> int:
    state = load(STATE)
    for cid, (url, render) in PAGES.items():
        try:
            got = releases(fetch.get(url, render=render), url)
            if not got and render:   # お知らせの部品が間に合わないことがあるので、もう一度だけ開く
                got = releases(fetch.get(url, render=True), url)
        except Exception as e:   # 1社の失敗で全体を止めない
            print(f"[NG] {cid}: {str(e)[:100]}")
            continue
        got = [x for x in got if x["day"] <= (today + timedelta(days=1)).isoformat()]
        print(f"{cid}: {len(got)}件 {got[0] if got else ''}")
        if got:
            state[cid] = {"read": today.isoformat(), "items": merge(state.get(cid, {}).get("items", []), got, today)}
    fetch.close()
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


def main(argv: list[str]) -> int:
    today = datetime.now(JST).date()
    if not {"--todo", "--seen"} & set(argv):
        return collect(today)
    state = load(STATE)
    seen = set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else set()
    left = waiting(state, seen)
    if "--seen" in argv:
        alive = {key(cid, x) for cid, s in state.items() for x in s["items"]}
        marks = set(argv[argv.index("--seen") + 1:])
        left = [(c, x) for c, x in left if mark(c, x) in marks]
        SEEN.write_text(json.dumps(sorted((seen & alive) | {key(c, x) for c, x in left}), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(left)}件を確かめ終わったことにしました")
        return 0
    names = {c["id"]: c["name"] for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    print(f"## まだ確かめていない創薬の会社の発表（{len(left)}件）")
    for cid, x in left:
        print(f"{mark(cid, x)} {x['day']} {names[cid]}（{cid}） {x['title']} {x['url']}")
    if miss := unread(state, today):
        print("## 機械で読めていない会社（会社名と日付で検索して確かめる）\n" + "、".join(f"{names[c]}（{c}）" for c in miss))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
