"""日本の会社の「決算のまとめ」を、発表の当日に作る。

数字は、会社のIRページにある決算短信の表紙から機械で読み、文は決まった型で作る（Claude は使わない）。
- 自動で読んだもの: docs/data/matome/auto.json（matome.yml が書く。手で直さない）
- 人や Claude が足すもの: docs/data/matome/<発表日>.json の items。同じ会社は、書いた項目だけが自動の分に重なる。
  自動で読めない会社の数字や、注目度（attention.json）が高い会社の comment（ひとこと）と deep（くわしいまとめ）を書く。

間違った数字を載せないための決まり:
- 短信の表紙の日付が発表日と同じときだけ使う（前の決算を今日の結果として載せない）。
- 前年比を2つの年の数字から計算し直し、書いてある前年比と合ったときだけ使う。
- robots.txt で禁止されたサイト、取得を断るサイトからは取らない。

使い方:
    python -m scraper.matome                今日（日本時間）発表の会社の短信を読む
    python -m scraper.matome --todo         今日の会社のうち、数字がない会社と、ひとことやまとめがいる会社を、注目度の高い順に並べる
                                            （--limit 100 で上限、--back 7 で前の7日分の残りも、今日の分のあとに並べる）
    python -m scraper.matome --check        手で書いた分の形を点検する
    （--date 2026-12-24 で日を選べる）
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "data" / "matome"
AUTO = SRC / "auto.json"
JST = timezone(timedelta(hours=9))
MINUTES = 25           # 短信を読むのにかける時間の上限（分）。読めた分だけ載せ、残りは次の回に回す
MAX_PAGES = 5          # 短信を探して開くページの数（1社）
SALES = "売上高|営業収益|売上収益|経常収益|完成工事高"
PROFITS = ("営業利益", "経常利益", "税引前利益")
HEADS = re.compile(rf"{SALES}|コア営業利益|事業利益|調整後\S*利益|営業利益|経常利益|税引前\S*|税金等調整前\S*")
NUM = re.compile(r"△?\d[\d,]*(?:\.\d+)?|(?<!\S)[-－―ー–](?!\S)")
PERIOD = re.compile(r"^\s*(20\d\d)年\s*(\d+)月期\s*(第\s*\d\s*四半期|中間期)?(?:\s*\(累計\))?")
NOT_TANSHIN = re.compile(r"補足|説明|訂正|English|英語|動画|summary|presentation", re.I)
ENGLISH_FILE = re.compile(r"english|_e(n|ng)?\.pdf", re.I)
NEXT_PAGE = re.compile(r"短信|決算資料|決算情報|決算関連|決算発表|IRライブラリ|IR資料|ライブラリ")


# ---- 短信を探して読む ----

class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.cur, self.recent = [], None, ""

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.cur = [dict(attrs).get("href") or "", "", self.recent[-60:]]

    def handle_data(self, d):
        d = " ".join(d.split())
        if d:
            self.recent += " " + d
            if self.cur:
                self.cur[1] += d

    def handle_endtag(self, tag):
        if tag == "a" and self.cur:
            self.out.append(tuple(self.cur))
            self.cur = None


def find_pdf(c: dict) -> str | None:
    """IRページから、いちばん上にある決算短信のPDFを探す。"""
    from scraper import fetch as F
    host = lambda u: ".".join(urlparse(u).netloc.split(".")[-3:])
    render = any(s.get("render") for s in c.get("sources", []))
    queue, seen = list(dict.fromkeys([c["ir_url"]] + [s["url"] for s in c.get("sources", [])])), set()
    while queue and len(seen) < MAX_PAGES:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        try:
            parser = _Links()
            parser.feed(F.get(u, render=render, tls_legacy=bool(c.get("tls_legacy"))))
        except F.FetchError:
            continue
        ls = [(urljoin(u, h), t, r) for h, t, r in parser.out if h and not h.startswith(("#", "mailto", "javascript"))]
        pdf = [(h, t) for h, t, r in ls if ".pdf" in h.lower() and "短信" in t + r and not NOT_TANSHIN.search(t) and not ENGLISH_FILE.search(h)]
        if pdf:
            return next((h for h, t in pdf if "短信" in t), pdf[0][0])
        queue = [h for h, t, _ in ls if ".pdf" not in h.lower() and host(h) == host(u) and NEXT_PAGE.search(t)] + queue
    return None


def pdf_text(url: str, pages: int = 2) -> str:
    from scraper import fetch as F
    if not F._allowed(url):
        raise F.FetchError(f"robots.txt で禁止されているため取得しません: {url}")
    F._wait_turn()
    r = F._http_get(url, headers={"User-Agent": F.USER_AGENT}, timeout=40)
    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
        raise F.FetchError(f"PDFを取れません（HTTP {r.status_code}）: {url}")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(r.content)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", "-l", str(pages), f.name, "-"], capture_output=True, text=True, check=True, timeout=60).stdout


def _nums(s: str) -> list[float | None]:
    return [float(x.replace("△", "-").replace(",", "")) if re.search(r"\d", x) else None for x in NUM.findall(s)]


def close_enough(written: float, computed: float) -> bool:
    return abs(written - computed) <= 0.6 + abs(written) * 0.01   # 百万円未満の切り捨てのずれを許す


def parse(text: str, day: date) -> dict | None:
    """短信の表紙の文字から数字を取る。日付か検算が合わなければ None。"""
    ls = [unicodedata.normalize("NFKC", x).replace("−", "△").replace("▲", "△") for x in text.splitlines()]
    ls = [re.sub(r"令和\s*(\d+)(?=\s*年)", lambda m: str(2018 + int(m.group(1))), x) for x in ls]
    flat = [re.sub(r"\s", "", x) for x in ls]
    if not any(f"{day.year}年{day.month}月{day.day}日" in x for x in flat[:15]):
        return None
    h = next((i for i, x in enumerate(ls) if re.search(SALES, x) and "利益" in x), None)
    if h is None or not any("百万円" in x for x in ls[h:h + 8]):
        return None
    heads = [m.group() for m in HEADS.finditer(ls[h])]
    heads = ["税引前利益" if x.startswith("税") else x for x in heads]
    rows = []
    for x in ls[h + 1:h + 14]:
        m = PERIOD.match(x)
        if m and len(n := _nums(x[m.end():])) >= 2 * len(heads):
            rows.append((m, n))
    if len(rows) < 2:
        return None
    (m, now), (_, old) = rows[:2]
    metrics, checked = [], 0
    for k, name in enumerate(heads):
        v, pct, was = now[2 * k], now[2 * k + 1], old[2 * k]
        if v is None:
            continue
        if pct is not None and was and was > 0:
            if not close_enough(pct, (v / was - 1) * 100):
                return None
            checked += 1
        metrics.append([name, v, pct])
    if not checked or not metrics:
        return None
    quarter = re.sub(r"\s", "", m.group(3) or "通期")
    out = {"period": f"{m.group(1)}年{m.group(2)}月期 {quarter}", "metrics": metrics}
    f = next((_nums(x[x.index("通期") + 2:]) for x in ls[h + 5:] if re.match(r"\s*通期", x)), None)
    if f and len(f) >= 2 * len(heads):
        out["forecast"] = [[n, f[2 * k], f[2 * k + 1]] for k, n in enumerate(heads) if f[2 * k] is not None]
        out["revised"] = any(re.search(r"業績予想からの修正の有無[^無]*有$", x) for x in flat)
    return out


# ---- 文を作る ----

def main_profit(ms: list) -> list | None:
    return next((x for p in PROFITS for x in ms if x[0] == p), None)


def yen(million: float) -> str:
    """百万円 → 「513億円」「1.8兆円」。"""
    a, sign = abs(million), "−" if million < 0 else ""
    if a >= 1_000_000:
        return f"{sign}{a / 1_000_000:.2f}兆円"
    if a >= 10_000:
        return f"{sign}{a / 100:,.0f}億円"
    return f"{sign}{a / 100:.1f}億円" if a >= 100 else f"{sign}{a:.0f}百万円"


def pct(x: float | None) -> str:
    return "" if x is None else f"（前年比{'+' if x > 0 else '−' if x < 0 else '±'}{abs(x):.1f}%）"


def headline(d: dict) -> str:
    s, m = d["metrics"][0], main_profit(d["metrics"])
    if not m:
        return ""
    if m[1] < 0:
        return "赤字"
    if s[2] is None or m[2] is None:
        return ""
    return ("増収" if s[2] > 0 else "減収" if s[2] < 0 else "売上は横ばい・") + ("増益" if m[2] > 0 else "減益" if m[2] < 0 else "利益は横ばい")


def outlook(d: dict) -> str:
    """会社の通期の見通し。"""
    m = main_profit(d.get("forecast") or [])
    if not m:
        return ""
    if d["period"].endswith("通期"):
        return f"次の1年の{m[0]}は{yen(m[1])}{pct(m[2])}の予想"
    was = d.get("forecast_before")   # 前の予想の営業利益など（百万円）。分かるときだけ
    if d.get("revised") and was and was != m[1]:
        return f"1年間の{m[0]}の予想を{yen(was)}から{yen(m[1])}に{'引き上げ（上方修正）' if m[1] > was else '引き下げ（下方修正）'}"
    word = "業績予想を修正。" if d.get("revised") else "業績予想は据え置き。" if d.get("revised") is False else ""
    return f"{word}1年間の{m[0]}は{yen(m[1])}{pct(m[2])}の予想"


def sentence(d: dict) -> str:
    s, m = d["metrics"][0], main_profit(d["metrics"])
    parts = [headline(d), "、".join(f"{x[0]}{yen(x[1])}{pct(x[2])}" for x in (s, m) if x), outlook(d)]
    return "。".join(x.rstrip("。") for x in parts if x) + "。"


# ---- 読み書き ----

def load(src: Path = SRC) -> dict[str, dict]:
    """「会社|発表日」→ まとめ。自動の分に、手で書いた分を重ねる。"""
    out = json.loads((src / "auto.json").read_text(encoding="utf-8"))["items"] if (src / "auto.json").exists() else {}
    for f in sorted(src.glob("20*.json")):
        for cid, x in json.loads(f.read_text(encoding="utf-8"))["items"].items():
            k = f"{cid}|{f.stem}"
            out[k] = {**out.get(k, {}), **x}
    return {k: v for k, v in out.items() if v.get("metrics")}


def latest(items: dict[str, dict], cid: str) -> tuple[str, dict] | None:
    days = sorted(k.split("|")[1] for k in items if k.split("|")[0] == cid)
    return (days[-1], items[f"{cid}|{days[-1]}"]) if days else None


def check(src: Path, ids: set[str]) -> list[str]:
    bad = []
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    for f in sorted(src.glob("20*.json")):
        for cid, x in json.loads(f.read_text(encoding="utf-8"))["items"].items():
            at = f"{f.name} {cid}: "
            if cid not in ids:
                bad.append(at + "companies.json にない会社です")
            for key in ("metrics", "forecast"):
                for r in x.get(key, []):
                    if not (len(r) == 3 and isinstance(r[0], str) and num(r[1]) and (r[2] is None or num(r[2]))):
                        bad.append(at + f"{key} は [名前, 百万円, 前年比% か null]")
            if "metrics" in x and not (str(x.get("source", "")).startswith("https://") and x.get("period")):
                bad.append(at + "数字には source（短信のURL）と period が必要です")
            if len(x.get("comment", "")) > 140:
                bad.append(at + "comment は140字まで")
            for p in x.get("deep", []):
                if not (isinstance(p, list) and len(p) == 2 and all(isinstance(t, str) and t.strip() for t in p)):
                    bad.append(at + "deep は [見出し, 文] の並び")
            if x.get("deep") and not x.get("sources"):
                bad.append(at + "deep には sources（[名前, URL] の並び）が必要です")
    return bad


def todays(day: date) -> list[dict]:
    data = json.loads((ROOT / "docs" / "data" / "earnings.json").read_text(encoding="utf-8"))
    conf = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
    conf = {c["id"]: c for c in (conf if isinstance(conf, list) else conf["companies"])}
    on = dict.fromkeys(e["company"] for e in data["events"] if e["date"] == day.isoformat() and not e.get("approx"))
    return [conf[i] for i in on if i in conf and conf[i]["market"] == "JP"]


def todo(day: date) -> dict:
    items = load()
    path = ROOT / "attention.json"
    level = json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else {}
    out: dict = {"numbers": [], "comment": [], "deep": []}
    for c in sorted(todays(day), key=lambda c: -level.get(c["id"], {}).get("score", 0)):
        x, lv = items.get(f"{c['id']}|{day}", {}), level.get(c["id"], {}).get("level", "auto")
        who = f"{c['id']} {c['name']} {c['ir_url']}"
        if not x:
            out["numbers"].append(who)
        if lv == "deep" and not x.get("deep"):
            out["deep"].append(who)
        if lv == "comment" and not x.get("comment"):
            out["comment"].append(who)
    return out


def show_todo(day: date, limit: int, back: int = 0) -> list[str]:
    """上限は会社の数で数える。くわしいまとめ→ひとこと→数字だけの会社の順に、今日の分から埋める。"""
    out, left = [], limit
    for n in range(back + 1):
        d = day - timedelta(days=n)
        t, used = todo(d), set()
        lines = []
        for k, name in (("deep", "くわしいまとめがいる"), ("comment", "ひとことがいる"), ("numbers", "数字がない")):
            rows = []
            for who in t[k]:
                cid = who.split()[0]
                if cid in used or left > 0:
                    left -= cid not in used
                    used.add(cid)
                    rows.append(who)
            lines += [f"[{name}] {len(t[k])}社" + (f"（うち今回は{len(rows)}社）" if len(rows) < len(t[k]) else ""), *(f"  {x}" for x in rows)]
        if n == 0 or any(t.values()):
            out += [f"## {d}", *lines]
    return out


def _read_one(c: dict, day: date) -> tuple[dict | None, str, str | None]:
    try:
        url = find_pdf(c)
        d = parse(pdf_text(url), day) if url else None
        return d, "短信が見つかりません" if not url else "まだ今日の短信ではないか、数字を確かめられません", url
    except Exception as e:   # 1社の失敗で止めない
        return None, str(e)[:100], None


def collect(day: date, minutes: float = MINUTES) -> int:
    """今日と、前の営業日の残り（夜おそくに短信が載る会社）を読む。会社ごとに別のサイトなので並べて読む。
    決算が集中する日は400社を超えるので、1社ずつだと matome.yml の制限時間を過ぎ、読めた分まで失われる。"""
    auto = json.loads(AUTO.read_text(encoding="utf-8")) if AUTO.exists() else {"items": {}}
    have, got = load(), 0
    before = day - timedelta(days=3 if day.weekday() == 0 else 1)
    jobs = [(c, d) for d in (day, before) for c in todays(d) if f"{c['id']}|{d}" not in have]
    ex = ProcessPoolExecutor(8)
    runs = {ex.submit(_read_one, c, d): (c, d) for c, d in jobs}
    done = 0
    try:
        for f in as_completed(runs, timeout=minutes * 60):
            c, d = runs[f]
            done += 1
            try:
                x, why, url = f.result()
            except Exception as e:
                x, why, url = None, str(e)[:100], None
            if x:
                auto["items"][f"{c['id']}|{d}"] = {**x, "source": url}
                got += 1
            else:
                print(f"{c['id']} {c['name']}: {why}")
    except TimeoutError:
        print(f"時間の上限になりました。残り {len(jobs) - done}社は次の回に読みます")
    workers = list((ex._processes or {}).values())
    ex.shutdown(wait=False, cancel_futures=True)
    for p in workers:   # 読みかけのまま止まっているものを待たない
        p.terminate()
    SRC.mkdir(parents=True, exist_ok=True)
    auto["items"] = dict(sorted(auto["items"].items(), key=lambda x: x[0].split("|")[::-1]))
    AUTO.write_text(json.dumps(auto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"新しくまとめた会社: {got}（調べた会社 {done}/{len(jobs)}）")
    return 0


# ---- 画面 ----

def source_name(url: str) -> str:
    return "決算短信（PDF）" if ".pdf" in url.lower() else "数字の出典"


def source_link(d: dict) -> str:
    """「今日の決算」の一覧で、まとめの下に出す引用元。"""
    from scraper import pages as p
    return (f'<span class="small">引用元：<a href="{p.esc(d["source"])}" rel="noopener" target="_blank" style="font-size:inherit;font-weight:400">'
            f'{source_name(d["source"])}</a></span>')


def section(c: dict, items: dict[str, dict]) -> str:
    """会社ページの「決算のまとめ」。"""
    from scraper import pages as p
    if not (hit := latest(items, c["id"])):
        return ""
    day, d = hit
    row = lambda x: f"<tr><td>{p.esc(x[0])}</td><td style='white-space:nowrap'>{yen(x[1])}</td><td>{p.esc(pct(x[2]).strip('（）').removeprefix('前年比')) or '—'}</td></tr>"
    table = (f'<table class="past-table"><thead><tr><th>{p.esc(d["period"])}</th><th>金額</th><th>前年比</th></tr></thead>'
             f'<tbody>{"".join(map(row, d["metrics"]))}</tbody></table>')
    comment = f'<p><b>ひとこと</b>　{p.esc(d["comment"])}</p>' if d.get("comment") else ""
    deep = "".join(f"<h3>{p.esc(h)}</h3><p>{p.esc(t)}</p>" for h, t in d.get("deep", []))
    src = [[source_name(d["source"]), d["source"]], *d.get("sources", [])]
    links = " ・ ".join(f'<a href="{p.esc(u)}" rel="noopener" target="_blank">{p.esc(n)}</a>' for n, u in src)
    return f"""
      <section class="panel" aria-labelledby="mt-h">
        <div class="panel-head"><h2 id="mt-h">決算のまとめ</h2><span class="muted small">{p.jp_date(date.fromisoformat(day))}発表</span></div>
        <div class="next-body"><p>{p.esc(sentence(d))}</p>{comment}{deep}{table}
          <p class="small">引用元：{links}</p>
        </div>
      </section>"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", type=date.fromisoformat, default=datetime.now(JST).date())
    ap.add_argument("--todo", action="store_true")
    ap.add_argument("--limit", type=int, default=10_000)
    ap.add_argument("--back", type=int, default=0)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        conf = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
        bad = check(SRC, {c["id"] for c in (conf if isinstance(conf, list) else conf["companies"])})
        print("\n".join(bad) or "問題ありません")
        return bool(bad)
    if a.todo:
        print("\n".join(show_todo(a.date, a.limit, a.back)))
        return 0
    return collect(a.date)


if __name__ == "__main__":
    sys.exit(main())
