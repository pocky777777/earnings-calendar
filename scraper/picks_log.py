"""注目銘柄に選んだ銘柄が、そのあとどう動いたかを docs/data/picks_log.json に残す。画面は scraper/picks.py が作る。

選んだ時刻（picks.json の銘柄ごとの at。python -m scraper.picks が付ける）より後に始まる最初の取引日の終値を、
その前の取引日の終値と比べる。日本株なら「明日」の値動き、米国株ならその夜の値動きになる。
同じ期間の市場平均（その国の株価指数）の値動きも並べて残す。

- 一度残した銘柄と値動きは、あとから原稿が変わっても消さず、書き換えない。都合の悪い結果だけが消えないようにするため。
- at のない銘柄（取引が始まってから書いた日や、このしくみを入れる前の日）は対象にしない。
- 配当の調整をしない終値を使う（株価のサイトに出る前日比と同じ計算にするため）。

使い方（scripts/push_data.sh が、1日2回の更新の最後に動かす）:
    python -m scraper.picks_log
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from scraper.movers import Bars, benchmark_of, change, fetch_bars
from scraper.results import CONFIG, ROOT, exchange_of, quote_symbol, settled

PICKS = ROOT / "docs" / "data" / "picks.json"
LOG = ROOT / "docs" / "data" / "picks_log.json"
GIVE_UP = 14   # 売買停止などで、これだけ待っても値動きが出ない銘柄は調べるのをやめる（日）


def add_new(log: dict, picks: dict) -> None:
    """原稿にある銘柄のうち、まだ記録にないものを足す。"""
    days = {d["date"]: d for d in log["days"]}
    for d in picks["days"]:
        for x in d["stocks"]:
            if "at" not in x:
                continue
            day = days.setdefault(d["date"], {"date": d["date"], "stocks": []})
            if all(r["company"] != x["company"] for r in day["stocks"]):
                day["stocks"].append({"company": x["company"], "title": x["title"], "at": x["at"]})
    log["days"] = sorted((d for d in days.values() if d["stocks"]), key=lambda d: d["date"], reverse=True)


def after(at: datetime, symbol: str, bars: Bars, bench: Bars, now: datetime) -> dict | None:
    """選んだあと最初の取引日の値動き。取引がまだ終わっていなければ None。"""
    tz, op, _ = exchange_of(symbol)
    days = sorted(bars)
    react = next((d for d in days if datetime.combine(d, op, tz) > at), None)
    base = max((d for d in days if react and d < react), default=None)
    if not react or not base or not settled(react, symbol, now):
        return None
    out = {"day": react.isoformat(), "change": round(bars[react][0] / bars[base][0] - 1, 4)}
    if react in bench and (m := change(bench, base, react)) is not None:
        out["market"] = round(m, 4)
    return out


def waiting(log: dict, now: datetime) -> list[dict]:
    """値動きがまだの銘柄。"""
    return [x for d in log["days"] for x in d["stocks"] if "change" not in x and now - _t(x["at"]) < timedelta(days=GIVE_UP)]


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def main() -> int:
    now = datetime.now(timezone.utc)
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {"days": []}
    add_new(log, json.loads(PICKS.read_text(encoding="utf-8")))
    symbols = {c["id"]: quote_symbol(c) for c in json.loads(CONFIG.read_text(encoding="utf-8"))["companies"]}
    todo = [x for x in waiting(log, now) if symbols.get(x["company"])]
    if todo:
        need = {symbols[x["company"]] for x in todo}
        bars = fetch_bars(sorted(need | {benchmark_of(s) for s in need}), "1mo", adjust=False)
        for x in todo:
            s = symbols[x["company"]]
            if r := after(_t(x["at"]), s, bars.get(s, {}), bars.get(benchmark_of(s), {}), now):
                x.update(r)
                print(f"  {x['company']} {r['day']} {r['change']:+.1%}")
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
