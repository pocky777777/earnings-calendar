"""配当の予想がまだ確かめられていない会社について、短信と会社の「配当」のページをまとめて読む（手動。GitHub Actions の dividend-wide.yml）。

dividends_auto が読めなかった会社が相手なので、開くページを増やし、JavaScriptで出るページはブラウザで開く。
サイトのデータは書きかえない。読めた額と、読めなかった表の文字を1つのファイルに出し、人が確かめてから
docs/data/dividends_auto.json か dividends.json に入れる。

使い方:
    python -m scraper.dividends_wide --shard 1/8 --out 1.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import unicodedata
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

from scraper import dividends as dv
from scraper import dividends_auto, matome

ROOT = Path(__file__).resolve().parent.parent
PAGES = 9          # 1社で開くページの数（ふつう・ブラウザそれぞれ）
SECONDS = 170      # 1社にかける時間の上限
WHOLE = 40 * 60    # 全体の上限。固まった会社があっても、終わった分を残して終える
DIV_LINK = re.compile(r"配当|株主還元|利益還元")
STOCK_LINK = re.compile(r"株式情報|株式・|株主・|株主の|投資家|株主情報|^\s*IR\s*$|IR情報|IRトップ|よくある|FAQ|ハイライト|財務情報|業績予想|業績見通し")
DIV_PDF = re.compile(r"配当予想|配当の?予想|増配|減配|剰余金の配当")
DECK = re.compile(r"決算説明|決算補足|補足説明|補足資料|説明資料|決算概要|株主通信|株主の皆様|報告書|IR資料|会社説明")
OLD = re.compile(r"20(?:0\d|1\d|2[0-5])年|平成|英語|English|動画|書き起こし|コーポレート・?ガバナンス|有価証券|統合報告", re.I)
HOPE = re.compile(r"予想|予定|計画|見通し|見込")
YEAR = re.compile(r"(?:2027年\s*\|?\s*(?:[1-9]|1[01])月期|2026年\s*\|?\s*(?:12月期|度)|2027/)[^\n]*\d")
_pools: list[ProcessPoolExecutor] = []
SKIP = {"script", "style", "noscript", "svg"}
BREAK = {"tr", "p", "li", "div", "h1", "h2", "h3", "h4", "br", "dt", "dd", "table"}


class _Text(HTMLParser):
    """表の1行を1行の文字にする。"""
    def __init__(self):
        super().__init__()
        self.lines, self.cur, self.skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        elif tag in BREAK:
            self.flush()

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BREAK:
            self.flush()

    def handle_data(self, d):
        d = " ".join(d.split())
        if d and not self.skip:
            self.cur.append(d)

    def flush(self):
        if self.cur:
            self.lines.append(" | ".join(self.cur))
            self.cur = []


def around(lines: list[str], size: int = 1500) -> str:
    """「配当」と「予想」が近くに出る行と、その前後だけを残す。"""
    ls = [unicodedata.normalize("NFKC", x) for x in lines]
    near = lambda k: "\n".join(ls[max(0, k - 12):k + 13])
    keep: set[int] = set()
    for i, x in enumerate(ls):
        if HOPE.search(x) and re.search(r"\d", "\n".join(ls[i:i + 6])) and "配当" in near(i):
            keep |= set(range(max(0, i - 4), min(len(ls), i + 6)))
    return "\n".join(ls[k][:200] for k in sorted(keep))[:size]


def table(text: str) -> str:
    """短信の表紙の「配当の状況」の表の文字。"""
    ls = [unicodedata.normalize("NFKC", x) for x in text.splitlines() if x.strip()]
    i = next((k for k, x in enumerate(ls) if re.search(r"配\s*当\s*の\s*状\s*況", x)), None)
    head = next((x.strip() for x in ls[:15] if dividends_auto.DAY.search(x)), "")
    return (head + "\n" + "\n".join(re.sub(r"\s{2,}", "  ", x)[:160] for x in ls[i:i + 16])) if i is not None else ""


def search(c: dict, render: bool, until: float) -> dict:
    """{pdf: [短信], notice: [配当のお知らせ], deck: [決算の説明資料など], text: [[URL, 配当のページの文字]]}"""
    from scraper import fetch as F
    host = lambda u: ".".join(urlparse(u).netloc.split(".")[-3:])
    first = list(dict.fromkeys([c["ir_url"]] + [s["url"] for s in c.get("sources", [])]))
    queue, seen, out = first, set(), {"pdf": [], "notice": [], "deck": [], "text": []}
    while queue and len(seen) < PAGES and time.monotonic() < until:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        try:
            page = F.get(u, render=render, tls_legacy=bool(c.get("tls_legacy")))
        except Exception:   # 1ページの失敗で会社ごとあきらめない
            continue
        links, words = matome._Links(), _Text()
        links.feed(page)
        words.feed(page)
        words.flush()
        if t := around(words.lines):
            out["text"].append([u, t])
        ls = [(urljoin(u, h), t, r) for h, t, r in links.out if h and not h.startswith(("#", "mailto", "javascript", "tel"))]
        for h, t, r in ls:
            if ".pdf" in h.lower() and DECK.search(t) and not OLD.search(t) and h not in out["deck"]:
                out["deck"].append(h)
            if ".pdf" in h.lower() and not matome.NOT_TANSHIN.search(t) and not matome.ENGLISH_FILE.search(h):
                kind = "pdf" if "短信" in t or "短信" in r[-30:] else "notice" if DIV_PDF.search(t) else None
                if kind and h not in out[kind]:
                    out[kind].append(h)
        rank = lambda t: next((k for k, r in enumerate((DIV_LINK, matome.NEXT_PAGE, STOCK_LINK)) if r.search(t)), None)
        go = [(rank(t), h.partition("#")[0]) for h, t, _ in ls if ".pdf" not in h.lower() and host(h) == host(u)]
        pick = lambda k, n: list(dict.fromkeys(h for r, h in go if r == k and h not in seen))[:n]
        queue = list(dict.fromkeys(pick(0, 2) + pick(1, 3) + queue + pick(2, 4)))
    return out


def read(c: dict) -> tuple[str, dict]:
    until, got = time.monotonic() + SECONDS, {}
    try:
        for render in (False, True):
            f = search(c, render, until)
            for u in f["pdf"][:2]:
                try:
                    t = matome.pdf_text(u)
                except Exception as e:
                    got.setdefault("err", str(e)[:80])
                    continue
                if p := dividends_auto.parse(t):
                    if p["day"] > got.get("plan", {}).get("day", ""):
                        got["plan"] = {**p, "source": u}
                elif (x := table(t)) and "table" not in got:
                    got["table"] = [u, x]
            for u in f["notice"][:1]:
                try:
                    got.setdefault("notice", [u, re.sub(r"[ \t]{2,}", "  ", unicodedata.normalize("NFKC", matome.pdf_text(u)))[:1500]])
                except Exception:
                    pass
            for u in f["deck"][:4]:   # 短信がよその置き場所にあって読めない会社の、説明資料の「配当」のページ
                if "plan" in got or "table" in got or "deck" in got or time.monotonic() > until:
                    break
                try:
                    t = matome.pdf_text(u, 60)
                except Exception:
                    continue
                if x := around(t.splitlines(), 2500):
                    got["deck"] = [u, " ".join(unicodedata.normalize("NFKC", t[:600]).split())[:200], x]
            if f["text"]:
                got.setdefault("text", f["text"][:4])
            if "plan" in got or "table" in got or "deck" in got or any(YEAR.search(x) for _, x in got.get("text", [])) or time.monotonic() > until:
                break
    except Exception as e:   # 1社の失敗で全体を止めない
        got["err"] = str(e)[:80]
    return c["id"], got


def left() -> list[str]:
    """会社の予想がまだない会社。"""
    data = ROOT / "docs" / "data"
    hold, noplan = dv.load_hold(data / dv.SRC.name)
    items = dv.merge(dv.load(data / dv.SRC.name), dv.load_plain(data / dv.AUTO.name),
                     dv.load_plain(data / dv.STATS.name)["companies"], hold, noplan)
    return [cid for cid, x in items.items() if not x.get("year") and cid not in noplan]


def run(work, rows: list[dict], path: Path) -> dict:
    """rows の会社を並べて読む。終わった会社から path に書き、WHOLE 秒で打ち切る。"""
    out, end, ex = {}, time.monotonic() + WHOLE, ProcessPoolExecutor(5)
    _pools.append(ex)
    todo = {ex.submit(work, c) for c in rows}
    while todo and time.monotonic() < end:
        done, todo = wait(todo, timeout=30, return_when=FIRST_COMPLETED)
        for f in done:
            if not f.exception():
                cid, out[cid] = f.result()
        path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def finish(cut: bool) -> None:
    """時間切れのとき、固まったブラウザを待たずに終える。"""
    if cut:
        for ex in _pools:
            for p in list((ex._processes or {}).values()):
                p.kill()
        os._exit(0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="1/1")
    ap.add_argument("--only", default="", help="会社のコード（空白で区切る）")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    comp = {c["id"]: c for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    n, of = map(int, a.shard.split("/"))
    ids = (a.only.split() or left())[n - 1::of]
    out = run(read, [comp[i] for i in ids if i in comp], a.out)
    print(f"{len(ids)}社: 額が読めた {sum('plan' in x for x in out.values())}、表だけ {sum('plan' not in x and 'table' in x for x in out.values())}、"
          f"ページだけ {sum('plan' not in x and 'table' not in x and ('text' in x or 'notice' in x) for x in out.values())}、時間切れ {len(ids) - len(out)}", flush=True)
    finish(len(out) < len(ids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
