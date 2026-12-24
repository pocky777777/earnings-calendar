"""自動更新を時間どおりに動かすための見張り。GitHub Actions の中で動く。

GitHub の予約実行（schedule）は、混んでいると何時間も遅れたり飛んだりする。そこで、
動いた処理のついでに「更新が古くなっていないか」を見て、古ければ news.yml / update.yml / pages.yml / matome.yml を直接動かす。

- news.yml の最後に毎回呼ばれる（「今日のポイント」の push（平日は朝と夕方、土日祝は夕方）でも動くので、そのときは必ず見張りが入る）。
- clock.yml は約1時間ごとに自分をもう一度動かす時計。待ち時間は GitHub の Environment「hourly-clock」の
  Wait timer が受け持つ。設定が無いと待たずに回り続けてしまうので、設定を確かめてからでないと動かさない。

使い方: python -m scraper.clock
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, time, timedelta, timezone

ENVIRONMENT = "hourly-clock"
MIN_WAIT = 30   # 分。これより短い設定では時計を回さない
NEWS_EVERY = timedelta(minutes=100)   # 1時間ごとの見張りで、ほぼ2時間おきになる
UPDATE_AT = (time(8, 30), time(21, 30))   # UTC。日本時間 17:30（日本株の発表のあと）と 6:30（米国株の取引のあと）
MIDNIGHT = (time(15, 0),)   # UTC。日本時間の0時。「今日の決算」などのページを新しい日付で作り直す
MATOME_AT = (time(8, 45), time(10, 15))   # UTC。日本時間 17:45 と 19:15。当日の決算のまとめを作る
ALIVE = {"queued", "waiting", "pending", "requested", "in_progress"}


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def last_slot(now: datetime, at: tuple[time, ...] = UPDATE_AT) -> datetime:
    """いちばん最近過ぎた、決算の更新（at を渡せばその処理）の時刻。"""
    slots = [datetime.combine(now.date() - timedelta(days=d), t, timezone.utc) for d in (0, 1) for t in at]
    return max(s for s in slots if s <= now)


def due(now: datetime, news: list[dict], update: list[dict], pages: list[dict], matome: list[dict] | None = None) -> list[str]:
    """いま動かすべき処理。引数は GitHub の実行の一覧（失敗も1回と数え、続けて何度も動かさない）。"""
    out = []
    if not any(now - _t(r["created_at"]) < NEWS_EVERY for r in news):
        out.append("news.yml")
    # push で動いた回はテストだけなので、更新したことにしない
    if not any(_t(r["created_at"]) >= last_slot(now) for r in update if r["event"] != "push"):
        out.append("update.yml")
    if not any(_t(r["created_at"]) >= last_slot(now, MIDNIGHT) for r in pages):
        out.append("pages.yml")
    # push で動いた回はページを作り直しただけなので、短信を読んだことにしない。夜中の分は翌日の回に任せる
    slot = last_slot(now, MATOME_AT)
    if matome is not None and now - slot < timedelta(hours=4) and slot.weekday() < 5 and not any(_t(r["created_at"]) >= slot for r in matome if r["event"] != "push"):
        out.append("matome.yml")
    return out


def clock_ready(env: dict | None) -> bool:
    rules = (env or {}).get("protection_rules", [])
    return any(r.get("type") == "wait_timer" and r.get("wait_timer", 0) >= MIN_WAIT for r in rules)


def clock_alive(runs: list[dict], me: str) -> bool:
    return any(r["status"] in ALIVE and str(r["id"]) != me for r in runs)


def api(path: str, body: dict | None = None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def runs(workflow: str) -> list[dict]:
    return api(f"actions/workflows/{workflow}/runs?per_page=30")["workflow_runs"]


def main() -> int:
    now = datetime.now(timezone.utc)
    todo = due(now, runs("news.yml"), runs("update.yml"), runs("pages.yml"), runs("matome.yml"))
    try:
        ready = clock_ready(api(f"environments/{ENVIRONMENT}"))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        ready = False
    if not ready:
        print(f"Environment「{ENVIRONMENT}」の Wait timer が{MIN_WAIT}分以上になっていないので、時計は動かしません")
    elif not clock_alive(runs("clock.yml"), os.environ.get("GITHUB_RUN_ID", "")):
        todo.append("clock.yml")
    for w in todo:
        api(f"actions/workflows/{w}/dispatches", {"ref": "main"})
        print(f"動かしました: {w}")
    if not todo:
        print("更新は間に合っています")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
