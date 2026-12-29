"""AI半導体ニュース（scraper/news.py）のテスト。ネットワークは使わない。"""
from datetime import datetime, timezone

import pytest

from scraper import news
from scraper.news import Rules, clean_title, load_config, merge, news_page, parse_gkg

RULES = Rules(load_config())
SEEN = datetime(2026, 12, 22, 3, 0, tzinfo=timezone.utc)


def pick(title, domain="nikkei.com", lang="ja", url="https://example.com/a"):
    return RULES.pick(lang, domain, url, title)


def row(title, domain="nikkei.com", url="https://example.com/a", lang="srclc:jpn;eng:GT-JPN 1.0", extra=""):
    c = [""] * 27
    c[3], c[4], c[25], c[26] = domain, url, lang, f"<PAGE_TITLE>{title}</PAGE_TITLE>{extra}"
    return "\t".join(c) + "\n"


def test_config_ids_exist():
    import json
    ids = {c["id"] for c in _companies(json.loads(news.COMPANIES.read_text(encoding="utf-8")))}
    cfg = load_config()
    assert set(cfg["company_aliases"]) == ids
    assert set(cfg["chip_companies"]) <= ids


def _companies(d):
    return d if isinstance(d, list) else d["companies"]


@pytest.mark.parametrize("title,topic", [
    ("米議会、半導体法案が通過 対中輸出防止へ規制強化", "規制・政策"),
    ("日経平均株価が反落 半導体関連株に売り先行", "株価・決算"),
    ("キオクシア、NANDの新製品を発表しました", "メモリ"),
    ("AIデータセンターの電力をどう確保するか", "データセンター・電力"),
    ("エヌビディアに株主提案、取締役会改革を要求", "製品・企業"),
])
def test_topics(title, topic):
    assert pick(title)["topic"] == topic


@pytest.mark.parametrize("title", [
    "懇親会後ディスコに連行、市長にパワハラ認定",
    "HBM ICテスターマーケットリサーチ：年平均成長率（CAGR）8.76％",
    "NVIDIA GeForce RTX 5090搭載ゲーミングPCが発売",
    "日立製作所、新しい鉄道車両を公開しました",
])
def test_unrelated_is_dropped(title):
    assert pick(title) is None


def test_sources():
    assert pick("半導体の新工場が稼働を始めました", "eetimes.itmedia.co.jp") is None   # 営利目的のリンクを断っている
    assert pick("Nvidia unveils new AI chip for servers", "unknown.com", "en") is None
    assert pick("Nvidia unveils new AI chip for servers", "cnbc.com", "en")["companies"] == ["NVDA"]
    assert pick("半導体の新工場が稼働を始めました", url="javascript:alert(1)") is None
    assert pick("半導体の新工場が稼働を始めました", url="https://x.jp/prwire/1") is None


def test_company_names_do_not_match_inside_words():
    assert RULES.companies("Oklahoma metal chips") == []
    assert RULES.companies("メタルの半導体") == []
    assert RULES.companies("メタ、半導体を自社開発") == ["META"]


def test_clean_title():
    assert clean_title("米議会、半導体法案が通過　対中輸出防止へ規制強化：中日新聞Web") == "米議会、半導体法案が通過 対中輸出防止へ規制強化"
    assert clean_title("米議会、半導体法案が通過 対中輸出防止へ規制強化:主要:福島民友新聞社") == "米議会、半導体法案が通過 対中輸出防止へ規制強化"
    assert clean_title("米議会、半導体法案が通過 対中輸出防止へ規制強化｜山形新聞") == "米議会、半導体法案が通過 対中輸出防止へ規制強化"


def test_parse_reads_japanese_and_skips_old():
    lines = [row("&#x534A;&#x5C0E;&#x4F53;の新工場が稼働を始めました"),
             row("半導体の話ですが韓国語の記事です", lang="srclc:kor"),
             row("半導体の古い記事があとから見つかった", extra="<PAGE_PRECISEPUBTIMESTAMP>20261201000000</PAGE_PRECISEPUBTIMESTAMP>")]
    got = parse_gkg(lines, "ja", SEEN, RULES)
    assert [g["title"] for g in got] == ["半導体の新工場が稼働を始めました"]
    assert got[0]["seen"] == "2026-12-22T03:00:00Z"


def _item(title, source, url, seen="2026-12-22T03:00:00Z"):
    return {"title": title, "url": url, "source": source, "lang": "ja", "topic": "規制・政策", "companies": [], "seen": seen}


def test_merge_same_story_and_rerun():
    a = _item("米議会、半導体法案が通過 対中輸出防止へ規制強化", "中日新聞", "https://a/1")
    b = _item("米議会、半導体法案が通過　対中輸出防止へ規制強化", "山形新聞", "https://b/1", "2026-12-22T04:00:00Z")
    c = _item("ラピダス、北海道の工場で試作を開始", "北海道新聞", "https://c/1")
    got = merge([], [a, b, c])
    assert len(got) == 2
    assert next(g for g in got if g["url"] == "https://a/1")["others"] == ["山形新聞"]
    assert merge(got, [a, b, c]) == got


def test_fetch_stops_before_failed_file(monkeypatch):
    """読めないファイルがあれば手前までで止め、次回そこから読み直す。"""
    class R:
        status_code = 200
        text = "1 x http://data.gdeltproject.org/gdeltv2/20261222030000.gkg.csv.zip"

    def fake(url):
        if url.endswith("lastupdate.txt"):
            return R()
        if "20261222023000" in url:
            raise RuntimeError("HTTP 500")
        r = R()
        r.status_code = 404
        return r
    monkeypatch.setattr(news, "_get", fake)
    _, cursor = news.fetch_feed("en", "2026-12-22T02:00:00Z", SEEN, RULES)
    assert cursor == "2026-12-22T02:15:00Z"


def test_page_escapes_and_links():
    store = {"generated_at": "2026-12-22T04:00:00Z", "items": [
        dict(_item("<script>半導体", "日本経済新聞", "https://a/1?x=1&y=2"), companies=["NVDA"], others=["中日新聞"])]}
    h = news_page(store, [{"id": "NVDA", "name": "エヌビディア"}])
    assert "&lt;script&gt;半導体" in h and "<script>半導体" not in h
    assert 'href="c/NVDA.html"' in h and "ほか1媒体" in h
    assert "12月22日<small>火曜日</small>" in h and ">12:00<" in h   # 日本時間
    assert "gdeltproject.org" in h   # 出典の表示は利用の条件


def test_translation_and_digest_on_page():
    en = dict(_item("Nvidia unveils new AI chip", "CNBC", "https://a/1"), lang="en", others=[])
    store = {"generated_at": "2026-12-22T04:00:00Z", "items": [en]}
    digest = {"updated_at": "2026-12-22T03:00:00Z", "points": [
        {"title": "新しいAI半導体", "body": "<b>本文</b>", "companies": ["NVDA"], "links": [{"source": "CNBC", "url": "https://a/1"}]}]}
    comps = [{"id": "NVDA", "name": "エヌビディア"}]
    h = news_page(store, comps, digest, {"https://a/1": "エヌビディアが新しいAI半導体を発表"}, {"https://a/1": 2})
    assert ">エヌビディアが新しいAI半導体を発表</a>" in h
    assert '<div class="news-orig" lang="en">Nvidia unveils new AI chip</div>' in h
    assert "今日のポイント" in h and "&lt;b&gt;本文" in h
    old = dict(digest, updated_at="2026-12-19T03:00:00Z")
    assert 'id="digest-h"' not in news_page(store, comps, old, {})   # 古いまとめは出さない


def test_digest_check():
    from scraper.digest import problems
    ok = {"updated_at": "2026-12-22T03:00:00Z", "points": [
        {"title": "題", "body": "あ" * 60, "companies": ["NVDA"], "links": [{"source": "CNBC", "url": "https://a/1"}]}]}
    assert problems(ok, {"https://a/1": "日本語の訳"}, {"NVDA"}) == []
    assert problems(ok, {"https://a/1": "English"}, {"NVDA"})
    assert problems(ok, {}, {"AMD"})
    assert problems(dict(ok, points=[]), {}, {"NVDA"})


def test_importance():
    from scraper.digest import problems
    a = dict(_item("半導体の大きなニュースです", "NHK", "https://a/1"), others=[])
    b = dict(_item("半導体のまだ判定していない話", "NHK", "https://a/2"), others=[])
    h = news_page({"generated_at": "2026-12-22T04:00:00Z", "items": [a, b]}, [], importance={"https://a/1": 3})
    assert 'data-imp="3"' in h and '<span class="badge imp-3">重要</span>' in h
    assert '<span class="badge imp-0">新着</span>' in h   # 未判定は新着
    assert any("重要度" in p for p in problems({}, {}, set(), {"https://a/1": 5}))


def _many(n, day=22, lang="ja"):
    return [dict(_item(f"半導体の見出し{day}-{k}", "NHK", f"https://a/{day}/{k}"), lang=lang, others=[], seen=f"2026-12-{day}T0{k}:00:00Z") for k in range(n)]


def test_shown_drops_small_and_limits_new():
    from scraper.news import NEW_MAX, shown
    a = _many(9)
    urls = [i["url"] for i in a]
    assert shown(a, {u: 2 if k < 4 else 1 for k, u in enumerate(urls)}) == a[:4]   # 「小」は載せない
    assert shown(a, {}) == a[-NEW_MAX:]   # 重要度がまだない見出しは新しいものだけ
    quiet = shown(a, {u: 3 if k == 0 else 1 for k, u in enumerate(urls)})   # 少ない日は「小」で補う
    assert quiet == [a[0], a[7], a[8]]
    h = news_page({"generated_at": "2026-12-22T12:00:00Z", "items": a}, [], importance=dict.fromkeys(urls, 2))
    assert 'class="badge imp-' not in h and "中以上" not in h   # 「中」は表示しない


def test_digest_apply():
    from scraper.digest import apply, key
    a = _many(2, lang="en")
    trans, imp = {}, {}
    k = [key(i["url"]) for i in a]
    bad = apply([f"{k[0]} 3", f"{k[0]} 訳した見出し", f"{k[1]} English", "zzz 2", ""], a, trans, imp)
    assert imp == {a[0]["url"]: 3} and trans == {a[0]["url"]: "訳した見出し"} and bad == [f"{k[1]} English", "zzz 2"]


def test_english_waits_for_translation():
    from scraper.news import on_page, shown
    a = _many(2, lang="en")
    u = [i["url"] for i in a]
    assert shown(a, {}) == []   # 重要度のない英語は「新着」にしない
    imp = dict.fromkeys(u, 2)
    assert shown(a, imp) == a and on_page(a, imp, {u[0]: "訳"}) == a[:1]
