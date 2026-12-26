"""権利落ち日カレンダーの日付・計算・表示の点検。"""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from scraper import dividend_page as page, dividends as dv

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("record,last,ex", [
    ("2025-12-31", "2025-12-26", "2025-12-29"),   # 大みそかは休みなので、12/30までに受け渡し
    ("2026-03-31", "2026-03-27", "2026-03-30"),
    ("2026-12-31", "2026-12-28", "2026-12-29"),
    ("2027-01-31", "2027-01-27", "2027-01-28"),   # 月末が日曜
    ("2027-02-28", "2027-02-24", "2027-02-25"),   # 2/23は祝日
    ("2027-03-31", "2027-03-29", "2027-03-30"),
])
def test_rights(record, last, ex):
    assert [x.isoformat() for x in dv.rights(date.fromisoformat(record))] == [last, ex]


def test_next_right_moves_on_after_last_day():
    assert dv.next_right(["6", "12"], date(2026, 12, 28))[0] == date(2026, 12, 31)
    assert dv.next_right(["6", "12"], date(2026, 12, 29))[0] == date(2027, 6, 30)


def test_streak():
    assert dv.streak([(2022, 10), (2023, 12), (2024, 14), (2025, 15)]) == (3, 3)
    assert dv.streak([(2021, 20), (2022, 10), (2023, 10), (2024, 12), (2025, 13)]) == (2, 3)   # 同じ額の年で増配は止まる
    assert dv.streak([(2024, 10), (2025, 9)]) == (0, 0)


def test_yearly_uses_fiscal_year_and_skips_running_year():
    div = {"2025-03-28": 10, "2025-09-29": 11, "2026-03-30": 12, "2026-09-29": 13}
    assert dv.yearly(div, 3, date(2026, 12, 26)) == [(2025, 10), (2026, 23)]


def test_around():
    days = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(40)]
    px = [(d, 100.0) for d in days]
    px[20] = (days[20], 97.0)   # 権利落ち日
    px[21] = (days[21], 98.0)
    e, = dv.around(px, {days[20]: 3.0})
    assert (e["day"], e["swing"], e["fill"]) == (-0.03, 0.03, 2)
    px = px[:21] + [(d, 98.0) for d in days[21:]]
    assert dv.around(px, {days[20]: 3.0})[0]["fill"] == "wait"   # まだ60営業日たっていない


def test_data_is_valid():
    conf = {c["id"]: c for c in json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))["companies"]}
    assert dv.check(dv.load(), conf) == []


def test_stale_amount_is_marked():
    c = {"id": "9999", "name": "テスト", "market": "JP", "industry": "bank"}
    x = {"when": ["3", "9"], "end": "3", "pay": {"2027-03": 50}, "year": 100, "fy": 2027, "source": "https://example.com", "checked": "2026-12-26"}
    done = {"company": "9999", "date": "2027-02-01", "status": "done", "jst": None}
    assert "確認中" not in page.Row(c, x, None, [], date(2027, 2, 2)).html()
    assert "決算後の額は確認中" in page.Row(c, x, None, [done], date(2027, 2, 2)).html()


def test_page_has_no_advice_words():
    text = (ROOT / "docs" / "dividend.html").read_text(encoding="utf-8")
    assert not [w for w in ("買い時", "おすすめ", "お得", "狙い目") if w in text]
