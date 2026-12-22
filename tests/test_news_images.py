"""見出しに添えるイメージ画像（scraper/news_images.py）のテスト。"""
from scraper import news_images as ni


def used():
    return {n for _, names in ni.RULES for n in names} | {n for v in ni.TOPICS.values() for n in v} | set(ni.CHIP.split())


def test_every_image_has_a_file_and_a_free_license():
    credits = ni.credits()
    assert used() <= set(credits)
    assert {p.stem for p in ni.DIR.glob("*.webp")} == set(credits)
    for c in credits.values():
        assert c["license"] in ("CC0", "Public domain")
        assert c["source"].startswith("https://commons.wikimedia.org/wiki/File:")


def test_words_choose_the_image():
    def first(t, topic="製品・企業"):
        return ni.candidates(t, topic)[0]
    assert first("米上院、半導体輸出規制法案を可決") == "capitol"
    assert first("東証大引け 日経平均は反落") == "tokyo1"
    assert first("サムスン、DRAMの首位奪還へ") == "ram1"
    assert first("Dramatic window for neutral chips") == "die1"   # DRAM・Dow・EU は単語のときだけ
    assert ni.candidates("ことばに当たらない見出し", "メモリ") == ni.TOPICS["メモリ"]


def test_assign_is_stable_and_avoids_repeats():
    items = [{"url": f"https://example.com/{n}", "title": "米上院が法案を可決", "topic": "規制・政策", "seen": f"2026-12-22T0{n}:00:00Z"} for n in range(5)]
    a = ni.assign(items, {})
    assert len(set(a.values())) == 5
    b = ni.assign(items + [{**items[0], "url": "https://example.com/new", "seen": "2026-12-22T09:00:00Z"}], {})
    assert all(b[u] == n for u, n in a.items())
