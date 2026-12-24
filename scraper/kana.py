"""社名の読み（カタカナ）。検索の50音順と、ひらがなでの検索に使う。

漢字や、つづり通りに読まない英字の社名は name_kana.json に読みを書く。
カタカナ・ひらがなの社名と、1文字ずつ読む英字（AMD など）は、ここで読みにするので書かなくてよい。
「日本」はニホンとニッポンが混ざると並びも検索も分かれるので、どの会社もニホンにそろえる。
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "name_kana.json"
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ&", (
    "エー ビー シー ディー イー エフ ジー エイチ アイ ジェイ ケー エル エム エヌ オー ピー キュー アール エス ティー ユー ブイ ダブリュー "
    "エックス ワイ ゼット アンド").split()))


def spell(name: str) -> str:
    """かなと英字の社名をカタカナの読みにする。かっこの中は読まない。漢字はそのまま残る。"""
    s = unicodedata.normalize("NFKC", re.sub(r"（.*?）", "", name))
    s = re.sub(r"HD$", "ホールディングス", s)
    s = "".join(chr(ord(ch) + 0x60) if "ぁ" <= ch <= "ゖ" else LETTERS.get(ch.upper(), ch) for ch in s)
    return re.sub(r"[\s・.\-]", "", s)


def readings() -> dict[str, str]:
    return json.loads(FILE.read_text(encoding="utf-8"))


def reading(company: dict, table: dict[str, str]) -> str:
    return table.get(company["id"]) or spell(company["name"])
