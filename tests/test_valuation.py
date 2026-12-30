"""株価の目安の計算と見せ方。"""
import re
from datetime import date

from scraper import nedan, valuation as v

TODAY = date(2026, 12, 29)
ROW = ["0000", "見本", "JP", ["chip"], "1円", ["1円"] * 3, [0, 0, 0], 1, "low", 0, 0, 0, 0, 1, "streak roe", ""]
C = {"id": "0000", "name": "見本", "market": "JP", "category": "見本"}


def years(xs, kind="Duration"):
    return {k + kind: x for k, x in zip(v.YEARS, xs) if x is not None}


def doc(per=(8, 9, 10, 11, 12), eps=(100,) * 5, ni=None, rev=(1000,) * 5, half=(40, 60), **kw):
    """3月決算の会社。株数は10。half は（前の上半期, 今の上半期）の1株利益。"""
    y = {"end": "2026-03-31", "fy": "2026-03-31", "eps": years(eps), "per": years(per), "ni": years(ni or [e * 10 for e in eps]), "rev": years(rev), **kw}
    if not half:
        return {"year": y}
    h = {"Prior1YearDuration": eps[-1], "Prior1InterimDuration": half[0], "InterimDuration": half[1]}
    return {"year": y, "half": {"end": "2027-03-31", "fy": "2027-03-31", "eps": h, "ni": {k: x * 10 for k, x in h.items()},
                                "rev": {"Prior1YearDuration": rev[-1], "Prior1InterimDuration": 400, "InterimDuration": 500}, "op": {"Prior1InterimDuration": -5, "InterimDuration": 50}}}


def one(d, price=1000, splits=None, **kw):
    q = {"price": price, "day": "2026-12-28", "splits": splits or {}, **kw}
    return v.build({"0000": d}, {"0000": q}, [C], TODAY)["0000"]


def test_three_prices_are_last_year_eps_times_per():
    g = one(doc())
    assert g["eps"] == 120 and g["span"] == "half"   # 100 − 40 ＋ 60
    assert g["pers"] == [8.5, 10, 11.5] and g["prices"] == [1020, 1200, 1380] and g["zone"] == "under"


def test_year_is_used_before_the_half_report():
    g = one(doc(half=None))
    assert g["eps"] == 100 and g["span"] == "year" and "前の年度の1株利益" in nedan.basis_text(g)


def test_split_after_the_filing_is_put_into_todays_shares():
    g = one(doc(), 500, {"2026-12-01": 2.0})
    assert g["eps"] == 60 and g["prices"] == [510, 600, 690] and "分割" in nedan.reason(g)
    assert one(doc(), 1000, {"2026-10-01": 2.0})["eps"] == 120   # 半期報告書が出る前の分割は、書類の数字に入っている


def test_half_report_after_a_split_needs_no_fix():
    d = doc(eps=(1000,) * 5)   # 有価証券報告書は分割の前、半期報告書は10分割のあと
    d["half"]["eps"] = {"Prior1YearDuration": 100, "Prior1InterimDuration": 40, "InterimDuration": 60}
    d["half"]["ni"] = {k: x * 100 for k, x in d["half"]["eps"].items()}
    assert one(d)["eps"] == 120


def test_peers_are_used_when_own_per_is_too_wide():
    ids = ["0000", *(f"p{i}" for i in range(6))]
    docs = {i: doc() for i in ids} | {"0000": doc(per=(5, 6, 10, 40, 50))}
    q = {i: {"price": 1200, "day": "2026-12-28", "splits": {}} for i in ids}
    cs = [{**C, "id": i} for i in ids]
    g = v.build(docs, q, cs, TODAY)["0000"]
    assert g["peers"] == 6 and g["how"] == "wide" and "同じ分野" in nedan.section(C, g)
    assert v.build(docs, q, cs[:4], TODAY)["0000"].get("peers") is None


def test_sales_are_used_for_a_company_with_a_loss():
    g = one(doc(per=(10, 10, 10, 10, None), eps=(10, 10, 10, 10, -10), half=(-5, -5)), 100)
    assert g["sales"] == 110 and g["pers"] == [.9, 1, 1.1] and g["how"] == "loss" and "eps" in g
    html = nedan.section(C, g)
    assert "PSR" in html and "注意：赤字" in html


def test_psr_of_a_loss_year_comes_from_the_shareholder_return():
    d = doc(per=(None, None, None, 10, None), eps=(-10, -10, -10, 10, -10), tsr=years((.5, 1, 1, 1, 2), "Instant"))
    assert v.psrs(d) and sorted(round(x, 3) for x in v.psrs(d)) == [.5, 1, 1, 1, 2]


def test_reasons_for_not_calculating():
    assert one(doc(), 10000)["why"] == "far"
    assert v.build({}, {}, [C], TODAY)["0000"]["why"] == "none"
    assert one(doc(), 1000, odd=1)["why"] == "split"
    g = one(doc(), 10000)
    assert v.WHY["far"] in nedan.section(C, g)


def test_strange_price_move_stops_the_calculation():
    old = {"a": {"price": 1000, "day": "2026-12-25"}, "b": {"price": 1000, "day": "2026-12-25"}, "c": {"price": 5, "day": "2026-12-25"}}
    q = lambda p, s={}: {"price": p, "day": "2026-12-28", "splits": s}
    got = v.merge({"a": q(500), "b": q(500, {"2026-12-28": 2.0})}, old)
    assert got["a"]["odd"] == 1 and "odd" not in got["b"] and got["c"]["price"] == 5


def test_growing_company_gets_prices_with_a_warning():
    g = one(doc(per=(18, 19, 20, 21, 22), eps=(20, 20, 20, 50, 100)), 2000)
    assert g["surge"] == 6 and "注意：利益が急増" in nedan.section(C, g) and "注意：利益が急増" in nedan.flash_block(C, g)
    g = one(doc(eps=(100, 100, 100, 100, -5), half=(-60, 50)), 1000)
    assert g["back"] == 1 and "赤字から黒字に" in nedan.care(g)
    assert nedan.care(one(doc())) == ""


def test_business_shows_the_half_year():
    g = one(doc())
    html = nedan.business(g)
    assert "2026年4〜9月の実績" in html and "+25%" in html and "黒字になった" in html
    assert nedan.quarter({"end": "2026-03-31", "span": "year"}) == "2025年4月〜2026年3月"
    assert nedan.quarter({"end": "2027-02-28", "span": "half"}) == "2026年9月〜2027年2月"
    assert v.half_end("2027-03-31") == date(2026, 9, 30) and v.half_end("2026-12-31") == date(2026, 6, 30) and v.half_end("2027-02-28") == date(2026, 8, 31)


def test_section_shows_the_formula_and_does_not_recommend():
    g = one(doc())
    html = nedan.section(C, g) + nedan.flash_block(C, g) + nedan.page([ROW], 2, "2026-12-28")
    assert "120円</b> × ふだんのPER <b>10.0倍" in html
    assert "約束するものでも" in html and "EDINET" in html and "加工して作成" in html
    assert not re.search(r"割安|割高|お買い得|買い時|売り時|買い推奨|おすすめ", html)
    assert not re.search(r"アナリスト(?!の予想は使)", html)


def test_traits_for_searching():
    g = one(doc(eps=(100, 110, 120, 130, 140), bps=years((900,) * 5, "Instant")), 1000)
    assert g["streak"] == 4 and g["roe"] == round(140 / 900, 3)
    assert set(nedan.tags(g, 5, True)) == {"rev", "ni", "streak", "roe", "div", "gift"}


def test_page_tells_the_result_of_checking():
    html = nedan.page([ROW], 2, "2026-12-28")
    assert nedan.TESTED in html and "株価の予想ではありません" in html and ">1社</span>" in html


def test_bar_shows_today_and_no_price_history():
    html = nedan.card(one(doc()))
    assert all(f'class="nd-t{k}"' in html for k in "abc") and "いま 1,000円" in html and "<svg" not in html
    assert not (nedan.p.ROOT / "docs" / "data" / "valuation_px.json").exists()


def test_the_end_of_the_period_can_be_written_two_ways():
    d = doc()
    d["half"]["end"] = "2026-09-30"   # 書類の一覧の期間が、年度の終わりでなく半期の終わりの会社がある
    assert one(d, 1000, {"2026-09-28": 5.0})["eps"] == 120


def test_wrong_eps_in_a_filing_is_replaced_by_net_income_and_shares():
    d = doc(eps=(100, 100, 100, 100, 1000), ni=(1000,) * 5)
    d["half"]["ni"]["Prior1YearDuration"] = 1000
    assert one(d)["eps"] == 120


def test_a_loss_company_whose_last_half_was_a_profit():
    g = one(doc(per=(10, 10, 10, 10, None), eps=(10, 10, 10, 10, -10), half=(2, 5)), 100)
    assert g["how"] == "loss" and "いちばん新しい半期は黒字" in nedan.care(g)
