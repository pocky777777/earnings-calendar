"""規約で使わないと決めた出どころ（scraper/blocked.py）が、データに入らないこと。"""
import json
import re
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


def test_articles_do_not_cite_blocked_sites():
    """手で書く解説の出典。会社の発表か、ほかの報道に替える。"""
    files = [ROOT / "docs/data" / f for f in ("analysis.json", "analysis_more.json", "picks.json", "drug_stages.json",
                                              "dividend_warn.json")]
    files += [ROOT / f for f in ("drug_guides.json", "milestones.json", "company_notes.json", "ipo.json")]
    text = {f.name: f.read_text(encoding="utf-8") for f in files}
    assert [(n, u) for n, t in text.items() for u in re.findall(r'https?://[^"\\s]+', t) if blocked.on(u)] == []


def test_weekly_analysis_swaps_blocked_sources():
    from scraper.analysis import swap
    assert not blocked.on(swap(["株探", "https://kabutan.jp/news/?b=k202610300239"])[1])
    assert blocked.on(swap(["株探", "https://kabutan.jp/news/?b=k1"])[1])   # 替わりがなければ、あとで落とす


def test_subdomains_are_blocked_but_lookalikes_are_not():
    assert blocked.on("https://f.irbank.net/pdf/a.pdf") and blocked.on("https://s.kabutan.jp/stocks/7203/finance/")
    assert not blocked.on("https://notirbank.net/") and not blocked.on(None)


def test_nikkei_headlines_are_not_used_in_any_language():
    r = Rules(load_config())
    for lang in ("ja", "en"):
        for host in ("www.nikkei.com", "asia.nikkei.com", "xtech.nikkei.com"):
            assert r.source(lang, host) is None and r.excluded(f"https://{host}/article/1")
    assert not r.excluded("https://special.nikkeibp.co.jp/a")
