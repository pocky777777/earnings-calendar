"""サイトの文言の決まり（2026-12-23）: 文章や訳を何が書いたかは、ページに書かない。"""
import re

from scraper.pages import DOCS

WRITTEN_BY = re.compile(r"AI（Claude）|Claude[ ]?(?:が|の定期)|(?<![A-Za-z])AI(?:が|で)(?:書|作成|生成|要約|翻訳|訳)|AIによる(?:要約|まとめ|翻訳|訳)")


def test_pages_do_not_say_who_wrote_the_text():
    pages = [p for p in DOCS.rglob("*") if p.suffix in (".html", ".js") and p.is_file()]
    assert pages
    bad = [str(p.relative_to(DOCS)) for p in pages if WRITTEN_BY.search(p.read_text(encoding="utf-8"))]
    # ニュースの見出しにたまたま同じ言葉があるページは、注意書き（class="note"）だけを見る
    real = [b for b in bad if any(WRITTEN_BY.search(n) for n in re.findall(r'<p class="note.*?</p>', (DOCS / b).read_text(encoding="utf-8"), re.S))]
    assert real == []


def test_generators_do_not_bring_it_back():
    src = (DOCS.parent / "scraper" / "news.py").read_text(encoding="utf-8")
    assert not WRITTEN_BY.search(src)
