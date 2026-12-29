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
    assert dv.check(dv.load(), conf) + dv.check_yutai(dv.load(dv.YUTAI), conf) == []


def test_stale_amount_is_marked():
    c = {"id": "9999", "name": "テスト", "market": "JP", "industry": "bank"}
    x = {"when": ["3", "9"], "end": "3", "pay": {"2027-03": 50}, "year": 100, "fy": 2027, "source": "https://example.com", "checked": "2026-12-26"}
    done = {"company": "9999", "date": "2027-02-01", "status": "done", "jst": None}
    assert "決算後の額は確認中" not in page.Row(c, x, None, [], date(2027, 2, 2)).html(False)
    assert "決算後の額は確認中" in page.Row(c, x, None, [done], date(2027, 2, 2)).html(False)


TANSHIN = """2027年3月期 第2四半期決算短信 2026年11月5日
2.配当の状況
        第1四半期末 第2四半期末 第3四半期末 期末 合計
 2026年3月期  - 35.00 - 45.00 80.00
 2027年3月期  - 42.00
 2027年3月期(予想) {plan}
3.2027年3月期の連結業績予想
"""


def test_reads_dividend_from_tanshin():
    from scraper.dividends_auto import parse
    got = parse(TANSHIN.format(plan="- 46.00 88.00"))
    assert got == {"day": "2026-11-05", "end": 3, "fy": 2027, "mid": 42.0, "last": 46.0, "total": 88.0, "before": 80.0}
    assert parse(TANSHIN.format(plan="- 15.00 -")) is None                 # 分割で合計が書かれていない
    assert parse(TANSHIN.format(plan="- 40.00~46.00 82.00~88.00")) is None   # 幅のある予想


def test_auto_amount_is_used_only_when_past_matches():
    s = {"years": [(2025, 70.0), (2026, 80.0)], "when": ["3", "9"], "end": 3, "year": 87.0, "price": 3000, "price_day": "2026-12-25", "paid": 42.0}
    a = {"day": "2026-11-05", "end": 3, "fy": 2027, "mid": 42.0, "last": 46.0, "total": 88.0, "before": 80.0, "source": "https://example.com"}
    assert dv.merge({}, {"9999": a}, {"9999": s})["9999"]["pay"] == {"2027-03": 46.0, "2026-09": 42.0}
    assert dv.merge({}, {"9999": {**a, "before": 160.0}}, {"9999": s})["9999"]["year"] == 88.0   # 分割があっても、中間配当が合えば使う
    assert dv.merge({}, {"9999": {**a, "before": 160.0, "mid": 21.0}}, {"9999": s})["9999"]["year"] is None
    assert dv.merge({}, {"9999": {**a, "day": "2025-11-05"}}, {"9999": s})["9999"]["year"] is None   # 古い短信
    assert dv.merge({}, {}, {"9999": s}, ["9999"])["9999"]["hold"]
    hand = {"9999": {"when": ["3", "9"], "end": "3", "fy": 2027, "pay": {}, "year": 90, "source": "https://example.com", "checked": "2026-12-01"}}
    assert dv.merge(hand, {"9999": a}, {"9999": s})["9999"]["year"] == 90   # 新しいほう


def test_fix_split_and_latest_year():
    assert dv.fix_split({"2025-11-27": 20.0, "2026-11-27": 110.0}, {"2026-11-27": 5.0})["2026-11-27"] == 22.0
    assert dv.fix_split({"2025-09-29": 20.0, "2026-09-29": 24.0}, {"2026-09-29": 5.0})["2026-09-29"] == 24.0
    assert sum(dv.latest_year({"2025-06-27": 40, "2025-12-29": 40, "2026-06-29": 41}).values()) == 81


def test_guess_when():
    assert dv.guess_when({"2025-09-29": 1, "2026-03-30": 1, "2026-09-29": 1}) == ["3", "9"]
    assert dv.guess_when({"2026-02-18": 1, "2026-08-19": 1}) == ["2-20", "8-20"]


def test_page_has_no_advice_words():
    text = (ROOT / "docs" / "dividend.html").read_text(encoding="utf-8")
    assert not [w for w in ("買い時", "おすすめ", "お得", "狙い目") if w in text]


def test_due_lists():
    d = date(2026, 12, 26)
    assert dv.warn_due("1", {}, {}, d) and not dv.warn_due("1", {}, {"1": "2026-12-01"}, d) and dv.warn_due("1", {"1": {"checked": "2026-10-01"}}, {}, d)
    items = {"1": {"when": ["3"]}, "2": {"when": ["9"]}}
    old = {"1": {"checked": "2026-06-01"}, "2": {"checked": "2026-06-01"}}
    assert [c for _, c in dv.gifts_due(old, items, d)] == ["1"]
    assert not dv.gifts_due({"1": {"checked": "2026-12-26"}}, items, d)


def test_high_yield_needs_company_forecast():
    s = {"years": [(2024, 28.0), (2025, 28.0), (2026, 50.0)], "when": ["3", "9"], "end": 3, "year": 53.0, "price": 690.0, "price_day": "2026-12-25"}
    assert dv.merge({}, {}, {"9999": s})["9999"]["hold"]
    assert "hold" not in dv.merge({}, {}, {"9999": s}, (), ["9999"])["9999"]
    assert "hold" not in dv.merge({}, {}, {"9999": {**s, "price": 2000.0}})["9999"]
    assert dv.reason(s, 53.0) == "年間の配当が3年前の1.9倍に増えています"


def test_company_page_answers_when_gift_and_dividend_days_differ():
    from scraper import dividend_company as dc
    c = {"id": "9999", "name": "テスト", "market": "JP", "industry": "bank"}
    x = {"when": ["3", "9"], "end": "3", "pay": {}, "year": 100, "fy": 2027, "source": "https://example.com", "checked": "2026-12-26"}
    g = {"text": "クオカード 1,000円分", "shares": 200, "value": 1000, "when": ["12"], "head": ["内容"], "rows": [[200, "1,000円分"]], "source": "https://example.com", "checked": "2026-12-26"}
    r = page.Row(c, x, {"price": 1000.0, "price_day": "2026-12-25"}, [], date(2027, 1, 5), g)
    days = dc.upcoming(r, date(2027, 1, 5))
    assert [d["what"] for d in days] == [["配当"], ["配当"], ["優待"]]
    text = dc.answer_text(r, days)
    assert "次の権利落ち日は2027年3月30日（火）" in text and "株主優待の次の権利付き最終日は2027年12月28日" in text
    h = dc.page(r, [], None, date(2027, 1, 5))
    assert "200株以上" in h and "約200,000円" in h and "None" not in h
    title, _ = dc.head_text(r, days)
    assert title.startswith("テストの権利落ち日はいつ？株主優待の内容と利回り")


def test_every_known_gift_has_its_own_page():
    """優待を載せた会社は、カレンダーに出ていれば必ず会社ごとのページがあり、サイトマップにも入る。"""
    sm = (ROOT / "docs" / "sitemap.xml").read_text(encoding="utf-8")
    cal = (ROOT / "docs" / "dividend.html").read_text(encoding="utf-8")
    for cid in dv.load(dv.YUTAI):
        if f'data-id="{cid}"' in cal:
            assert f"/dividend/{cid}.html</loc>" in sm and f'href="dividend/{cid}.html"' in cal, cid


def test_fiscal_month_comes_from_the_list_before_the_guess():
    from scraper import dividends as V
    from datetime import date, timedelta
    ends = V.fiscal_ends()
    assert ends["3028"] == 6 and ends["9166"] == 1 and ends["7203"] == 3   # アルペン（6月決算）は、配当が6月と12月でも12月決算ではない
    px = [((date(2026, 12, 28) - timedelta(days=k)).isoformat(), 100.0) for k in range(420, -1, -1)]
    div = {"2026-06-29": 25.0, "2025-12-29": 25.0}
    assert V.company_stats("3028", px, div, {}, {}, date(2026, 12, 28))["end"] == 6


def test_wide_keeps_only_dividend_plan_lines():
    from scraper import dividends_wide as w
    t = w._Text()
    t.feed("<p>会社の紹介</p><h2>配当の推移</h2><table><tr><td>2026年3月期</td><td>30円</td></tr>"
           "<tr><td>2027年3月期（予想）</td><td>20円</td><td>40円</td></tr></table><script>予想1</script>")
    t.flush()
    assert "2027年3月期(予想) | 20円 | 40円" in w.around(t.lines)
    assert "予想1" not in w.around(t.lines)
    assert w.around(["売上高の予想", "100"]) == ""
