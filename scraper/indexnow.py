"""増えたページと中身が変わったページを、Bing などの検索エンジンに知らせる（IndexNow）。

サイトマップにある全ページの本文から指紋を作り、前回知らせたときの指紋と比べて、違うページだけを送る。
前回の指紋は GitHub Actions のキャッシュに置く（.github/workflows/indexnow.yml）。なければ全ページを送る。
KEY はサイトの持ち主だと示す合言葉で、docs/<KEY>.txt と同じもの（公開してよい）。Google は IndexNow に対応していない。
使い方: python3 -m scraper.indexnow 指紋のファイル [--dry-run]
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .pages import SITE

DOCS = Path(__file__).resolve().parent.parent / "docs"
KEY = "d74178e1dceaf65b411fece5def840b1"
ENDPOINT = "https://www.bing.com/indexnow"   # 受け取った先が、ほかの対応エンジンにも伝える
LIMIT = 10000   # 1回に送れるURLの上限


def fingerprint(page: str) -> str:
    """本文の指紋。毎回変わる「このページの更新」の時刻と、全ページ共通のメニューの変化では変わらない。"""
    title = re.search(r"<title>.*?</title>", page, re.S)
    main = re.search(r"<main\b.*?</main>", page, re.S)
    text = (title[0] if title else "") + (main[0] if main else page)
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S)
    text = re.sub(r"このページの更新：[^<]*", " ", text)
    text = " ".join(re.sub(r"<[^>]+>", " ", text).split())
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def current(docs: Path = DOCS) -> dict[str, str]:
    """サイトマップにあるページの {URL: 指紋}。"""
    out = {}
    for url in re.findall(r"<loc>([^<]+)</loc>", (docs / "sitemap.xml").read_text(encoding="utf-8")):
        path = url.removeprefix(SITE)
        file = docs / (path + "index.html" if path == "" or path.endswith("/") else path)
        if file.exists():
            out[url] = fingerprint(file.read_text(encoding="utf-8"))
    return out


def changed(old: dict[str, str], new: dict[str, str]) -> list[str]:
    """増えた・変わったページと、なくなったページ。"""
    return [u for u in new if old.get(u) != new[u]] + [u for u in old if u not in new]


def get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read().decode("utf-8")


def wait_until_live(url: str, want: str, tries: int = 20, pause: int = 30) -> bool:
    """GitHub Pages に反映されるまで待つ（最長10分）。反映の前に知らせると、古いページを読まれてしまう。"""
    for i in range(tries):
        try:
            if fingerprint(get(url)) == want:
                return True
        except OSError:
            pass
        if i < tries - 1:
            time.sleep(pause)
    return False


def send(urls: list[str]) -> None:
    host = SITE.split("/")[2]
    for i in range(0, len(urls), LIMIT):
        body = {"host": host, "key": KEY, "keyLocation": f"{SITE}{KEY}.txt", "urlList": urls[i:i + LIMIT]}
        req = urllib.request.Request(ENDPOINT, json.dumps(body).encode(), {"Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:   # 200と202が成功
                print(f"{len(body['urlList'])}ページを知らせました（HTTP {r.status}）")
        except urllib.error.HTTPError as e:   # 403は合言葉のファイルを確かめられなかったとき
            print(f"断られました（HTTP {e.code}）: {e.read().decode('utf-8', 'replace')[:500]}")
            raise


def main(argv: list[str]) -> int:
    state = Path(argv[0])
    old = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    new = current()
    urls = changed(old, new)
    print(f"サイトマップの{len(new)}ページのうち、知らせるのは{len(urls)}ページ")
    for u in urls[:10]:
        print(" ", u)
    if "--dry-run" in argv:
        return 0
    if urls:
        if urls[0] in new and not wait_until_live(urls[0], new[urls[0]]):
            print("公開サイトへの反映を確かめられないので、今回は送らず次の回にまとめて知らせます")
            return 1
        send(urls)
    state.write_text(json.dumps(new), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
