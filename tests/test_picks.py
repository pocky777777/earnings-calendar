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
BASE = datetime.fromisoformat(PICKS["updated_at"].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=9))).date()


def page(picks=PICKS, today=DAY, plans=(), movers=None, news=None):
    return pk.Page(picks, json.loads(DATA.read_text(encoding="utf-8")), today, list(plans), movers or {}, news or {}, NOW).html()


def test_saved_picks_pass_the_check():
    assert pk.problems(PICKS, IDS, BASE) == []


def test_check_stops_advice_unknown_companies_and_old_reviews():
    bad = copy.deepcopy(PICKS)
    bad["days"][0]["stocks"][0]["watch"] = "いまが買い時です"
    bad["half"]["stocks"][0]["company"] = "NOPE"
    del bad["long"]["stocks"][0]["risk"]
    out = "\n".join(pk.problems(bad, IDS, DAY + timedelta(days=20)))
    for word in ("買い時", "NOPE", "why と risk", "見直していません"):
        assert word in out


def h1(picks=PICKS, today=DAY):
    h = page(picks, today)
    return re.sub(r"<[^>]+>", "", h[h.index("<h1>"):h.index("</h1>")])


def dated(day, at="2026-12-24T10:00:00Z"):
    out = copy.deepcopy(PICKS)
    out["days"] = [{**out["days"][0], "date": day}]
    return {**out, "updated_at": at}


def test_heading_says_which_day_with_the_date():
    fri, mon = dated("2026-12-25"), dated("2026-12-28", "2026-12-25T10:00:00Z")
    assert h1(fri, date(2026, 12, 24)) == "明日（12/25・金）の注目銘柄"
    assert h1(fri, date(2026, 12, 25)) == "今日（12/25・金）の注目銘柄"
    assert h1(fri, date(2026, 12, 26)) == "直近（12/25・金）の注目銘柄"
    assert h1(mon, date(2026, 12, 25)) == "次の取引日（12/28・月）の注目銘柄"
    h = page(mon, date(2026, 12, 25))   # 日付が変わったあとの呼び方は site.js が直す
    assert 'data-day="2026-12-28" data-far="次の取引日"' in h and 'data-far="12/28">12/28</span></b><span>12/28(月)' in h


def test_periods_are_counted_from_the_day_of_the_update():
    h = page(dated("2026-12-25"), date(2026, 12, 24))
    assert "2026年12月24日 19:00 更新" in h
    assert "<b>12/24〜12/31</b>" in h and "<b>2026/12/24〜2027/6/24</b>" in h
    assert pk.months_later(date(2026, 8, 31), 6) == date(2027, 2, 28)


def test_the_day_must_be_the_next_trading_day():
    assert pk.next_trading_day(date(2026, 12, 25)) == date(2026, 12, 28)
    assert pk.next_trading_day(date(2026, 12, 30)) == date(2027, 1, 4)   # 年末年始
    assert pk.next_trading_day(date(2027, 1, 8)) == date(2027, 1, 12)    # 成人の日
    check = lambda day, today: "\n".join(pk.problems(dated(day), IDS, today))
    assert "days の先頭" not in check("2026-12-25", date(2026, 12, 24))
    assert "次の取引日（2026-12-25）まで" in check("2026-12-28", date(2026, 12, 24))
    assert "休みの日" in check("2026-12-26", date(2026, 12, 25))


def test_tonight_and_the_week_ahead():
    picks = dated("2026-12-25")
    src = [{"source": "試し", "url": "https://example.com/"}]
    picks["days"][0]["tonight"] = [{"time": "22:30", "text": "試しの指標の発表です。", "links": src}]
    data = json.loads(DATA.read_text(encoding="utf-8"))
    ev = lambda c, d, jst=None: {"company": c, "date": d, "status": "confirmed", "approx": None, "jst": jst}
    data["events"] = [ev("NVDA", "2026-12-24", "2026-12-25T06:00"), ev("7203", "2026-12-29", "2026-12-29T15:00"), ev("7267", "2027-01-05", "2027-01-05T15:00")]
    plan = lambda t: {"companies": [], "state": "plan", "kind": "policy", "kind_name": "政策", "title": t, "day": "2026-12-28", "start": "2026-12-28", "end": "2026-12-28"}
    h = pk.Page(picks, data, date(2026, 12, 24), [plan("試しの予定（宇宙）"), plan("試しの予定（量子）")], {}, {}, NOW).html()
    night = h[h.index("夜の米国の予定"):h.index('id="week"')]
    assert "試しの指標" in night and "エヌビディア" in night
    week = h[h.index("この1週間の予定"):h.index('id="half"')]
    assert week.count("試しの予定") == 1 and "トヨタ" in week and "ホンダ" not in week


def test_dates_and_past_picks_are_added():
    c = PICKS["half"]["stocks"][0]["company"]
    end = pk.months_later(BASE, 6).isoformat()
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
    bad["week"]["stocks"][0]["art"] = "nope"
    bad["days"][0]["stocks"][0]["point"] = "長" * 46
    del bad["half"]["stocks"][0]["worry"]
    out = "\n".join(pk.problems(bad, IDS, DAY))
    for word in ("art は", "point は", "worry"):
        assert word in out


def test_pictures_exist_and_long_text_is_folded():
    h = page()
    assert all((DOCS / s).exists() for s in re.findall(r'<img src="([^"]+)"', h))
    x = PICKS["days"][0]["stocks"][0]
    assert h.index(x["point"]) < h.index("<details") < h.index(x["body"])
    assert all((pk.ART / f"{a}.webp").exists() for a in [*pk.INDUSTRY_ART.values(), "chart"])
    assert INDS <= set(pk.INDUSTRY_ART) and all((pk.ICON / f"{i}.webp").exists() for i in INDS)


def test_page_switch_points_to_real_sections_and_icons_are_in_every_header():
    h = page()
    nav = h[h.index('class="pk-nav"'):h.index("</nav>", h.index('class="pk-nav"'))]
    assert re.findall(r'href="#(\w+)"', nav) == ["day", "week", "half", "long"]
    assert all(f'id="{i}"' in h for i in ("day", "week", "half", "long"))
    index = (DOCS / "index.html").read_text(encoding="utf-8")
    assert all(f'src="./img/icon/{i}.webp"' in h and f'src="img/icon/{i}.webp"' in index for i in INDUSTRY_NAV)


def test_every_map_category_has_a_picture():
    icons = re.findall(r'icon: "(\w+)"', (DOCS / "app.js").read_text(encoding="utf-8"))
    cats = {c for block in re.findall(r"cats: \[([^\]]+)\]", (DOCS / "app.js").read_text(encoding="utf-8")) for c in re.findall(r'"([^"]+)"', block)}
    assert len(icons) == len(cats) and all((DOCS / "img" / "map" / f"{i}.webp").exists() for i in icons)


def test_every_industry_has_its_own_next_card_picture():
    css = (DOCS / "style.css").read_text(encoding="utf-8")
    for i in INDUSTRY_NAV:
        assert f'[data-pic="{i}"]::before {{ background-image: url(img/3d/ind/{i}.webp); }}' in css
        assert (DOCS / "img" / "3d" / "ind" / f"{i}.webp").exists()


def test_prep_lists_the_materials():
    out = "\n".join(pk.prep(pk.load(pk.PICKS, {}), pk.load(DATA, {}), pk.load(pk.MOVERS, {}), pk.ms.prepare(pk.ms.load(), BASE), BASE))
    assert f"次の取引日 {pk.next_trading_day(BASE)}" in out and "## 半年" in out and "## 決算以外の予定" in out and len(out) < 30_000
