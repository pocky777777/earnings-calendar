"""会社のIRページにある決算短信をまとめて読み、過去の発表日と、今期の配当の予想を集める（手動。GitHub Actions の tanshin-wide.yml）。

IRBANK・株探を出どころに使うのをやめた（scraper/blocked.py）あと、会社の発表で確かめ直すための道具。
サイトのデータは書きかえない。結果は tanshin-wide の枝の tanshin.json に出し、人が確かめてから
manual_dates.json と docs/data/dividends.json に入れる。

- 発表日は、短信の表紙に書いてある日付を使う。PDFが robots.txt で読めないときは、一覧で短信の横に書いてある日付（listed）を別に残す。
- robots.txt で禁止されたページと、取得を断るサイトは読まない。

使い方:
    python -m scraper.tanshin_wide --only "7611 6668*" --shard 1/12 --out 1.json
"""
from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

from scraper import dividends_auto, matome
from scraper.dividends_wide import table

ROOT = Path(__file__).resolve().parent.parent
PAGES, FILES, SECONDS = 8, 10, 240   # 1社で開くページ、読む短信、かける時間（秒）の上限
SINCE = "2025-01-01"
DATE = re.compile(r"(20\d\d)\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})")
PERIOD = re.compile(r"(20\d\d)年\s*(\d{1,2})月期(?:\s*(第\s*[1-4]\s*四半期|中間期?|通期))?")
OLD = re.compile(r"(?:20(?:0\d|1\d|2[0-3])年\s*\d{1,2}月期|平成)")
MORE = re.compile(r"短信|決算|IRライブラリ|IR資料|IRニュース|ライブラリ|過去|バックナンバー|20(?:25|26)年")


def day_of(m: re.Match) -> str:
    return f"{int(m[1])}-{int(m[2]):02d}-{int(m[3]):02d}"


def cover(text: str) -> dict | None:
    """短信の表紙の日付と決算期。短信でなければ None。"""
    ls = [unicodedata.normalize("NFKC", x) for x in text.splitlines()]
    ls = [re.sub(r"令和\s*(\d+)(?=\s*年)", lambda m: str(2018 + int(m[1])), x) for x in ls]
    top = [x for x in ls if x.strip()][:15]
    if not re.search(r"決\s*算\s*短\s*信", " ".join(top)) or re.search(r"訂\s*正|の一部", " ".join(top)):
        return None
    period = next((m for x in top if (m := PERIOD.search(x))), None)
    # 表紙の日付は、ふつう行の右はしに1つだけある
    day = next((m for x in top if not PERIOD.search(x) and (m := re.search(r"(20\d\d)年\s*(\d{1,2})月\s*(\d{1,2})日\s*$", x))), None)
    return {"day": day_of(day), "label": re.sub(r"\s", "", period[0]) if period else None} if day else None


def crawl(c: dict, render: bool, until: float) -> tuple[list[tuple[str, str, str]], int]:
    """[(短信のURL, リンクの文字, すぐ前の文字)] と、読めたページの数。"""
    from scraper import fetch as F
    host = lambda u: ".".join(urlparse(u).netloc.split(".")[-3:])
    queue, seen, out, ok = list(dict.fromkeys([c["ir_url"]] + [s["url"] for s in c.get("sources", [])])), set(), {}, 0
    while queue and len(seen) < PAGES and time.monotonic() < until:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        try:
            page = F.get(u, render=render, tls_legacy=bool(c.get("tls_legacy")))
        except Exception:   # 1ページの失敗で会社ごとあきらめない
            continue
        ok += 1
        parser = matome._Links()
        parser.feed(page)
        ls = [(urljoin(u, h), unicodedata.normalize("NFKC", t), unicodedata.normalize("NFKC", r)) for h, t, r in parser.out
              if h and not h.startswith(("#", "mailto", "javascript", "tel"))]
        for h, t, r in ls:
            if ".pdf" in h.lower() and "短信" in t + r[-40:] and not matome.NOT_TANSHIN.search(t) and not matome.ENGLISH_FILE.search(h) and not OLD.search(t):
                out.setdefault(h, (h, t, r))
        go = [(not re.search("短信", t), h.partition("#")[0]) for h, t, _ in ls if ".pdf" not in h.lower() and host(h) == host(u) and MORE.search(t) and not OLD.search(t)]
        queue = list(dict.fromkeys(h for _, h in sorted(go, key=lambda x: x[0]) if h not in seen))[:4] + queue
    return list(out.values()), ok


def read(c: dict) -> tuple[str, dict]:
    until, got = time.monotonic() + SECONDS, {"dates": [], "listed": [], "pages": 0}
    try:
        for render in (False, True):
            files, ok = crawl(c, render, until)
            got["pages"] = max(got["pages"], ok)
            if files:
                break
        for u, t, r in files[:FILES]:
            if time.monotonic() > until:
                break
            near = DATE.search(t) or next(iter(reversed(list(DATE.finditer(r)))), None)
            try:
                text = matome.pdf_text(u)
            except Exception as e:
                got["err"] = str(e)[:80]
                if near and (p := PERIOD.search(t)):
                    got["listed"].append([day_of(near), re.sub(r"\s", "", p[0]), u])
                continue
            x = cover(text)
            if not x:
                continue
            if x["day"] >= SINCE:
                got["dates"].append([x["day"], x["label"], u])
            if x["day"] > got.get("newest", ""):
                got["newest"] = x["day"]
                got.pop("plan", None), got.pop("table", None)
                if p := dividends_auto.parse(text):
                    got["plan"] = {**p, "source": u}
                elif s := table(text):
                    got["table"] = [u, s]
            if c.get("heads"):
                got.setdefault("heads", []).append([u, text[:3500]])
    except Exception as e:   # 1社の失敗で全体を止めない
        got["err"] = str(e)[:80]
    return c["id"], got


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", required=True, help="会社のコード（空白で区切る。表紙の文字も残す会社は、うしろに * を付ける）")
    ap.add_argument("--shard", default="1/1")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    comp = {c["id"]: c for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    n, of = map(int, a.shard.split("/"))
    rows = a.only.split()[n - 1::of]
    ids = [dict(comp[x.rstrip("*")], heads=x.endswith("*")) for x in rows if x.rstrip("*") in comp]
    out = {}
    with ProcessPoolExecutor(6) as ex:
        for cid, got in ex.map(read, ids):
            out[cid] = got
            a.out.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"{len(ids)}社: 発表日が読めた {sum(bool(x['dates']) for x in out.values())}、配当の予想 {sum('plan' in x for x in out.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
