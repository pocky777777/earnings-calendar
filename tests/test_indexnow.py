"""検索エンジンへのお知らせ（scraper/indexnow.py）のテスト。"""
from scraper.indexnow import DOCS, KEY, changed, current, fingerprint

PAGE = "<title>A</title><nav>{nav}</nav><main><p>決算は{day}</p><p>このページの更新：{at}（日本時間）</p></main>"


def test_fingerprint_ignores_menu_and_update_time():
    a = fingerprint(PAGE.format(nav="半導体", day="2月5日", at="2026年12月24日 13:28"))
    assert a == fingerprint(PAGE.format(nav="半導体 商社", day="2月5日", at="2026年12月25日 6:40"))
    assert a != fingerprint(PAGE.format(nav="半導体", day="2月6日", at="2026年12月24日 13:28"))


def test_changed():
    assert changed({"a": "1", "b": "1", "gone": "1"}, {"a": "1", "b": "2", "new": "1"}) == ["b", "new", "gone"]
    assert changed({}, {"a": "1"}) == ["a"]


def test_key_file_and_sitemap():
    assert (DOCS / f"{KEY}.txt").read_text(encoding="utf-8") == KEY
    assert len(current()) > 1000   # サイトマップのページがファイルとして見つかる
