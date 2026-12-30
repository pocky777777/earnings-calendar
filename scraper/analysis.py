"""決算の解説（週次更新の artifact のHTML）を、サイトが読む docs/data/analysis.json に直す。

解説の原稿は「AI半導体 決算カレンダー」の artifact の <script> の中にある（E＝決算の一覧、V＝結果の評価、SRC＝出典）。
そのデータだけを取り出し、会社名をサイトの会社コードに結び付ける。スクリプトは実行せず、データとして読むだけ。

使い方（毎週の更新のあと。json5 が要る: pip install json5）:
    python -m scraper.analysis 保存したHTML
    python -m scraper.pages
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from scraper import blocked

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "companies.json"
OUT = ROOT / "docs" / "data" / "analysis.json"

# 原稿での呼び方がサイトの会社名と違うもの
ALIAS = {
    "Meta": "META", "Arm": "ARM", "鴻海": "2317.TW", "Besi": "BESI", "KOKUSAI": "6525",
    "ソフトバンクグループ": "9984", "MS": "MSFT",
}
# 原稿の出典のうち、規約で使わないと決めた所（scraper/blocked.py）の記事の替わり。ここにないものは載せない
SWAP = {
    "k202610280046": ("アドバンテスト 上方修正（JPJJ）",
                      "https://jpjj.jp/articles/advantest-fy2026-h1-results-forecast-raise/"),
    "n202610290558": ("アドバンテスト 大幅続伸（財経新聞）",
                      "https://www.zaikei.co.jp/article/20261029/875395.html"),
    "k202610300239": ("東京エレクトロンの決算短信（会社の発表）",
                      "https://www.tel.co.jp/ir/irta3a00000006g5-att/fy27q2tanshin-j.pdf"),
    "k202610300302": ("キオクシア 決算と株価（東京報道新聞）",
                      "https://tokyonewsmedia.com/archives/29855"),
    "n202611020250": ("キオクシア 急落（財経新聞）",
                      "https://www.zaikei.co.jp/article/20261102/875883.html"),
}
GRADES = {"good", "mixed", "bad"}


def literal(src: str, name: str, close: str):
    """`const 名前=[ … ];` の中身を JSON5 として読む。"""
    import json5   # この変換のときだけ使う（毎晩の更新では要らない）
    m = re.search(rf"^const {name}=(.*?^\{close});", src, re.S | re.M)
    if not m:
        raise ValueError(f"原稿に const {name} が見つかりません")
    return json5.loads(m.group(1))


def swap(source: list) -> tuple[str, str]:
    """使わない出典の記事なら、替わりの [名前, URL] にする。"""
    name, url = source
    return SWAP.get(url.rsplit("=", 1)[-1], (name, url)) if blocked.on(url) else (name, url)


def company_id(name: str, companies: list[dict]) -> str | None:
    if name in ALIAS:
        return ALIAS[name]
    return next((c["id"] for c in companies if c["name"] == name), None)


def company_ids(title: str, companies: list[dict]) -> list[str]:
    """「マイクロソフト・アルファベット（7〜9月）」→ ["MSFT", "GOOGL"]。サイトにない会社は入らない。"""
    base = re.split(r"[（ ]", title)[0]
    whole = company_id(base, companies)
    if whole:
        return [whole]
    return [i for i in (company_id(p, companies) for p in base.split("・")) if i]


def convert(src: str, companies: list[dict]) -> dict:
    events, verdicts, sources = literal(src, "E", "]"), literal(src, "V", "}"), literal(src, "SRC", "]")
    updated = re.search(r'^const TODAY="(\d{4}-\d\d-\d\d)"', src, re.M)
    if not updated:
        raise ValueError("原稿に const TODAY が見つかりません")

    def grade(x: list[str]) -> dict:
        if x[0] not in GRADES:
            raise ValueError(f"評価が good / mixed / bad ではありません: {x[0]}")
        return {"grade": x[0], "label": x[1], "text": x[2]}

    items = []
    for e in events:
        v = verdicts.get(e["id"])
        item = {
            "id": e["id"], "date": e.get("d"), "name": e["name"], "when": e["when"],
            # 月の売上や利益の速報は、四半期の決算とは別もの。カレンダーの決算には結び付けない
            "kind": "other" if re.search(r"月の売上|速報", e["name"]) else "earnings",
            "companies": company_ids(e["name"], companies),
            "done": e["st"] == "done",
            "watch": e["watch"],
            "impact": [{"names": [{"name": n, "id": company_id(n, companies)} for n in names.split("・")], "reason": why}
                       for names, why in e["jp"]],
        }
        if v:
            item["verdict"], item["reaction"] = grade(v["v"]), grade(v["r"])
        if e.get("res"):
            item["result"] = e["res"]
        items.append(item)
    if len({i["id"] for i in items}) != len(items):
        raise ValueError("id が重なっています")
    return {"updated": updated.group(1), "items": items,
            "sources": [{"name": n, "url": u} for n, u in map(swap, sources)
                        if u.startswith("https://") and not blocked.on(u)]}


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    raw = json.loads(COMPANIES.read_text(encoding="utf-8"))
    companies = raw["companies"] if isinstance(raw, dict) else raw
    data = convert(Path(sys.argv[1]).read_text(encoding="utf-8"), companies)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"解説を書き出しました: {len(data['items'])}件（{data['updated']} 時点）")
    for i in data["items"]:
        if not i["companies"]:
            print(f"  サイトの会社に結び付かない: {i['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
