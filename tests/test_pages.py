"""会社ごとのページ（scraper/pages.py）のテスト。ネットワークは使わない。"""
from datetime import date

from scraper import pages
from scraper.pages import build

TODAY = date(2026, 11, 24)
DATA = {
    "generated_at": "2026-11-24T12:20:00Z",
    "categories": ["製造装置", "AI半導体"],
    "companies": [
        {"id": "6857", "name": "アドバンテスト", "name_en": "Advantest", "market": "JP", "role": "related",
         "category": "製造装置", "tz": "Asia/Tokyo", "ir_url": "https://example.com/ir"},
        {"id": "NVDA", "name": "エヌビディア", "name_en": "NVIDIA", "market": "US", "role": "leader",
         "category": "AI半導体", "tz": "America/Los_Angeles", "ir_url": "https://example.com/nv"},
        {"id": "7735", "name": "SCREEN", "name_en": "SCREEN", "market": "JP", "role": "related",
         "category": "製造装置", "tz": "Asia/Tokyo", "ir_url": "https://example.com/sc"},
    ],
    "events": [
        {"company": "6857", "date": "2026-10-28", "time": "15:30", "jst": "2026-10-28T15:30",
         "label": "2026年度第2四半期", "status": "done", "source": "https://example.com/ir/cal"},
        {"company": "6857", "date": "2027-01-27", "time": None, "jst": None, "label": None,
         "status": "estimated", "basis": "前年同期（2026-01-28）と同じ時期と推定", "source": "https://example.com/ir"},
        {"company": "NVDA", "date": "2027-02-24", "time": "14:00", "jst": "2027-02-25T07:00",
         "label": "Q4 FY2027", "status": "confirmed", "source": "https://example.com/pr"},
        {"company": "7735", "date": "2027-01-26", "time": None, "jst": None, "label": None,
         "status": "confirmed", "approx": "1月下旬", "source": "https://example.com/sc/cal"},
    ],
}


def test_build_writes_company_pages_index_and_sitemap(tmp_path):
    out = tmp_path / "c"
    build(DATA, TODAY, out=out, docs=tmp_path)
    adv = (out / "6857.html").read_text(encoding="utf-8")
    assert "<title>アドバンテスト（6857）の決算発表日はいつ？次回は2027年1月27日（予想）" in adv
    assert "推定の根拠：前年同期" in adv
    assert "2026年10月28日（水）" in adv            # 過去の決算
    assert 'href="7735.html"' in adv and "1月下旬" in adv   # 同じ分野の会社へのリンク
    nv = (out / "NVDA.html").read_text(encoding="utf-8")
    assert '<p class="next-date">2027年2月25日（木）</p>' in nv and "7:00（日本時間）" in nv
    assert "現地 2月24日 14:00" in nv
    assert "（確定・日本時間）" in nv and "米国株 決算スケジュール" in nv and "NVIDIA・NVDA" in nv
    sc = (out / "7735.html").read_text(encoding="utf-8")
    assert "次回は1月下旬（時期のみ発表）" in sc
    index = (out / "index.html").read_text(encoding="utf-8")
    assert index.count('.html">') >= 3
    sm = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert "c/NVDA.html" in sm and "<lastmod>2026-11-24</lastmod>" in sm


def test_company_without_dates_is_kept_out_of_search(tmp_path):
    """次の決算日も過去の決算もない会社は、検索と広告の対象から外す。日付が入れば戻る。"""
    new = {**DATA["companies"][0], "id": "9999", "name": "日付なし"}
    keep = {**new, "id": "676A"}
    build({**DATA, "companies": DATA["companies"] + [new, keep]}, TODAY, out=tmp_path / "c", docs=tmp_path)
    page = lambda i: (tmp_path / "c" / f"{i}.html").read_text(encoding="utf-8")
    sm = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert 'content="noindex"' in page("9999") and "adsbygoogle" not in page("9999") and "c/9999.html" not in sm
    for i in ("6857", "676A"):
        assert "noindex" not in page(i) and "adsbygoogle" in page(i) and f"c/{i}.html" in sm
    dated = {**DATA["events"][1], "company": "9999"}
    build({**DATA, "companies": DATA["companies"] + [new], "events": DATA["events"] + [dated]}, TODAY, out=tmp_path / "c", docs=tmp_path)
    assert "noindex" not in page("9999") and "c/9999.html" in (tmp_path / "sitemap.xml").read_text(encoding="utf-8")


def test_removed_company_page_is_deleted(tmp_path):
    out = tmp_path / "c"
    out.mkdir()
    (out / "OLD.html").write_text("old", encoding="utf-8")
    build(DATA, TODAY, out=out, docs=tmp_path)
    assert not (out / "OLD.html").exists()


def test_page_text_is_escaped(tmp_path):
    data = {**DATA, "companies": [{**DATA["companies"][0], "name": "A<b>&C"}] + DATA["companies"][1:]}
    build(data, TODAY, out=tmp_path / "c", docs=tmp_path)
    assert "A&lt;b&gt;&amp;C" in (tmp_path / "c" / "6857.html").read_text(encoding="utf-8")


def test_menu_links_leave_the_current_page():
    """トップ直下のページ（news.html など）のメニューから、カレンダーの各表示へ移れること。"""
    from scraper.pages import page_shell
    for depth in ("", "../"):
        h = page_shell("題", "説明", "https://example.com/", "", depth=depth)
        for view in ("month", "map"):
            assert f'href="{depth or "./"}#{view}"' in h
        assert 'href="#' not in h and 'href=""' not in h


def test_menu_marks_the_current_page():
    """カレンダー以外のページでも、メニューに今いるページの印が1つだけ付くこと。"""
    import re
    from scraper.pages import SITE, page_shell
    for path, name in {"analysis.html": "決算の解説", "news.html": "ニュース", "week.html": "決算",
                       "ranking.html": "株価の反応", "c/": "銘柄一覧", "c/NVDA.html": "銘柄一覧",
                       "kessan/today.html": "今日・明日の決算", "kessan/tomorrow.html": "今日・明日の決算", "kessan/": "決算"}.items():
        h = page_shell("題", "説明", SITE + path, "", depth="../" if path.startswith("c/") else "")
        head = h[h.index('<nav class="tabs"'):h.index('<nav class="industries"')]   # メニューと、2つのカレンダーの切り替え
        assert re.findall(r'<a [^>]*aria-current="\w+">(?:<img [^>]*><b>)?([^<]+)<', head) == [name]


def test_share_images(tmp_path):
    """会社ごとに共有用の画像を作り、中身が変わらなければ書き直さない。"""
    import re

    from PIL import Image

    from scraper.pages import company_card, next_event, week_card
    out = tmp_path / "c"
    (out / "og").mkdir(parents=True)
    (out / "og" / "GONE.png").write_bytes(b"x")
    build(DATA, TODAY, out=out, docs=tmp_path)
    page = (out / "NVDA.html").read_text(encoding="utf-8")
    assert re.search(r'og:image" content="https://[^"]+/c/og/NVDA\.png\?v=[0-9a-f]{10}"', page)
    assert Image.open(out / "og" / "NVDA.png").size == (1200, 630)
    assert not (out / "og" / "GONE.png").exists()
    before = (out / "og" / "NVDA.png").stat().st_mtime_ns
    build(DATA, TODAY, out=out, docs=tmp_path)
    assert (out / "og" / "NVDA.png").stat().st_mtime_ns == before

    def card(cid):
        c = next(c for c in DATA["companies"] if c["id"] == cid)
        return company_card(c, next_event([e for e in DATA["events"] if e["company"] == cid], TODAY))
    assert card("NVDA")["lines"] == ["2027年2月25日（木）", "日本時間 7:00"] and card("NVDA")["badge"] == "確定"
    assert card("6857")["lines"] == ["2027年1月27日（水）"] and card("6857")["badge"] == "予想"
    assert card("7735")["lines"] == ["2027年1月下旬"] and card("7735")["badge"] == "時期のみ"
    assert week_card(DATA, TODAY)["lines"] == ["発表の予定はありません"]
    assert week_card(DATA, date(2026, 10, 28))["lines"] == ["1社が発表", "アドバンテスト"]


def test_site_address_is_the_same_everywhere():
    """サイトのURLは pages.py の SITE が元。手で書いているファイルとずれていないか。"""
    from scraper.pages import DOCS, SITE
    assert f'<link rel="canonical" href="{SITE}">' in (DOCS / "index.html").read_text(encoding="utf-8")
    assert f"Sitemap: {SITE}sitemap.xml" in (DOCS / "robots.txt").read_text(encoding="utf-8")
    assert (DOCS / "CNAME").read_text(encoding="utf-8").strip() == SITE.split("/")[2]


def test_index_has_the_parts_app_js_uses():
    """app.js が名前で探す部品が index.html にあり、読み込むファイルの版が pages.py とそろっていること。"""
    import re

    from scraper.pages import ASSET_V, DOCS
    index, app = ((DOCS / f).read_text(encoding="utf-8") for f in ("index.html", "app.js"))
    made = {"month-milestones", "stage-guide", "ms-title", "detail-title", "cal-open", "ipo-line"}   # app.js が自分で作るもの
    for name in set(re.findall(r'\$\("([a-z-]+)"\)', app)) - made:
        assert f'id="{name}"' in index, name
    assert set(re.findall(r"\.(?:js|css)\?v=(\w+)\"", index)) == {ASSET_V}


def test_arrows_are_only_for_price_moves():
    """▲▼は値動きだけに使う。決算の良し悪しは文字で書く。"""
    from scraper.pages import DOCS, VERDICT
    assert not any(m in label for label, _ in VERDICT.values() for m in "▲▼")
    for f in ("app.js", "my.js"):
        assert not set("▲▼") & set((DOCS / f).read_text(encoding="utf-8")), f


def test_famous_companies_are_written_for_the_calendar(tmp_path):
    import json

    from scraper.kessan import FAMOUS
    build(DATA, TODAY, out=tmp_path / "c", docs=tmp_path)
    assert json.loads((tmp_path / "data" / "famous.json").read_text(encoding="utf-8")) == FAMOUS


def test_adsense_code_is_on_every_page_but_my():
    """AdSense のコードが全ページに1つずつ入り、ads.txt のIDと同じこと。my.html には入れない（会社のコードを外に送らない）。"""
    from pathlib import Path
    from scraper.pages import ADSENSE, SITE, page_shell
    docs = Path(__file__).parent.parent / "docs"
    assert page_shell("題", "説明", SITE + "c/NVDA.html", "").count(ADSENSE) == 1
    assert "adsbygoogle" not in page_shell("題", "説明", SITE + "my.html", "", depth="")
    assert (docs / "index.html").read_text(encoding="utf-8").count(ADSENSE) == 1
    publisher = (docs / "ads.txt").read_text(encoding="utf-8").split(",")[1].strip()
    assert f"client=ca-{publisher}\"" in ADSENSE


def test_report_link_opens_the_form_with_the_company_filled_in():
    import html
    import re
    from urllib.parse import parse_qs, urlsplit

    c = {"id": "285A", "name": "A&B", "market": "JP"}
    link = lambda nxt: pages.report_link(c, nxt)
    url = html.unescape(re.search(r'href="([^"]+)"', link(None)).group(1))
    assert parse_qs(urlsplit(url).query)["entry.1873405061"] == ["A&B（285A）"]
    assert "正しい日付を知らせる" in link(None) and "正しい日付を知らせる" in link({"status": "estimated"})
    assert "正しい日付を知らせる" in link({"status": "confirmed", "approx": "2月中旬"})
    assert "日付の間違いを知らせる" in link({"status": "confirmed"})
    js = (pages.ROOT / "docs" / "app.js").read_text(encoding="utf-8")
    assert pages.REPORT_ASK in link(None) and pages.REPORT_ASK not in link({"status": "confirmed"}) and pages.REPORT_ASK in js
    assert f'REPORT_FORM = "{pages.REPORT_FORM}"' in js   # 画面とページで同じフォームを開く

