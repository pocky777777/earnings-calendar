"""「注意」「高い理由」の文（docs/data/dividend_warn.json）の数字が書いてある、会社自身の発表を探す（手動。GitHub Actions の dividend-wide.yml）。

出典が使わないサイト（scraper/blocked.py と、株探・みんかぶの記事）になっている会社だけを見る。サイトのデータは書きかえない。
会社のIRニュース・短信・配当のページを読み、文の数字がいくつ書いてあるかを数えて、多い順に出す。人が確かめてから出典を替える。

使い方:
    python -m scraper.evidence_wide --shard 1/12 --out 1.json
"""
from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlparse

from scraper import dividends_wide, matome

ROOT = Path(__file__).resolve().parent.parent
WARN = ROOT / "docs" / "data" / "dividend_warn.json"
PAGES, FILES, SECONDS = 14, 16, 230
NEWS = re.compile(r"ニュース|お知らせ|適時開示|リリース|トピックス|新着|2026年|一覧|もっと見る|短信|決算|ライブラリ|IR資料|配当|株主還元|投資家|^\s*IR")
FILE = re.compile(r"短信|修正|配当|業績|差異|損失|損益|還元|方針|決算説明|補足|特別|第三者|課徴金|記念")
TITLE = (re.compile(r"修正|差異"), re.compile(r"配当|還元|方針|特別|損失|第三者|課徴金"), re.compile(r"短信"))


def wanted() -> dict[str, str]:
    d = json.loads(WARN.read_text(encoding="utf-8"))
    return {c: x["text"] for k in ("companies", "why") for c, x in d[k].items() if re.search(r"kabutan\.jp|minkabu\.jp", x.get("source", ""))}


def tokens(text: str) -> list[tuple[str, float, float]]:
    """文の中の数字。[(種類, 値, 丸めの幅)]"""
    out = []
    for v, unit in re.findall(r"(\d+(?:\.\d+)?)(億円|円|%)", text):
        half = 0.5 * 10 ** -len(v.partition(".")[2])
        out.append((unit, float(v), half))
    return out


def score(text: str, want: list[tuple[str, float, float]]) -> int:
    t = unicodedata.normalize("NFKC", text)
    nums = {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", t) if x.replace(",", "").replace(".", "")}
    nums |= {float(f"{a}.{b}") for a, b in re.findall(r"(\d+)円\s*(\d\d)銭", t)}
    n = 0
    for unit, v, half in want:
        if unit == "億円":   # 短信は百万円か千円で書く
            n += any(abs(x / 100 - v) <= half * 2.01 or abs(x / 100000 - v) <= half * 2.01 for x in nums) or f"{v:g}億" in t
        elif unit == "円":
            n += v in nums
        else:
            n += any(abs(x - v) <= 0.51 for x in nums)
    return n


def read(c: dict) -> tuple[str, dict]:
    from scraper import fetch as F
    until, want, got = time.monotonic() + SECONDS, tokens(c["say"]), {"want": len(tokens(c["say"])), "hits": [], "blocked": [], "pages": 0}
    host = lambda u: ".".join(urlparse(u).netloc.split(".")[-3:])
    try:
        for render in (False, True):
            queue, seen, files = list(dict.fromkeys([c["ir_url"]] + [s["url"] for s in c.get("sources", [])])), set(), {}
            while queue and len(seen) < PAGES and time.monotonic() < until - 90 * (not render):
                u = queue.pop(0)
                if u in seen:
                    continue
                seen.add(u)
                try:
                    page = F.get(u, render=render, tls_legacy=bool(c.get("tls_legacy")))
                except Exception:   # 1ページの失敗で会社ごとあきらめない
                    continue
                got["pages"] += 1
                links, words = matome._Links(), dividends_wide._Text()
                links.feed(page)
                words.feed(page)
                words.flush()
                if n := score("\n".join(words.lines), want):
                    got["hits"].append([n, u, "ページ", ""])
                go = []
                for h, t, r in links.out:
                    if not h or h.startswith(("#", "mailto", "javascript", "tel")):
                        continue
                    h, t, r = urljoin(u, h), unicodedata.normalize("NFKC", t), unicodedata.normalize("NFKC", r)
                    if ".pdf" in h.lower():
                        if FILE.search(t + r[-40:]) and not re.search(r"English|英語|動画|20(?:0\d|1\d|2[0-4])年", t) and not matome.ENGLISH_FILE.search(h):
                            files.setdefault(h, (t.strip() or r[-40:].strip())[:80])
                    elif host(h) == host(u) and (NEWS.search(t) or FILE.search(t)):
                        go.append((0 if TITLE[0].search(t) else 1 if NEWS.search(t) else 2, h.partition("#")[0]))
                queue = list(dict.fromkeys(h for _, h in sorted(go, key=lambda x: x[0]) if h not in seen))[:6] + queue
            order = sorted(files.items(), key=lambda x: next((k for k, p in enumerate(TITLE) if p.search(x[1])), 3))
            for h, t in order[:FILES]:
                if time.monotonic() > until:
                    break
                try:
                    text = matome.pdf_text(h, 12)
                except Exception as e:
                    if "robots" in str(e):
                        got["blocked"].append([h, t])
                    continue
                if n := score(text, want):
                    got["hits"].append([n, h, t, " ".join(unicodedata.normalize("NFKC", text[:900]).split())[:260]])
            if any(n >= got["want"] for n, *_ in got["hits"]) or files and render:
                break
    except Exception as e:   # 1社の失敗で全体を止めない
        got["err"] = str(e)[:80]
    got["hits"] = sorted(got["hits"], key=lambda x: (-x[0], x[2] == "ページ"))[:4]
    got["blocked"] = got["blocked"][:8]
    return c["id"], got


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="1/1")
    ap.add_argument("--only", default="", help="会社のコード（空白で区切る）")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    say = wanted()
    comp = {c["id"]: c for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    n, of = map(int, a.shard.split("/"))
    ids = [i for i in (a.only.split() or sorted(say)) if i in say and i in comp][n - 1::of]
    out = dividends_wide.run(read, [dict(comp[i], say=say[i]) for i in ids], a.out)
    print(f"{len(ids)}社: 全部の数字があった {sum(any(h[0] >= x['want'] for h in x['hits']) for x in out.values())}", flush=True)
    dividends_wide.finish(len(out) < len(ids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
