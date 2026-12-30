"""株価の目安の計算と見せ方。"""
import re
from datetime import date, timedelta

from scraper import nedan, valuation as v

TODAY = date(2026, 12, 29)
ROW = ["0000", "見本", "JP", ["chip"], "1円", [], [], 1, "low", 0, 0, 0, 1, 1, "streak roe", ""]


def raw(eps=(100, 100, 100, 100), est=(100, 100), per=(8, 10, 12), **kw):
    """3月決算の会社。PER が3つの値を同じ数ずつ行き来する。"""
    weeks = [TODAY - timedelta(days=1 + 7 * i) for i in range(260)][::-1]
    r = {"symbol": "0000.T", "info": {"currency": "JPY", "financialCurrency": "JPY", "trailingEps": eps[-1]},
         "px": [[d.isoformat(), 100.0 * per[i % len(per)]] for i, d in enumerate(weeks)], "splits": {},
         "year": {f"{2023 + i}-03-31": {"eps": e} for i, e in enumerate(eps)}, "quarter": {}, "rev": {},
         "eps": {"0y": {"avg": est[0], "yearAgoEps": eps[-1], "numberOfAnalysts": 5}, "+1y": {"avg": est[1]}} if est else {}}
    return {**r, **kw}


def test_three_prices_are_eps_times_per():
    g = v.price_guide(raw(), TODAY)
    assert (g["basis"], g["eps"], g["pers"], g["n"]) == ("ahead", 100, [8, 10, 12], 5)
    assert g["prices"] == [800, 1000, 1200]


def test_next_year_estimate_is_mixed_by_days_left():
    g = v.price_guide(raw(est=(100, 200)), TODAY)
    left = (date(2027, 3, 31) - TODAY).days / 365
    assert abs(g["eps"] - (100 * left + 200 * (1 - left))) < 0.001


def test_actual_results_are_used_without_estimates():
    g = v.price_guide(raw(est=None), TODAY)
    assert g["basis"] == "past" and g["prices"] == [800, 1000, 1200]
    assert "実績" in nedan.basis_text(g)


def test_reasons_for_not_calculating():
    why = lambda **kw: v.price_guide(raw(**kw), TODAY).get("why")
    assert why(est=(-10, -5)) == "loss"
    assert why(eps=(-5, -5, -5, 100)) == "short"
    assert why(per=(5, 10, 40)) == "wide"
    assert why(est=(10, 10)) == "jump"
    assert why(px=[["2026-12-21", 1000.0], ["2026-12-28", 1000.0]]) == "new"
    assert why(px=[["2026-10-01", 1000.0]]) == "none"
    r = raw(symbol="X")
    r["eps"]["0y"]["yearAgoEps"] = 150
    r["info"]["financialCurrency"] = "USD"
    assert v.price_guide(r, TODAY)["why"] in ("base", "none")


def test_us_company_uses_the_same_kind_of_eps_as_the_estimate():
    said = {}
    for y in range(2022, 2026):
        for m, d in ((5, 1), (8, 1), (11, 1)):
            said[f"{y}-{m:02d}-{d:02d}"] = 2.0
        said[f"{y + 1}-02-01"] = 2.0
    r = raw(symbol="X", said=said, year={f"{y}-12-31": {"eps": 5.0} for y in range(2022, 2026)})
    r["eps"]["0y"]["yearAgoEps"] = 8.0
    assert set(v.year_eps(r).values()) == {8.0}
    r["eps"]["0y"]["yearAgoEps"] = 5.0
    assert set(v.year_eps(r).values()) == {5.0}


def test_quarter_names():
    assert nedan.quarter("2026-09-30") == "2026年7〜9月"
    assert nedan.quarter("2027-01-31") == "2026年11月〜2027年1月"
    assert nedan.quarter("2026-11-01") == "2026年8〜10月"


def test_section_shows_the_formula_and_does_not_recommend():
    g = v.build({"0000": raw()}, TODAY)["0000"]
    c = {"id": "0000", "name": "見本"}
    html = nedan.section(c, g) + nedan.flash_block(c, g) + nedan.page([ROW], 2, "2026-12-28")
    assert "100円</b> × ふだんのPER <b>10倍" in html.replace("10.0倍", "10倍")
    assert "約束するものでも" in html
    assert not re.search(r"割安|割高|お買い得|買い時|売り時|買い推奨|おすすめ", html)


def test_reason_is_written_when_there_is_no_price():
    g = {**v.price_guide(raw(est=(-10, -5)), TODAY), "last": {"end": "2026-09-30", "rev": 1e9}}
    assert v.WHY["loss"] in nedan.section({"id": "0000", "name": "見本"}, g)


def test_peers_are_used_when_own_per_is_too_wide():
    raws = {"a": raw(per=(5, 10, 40)), **{f"p{i}": raw(per=(8, 10, 12)) for i in range(6)}}
    companies = [{"id": i, "market": "JP", "category": "見本"} for i in raws]
    g = v.build(raws, TODAY, companies)["a"]
    assert g["peers"] == 6 and "prices" in g
    assert "同じ分野" in nedan.section({"id": "a", "name": "見本"}, g)
    assert "peers" not in v.build(raws, TODAY, companies[:4])["a"]


def test_page_starts_with_japanese_stocks():
    html = nedan.page([ROW, ["X", "X", "US", *ROW[3:]]], 3, "2026-12-28")
    assert 'value="JP" selected' in html and '>1社</span>' in html


def test_daily_price_only_moves_the_position():
    g = v.build({"a": raw()}, TODAY)["a"]
    before = list(g["prices"])
    v.reprice(g, "2026-12-29", 700)
    assert (g["zone"], g["per"], g["prices"], g["day"]) == ("under", 7.0, before, "2026-12-29")
    v.reprice(g, "2026-12-30", 350)   # 1日で半分は分割とみなして、出すのをやめる
    assert g["why"] == "split" and "prices" not in g and v.zone(g) is None


def test_traits_for_searching():
    r = raw(year={f"{2023 + i}-03-31": {"eps": 100, "ni": n} for i, n in enumerate((1, 2, 3, 4))}, trend={"0y": {"current": 110, "90daysAgo": 100}})
    r["info"]["bookValue"] = 500
    t = v.traits(r)
    assert (t["streak"], t["roe"], t["revised"], t["top"]) == (3, 0.2, 0.1, 1200)
    assert set(nedan.tags({**t, "price": 1150}, 5, True)) == {"up", "streak", "roe", "div", "gift", "top"}
    r["year"]["2025-03-31"]["ni"] = -3
    assert v.traits(r)["streak"] == 0


def test_fast_growing_company_gets_prices_with_a_warning():
    g = v.build({"a": raw(est=(220, 220), per=(18, 20, 22))}, TODAY)["a"]
    assert "prices" in g and g["surge"] >= 2
    c = {"id": "a", "name": "見本"}
    assert "注意：利益が急増" in nedan.section(c, g) and "注意：利益が急増" in nedan.flash_block(c, g)
    g = v.build({"a": raw(eps=(100, 100, 100, -5))}, TODAY)["a"]
    assert "prices" in g and "surge" not in g and "急に戻る" in nedan.care(g)
    assert nedan.care(v.build({"a": raw()}, TODAY)["a"]) == ""


def test_recent_weeks_are_part_of_the_usual_per():
    r = raw(per=(10,))
    r["px"] = [[d, 2000.0 if d > "2026-03-31" else p] for d, p in r["px"]]
    assert v.price_guide(r, TODAY)["pers"][1] == 10 and v.price_guide(r, TODAY)["weeks"] > 180


def test_page_tells_the_result_of_checking():
    html = nedan.page([ROW], 2, "2026-12-28")
    assert nedan.TESTED in html and "株価の予想ではありません" in html


def test_estimate_side_eps_is_used_when_the_books_differ():
    r = raw(est=(150, 150))
    r["eps"]["0y"]["yearAgoEps"] = 150
    r["info"]["trailingEps"] = 20   # 決算書側は一時的な損失で小さい
    g = v.build({"a": r}, TODAY)["a"]
    assert g["said"] == 1 and g["eps"] == 150 and "数え方が違う" in nedan.reason(g)


def test_new_split_is_put_into_todays_shares():
    base = raw(eps=(300, 300, 300, 300), est=(300, 300))
    base["info"].update(sharesOutstanding=3000, trailingEps=300)
    for y in base["year"].values():
        y["sh"] = 1000
    g = v.build({"a": {**base, "splits": {"2026-12-28": 3.0}}}, TODAY)["a"]
    assert (g["eps"], g["prices"], g["split"]) == (100, [800, 1000, 1200], 1)
    base["eps"]["0y"]["avg"] = base["eps"]["+1y"]["avg"] = 100   # 予想だけ、もう新しい株数になっている
    assert v.build({"a": {**base, "splits": {"2026-12-28": 3.0}}}, TODAY)["a"]["eps"] == 100
    assert base["year"]["2026-03-31"]["eps"] == 300   # 元のデータは変えない


def sales_raw(**kw):
    r = raw(eps=(-5, -5, -5, -5), est=None, **kw)
    r["info"]["sharesOutstanding"] = 100
    for y in r["year"].values():
        y.update(rev=50000, sh=100)   # 1株あたり500円
    return r


def test_sales_are_used_for_a_company_with_a_loss():
    g = v.build({"a": sales_raw()}, TODAY)["a"]
    assert (g["sales"], g["pers"], g["prices"], g["how"]) == (500, [1.6, 2, 2.4], [800, 1000, 1200], "loss")
    html = nedan.section({"id": "a", "name": "見本"}, g)
    assert "PSR" in html and "赤字で、PERが使えません" in html and "注意：赤字" in html
    v.reprice(g, "2026-12-29", 900)
    assert g["psr"] == 1.8 and g["zone"] == "low"


def test_last_year_is_used_when_the_market_changed_its_view():
    r = raw(per=(5,))
    r["px"] = [[d, 2000.0 + i % 3 * 50 if d > "2025-12-20" else p] for i, (d, p) in enumerate(r["px"])]
    g = v.build({"a": r}, TODAY)["a"]
    assert g["how"] == "far" and 20 <= g["pers"][1] <= 21 and "見方が" in nedan.reason(g)


def test_chart_labels_do_not_overlap():
    for ys in ([50, 50, 50], [9, 9, 9], [91, 91, 91], [10, 50, 90]):
        out = nedan.spread(ys, 19, 9, 91)
        assert all(b - a > 18 for a, b in zip(out, out[1:])) and out[0] >= 8.9 and out[-1] <= 91.1, out
    g = v.build({"a": raw()}, TODAY)["a"]
    assert nedan.chart(g).count("nd-t") >= 3 and "いま" in nedan.chart({**g, "hist": [700, 800, 900]})


def test_old_prices_left_before_a_split_are_fixed():
    r = raw()
    r["splits"] = {"2026-06-29": 3.0}
    r["px"] = [[d, p * 3 if d < "2026-06-29" else p] for d, p in r["px"]]
    r["px"] = [[d, 3000.0 if d < "2026-06-29" else 1000.0] for d, _ in r["px"]]
    assert {p for _, p in v.smooth(r)["px"]} == {1000.0}
    r["splits"] = {"2026-06-29": 10.0}   # 値動きが分割の割合と合わなければ触らない
    assert v.smooth(r)["px"][0][1] == 3000.0


def test_share_count_from_another_side_of_a_split_is_not_mixed():
    r = sales_raw()
    r["info"]["sharesOutstanding"] = 50
    r["quarter"] = {d: {"rev": 12500} for d in ("2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")}
    assert v.build({"a": r}, TODAY)["a"]["sales"] == 500
