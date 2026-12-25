"""会社ページの「決算後の値動きのくせ」（scraper/habit.py）。"""
from scraper import habit


def r(change, eps="beat"):
    return {"change": change, "eps": eps}


def test_hidden_when_records_are_few():
    assert habit.section("A社", "分野", [r(0.1)] * 3, [[r(0.1)] * 8] * 10) == ""
    assert habit.section("A社", "分野", [], []) == ""
    # 予想だけあって値動きがまだない回は、回数に入れない
    assert habit.section("A社", "分野", [r(0.1)] * 3 + [{"eps": "beat"}], [[r(0.1)] * 8] * 10) == ""


def test_beat_and_miss_are_counted_separately():
    text, rows = habit.by_forecast([r(0.1), r(0.05), r(-0.03), r(-0.08, "miss"), r(0.2, None)])
    assert "1株利益が予想を上回ったのは3回で、そのあと株価が上がったのは2回、下がったのは1回です。" in text
    assert "直近4回の決算" in text and "下回ったのは1回で、そのあと株価が上がったのは0回、下がったのは1回です。" in text
    assert "+4.0%" in rows and "−8.0%" in rows and "1回だけ" in rows
    assert habit.by_forecast([r(0.1)] * 3 + [r(0.1, None)] * 5) == ("", "")   # 予想の分かる回が4回未満


def test_no_miss_is_said_and_has_no_bar():
    text, rows = habit.by_forecast([r(0.1)] * 4)
    assert "予想を下回った決算はありません" in text and "下回ったとき" not in rows


def test_compared_with_same_field():
    few = [r(0.5)] * 3   # 記録が少ない相手は比べない
    text, _ = habit.against_peers("A社", "分野", [r(0.1), r(-0.1)] * 2, [[r(0.04)] * 4] * 4 + [[r(-0.14)] * 4] + [few])
    assert "平均で10.0%" in text and "ほか5社の平均6.0%より大きめ" in text and "6社の中では2番目" in text
    assert habit.against_peers("A社", "分野", [r(0.1)] * 4, [[r(0.04)] * 4] * 4) == ("", "")


def test_name_is_escaped():
    assert "A&amp;B" in habit.section("A&B", "分野", [r(0.1)] * 4, [])
