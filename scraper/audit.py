"""決算日の定期点検。会社のIRページをまとめて読み、サイトの日付と食い違うものだけを短い一覧で出す。

毎日の更新は、会社ごとに決めた取得元だけを読む。ここではIRのトップから予定表やお知らせのリンクもたどり、
「予想」の会社の発表が出ていないか、「確定」の日付が会社の案内と違わないかを確かめる。
データは書き換えない。一覧を見た人が会社の発表で確かめ、manual_dates.json に書く。

使い方: python -m scraper.audit          これから3週間に発表する会社
        python -m scraper.audit --all    全社
        python -m scraper.audit --shard 2/8 --out 2.json   対象を8つに分けた2つ目だけを読んで保存（Actions で並べて動かす）
        python -m scraper.audit --merge フォルダ            分けて読んだ結果をまとめて一覧にする
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from . import fetch
from .extract import extract_candidates, html_to_lines
from .schedule import extract_schedule
from .update import CONFIG, DATA, JST, business_day_on_or_before, old_label

SOON = 21          # ふだんの点検で見るのは、この日数以内に発表する会社
GUESS = 35         # 予想の会社は、実際の発表が予想より早いことがあるので、早めに見始める
SAME = 45          # この日数以内の日付は、同じ決算とみなす
PAGES = 9          # 1社で開くページの上限
WAIT = 2.5         # 同じ会社のページを続けて開くときの間（秒）
RENDER_MINUTES = 60
SHOWN = 90         # 一覧に出す元の文の長さ

CALENDAR = re.compile(r"カレンダー|スケジュール|予定|calendar|schedule|calender", re.I)
NOTICE = re.compile(r"決算発表(?:予定)?日|to (?:report|announce|release|host).*(?:results|earnings)|"
                    r"(?:results|earnings).*(?:date|conference call)", re.I)
# ir_url が会社のトップページのとき、IRのページへ進むため
INVESTOR = re.compile(r"\bIR\b|投資家|株主|investor", re.I)
INVESTOR_PATH = re.compile(r"/(?:ir|investors?|investor-relations|kabunushi)(?:/|\.|$)", re.I)
MONTH = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
# ふだんの読み取りでは拾えない「9 February 2027 FY 2026 results」のような行のため
DMY = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?,?\s+(20\d{2})", re.I)
RESULT = re.compile(r"results|earnings", re.I)


def next_events(events: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for e in sorted(events, key=lambda e: e["date"]):
        if e["status"] != "done":
            out.setdefault(e["company"], e)
    return out


def select(companies: list[dict], nexts: dict[str, dict], today: date, everyone: bool, lost: set[str] = frozenset()) -> list[dict]:
    """点検する会社。lost は次の予定がない会社など（todo.missing）。日付だけで選ぶと、この会社たちはずっと漏れる。"""
    if everyone:
        return companies
    limit = {k: (today + timedelta(days=n)).isoformat() for k, n in (("fixed", SOON), ("guess", GUESS))}
    return [c for c in companies if c["id"] in lost or c["id"] in nexts and nexts[c["id"]]["date"]
            <= limit["fixed" if nexts[c["id"]]["status"] == "confirmed" and not nexts[c["id"]].get("approx") else "guess"]]


def _site(url: str) -> str:
    """ir.example.co.jp と www.example.co.jp を同じ会社とみなすための名前。"""
    parts = urlparse(url).netloc.split(":")[0].split(".")
    return ".".join(parts[-3:] if len(parts) > 2 and len(parts[-1]) == 2 and len(parts[-2]) <= 3 else parts[-2:])


def links(html: str, base: str) -> list[str]:
    calendar, notice, investor = [], [], []
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url, text = urljoin(base, a["href"]).split("#")[0], a.get_text(" ", strip=True)
        if not url.startswith("http") or url.lower().endswith((".pdf", ".ics", ".zip")):
            continue
        if _site(url) != _site(base):   # 別の会社のページの予定を拾わない
            continue
        path = urlparse(url).path
        group = (calendar if CALENDAR.search(text) or CALENDAR.search(path) else notice if NOTICE.search(text)
                 else investor if INVESTOR.search(text) or INVESTOR_PATH.search(path) else None)
        if group is not None and url not in group and url != base:
            group.append(url)
    # 会社のトップページからは、短いアドレス（IRの入口）を先に開く
    return calendar[:3] + notice[:2] + ([] if calendar else sorted(investor, key=len)[:2])


def dates_in(company: dict, url: str, html: str, src: dict, today: date) -> list[dict]:
    """ページから、これからの決算の日付らしいものを読む。"""
    lines = html_to_lines(html)
    before = src.get("date_line", "before")
    if src.get("style") == "calendar":
        cands = extract_schedule(lines, today, date_line=before)
    else:
        cands = extract_candidates(lines, company["lang"], today, date_line=before)
    out = [{"date": c.date.isoformat(), "time": c.time, "approx": c.approx, "text": c.context, "url": url}
           for c in cands if c.date >= today and c.scheduled and not old_label(c.label, c.date)]
    for line in lines:
        m = DMY.search(line)
        if m and len(line) < 200 and RESULT.search(line):
            try:
                d = date(int(m[3]), MONTH[m[2][:3].lower()], int(m[1]))
            except ValueError:
                continue
            if d >= today:
                out.append({"date": d.isoformat(), "time": None, "approx": None, "text": line, "url": url})
    return out


def read_plain(company: dict, today: date) -> dict:
    """予定表のリンクを3段までたどって読む。断っているサイト（403など）には回り込まない。"""
    todo = [(s["url"], s, 0) for s in company.get("sources", [])] + [(company["ir_url"], {}, 0)]
    found, errors, opened = [], [], []
    seen: set[str] = set()
    while todo and len(seen) < PAGES:
        url, src, depth = todo.pop(0)
        if url in seen or "finance.yahoo" in url:
            continue
        seen.add(url)
        try:
            if not fetch._allowed(url):
                errors.append("robots.txt で禁止")
                continue
            html = fetch._get_plain(url)
        except fetch.FetchError as e:
            errors.append(str(e)[:60])
            continue
        finally:
            time.sleep(WAIT)
        opened.append(url)
        found += dates_in(company, url, html, src, today)
        if depth < 3:
            todo += [(u, {}, depth + 1) for u in links(html, url) if u not in seen]
    return {"found": found, "errors": errors, "opened": opened}


def render_url(company: dict, page: dict) -> str | None:
    """JavaScript で表示しないと読めない見込みのページを1つ選ぶ。"""
    if page["found"] or any("HTTP 403" in e or "robots" in e for e in page["errors"]):
        return None
    own = [s["url"] for s in company.get("sources", []) if s.get("render")]
    calendars = [u for u in page["opened"] if CALENDAR.search(urlparse(u).path)]
    return (own + calendars + [company["ir_url"]])[0]


def compare(company: dict, event: dict | None, found: list[dict]) -> tuple[str, dict] | None:
    """サイトの日付と会社のページを見比べる。同じなら None。"""
    if not event:
        return ("予想・未定だが、会社の日付が見つかった", found[0]) if found else None
    here = date.fromisoformat(event["date"])
    near = [f for f in found if abs((date.fromisoformat(f["date"]) - here).days) <= SAME]
    exact = [f for f in near if not f["approx"]]
    fixed = event["status"] == "confirmed"
    if fixed and not event.get("approx"):
        if not near or any(f["date"] == event["date"] for f in near):
            return None
        return "確定の日付と、会社のページが違う", min(exact or near, key=lambda f: abs((date.fromisoformat(f["date"]) - here).days))
    if exact:
        best = min(exact, key=lambda f: abs((date.fromisoformat(f["date"]) - here).days))
        return "予想・未定だが、会社の日付が見つかった", best
    if near and event.get("approx") != near[0]["approx"]:
        return "会社は時期だけ発表している", near[0]
    return None


def odd(events: list[dict], by_id: dict[str, dict], today: date) -> list[str]:
    """ページを読まなくても分かる、おかしな予定。"""
    out: list[str] = []
    future: dict[str, list[date]] = {}
    for e in events:
        c = by_id.get(e["company"])
        if not c or e["status"] == "done":
            continue
        d = date.fromisoformat(e["date"])
        name = f"{e['company']} {c['name']}: {e['date']}"
        if d < today:
            out.append(f"{name} 日付が過ぎたのに発表済みになっていない")
        elif not e.get("approx") and c["market"] in ("JP", "US") and business_day_on_or_before(d, c["tz"]) != d:
            out.append(f"{name} 休みの日に当たる")
        future.setdefault(e["company"], []).append(d)
    for cid, days in future.items():
        days.sort()
        if any((b - a).days <= SAME for a, b in zip(days, days[1:])):
            out.append(f"{cid} {by_id[cid]['name']}: 近い日付に予定が2つある（{'、'.join(map(str, days))}）")
    return out


def report(companies: list[dict], data: dict, pages: dict[str, dict], today: date) -> str:
    nexts = next_events(data["events"])
    rows: dict[str, list[str]] = {"確定の日付と、会社のページが違う": [], "予想・未定だが、会社の日付が見つかった": [], "会社は時期だけ発表している": []}
    unread, limit = [], (today + timedelta(days=SOON)).isoformat()
    for c in companies:
        ev, page = nexts.get(c["id"]), pages.get(c["id"], {"found": [], "errors": []})
        hit = compare(c, ev, page["found"])
        if hit:
            kind, f = hit
            text = " ".join(f["text"].split())[:SHOWN]
            rows[kind].append(f"{c['id']} {c['name']}: いま {ev['date'] if ev else '未定'} → "
                              f"{f['approx'] or f['date']}{' ' + f['time'] if f['time'] else ''} 「{text}」 {f['url']}")
        elif ev and ev["status"] == "estimated" and ev["date"] <= limit:
            unread.append(c["id"])
    by_id = {c["id"]: c for c in companies}
    rows["会社の日付と Yahoo の確定日が違う"] = [
        f"{c['id']} {c['name']}: いま {nexts[c['id']]['date'] if c['id'] in nexts else '未定'}、Yahoo {data['status'][c['id']]['yahoo_differs']}"
        for c in companies if data["status"].get(c["id"], {}).get("yahoo_differs")]
    rows["おかしな予定"] = odd(data["events"], by_id, today)
    cut = [c["id"] for c in companies if c["id"] not in pages or "時間切れ" in pages[c["id"]]["errors"]]
    if cut:   # 読み残しを「違いなし」と取り違えないように、はっきり出す
        rows["読み終わらなかった会社"] = ["、".join(cut)]
    known = [nexts[c["id"]] for c in companies if c["id"] in nexts]
    fixed = sum(e["status"] == "confirmed" for e in known)
    head = (f"# 決算日の点検 {today}（{len(companies)}社）\n"
            f"確定 {fixed}（うち時期だけ {sum(e['status'] == 'confirmed' and bool(e.get('approx')) for e in known)}）、"
            f"予想 {len(known) - fixed}、未定 {len(companies) - len(known)}")
    return "\n\n".join([head] + [f"## {k}（{len(v)}件）\n" + ("\n".join(f"- {r}" for r in v) or "- なし") for k, v in rows.items()]
                       + [f"## {SOON}日以内の予想で、会社の発表を機械で確かめられなかった（{len(unread)}社。調べる順番は scraper.todo --plan）\n{'、'.join(unread) or 'なし'}"])


def read_pages(chosen: list[dict], today: date) -> dict[str, dict]:
    pages: dict[str, dict] = {}
    lock = threading.Lock()

    def one(c: dict) -> None:
        try:
            page = read_plain(c, today)
        except Exception as e:   # 1社の失敗で全体を止めない
            page = {"found": [], "errors": [str(e)[:60]], "opened": []}
        with lock:
            pages[c["id"]] = page

    with ThreadPoolExecutor(16) as pool:   # 会社ごとに別のサイトなので、同じサイトには続けて行かない
        list(pool.map(one, chosen))
    end = time.monotonic() + RENDER_MINUTES * 60
    for c in chosen:
        url = render_url(c, pages[c["id"]])
        if not url:
            continue
        if time.monotonic() > end:
            pages[c["id"]]["errors"].append("時間切れ")
            continue
        try:
            src = next((s for s in c.get("sources", []) if s["url"] == url), {})
            pages[c["id"]]["found"] += dates_in(c, url, fetch.get(url, render=True), src, today)
        except Exception as e:
            pages[c["id"]]["errors"].append(str(e)[:60])
    fetch.close()
    return pages


def part(chosen: list[dict], shard: str) -> list[dict]:
    """"2/8" なら8つに分けた2つ目。並び順に1社ずつ配る。"""
    i, n = map(int, shard.split("/"))
    return chosen[i - 1::n]


def main(everyone: bool, shard: str | None = None, out: str | None = None, merge: str | None = None) -> int:
    from .todo import missing
    today = datetime.now(JST).date()
    companies = json.loads(CONFIG.read_text(encoding="utf-8"))["companies"]
    data = json.loads(DATA.read_text(encoding="utf-8"))
    lost = {c["id"] for c in missing(companies, data, today)}
    chosen = select(companies, next_events(data["events"]), today, everyone, lost)
    if merge:   # 分けた1つが失敗しても、その会社は「読み終わらなかった会社」に出る
        pages: dict[str, dict] = {}
        for f in sorted(Path(merge).rglob("*.json")):
            pages |= json.loads(f.read_text(encoding="utf-8"))
        print(report(chosen, data, pages, today))
        return 0
    if shard:
        chosen = part(chosen, shard)
    print(f"{len(chosen)}社のページを読みます", file=sys.stderr)
    pages = read_pages(chosen, today)
    if out:
        Path(out).write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    else:
        print(report(chosen, data, pages, today))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="全社を点検する（ふだんは、近く発表する会社と、次の予定がない会社）")
    ap.add_argument("--shard")
    ap.add_argument("--out")
    ap.add_argument("--merge")
    a = ap.parse_args()
    raise SystemExit(main(a.all, a.shard, a.out, a.merge))
