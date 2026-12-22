"""決算の解説の取り込み（scraper/analysis.py）と表示（scraper/pages.py）のテスト。"""
import pytest

from scraper.analysis import convert
from scraper.pages import build
from tests.test_pages import DATA, TODAY

COMPANIES = [{"id": "MSFT", "name": "マイクロソフト"}, {"id": "META", "name": "メタ"}, {"id": "TSM", "name": "TSMC"},
             {"id": "AMAT", "name": "アプライド・マテリアルズ"}, {"id": "NVDA", "name": "エヌビディア"}, {"id": "6857", "name": "アドバンテスト"}]
SRC = """
const TODAY="2026-11-23";
const E=[
 // コメント
 {id:"msmt",d:"2026-10-29",mkt:"us",name:"マイクロソフト・Meta（7〜9月）",cat:"cloud",st:"est",when:"米国",watch:["投資"],jp:[["アドバンテスト・メイコー","検査"]]},
 {id:"amat",d:"2026-11-13",mkt:"us",name:"アプライド・マテリアルズ（8〜10月）",cat:"equip",st:"est",when:"米国",watch:["装置"],jp:[]},
 {id:"tsmc10",d:"2026-11-10",mkt:"tw",name:"TSMC 10月の売上",cat:"equip",st:"est",when:"台湾",watch:["売上"],jp:[]},
 {id:"nvda",d:"2026-11-18",mkt:"us",name:"エヌビディア（8〜10月）",cat:"gpu",st:"done",when:"米国",res:"売上 <1,158>億ドル",watch:["見通し"],jp:[["アドバンテスト","GPUの検査"]]}
];
const V={
 nvda:{v:["good","好決算","予想超え"],r:["mixed","まちまち","小さい"]}
};
const SRC=[
 ["出典A","https://example.com/a"],
 ["出典B","javascript:alert(1)"]
];
"""


def test_convert_links_companies_and_verdicts():
    data = convert(SRC, COMPANIES)
    by = {i["id"]: i for i in data["items"]}
    assert data["updated"] == "2026-11-23"
    assert by["msmt"]["companies"] == ["MSFT", "META"]
    assert by["amat"]["companies"] == ["AMAT"]          # 名前の中の「・」では分けない
    assert by["tsmc10"]["kind"] == "other"               # 月の売上は決算として扱わない
    assert by["nvda"]["verdict"] == {"grade": "good", "label": "好決算", "text": "予想超え"}
    assert by["msmt"]["impact"][0]["names"] == [{"name": "アドバンテスト", "id": "6857"}, {"name": "メイコー", "id": None}]
    assert [s["name"] for s in data["sources"]] == ["出典A"]   # https 以外のリンクは載せない


def test_convert_rejects_unexpected_source():
    with pytest.raises(ValueError):
        convert("<html></html>", COMPANIES)


def test_analysis_is_shown_inside_the_site(tmp_path):
    build(DATA, TODAY, out=tmp_path / "c", docs=tmp_path, analysis=convert(SRC, COMPANIES))
    page = (tmp_path / "analysis.html").read_text(encoding="utf-8")
    assert 'id="nvda"' in page and 'href="c/6857.html"' in page and "&lt;1,158&gt;" in page
    nv = (tmp_path / "c" / "NVDA.html").read_text(encoding="utf-8")
    assert "前回の決算の解説" in nv and "analysis.html#nvda" in nv and "claude.ai" not in nv
    assert "前回の決算の解説" not in (tmp_path / "c" / "6857.html").read_text(encoding="utf-8")
    assert "analysis.html" in (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
