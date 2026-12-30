"""規約で使わないと決めた出どころ（scraper/blocked.py）が、データに入らないこと。"""
import json
from pathlib import Path

from scraper import blocked
from scraper.news import Rules, load_config

ROOT = Path(__file__).resolve().parent.parent


def test_dates_and_dividends_do_not_come_from_blocked_sites():
    dates = json.loads((ROOT / "manual_dates.json").read_text(encoding="utf-8"))["dates"]
    assert [r for r in dates if blocked.on(r["source"])] == []
    div = json.loads((ROOT / "docs/data/dividends.json").read_text(encoding="utf-8"))["companies"]
    assert [k for k, x in div.items() if blocked.on(x["source"])] == []


def test_irbank_is_not_cited_anywhere():
    files = [*ROOT.glob("*.json"), *(ROOT / "docs/data").rglob("*.json")]
    assert [f.name for f in files if "irbank.net" in f.read_text(encoding="utf-8")] == []


def test_subdomains_are_blocked_but_lookalikes_are_not():
    assert blocked.on("https://f.irbank.net/pdf/a.pdf") and blocked.on("https://s.kabutan.jp/stocks/7203/finance/")
    assert not blocked.on("https://notirbank.net/") and not blocked.on(None)


def test_nikkei_headlines_are_not_used_in_any_language():
    r = Rules(load_config())
    for lang in ("ja", "en"):
        for host in ("www.nikkei.com", "asia.nikkei.com", "xtech.nikkei.com"):
            assert r.source(lang, host) is None and r.excluded(f"https://{host}/article/1")
    assert not r.excluded("https://special.nikkeibp.co.jp/a")
