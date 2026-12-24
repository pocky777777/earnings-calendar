"""注目銘柄のページ（scraper/picks.py）。ネットワークは使わない。"""
import copy
import json
import re
from datetime import date, datetime, timedelta, timezone

from scraper import movers as mv
from scraper import picks as pk
from scraper.pages import DATA, DOCS, INDUSTRY_NAV, ROOT

PICKS = json.loads(pk.PICKS.read_text(encoding="utf-8"))
CFG = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
IDS, INDS = {c["id"] for c in CFG["companies"]}, {i["id"] for i in CFG["industries"]}
DAY = date.fromisoformat(PICKS["days"][0]["date"])
NOW = datetime(DAY.year, DAY.month, DAY.day, 3, tzinfo=timezone.utc)


def page(picks=PICKS, today=DAY, plans=(), movers=None, news=None):
    return pk.Page(picks, json.loads(DATA.read_text(encoding="utf-8")), today, list(plans), movers or {}, news or {}, NOW).html()


def test_saved_picks_pass_the_check():
    assert pk.problems(PICKS, IDS, INDS, DAY) == []


def test_check_stops_advice_unknown_companies_and_old_reviews():
    bad = copy.deepcopy(PICKS)
    bad["days"][0]["stocks"][0]["watch"] = "いまが買い時です"
    bad["half"]["stocks"][0]["company"] = "NOPE"
    del bad["long"]["stocks"][0]["risk"]
    out = "\n".join(pk.problems(bad, IDS, INDS, DAY + timedelta(days=20)))
    for word in ("買い時", "NOPE", "why と risk", "見直していません"):
        assert word in out


def test_heading_does_not_call_an_old_day_today():
    assert "<h1>今日の注目銘柄" in page()
    assert "<h1>直近の注目銘柄" in page(today=DAY + timedelta(days=1))


def test_dates_and_past_picks_are_added():
    c = PICKS["half"]["stocks"][0]["company"]
    end = PICKS["half"]["until"]
    plan = {"companies": [c], "state": "plan", "kind": "launch", "kind_name": "打ち上げ", "title": "試しの予定", "day": end, "until": end, "date": end, "start": end, "end": end}
    h = page(plans=[plan])
    assert "試しの予定" in h and "これまでに取り上げた銘柄" not in h[:h.index("</header>")]
    old = copy.deepcopy(PICKS)
    old["days"] = [old["days"][0], {**copy.deepcopy(old["days"][0]), "date": (DAY - timedelta(days=1)).isoformat()}]
    assert "これまでに取り上げた銘柄" in page(old)


def test_old_prices_and_news_are_not_shown():
    def movers(at):
        return {"generated_at": at, "industries": [], "top": [], "stocks": {"up": [{"id": "NVDA", "change": 0.05, "day": "2026-12-23"}], "down": []}}
    news = lambda at: {"chip": {"updated_at": at, "points": [{"title": "試しのニュース"}]}}
    now, old = NOW.isoformat(), (NOW - timedelta(days=9)).isoformat()
    assert "1日で大きく動いた会社" in page(movers=movers(now)) and "試しのニュース" in page(news=news(now))
    assert "1日で大きく動いた会社" not in page(movers=movers(old)) and "試しのニュース" not in page(news=news(old))


def test_big_moves_skip_small_and_old_ones():
    m = lambda x, d: {"day": x, "end": d}
    out = mv.big_moves({"A": m(0.08, DAY), "B": m(-0.05, DAY), "C": m(0.01, DAY), "D": m(0.3, DAY - timedelta(days=8))}, NOW)
    assert [r["id"] for r in out["up"]] == ["A"] and [r["id"] for r in out["down"]] == ["B"]


def test_every_menu_has_the_page():
    index = (DOCS / "index.html").read_text(encoding="utf-8")
    assert '<a href="picks.html">注目銘柄</a>' in index
    for n in INDUSTRY_NAV.values():
        assert "picks.html" in (DOCS / (n["home"] or "index.html")).read_text(encoding="utf-8")


def test_cards_need_a_picture_and_short_words():
    bad = copy.deepcopy(PICKS)
    bad["days"][0]["industries"][0]["art"] = "nope"
    bad["days"][0]["industries"][0]["point"] = "長" * 46
    del bad["half"]["stocks"][0]["worry"]
    out = "\n".join(pk.problems(bad, IDS, INDS, DAY))
    for word in ("art は", "point は", "worry"):
        assert word in out


def test_pictures_exist_and_long_text_is_folded():
    h = page()
    assert all((DOCS / s).exists() for s in re.findall(r'<img src="([^"]+)"', h))
    x = PICKS["days"][0]["stocks"][0]
    assert h.index(x["point"]) < h.index("<details") < h.index(x["body"])
    assert all((pk.ART / f"{a}.svg").exists() for a in [*pk.INDUSTRY_ART.values(), "chart"])
    assert INDS <= set(pk.INDUSTRY_ART) and all((pk.ICON / f"{i}.svg").exists() for i in INDS)


def test_page_switch_points_to_real_sections_and_icons_are_in_every_header():
    h = page()
    nav = h[h.index('class="pk-nav"'):h.index("</nav>", h.index('class="pk-nav"'))]
    assert re.findall(r'href="#(\w+)"', nav) == ["today", "industries", "half", "long"]
    assert all(f'id="{i}"' in h for i in ("today", "industries", "half", "long"))
    index = (DOCS / "index.html").read_text(encoding="utf-8")
    assert all(f'src="./img/icon/{i}.svg"' in h and f'src="img/icon/{i}.svg"' in index for i in INDUSTRY_NAV)
