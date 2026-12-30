"""evidence_wide が見つけた会社の発表の、はじめの数ページの文字を書き出す（手動。GitHub Actions の dividend-wide.yml）。

注意・高い理由の文が、その発表に本当に書いてあるかを人が読んで確かめるため。サイトには出さない。
"""
from __future__ import annotations

import json
import unicodedata
import urllib.request

from scraper import dividends_wide as W, evidence_wide, matome

SRC = "https://raw.githubusercontent.com/pocky777777/earnings-calendar/evidence-wide/wide.json"
_hits: dict = {}


def read(c: dict) -> tuple[str, dict]:
    if not _hits:
        with urllib.request.urlopen(SRC, timeout=60) as r:
            _hits.update(json.load(r))
    got = {"files": []}
    for _, url, title, _head in _hits.get(c["id"], {}).get("hits", [])[:4]:
        if ".pdf" not in url.lower() and "download" not in url.lower():
            continue
        try:
            t = matome.pdf_text(url, 4)
        except Exception as e:
            got.setdefault("err", str(e)[:80])
            continue
        got["files"].append([url, title, "\n".join(" ".join(x.split()) for x in unicodedata.normalize("NFKC", t).splitlines() if x.strip())[:7000]])
    return c["id"], got


if __name__ == "__main__":
    W.read, W.left = read, lambda: list(evidence_wide.wanted())
    raise SystemExit(W.main())
