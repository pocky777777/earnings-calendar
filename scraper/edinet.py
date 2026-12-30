"""有価証券報告書・半期報告書の「主要な経営指標等の推移」を、EDINET（金融庁）のAPIから集める。株価の目安のもとにする。

- 使うのはAPIだけ（EDINETの画面を自動で読むことは禁止されている）。キーは GitHub の Secrets の EDINET_API_KEY。記録や画面に出さないこと。
- データは公共データ利用規約（PDL1.0）。載せるページには、出典と「加工して作成」を書く。
- 有価証券報告書には、過去5年度の1株利益・PER（期末の株価で会社が計算したもの）・売上がある。株価そのものは集めない。
- 結果は edinet.json。会社ごとに、いちばん新しい有価証券報告書と、そのあとの半期報告書を残す。

使い方: python -m scraper.edinet [--days 400] [--only "7203 5801"] [--minutes 150]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "edinet.json"
API = "https://api.edinet-fsa.go.jp/api/v2"
KINDS = {"120": "year", "130": "year", "160": "half", "170": "half"}   # 有価証券報告書・半期報告書と、その訂正
PAUSE = 0.7   # 続けて読むときに空ける秒数
WORKERS = 3   # 同時に読む書類の数。増やしすぎない
# 項目 → 要素IDの頭（会計基準で終わりが変わる）。上から順に、数字がそろうものを使う
ITEMS = {
    "eps": ["BasicEarningsLossPerShare"],
    "per": ["PriceEarningsRatio"],
    "rev": ["Revenue", "Revenues", "NetSalesAndOperatingRevenue", "OperatingRevenue1", "NetSales", "GrossOperatingRevenue", "OperatingRevenue2", "OrdinaryIncome"],
    "ni": ["ProfitLossAttributableToOwnersOfParent", "NetIncomeLossAttributableToOwnersOfParent", "NetIncomeLoss"],
    "bps": ["NetAssetsPerShare", "EquityToAssetRatio"],   # IFRSの1株あたり純資産は、要素の名前が EquityToAssetRatioIFRS になっている
}
NAME = re.compile(r"^jpcrp_cor:(\w+?)(IFRS|USGAAP|JMIS)?SummaryOfBusinessResults$")
# 上の表にない売上（トヨタなどは、会社が自分で作った要素を使う）と、営業利益・株主総利回り
SALES = re.compile(r":(?!Cost|Proceeds|Cash)(NetSales|Sales\w*Revenues?|(Operating|Insurance|Total\w*)?Revenues?\w?)(IFRS|USGAAP|JMIS)?(KeyFinancialData)?$")
OP = re.compile(r":Operating(Income|IncomeLoss|ProfitLoss|Profit)(IFRS|USGAAP|JMIS)?(KeyFinancialData)?$")
TSR = "jpcrp_cor:TotalShareholderReturn"


def number(s: str) -> float | None:
    s = s.strip().replace(",", "").replace("△", "-").replace("▲", "-")
    try:
        return float(s)
    except ValueError:   # 「－」は、値がないこと
        return None


def table(blob: bytes) -> list[tuple[str, str, str]]:
    """ZIPの中の本文のCSV → (要素ID, コンテキストID, 値)。必要な行だけを残す（役員の名前などは残さない）。"""
    rows = []
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if not re.search(r"(^|/)jpcrp[^/]*\.csv$", name):
                continue
            r = csv.DictReader(io.StringIO(z.read(name).decode("utf-16")), delimiter="\t")
            for x in r:
                key = x.get("要素ID") or ""
                if NAME.match(key) or SALES.search(key) or OP.search(key) or key.startswith(TSR) or key.startswith("jpdei_cor:CurrentFiscalYearEndDate"):
                    rows.append((key, x.get("コンテキストID") or "", x.get("値") or ""))
    return rows


def show(blob: bytes) -> None:
    """書類にどんな要素があるかを見る（項目を足すときの調べもの用）。数字の行だけを出し、文章や人の名前は出さない。"""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if re.search(r"(^|/)jpcrp[^/]*\.csv$", name):
                for x in csv.DictReader(io.StringIO(z.read(name).decode("utf-16")), delimiter="\t"):
                    key, ctx = x.get("要素ID") or "", x.get("コンテキストID") or ""
                    if len(x.get("値") or "") < 40 and re.search(r"SummaryOfBusinessResults|(?i:shareprice|stockprice|marketprice|shareholderreturn|highest|lowest|revenue|sales)|jp[a-z]+_cor:(Operating(Income|Profit)|NumberOfIssued|NumberOfShares|TotalNumberOfIssued)", key) and ("_" not in ctx or ctx.endswith("_NonConsolidatedMember") and ctx.count("_") == 1):
                        print(key, ctx, x["値"], sep="\t")


def series(rows: list[tuple[str, str, str]]) -> dict[str, dict[str, float]]:
    """項目 → {期間の名前: 値}。連結の数字を先に使い、連結がない会社は単体の数字を使う。"""
    seen: dict[tuple[str, bool], dict[str, float]] = {}
    for key, ctx, v in rows:
        m, n = NAME.match(key), number(v)
        name = m[1] if m else "tsr" if key.startswith(TSR) else "op" if OP.search(key) else "sales:" + key if SALES.search(key) else None
        if not name or n is None:
            continue
        alone = ctx.endswith("_NonConsolidatedMember")
        when = ctx.removesuffix("_NonConsolidatedMember")
        if "_" in when:   # 株の種類や事業ごとの内訳
            continue
        seen.setdefault((name, alone), {}).setdefault(when, n)
    out = {}
    group = not any((k, False) in seen for k in ("BasicEarningsLossPerShare", *ITEMS["rev"]))   # 連結の数字がまったくない会社
    for item, names in ITEMS.items():
        best = max((seen.get((n, group), {}) for n in names), key=len, default={})
        if best:
            out[item] = best
    if "rev" not in out:   # 年度の数が多いもの、同じなら金額の大きいもの（内訳でなく合計）
        best = max((v for (n, a), v in seen.items() if a == group and n.startswith("sales:")), key=lambda v: (len(v), max(v.values())), default={})
        if best:
            out["rev"] = best
    if ("op", group) in seen:
        out["op"] = seen["op", group]
    if tsr := seen.get(("tsr", True)) or seen.get(("tsr", False)):
        out["tsr"] = tsr
    return out


def read(blob: bytes) -> dict:
    rows = table(blob)
    out = series(rows)
    if end := next((v for k, _, v in rows if k.startswith("jpdei_cor:") and re.match(r"\d{4}-\d\d-\d\d", v)), None):
        out["fy"] = end[:10]
    return out


class Client:
    def __init__(self, key: str):
        import requests
        self.key, self.s = key, requests.Session()

    def get(self, path: str, **params):
        for wait in (0, 30, 120, 300):
            time.sleep(wait or PAUSE)
            try:
                r = self.s.get(f"{API}/{path}", params={**params, "Subscription-Key": self.key}, timeout=60)
            except Exception as e:   # 例外の文にはキーの入ったURLが含まれることがあるので、種類だけを書く
                print(f"  通信に失敗: {type(e).__name__}", file=sys.stderr)
                continue
            if r.status_code == 200:
                return r
            if r.status_code not in (429, 500, 502, 503):
                break
        raise RuntimeError(f"EDINETから取れない: {path} {r.status_code if 'r' in locals() else ''}")

    def filings(self, day: date) -> list[dict]:
        d = self.get("documents.json", date=day.isoformat(), type=2).json()
        if str(d.get("StatusCode") or d.get("metadata", {}).get("status")) != "200":
            raise RuntimeError(f"EDINETの一覧が読めない: {d.get('message') or d.get('metadata')}")
        return d.get("results") or []

    def document(self, doc: str) -> bytes:
        r = self.get(f"documents/{doc}", type=5)
        if not r.content.startswith(b"PK"):
            raise RuntimeError(f"CSVではない: {doc}")
        return r.content


def newest(filings: list[dict], ids: set[str]) -> dict[tuple[str, str], dict]:
    """(会社, 種類) → いちばん新しい期の、いちばん新しい書類。訂正の書類に数字がないことがあるので、元の書類を先にする。"""
    out: dict[tuple[str, str], dict] = {}
    for f in filings:
        cid, kind = (f.get("secCode") or "")[:4], KINDS.get(f.get("docTypeCode") or "")
        if cid not in ids or not kind or f.get("csvFlag") != "1" or f.get("withdrawalStatus") not in (None, "0") or not f.get("periodEnd"):
            continue
        rank = lambda x: (x["periodEnd"], x["docTypeCode"] in ("120", "160"), x.get("submitDateTime") or "")
        if (cid, kind) not in out or rank(f) > rank(out[cid, kind]):
            out[cid, kind] = f
    return out


def save(data: dict) -> None:
    rows = ",\n".join(f"{json.dumps(i)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for i, v in sorted(data["companies"].items()))
    OUT.write_text(f'{{"read_until":{json.dumps(data["read_until"])},\n"companies":{{\n{rows}\n}}}}\n', encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=0, help="何日前の提出から見るか。書かなければ、前回の続きから")
    ap.add_argument("--only", default="")
    ap.add_argument("--show", default="", help="書類の番号。中の数字の要素を並べるだけで、保存しない")
    ap.add_argument("--minutes", type=float, default=150, help="この時間がたったら、そこまでを保存して終わる")
    a = ap.parse_args()
    key = os.environ.get("EDINET_API_KEY", "").strip()
    if not key:
        print("EDINET_API_KEY がないので、何もしません")
        return 0
    if a.show:
        for doc in a.show.split():
            print("##", doc)
            show(Client(key).document(doc))
        return 0
    stop = time.monotonic() + a.minutes * 60
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"read_until": "", "companies": {}}
    companies = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]
    ids = set(a.only.split()) or {c["id"] for c in companies if c["market"] == "JP"}
    today = date.today()
    start = today - timedelta(days=a.days) if a.days or not data["read_until"] else date.fromisoformat(data["read_until"]) - timedelta(days=1)
    if not a.days and not data["read_until"]:
        start = today - timedelta(days=400)
    api, found = Client(key), []
    for n in range((today - start).days + 1):
        day = start + timedelta(days=n)
        if day.weekday() < 5:
            found += api.filings(day)
    have = data["companies"]
    new = newest(found, ids)
    ended = {i: max(new.get((i, "year"), {}).get("periodEnd", ""), have.get(i, {}).get("year", {}).get("end", "")) for i in ids}
    todo = {k: f for k, f in new.items() if have.get(k[0], {}).get(k[1], {}).get("doc") != f["docID"] and f["periodEnd"] >= have.get(k[0], {}).get(k[1], {}).get("end", "")
            and (k[1] == "year" or f["periodEnd"] > ended[k[0]])}   # 年度が終わったあとの半期報告書はいらない

    def work(item):
        if time.monotonic() > stop:
            return None
        try:
            return item, read(api.document(item[1]["docID"]))
        except Exception as e:
            return item, f"{type(e).__name__} {str(e)[:100]}"

    done = bad = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        for x in pool.map(work, sorted(todo.items())):
            if not x:
                continue
            ((cid, kind), f), got = x
            if isinstance(got, str) or not (got.get("eps") or got.get("rev")):
                bad += 1
                print(f"  {cid}: {got if isinstance(got, str) else '数字が見つからない'} {f['docID']}", file=sys.stderr)
                continue
            done += 1
            have.setdefault(cid, {})[kind] = {"end": f["periodEnd"], "doc": f["docID"], "filed": (f.get("submitDateTime") or "")[:10], **got}
    for v in have.values():   # 新しい年度の有価証券報告書が出たら、前の半期は消す
        if "half" in v and v["half"]["end"] <= v.get("year", {}).get("end", ""):
            del v["half"]
    if done + bad >= len(todo) and not a.only:   # 途中で止まったら、次も同じ日から見る
        data["read_until"] = today.isoformat()
    save(data)
    print(f"読む書類 {len(todo)}、読めた {done}、うまくいかない {bad}、会社 {len(data['companies'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
