"""dividends_wide で何も見つからなかった会社の、いちばん新しい短信のリンクを探す（手動。GitHub Actions の dividend-wide.yml）。

トップページしか分かっていない会社が多いので、画像のリンクや、IRだけ別の住所にある会社もたどる。
短信のファイルが読み取りを断る置き場所にあるときは、開かずにリンクだけを書き出す（人かブラウザで1件ずつ確かめる）。

使い方:
    python -m scraper.dividends_links --shard 1/8 --only "7463 3964" --out 1.json
"""
from __future__ import annotations

import re
import time
from urllib.parse import urljoin, urlparse

from scraper import dividends_auto, dividends_wide as W, matome

PAGES, SECONDS = 14, 200
FILE = re.compile(r"\.pdf|/tdnet/|download", re.I)
NOT = re.compile(r"補足|説明|訂正|English|英語|英文|動画|summary|presentation", re.I)
EN = re.compile(r"/en/|/en$|/english|/global/|lang=en", re.I)
RANK = [re.compile(x, re.I) for x in (
    r"短信|tanshin",
    r"決算資料|決算情報|決算関連|決算発表|決算書類|ライブラリ|IR資料|資料室|IR Library|/library|/results?\b",
    r"IRニュース|IR情報|投資家|株主・|^\s*IR\s*$|investor|/ir/?$|/ir/index",
    r"配当|株主還元|利益還元|業績|財務|決算|IR")]


class Links(matome._Links):
    """文字のほかに、画像の説明（alt）と title も読む。"""
    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        a = dict(attrs)
        if self.cur:
            self.cur[1] += " " + (a.get("alt") or "") + " " + (a.get("title") or "") + " " + (a.get("aria-label") or "")


def rank(text: str, url: str) -> int | None:
    if len(text) > 60 or EN.search(url):
        return None
    return next((k for k, r in enumerate(RANK) if r.search(text) or k < 3 and r.search(urlparse(url).path)), None)


def read(c: dict) -> tuple[str, dict]:
    from scraper import fetch as F
    until, got, seen, pdf = time.monotonic() + SECONDS, {"log": []}, set(), {}
    base = lambda u: ".".join(urlparse(u).netloc.split(".")[-3:])
    home = base(c["ir_url"])
    queue = [(1, u) for u in dict.fromkeys([c["ir_url"]] + [s["url"] for s in c.get("sources", [])])]
    try:
        while queue and len(seen) < PAGES and time.monotonic() < until and len(pdf) < 3:
            queue.sort(key=lambda x: x[0])
            k, u = queue.pop(0)
            if u in seen:
                continue
            seen.add(u)
            for render in ((False, True) if k <= 1 or len(seen) == 1 else (False,)):
                try:
                    page = F.get(u, render=render, tls_legacy=bool(c.get("tls_legacy")))
                except Exception as e:
                    got["log"].append([u, render, str(e)[:60]])
                    continue
                links, words = Links(), W._Text()
                links.feed(page), words.feed(page), words.flush()
                if t := W.around(words.lines):
                    got.setdefault("text", []).append([u, t])
                ls = [(urljoin(u, h.strip()), t, r) for h, t, r in links.out if h and not h.startswith(("#", "mailto", "javascript", "tel"))]
                found = 0
                for h, t, r in ls:
                    near = t if "短信" in t else r[-50:]
                    if FILE.search(h) and "短信" in near and not NOT.search(t) and not matome.ENGLISH_FILE.search(h):
                        pdf.setdefault(h, " ".join((r[-40:] + "｜" + t).split())[:120])
                        found += 1
                for h, t, _ in ls:
                    h = h.partition("#")[0]
                    if h.startswith("http") and not FILE.search(h) and h not in seen and (q := rank(" ".join(t.split()), h)) is not None and (base(h) == home or q == 2):
                        queue.append((q, h))
                got["log"].append([u, render, len(ls)])
                if found or (len(ls) > 25 and k > 1):
                    break
        got["pdf"] = [[h, t] for h, t in pdf.items()][:6]
        got["text"] = got.get("text", [])[:4]
        for h, _ in got["pdf"][:2]:
            try:
                x = matome.pdf_text(h)
            except Exception as e:
                got.setdefault("err", str(e)[:80])
                continue
            if p := dividends_auto.parse(x):
                got["plan"] = {**p, "source": h}
                break
            if t := W.table(x):
                got.setdefault("table", [h, t])
    except Exception as e:   # 1社の失敗で全体を止めない
        got["err"] = str(e)[:80]
    return c["id"], got


if __name__ == "__main__":
    W.read = read
    raise SystemExit(W.main())
