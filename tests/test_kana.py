import json
import re
from pathlib import Path

from scraper.kana import reading, readings, spell
from scraper.pages import INDUSTRY_NAV, search_file

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))


def test_every_company_has_a_katakana_reading():
    """読みのない社名があると50音順に並ばない。漢字などの社名は name_kana.json に読みを足す。"""
    table = readings()
    bad = [f'{c["id"]} {c["name"]}' for c in CFG["companies"] if not re.fullmatch(r"[ァ-ヶー]+", reading(c, table))]
    assert not bad, bad
    # 小文字のまじる英字（Kudan など）は1文字ずつ読まないので、書いていなければ気づけるようにする
    word = [c["name"] for c in CFG["companies"] if c["id"] not in table and re.search(r"[a-z]", re.sub(r"（.*?）", "", c["name"]))]
    assert not word, word
    assert set(table) <= {c["id"] for c in CFG["companies"]}


def test_spell():
    assert spell("AMD") == "エーエムディー" and spell("GM（ゼネラル・モーターズ）") == "ジーエム"
    assert spell("セガサミーHD") == "セガサミーホールディングス" and spell("きんでん") == "キンデン"


def test_search_file_lists_every_company_in_all_its_industries(tmp_path):
    search_file(CFG, tmp_path)
    d = json.loads((tmp_path / "data" / "search.json").read_text(encoding="utf-8"))
    assert [i["id"] for i in d["industries"]] == list(INDUSTRY_NAV) and len(d["companies"]) == len(CFG["companies"])
    nvda = next(c for c in d["companies"] if c[0] == "NVDA")
    assert {d["industries"][i]["id"] for i in nvda[4]} == {"chip", "car", "robot"}
