"""日ごとのニュースのページ（scraper/news_archive.py）のテスト。"""
import json
from datetime import date, timedelta

from scraper import news_archive as na
from scraper.pages import SITE

COMPS = [{"id": "NVDA", "name": "エヌビディア"}]
KEEP = timedelta(days=7)


def item(n, seen, title="NVIDIA unveils new AI chip", lang="en"):
    return {"title": title, "url": f"https://a/{n}", "source": "CNBC", "lang": lang, "topic": "製品・企業",
            "companies": ["NVDA"], "seen": seen, "others": []}


def digest(at, title):
    return {"updated_at": at, "points": [{"title": title, "body": "本文", "companies": ["NVDA"],
                                          "links": [{"source": "CNBC", "url": "https://a/1"}]}]}


def read(docs, d):
    return json.loads((docs / "data" / "news" / f"{d}.json").read_text(encoding="utf-8"))


def go(docs, now, items, dig=None, trans=None, imp=None):
    return na.update({"generated_at": now, "items": items}, COMPS, dig or {}, trans or {}, imp or {}, KEEP, docs)


def test_day_is_japan_time_and_today_has_no_page(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "sitemap.xml").write_text(f"<urlset>\n  <url>\n    <loc>{SITE}news/</loc>\n  </url>\n</urlset>\n", encoding="utf-8")
    a, b = item(1, "2026-12-21T14:59:00Z"), item(2, "2026-12-21T15:00:00Z")   # 日本時間 21日 23:59 と 22日 0:00
    days = go(tmp_path, "2026-12-22T03:00:00Z", [a, b], digest("2026-12-21T08:43:00Z", "21日のポイント"),
              {"https://a/1": "新しいAI半導体を発表"}, {"https://a/1": 3})
    assert days == [date(2026, 12, 21)]
    assert not (tmp_path / "news" / "2026-12-22.html").exists()
    h = (tmp_path / "news" / "2026-12-21.html").read_text(encoding="utf-8")
    assert "新しいAI半導体を発表" in h and "21日のポイント" in h and "重要なニュース" in h
    assert 'src="../img/news/' in h and 'href="../c/NVDA.html"' in h and 'src="../news.js' in h
    assert 'href="../news.html" aria-current="true"' in h
    assert 'content="noindex"' in h and "adsbygoogle" not in h   # 日ごとのページは検索と広告の対象にしない
    for _ in range(2):   # 前に載せていた行も消える
        go(tmp_path, "2026-12-22T03:00:00Z", [a, b])
    sm = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert f"{SITE}news/2026-12-21.html" not in sm and f"{SITE}news/<" not in sm   # 一覧も日ごとのページも載せない


def test_old_days_survive_after_news_json_drops_them(tmp_path):
    (tmp_path / "data").mkdir()
    a, b = item(1, "2026-12-21T01:00:00Z"), item(2, "2026-12-21T09:00:00Z")
    go(tmp_path, "2026-12-21T10:00:00Z", [a, b], digest("2026-12-21T08:43:00Z", "夕方"), {"https://a/1": "訳です", "https://a/2": "訳2です"}, {"https://a/1": 2, "https://a/2": 2})
    go(tmp_path, "2026-12-28T05:00:00Z", [b])   # a だけ7日を過ぎて消えた
    d = read(tmp_path, "2026-12-21")
    assert [i["url"] for i in d["items"]] == ["https://a/2", "https://a/1"]
    assert d["items"][1]["ja"] == "訳です" and d["items"][1]["imp"] == 2
    assert go(tmp_path, "2027-01-20T00:00:00Z", []) == [date(2026, 12, 21)]
    assert "夕方" in (tmp_path / "news" / "2026-12-21.html").read_text(encoding="utf-8")


def test_late_translation_reaches_the_day(tmp_path):
    (tmp_path / "data").mkdir()
    a = item(1, "2026-12-21T14:00:00Z")
    go(tmp_path, "2026-12-21T14:30:00Z", [a])
    go(tmp_path, "2026-12-21T21:50:00Z", [a], None, {"https://a/1": "あとから付いた訳"})
    assert read(tmp_path, "2026-12-21")["items"][0]["ja"] == "あとから付いた訳"


def test_last_digest_of_the_day_is_kept(tmp_path):
    (tmp_path / "data").mkdir()
    a = item(1, "2026-12-21T01:00:00Z")
    for at, t in [("2026-12-20T21:43:00Z", "朝"), ("2026-12-21T08:43:00Z", "夕方"), ("2026-12-21T21:43:00Z", "翌朝")]:
        go(tmp_path, "2026-12-21T22:00:00Z", [a], digest(at, t))
    assert read(tmp_path, "2026-12-21")["digest"]["points"][0]["title"] == "夕方"
    assert read(tmp_path, "2026-12-22")["digest"]["points"][0]["title"] == "翌朝"
