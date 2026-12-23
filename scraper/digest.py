"""「今日のポイント」（半導体は docs/data/digest.json、ほかの業種は digest_car.json など）、見出しの日本語訳（docs/data/news_ja.json）、
重要度（docs/data/news_importance.json）の下ごしらえと点検。

どのファイルも定期タスクが1日2回書く。ページにするのは scraper/news.py。
ニュースの見出し（news.json）は GitHub Actions が2時間ごとに書くので、ぶつからないようファイルを分けている。

使い方:
    python -m scraper.digest --todo    # まだ訳・重要度が付いていない見出しと、直近24時間の見出しを出す
    python -m scraper.digest --check   # 形を点検し、一覧から消えた見出しの訳・重要度を取り除く
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone

from scraper.news import COMPANIES, IMP_NAME, IMPORTANCE, INDUSTRY_NEWS, TRANS, _t, digest_path, load_json, store_path
from scraper.pages import INDUSTRY_NAV

JA = re.compile(r"[ぁ-んァ-ヶ一-龠]")


def problems(digest: dict, trans: dict, ids: set[str], importance: dict | None = None) -> list[str]:
    out = []
    try:
        if _t(digest["updated_at"]) > datetime.now(timezone.utc) + timedelta(minutes=5):
            out.append("updated_at が未来の時刻です")
    except (KeyError, ValueError):
        out.append("updated_at は 2026-12-22T03:00:00Z の形で書いてください")
    points = digest.get("points", [])
    if not 1 <= len(points) <= 5:
        out.append(f"points は1〜5件にしてください（いま{len(points)}件）")
    for n, p in enumerate(points, 1):
        if not p.get("title") or len(p["title"]) > 60:
            out.append(f"{n}件目: title は60字まで")
        if not 40 <= len(p.get("body", "")) <= 260:
            out.append(f"{n}件目: body は40〜260字（いま{len(p.get('body', ''))}字）")
        if bad := [c for c in p.get("companies", []) if c not in ids]:
            out.append(f"{n}件目: companies.json に無い会社 {bad}")
        links = p.get("links", [])
        if not links or any(not x.get("source") or not re.match(r"https?://", x.get("url", "")) for x in links):
            out.append(f"{n}件目: links に媒体名とURLが要ります")
    out += [f"日本語になっていない訳: {u}" for u, t in trans.items() if not JA.search(t)]
    out += [f"重要度は 3・2・1 のどれかにしてください: {u}" for u, v in (importance or {}).items() if v not in IMP_NAME]
    return out


def main(argv: list[str]) -> int:
    industries = ["chip", *INDUSTRY_NEWS]
    stores = {k: load_json(store_path(k), {"items": []})["items"] for k in industries}
    items = list({i["url"]: i for k in industries for i in stores[k]}.values())   # いくつかの業種に載る見出しは1回だけ
    trans = load_json(TRANS, {})
    importance = load_json(IMPORTANCE, {})
    if "--todo" in argv:
        now = datetime.now(timezone.utc)
        print("## 訳していない見出し")
        for i in items:
            if i["lang"] == "en" and i["url"] not in trans:
                print(json.dumps({"url": i["url"], "title": i["title"]}, ensure_ascii=False))
        print("## 重要度が付いていない見出し")
        for i in items:
            if i["url"] not in importance:
                print(json.dumps({"url": i["url"], "title": i["title"]}, ensure_ascii=False))
        for k in industries:   # 「今日のポイント」は業種ごとに、その業種の見出しから書く
            print(f"## 直近24時間の見出し：{INDUSTRY_NAV[k]['name']}（ポイントは {digest_path(k).name}）")
            for i in sorted(stores[k], key=lambda i: i["seen"], reverse=True):
                if now - _t(i["seen"]) > timedelta(hours=24):
                    continue
                print(f"{i['seen']} [{i['topic']}] {trans.get(i['url'], i['title'])}（{i['source']}、ほか{len(i['others'])}媒体）{i['url']}")
        return 0
    urls = {i["url"] for i in items}
    trans = {u: t for u, t in trans.items() if u in urls}
    importance = {u: v for u, v in importance.items() if u in urls}
    companies = json.loads(COMPANIES.read_text(encoding="utf-8"))
    companies = companies if isinstance(companies, list) else companies["companies"]
    ids = {c["id"] for c in companies}
    bad = problems(load_json(digest_path("chip"), {}), trans, ids, importance)
    for k in INDUSTRY_NEWS:   # ほかの業種のポイントは、書くことがない日もあるので、あるときだけ見る
        if digest_path(k).exists():
            bad += [f"{digest_path(k).name}: {x}" for x in problems(load_json(digest_path(k), {}), {}, ids)]
    if bad:
        print("\n".join(bad))
        return 1
    TRANS.write_text(json.dumps(trans, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    IMPORTANCE.write_text(json.dumps(importance, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    left = sum(i["lang"] == "en" and i["url"] not in trans for i in items)
    print(f"点検OK。訳 {len(trans)}本、まだ訳していない見出し {left}本、"
          f"重要度なし {sum(i['url'] not in importance for i in items)}本")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
