"""サイトのデータの出どころに使わない場所（規約のため。2026-12-30 運営者の決定）。

- IRBANK（irbank.net）: 規約で再配布・自動での取得・承諾のない商業利用を断っている。どこにも使わない。
- 株探・みんかぶ（kabutan.jp・minkabu.jp）: 規約で複製・加工と第三者への提供、機械での取得を断っている。決算日・配当の額・解説の出典に使わない。
- 日本経済新聞・Nikkei Asia（nikkei.com）: 規約で無断の翻訳公開と、許可のない営利目的のリンクを断っている。ニュースの見出しは news_config.json で外す。

決算日と配当の額は、会社の発表（IRページ、短信）で確かめる。
"""
from __future__ import annotations

from urllib.parse import urlparse

EVERYWHERE = ("irbank.net",)
NUMBERS = (*EVERYWHERE, "kabutan.jp", "minkabu.jp")   # 決算日と配当の額


def on(url: str | None, hosts=NUMBERS) -> bool:
    """url が hosts のどれか（サブドメインも）にあるか。"""
    host = urlparse(url or "").hostname or ""
    return any(host == h or host.endswith("." + h) for h in hosts)
