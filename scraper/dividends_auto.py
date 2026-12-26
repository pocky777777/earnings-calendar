"""決算短信の表紙の「配当の状況」から、今期の配当の予想を機械で読む。結果は docs/data/dividends_auto.json（手で直さない）。

間違った数字を載せないための決まり:
- 短信に書いてある前の年度の配当が、Yahoo Finance の過去の配当の合計と合ったときだけ使う（株式分割の前後の取り違えも防げる）。
- 期末と年間の予想がそろい、幅のある予想や、分割で合計が書かれていない予想は使わない（手で docs/data/dividends.json に書く）。
- robots.txt で禁止されたサイト、取得を断るサイトからは取らない。

使い方:
    python -m scraper.dividends_auto           この5日に決算を発表した会社の短信を読む（毎日の更新の中で動く）
    python -m scraper.dividends_auto --all     全社（--shard 0/8 で分けられる）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data" / "dividends_auto.json"
DAYS = 5
LABEL = re.compile(r"^\s*(?:20)?(\d\d)年\s*(\d{1,2})月期\s*")
TOKEN = re.compile(r"\d[\d,]*\.\d\d|(?<![\d.])0(?![\d.])|[-－―ー–−]")
DAY = re.compile(r"(20\d\d)年\s*(\d{1,2})月\s*(\d{1,2})日")


def parse(text: str) -> dict | None:
    """{day, end, fy, mid, last, total, before} を返す。読めないときは None。"""
    ls = [unicodedata.normalize("NFKC", x) for x in text.splitlines()]
    day = next((m for x in ls[:15] if (m := DAY.search(x))), None)
    i = next((k for k, x in enumerate(ls) if re.search(r"配\s*当\s*の\s*状\s*況", x)), None)
    if not day or i is None:
        return None
    rows: list[tuple[int, int, bool, list[float | None]]] = []
    for k in range(i + 1, min(i + 18, len(ls))):
        if re.search(r"業績予想|業績目標", ls[k]):
            break
        m = LABEL.match(ls[k])
        if not m:
            continue
        rest = ls[k][m.end():]
        if re.search(r"[~〜]", rest):
            return None
        nums = [float(t.replace(",", "")) if t[0].isdigit() else None for t in TOKEN.findall(re.sub(r"\(.*?\)", " ", rest))]
        rows.append((2000 + int(m.group(1)), int(m.group(2)), "予" in rest, nums))
    if len(rows) < 2:
        return None
    fy = max(r[0] for r in rows)
    ahead = [r for r in rows if r[0] == fy]
    plan = next((r for r in ahead if r[2]), ahead[-1] if len(ahead) > 1 else None)
    past = next((r for r in rows if r[0] == fy - 1), None)
    if not plan or not past or len(plan[3]) < 2 or len(past[3]) < 5 or None in plan[3][-1:] or past[3][-1] is None:
        return None
    total, last = plan[3][-1], plan[3][-2]   # last が None なら、期末の額だけがまだ分からない
    if last is not None and last > total + 0.005:
        return None
    if abs(sum(v or 0 for v in past[3][:4]) - past[3][-1]) > 0.02:   # 前の年度の合計が合わないときは、分割をまたいでいる
        return None
    return {"day": date(*map(int, day.groups())).isoformat(), "end": plan[1], "fy": fy, "mid": None if last is None else round(total - last, 2), "last": last, "total": total, "before": past[3][-1]}


def read(c: dict) -> tuple[str, dict | str]:
    from scraper import matome
    try:
        url = matome.find_pdf(c)
        if not url:
            return c["id"], "短信が見つからない"
        got = parse(matome.pdf_text(url))
        return c["id"], {**got, "source": url} if got else "表を読めない"
    except Exception as e:   # 1社の失敗で全体を止めない
        return c["id"], str(e)[:60]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    comp = [c for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"] if c["market"] == "JP"]
    old = json.loads(a.out.read_text(encoding="utf-8")) if a.out.exists() else {}
    if not a.all:
        since = (datetime.now(timezone(timedelta(hours=9))).date() - timedelta(days=DAYS)).isoformat()
        events = json.loads((ROOT / "docs" / "data" / "earnings.json").read_text(encoding="utf-8"))["events"]
        done = {e["company"]: e["date"] for e in events if e["status"] == "done" and e["date"] >= since}
        comp = [c for c in comp if done.get(c["id"], "") > old.get(c["id"], {}).get("day", "")]
        comp = [c for c in comp if c["id"] in done]
    n, of = map(int, a.shard.split("/"))
    comp = comp[n::of]
    bad: dict[str, int] = {}
    with ProcessPoolExecutor(4) as ex:
        for cid, got in ex.map(read, comp):
            if isinstance(got, dict):
                if got["day"] >= old.get(cid, {}).get("day", ""):
                    old[cid] = got
            else:
                bad[got] = bad.get(got, 0) + 1
    a.out.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(old.items())) + "\n}\n", encoding="utf-8")
    print(f"短信の配当: {len(comp)}社を調べ、{len(comp) - sum(bad.values())}社で読めた", sorted(bad.items(), key=lambda x: -x[1])[:6])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
