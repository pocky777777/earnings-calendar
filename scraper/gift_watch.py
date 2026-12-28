"""株主優待の変更を、機械で毎週見張る。Claude が見直す会社を、変わった会社だけに絞るために使う。

- 優待を載せている会社（docs/data/yutai.json）は、出典のページの優待の文を前の週と比べる。
- 日本の全社は、IRのトップに「優待」の新設・変更・廃止などのお知らせが新しく出ていないかを見る。
変わったところは gift_pages.json の alerts に残り、`python -m scraper.dividends --gifts` に並ぶ。
サイトの内容（yutai.json）は書き換えない。robots.txt で禁止されたサイト、断るサイトは読まない。

使い方: python -m scraper.gift_watch --shard 2/8 --out 2.json   対象を8つに分けた2つ目だけを読む（Actions で並べて動かす）
        python -m scraper.gift_watch --merge フォルダ            分けて読んだ結果を前の週と比べ、gift_pages.json に書く
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

from . import fetch
from .extract import html_to_lines
from .update import CONFIG, JST, ROOT

STATE = ROOT / "gift_pages.json"
YUTAI = ROOT / "docs" / "data" / "yutai.json"
RENDER_MINUTES = 40
FRESH = 9          # この日数以内に機械で読めていれば、「前の週と同じ」と言える
GONE = 0.3         # 前の週の文のうち、これ以上が消えたら知らせる（入れ替わる広告などは無視する）
TERMS = re.compile(r"優待|贈呈|進呈|基準日|継続保有|株以上|\d円分|円相当|QUO|クオ・?カード")
CHANGE = re.compile(r"新設|導入|変更|拡充|廃止|再開|休止|中止|終了|見直し|記念")


def clean(line: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", line))


def mark(line: str) -> str:
    return hashlib.sha1(line.encode()).hexdigest()[:8]


def gift_lines(lines: list[str]) -> list[str]:
    """優待の内容を書いた文。ページに優待の話がなければ空（読めなかったのと同じ扱い）。"""
    out = list(dict.fromkeys(x for x in map(clean, lines) if len(x) < 400 and TERMS.search(x)))
    return out if len(out) >= 2 and any("優待" in x for x in out) else []


def news_lines(lines: list[str]) -> list[str]:
    """「株主優待制度の変更に関するお知らせ」のような見出し。"""
    return list(dict.fromkeys(x for x in map(clean, lines) if len(x) < 160 and "優待" in x and CHANGE.search(x)))


def old_news(line: str, today: date) -> bool:
    """90日より前の日付が付いたお知らせ。一覧の出方が変わって、前からあるお知らせが新しく見えることがある。"""
    m = re.match(r"\D{0,12}(20\d\d)[年./-](\d{1,2})[月./-](\d{1,2})", line)
    try:
        return bool(m) and (today - date(*map(int, m.groups()))).days > 90
    except ValueError:
        return False


def numbers(text: str) -> set[int]:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", clean(text))
    out = {int(x) for x in re.findall(r"\d+", text) if len(x) < 10}
    return out | {round(float(a) * (10000 if b == "万" else 1000)) for a, b in re.findall(r"(\d+(?:\.\d+)?)([万千])", text)}


def matches(gift: dict, lines: list[str]) -> bool:
    """サイトに載せている株数がすべて、内容の数字の7割以上がページにあるか。優待の表が画像のページなどは、見張っても変更に気づけないため。"""
    here = numbers("\n".join(lines))
    rows = gift.get("rows") or [[gift.get("shares")]]
    shares = {r[0] for r in rows if isinstance(r[0], int)} | {gift["shares"]}
    inside = {n for r in rows for x in r[1:] for n in numbers(str(x)) if n >= 10}
    return shares <= here and len(inside & here) >= 0.7 * len(inside)


def read_pdf(url: str) -> list[str]:
    from .matome import pdf_text
    return pdf_text(url).splitlines()


def read(c: dict, gift: dict | None) -> dict:
    out: dict = {}
    legacy = bool(c.get("tls_legacy"))
    if legacy:
        fetch._legacy_hosts.add(fetch.urlparse(c["ir_url"]).netloc)
    for key, url, pick in (("page", (gift or {}).get("source"), gift_lines), ("news", c["ir_url"], news_lines)):
        if not url:
            continue
        try:
            if ".pdf" in url.lower():
                lines = read_pdf(url)
            elif fetch._allowed(url):
                lines = html_to_lines(fetch._get_plain(url))
            else:
                out[key + "_error"] = "robots.txt で禁止"
                continue
            out[key] = pick(lines)
            if key == "page":
                out["match"] = matches(gift, lines)
        except Exception as e:   # 1社の失敗で全体を止めない
            out[key + "_error"] = str(e)[:60]
        time.sleep(2)
    return out


def read_all(chosen: list[dict], gifts: dict[str, dict]) -> dict[str, dict]:
    got: dict[str, dict] = {}
    lock = threading.Lock()

    def one(c: dict) -> None:
        r = read(c, gifts.get(c["id"]))
        with lock:
            got[c["id"]] = r

    with ThreadPoolExecutor(16) as pool:
        list(pool.map(one, chosen))
    end = time.monotonic() + RENDER_MINUTES * 60
    for c in chosen:   # 開けたのに優待の内容が見えないページは、JavaScript で表示しているとみて、もう一度だけ開く
        r, gift = got[c["id"]], gifts.get(c["id"])
        url = (gift or {}).get("source")
        if url and "page" in r and not (r["page"] and r["match"]) and ".pdf" not in url.lower() and time.monotonic() < end:
            try:
                lines = html_to_lines(fetch._get_rendered(url))
                if gift_lines(lines) and (matches(gift, lines) or not r["page"]):
                    r["page"], r["match"] = gift_lines(lines), matches(gift, lines)
            except Exception as e:
                r["page_error"] = str(e)[:60]
    fetch.close()
    return got


def compare(state: dict, got: dict[str, dict], sources: dict[str, str], today: date) -> dict:
    """前の週の state と比べ、新しい state を返す。初めて読んだページは、くらべる相手がないので覚えるだけ。"""
    pages, alerts, day = dict(state.get("pages", {})), dict(state.get("alerts", {})), today.isoformat()
    for cid, r in got.items():
        old, new = pages.get(cid, {}), {}
        found: list[str] = []
        url, gone = sources.get(cid), 0
        if url and r.get("page"):
            marks = {mark(x): x for x in r["page"]}
            if old.get("url") == url and old.get("page"):
                found = [x for m, x in marks.items() if m not in old["page"]]
                gone = sum(m not in marks for m in old["page"])
                if gone < GONE * len(old["page"]):
                    gone = 0
            new.update(url=url, page=list(marks), read=day, match=bool(r.get("match")))
        elif url and old.get("url") == url:   # 今週は読めなかった。前に読めた分を残す
            new.update({k: old[k] for k in ("url", "page", "read", "match") if k in old})
        if "news" in r:
            marks = {mark(x): x for x in r["news"]}
            fresh = [x for m, x in marks.items() if m not in old.get("news", []) and not old_news(x, today)]
            if "news" in old:
                found += fresh
            new["news"] = sorted(set(old.get("news", [])) | set(marks))   # 一度見たお知らせは、また出てきても知らせない
        elif "news" in old:
            new["news"] = old["news"]
        if new:
            pages[cid] = new
        if found or gone:
            before = alerts.get(cid, {}).get("text", [])
            alerts[cid] = {"day": day, "text": list(dict.fromkeys([x[:120] for x in found] + before))[:6], "gone": gone}
    return {"read_at": day, "pages": pages, "alerts": alerts, "seen": state.get("seen", {})}


def waiting(state: dict, yutai: dict) -> dict[str, dict]:
    """まだ人（Claude）が確かめていない変更。確かめると checked か seen の日付が追いつき、消える。"""
    seen = state.get("seen", {})
    return {cid: a for cid, a in state.get("alerts", {}).items()
            if a["day"] > max(yutai.get(cid, {}).get("checked", ""), seen.get(cid, ""))}


def same_as_before(state: dict, cid: str, source: str, today: date) -> bool:
    """出典のページを機械で最近読めていて、載せている株数と内容がそのページにある。"""
    p = state.get("pages", {}).get(cid, {})
    return p.get("url") == source and bool(p.get("match")) and bool(p.get("read")) and (today - date.fromisoformat(p["read"])).days <= FRESH


def load_state(path: Path = STATE) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(state: dict, path: Path = STATE) -> None:
    rows = lambda d: "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(d.items())) + "\n }"
    path.write_text("{\n" + ",\n".join(f' "{k}": ' + (rows(v) if isinstance(v, dict) else json.dumps(v)) for k, v in state.items()) + "\n}\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="1/1")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--merge", type=Path)
    a = ap.parse_args()
    companies = [c for c in json.loads(CONFIG.read_text(encoding="utf-8"))["companies"] if c["market"] == "JP"]
    gifts = json.loads(YUTAI.read_text(encoding="utf-8"))["companies"]
    sources = {k: v["source"] for k, v in gifts.items()}
    if a.merge:
        got: dict[str, dict] = {}
        for f in sorted(a.merge.rglob("*.json")):
            got.update(json.loads(f.read_text(encoding="utf-8")))
        state, today = load_state(), datetime.now(JST).date()
        new = compare(state, got, sources, today)
        save(new)
        fresh = {k: v for k, v in new["alerts"].items() if v["day"] == today.isoformat()}
        ok = sum(bool(got.get(k, {}).get("page")) for k in sources)
        print(f"# 優待の見張り {today}\n優待のページ {len(sources)}社のうち {ok}社を読めた（載せている内容がページにもある会社 {sum(bool(got.get(k, {}).get("match")) for k in sources)}社）。IRのトップは {len(companies)}社のうち {sum('news' in r for r in got.values())}社を読めた。変わったところがある会社 {len(fresh)}社")
        for k, v in fresh.items():
            print(f"- {k}: {' / '.join(v['text']) or '文が多く消えた'}")
        first = {k: r["news"] for k, r in got.items() if r.get("news") and "news" not in state.get("pages", {}).get(k, {})}
        if first:   # くらべる相手がまだない会社に出ていたお知らせ。記録に残すだけで、alerts には入れない
            print(f"\n## 初めて読んだ会社に出ていたお知らせ（{len(first)}社）")
            for k, v in sorted(first.items()):
                print(f"- {k}{'' if k in sources else '（未掲載）'}: {' / '.join(x[:90] for x in v[:3])}")
        return 0
    n, of = map(int, a.shard.split("/"))
    got = read_all(companies[n - 1::of], gifts)
    a.out.write_text(json.dumps(got, ensure_ascii=False), encoding="utf-8")
    print(f"{len(got)}社を読んだ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
