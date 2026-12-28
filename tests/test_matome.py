"""当日の決算のまとめ（scraper/matome.py）のテスト。"""
import json
from datetime import date

from scraper import matome as m

COVER = """
              2027年２月期 第３四半期決算短信〔日本基準〕（連結）
                                                     2026年12月24日
（１）連結経営成績（累計）              （％表示は、対前年同四半期増減率）
                    営業収益          営業利益        経常利益      親会社株主に帰属する
                   百万円    ％     百万円    ％    百万円    ％    百万円    ％
2027年２月期第３四半期  346,286   3.1   6,857 △20.4   7,652 △19.9   4,319 △26.8
2026年２月期第３四半期  335,874   3.0   8,616   1.8   9,554   1.4   5,903 △10.7
３．連結業績予想
                    営業収益          営業利益        経常利益
        通期       473,000   3.7  10,500 △21.1  11,500 △21.3   9,800   4.1   198.16
（注）直近に公表されている業績予想からの修正の有無：有
"""
DAY = date(2026, 12, 24)


def test_parse():
    d = m.parse(COVER, DAY)
    assert d["period"] == "2027年2月期 第3四半期"
    assert d["metrics"] == [["営業収益", 346286, 3.1], ["営業利益", 6857, -20.4], ["経常利益", 7652, -19.9]]
    assert d["forecast"][1] == ["営業利益", 10500, -21.1] and d["revised"] is True
    assert m.parse(COVER.replace("修正の有無：有", "修正の有無：無"), DAY)["revised"] is False


def test_parse_reads_japanese_era_years():
    old = COVER.replace("2027年", "令和９年").replace("2026年", "令和８年")
    assert m.parse(old, DAY)["period"] == "2027年2月期 第3四半期"


def test_parse_refuses_doubtful_numbers():
    assert m.parse(COVER, date(2026, 12, 25)) is None   # 前の決算の短信
    assert m.parse(COVER.replace("6,857 △20.4", "6,857 △10.4"), DAY) is None   # 検算が合わない
    assert m.parse("なにもない", DAY) is None


def test_sentence():
    d = m.parse(COVER, DAY)
    assert m.sentence(d) == "増収減益。営業収益3,463億円（前年比+3.1%）、営業利益68.6億円（前年比−20.4%）。業績予想を修正。1年間の営業利益は105億円（前年比−21.1%）の予想。"
    assert "143億円から105億円に引き下げ（下方修正）" in m.sentence({**d, "forecast_before": 14300})
    assert m.headline({"metrics": [["売上高", 100, 5.0], ["営業利益", -20, None]]}) == "赤字"


def test_hand_written_parts_are_laid_over(tmp_path):
    (tmp_path / "auto.json").write_text(json.dumps({"items": {"1|2026-12-24": {**m.parse(COVER, DAY), "source": "https://a"}}}))
    (tmp_path / "2026-12-24.json").write_text(json.dumps({"items": {"1": {"comment": "ひとこと"}, "2": {"comment": "数字がないうちは出さない"}}}))
    items = m.load(tmp_path)
    assert list(items) == ["1|2026-12-24"] and items["1|2026-12-24"]["comment"] == "ひとこと"
    assert m.check(tmp_path, {"1", "2"}) == [] and m.check(tmp_path, {"1"})


def test_files_are_valid():
    ids = {c["id"] for c in m.todays(DAY)}
    assert {"8227", "8276"} <= ids
    assert m.main(["--check"]) == 0


def test_source_is_shown_with_the_summary():
    d = {**m.parse(COVER, DAY), "source": "https://example.com/tanshin.pdf"}
    assert 'href="https://example.com/tanshin.pdf"' in m.source_link(d) and "決算短信（PDF）" in m.source_link(d)
    html = m.section({"id": "1", "name": "会社"}, {"1|2026-12-24": d})
    assert "引用元：" in html and 'href="https://example.com/tanshin.pdf"' in html


def test_todo_is_capped_by_company(monkeypatch):
    t = {date(2027, 2, 12): {"numbers": ["1 甲 u", "2 乙 u", "3 丙 u"], "comment": [], "deep": ["1 甲 u"]},
         date(2027, 2, 11): {"numbers": ["4 丁 u"], "comment": [], "deep": []}}
    monkeypatch.setattr(m, "todo", lambda d: t[d])
    out = "\n".join(m.show_todo(date(2027, 2, 12), 2, back=1))
    assert out.count("1 甲") == 2 and "2 乙" in out and "3 丙" not in out and "4 丁" not in out
    assert "数字がない] 3社（うち今回は2社）" in out and "4 丁" in "\n".join(m.show_todo(date(2027, 2, 12), 4, back=1))


def test_collect_keeps_what_was_read(monkeypatch, tmp_path):
    monkeypatch.setattr(m, "SRC", tmp_path)
    monkeypatch.setattr(m, "AUTO", tmp_path / "auto.json")
    monkeypatch.setattr(m, "load", lambda: {})
    monkeypatch.setattr(m, "todays", lambda d: [{"id": "1", "name": "甲"}, {"id": "2", "name": "乙"}] if d == DAY else [])
    monkeypatch.setattr(m, "_read_one", _fake_read)
    m.collect(DAY, minutes=0.05)   # 乙は時間内に終わらない
    assert list(json.loads((tmp_path / "auto.json").read_text())["items"]) == ["1|2026-12-24"]


def _fake_read(c, day):
    import time
    if c["id"] == "2":
        time.sleep(30)
    return {"day": str(day)}, "", "https://a"
