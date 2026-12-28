"""優待の見張り（scraper/gift_watch.py）のテスト。"""
from datetime import date

from scraper import dividends as dv, gift_watch as gw

A = ["株主優待制度", "対象は3月31日の基準日に100株以上をお持ちの株主", "100株以上 QUOカード 1,000円分", "500株以上 QUOカード 3,000円分", "会社概要"]
URL = {"1": "https://a.example/yutai"}
D1, D2 = date(2027, 1, 6), date(2027, 1, 13)


def read(lines, news=()):
    return {"1": {"page": gw.gift_lines(lines), "news": gw.news_lines(news), "match": True}}


def test_only_changes_are_reported():
    s = gw.compare({}, read(A), URL, D1)
    assert s["alerts"] == {} and s["pages"]["1"]["read"] == "2027-01-06"
    assert gw.compare(s, read(A + ["本日の株価 1,234円"]), URL, D2)["alerts"] == {}
    s2 = gw.compare(s, read([x.replace("1,000", "500") for x in A]), URL, D2)
    assert s2["alerts"]["1"]["text"] == ["100株以上QUOカード500円分"]
    assert gw.compare(s, read(A[:2]), URL, D2)["alerts"]["1"]["gone"] == 2


def test_news_is_reported_once():
    s = gw.compare({}, read(A), URL, D1)
    n = ["株主優待制度の廃止に関するお知らせ", "株主優待のご案内"]
    s = gw.compare(s, read(A, n), URL, D2)
    assert s["alerts"]["1"]["text"] == ["株主優待制度の廃止に関するお知らせ"]
    assert gw.waiting(s, {"1": {"checked": "2027-01-12"}}) and not gw.waiting(s, {"1": {"checked": "2027-01-13"}})
    later = gw.compare(gw.compare(s, read(A), URL, date(2027, 1, 20)), read(A, n), URL, date(2027, 1, 27))
    assert later["alerts"]["1"]["day"] == "2027-01-13"


def test_unread_page_is_not_the_same():
    s = gw.compare({}, read(A), URL, D1)
    s = gw.compare(s, {"1": {"page_error": "HTTP 403"}}, URL, date(2027, 1, 20))
    assert s["alerts"] == {} and not gw.same_as_before(s, "1", URL["1"], date(2027, 1, 20))
    items = {"1": {"when": ["3"]}}
    gift = {"1": {"checked": "2026-12-01", "source": URL["1"]}}
    assert [c for _, c in dv.gifts_due(gift, items, date(2027, 1, 20), s)] == ["1"]
    s = gw.compare(s, read(A), URL, date(2027, 1, 20))
    assert not dv.gifts_due(gift, items, date(2027, 1, 20), s)
    assert dv.gifts_due({"1": {**gift["1"], "checked": "2026-01-10"}}, items, date(2027, 1, 20), s)   # 1年に1回は読み直す


def test_state_round_trip(tmp_path):
    s = gw.compare({}, read(A), URL, D1)
    gw.save(s, tmp_path / "s.json")
    assert gw.load_state(tmp_path / "s.json") == s


def test_match_needs_the_numbers_on_the_site():
    gift = {"shares": 100, "rows": [[100, "QUOカード 1,000円分"], [500, "QUOカード 3,000円分"]]}
    assert gw.matches(gift, A) and gw.matches({"shares": 100, "rows": [[100, "割引券 1万円分"]]}, ["100株以上", "10,000円"])
    assert not gw.matches(gift, A[:3]) and not gw.matches(gift, ["株主優待", "表は画像"])
    s = gw.compare({}, {"1": {**read(A)["1"], "match": False}}, URL, D1)
    assert not gw.same_as_before(s, "1", URL["1"], D1)


def test_old_news_is_ignored():
    s = gw.compare({}, read(A), URL, D1)
    assert not gw.compare(s, read(A, ["2025/11/14IR情報株主優待制度の一部変更に関するお知らせ"]), URL, D2)["alerts"]
    assert gw.compare(s, read(A, ["2027年1月12日株主優待制度の廃止に関するお知らせ"]), URL, D2)["alerts"]
