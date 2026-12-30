"""EDINETの書類から数字を取り出すところ。"""
import io
import zipfile

from scraper import edinet as e

HEAD = ["要素ID", "項目名", "コンテキストID", "相対年度", "連結・個別", "期間・時点", "ユニットID", "単位", "値"]


def blob(rows):
    text = "\r\n".join("\t".join(f'"{x}"' for x in r) for r in [HEAD, *[[k, "", c, "", "", "", "", "", v] for k, c, v in rows]])
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("XBRL_TO_CSV/jpcrp030000-asr-001_E00000-000.csv", text.encode("utf-16"))
        z.writestr("XBRL_TO_CSV/jpaud-aar-cn-001.csv", "x".encode("utf-16"))
    return b.getvalue()


def key(name):
    return f"jpcrp_cor:{name}SummaryOfBusinessResults"


def test_group_numbers_come_first():
    got = e.read(blob([
        ("jpdei_cor:CurrentFiscalYearEndDateDEI", "FilingDateInstant", "2026-03-31"),
        (key("BasicEarningsLossPerShareIFRS"), "CurrentYearDuration", "102.90"), (key("BasicEarningsLossPerShareIFRS"), "Prior1YearDuration", "△47.3"),
        (key("BasicEarningsLossPerShare"), "CurrentYearDuration_NonConsolidatedMember", "9"),
        (key("PriceEarningsRatioIFRS"), "CurrentYearDuration", "30.0"), (key("PriceEarningsRatioIFRS"), "Prior1YearDuration", "－"),
        ("jpcrp_cor:NameInformationAboutDirectors", "CurrentYearDuration", "見本 太郎")]))
    assert got == {"fy": "2026-03-31", "eps": {"CurrentYearDuration": 102.9, "Prior1YearDuration": -47.3}, "per": {"CurrentYearDuration": 30.0}}


def test_company_without_a_group_uses_its_own_numbers():
    got = e.read(blob([(key("BasicEarningsLossPerShare"), "CurrentYearDuration_NonConsolidatedMember", "9"), (key("NetSales"), "CurrentYearDuration_NonConsolidatedMember", "1,000")]))
    assert got == {"eps": {"CurrentYearDuration": 9.0}, "rev": {"CurrentYearDuration": 1000.0}}


def test_newest_filing_is_chosen():
    f = lambda doc, end, kind="120", **kw: {"docID": doc, "secCode": "72030", "docTypeCode": kind, "csvFlag": "1", "withdrawalStatus": "0", "periodEnd": end, "submitDateTime": "2026-06-20 10:00", **kw}
    got = e.newest([f("a", "2025-03-31"), f("b", "2026-03-31"), f("c", "2026-03-31", "130"), f("d", "2026-09-30", "160"), f("x", "2027-03-31", csvFlag="0"), f("y", "2027-03-31", secCode=None)], {"7203"})
    assert {k: v["docID"] for k, v in got.items()} == {("7203", "year"): "b", ("7203", "half"): "d"}


def test_error_message_does_not_show_the_key(monkeypatch, capsys):
    c = e.Client("himitsu")
    monkeypatch.setattr(e.time, "sleep", lambda s: None)
    monkeypatch.setattr(c.s, "get", lambda url, params, timeout: (_ for _ in ()).throw(OSError(f"{url}?{params}")))
    try:
        c.get("documents.json")
    except RuntimeError as err:
        assert "himitsu" not in str(err)
    assert "himitsu" not in capsys.readouterr().err


def test_sales_with_the_companys_own_name_and_operating_income():
    own = "jpcrp030000-asr_E02144-000:"
    got = e.read(blob([(key("BasicEarningsLossPerShareIFRS"), "CurrentYearDuration", "295.25"),
                       (own + "OperatingRevenuesIFRSKeyFinancialData", "Prior1YearDuration", "480"), (own + "OperatingRevenuesIFRSKeyFinancialData", "CurrentYearDuration", "506"),
                       (own + "SalesOfProductsIFRS", "CurrentYearDuration", "458"), (own + "ProceedsFromSalesOfFixedAssetsInvCFIFRS", "CurrentYearDuration", "9999"),
                       (key("NetSales"), "CurrentYearDuration_NonConsolidatedMember", "182"),
                       ("jpigp_cor:OperatingProfitLossIFRS", "CurrentYearDuration", "37"), ("jpigp_cor:OperatingProfitLossIFRS", "CurrentYearDuration_ReportableSegmentsMember", "99"),
                       ("jpcrp_cor:TotalShareholderReturn", "CurrentYearInstant_NonConsolidatedMember", "2.022")]))
    assert got["rev"] == {"Prior1YearDuration": 480.0, "CurrentYearDuration": 506.0}
    assert got["op"] == {"CurrentYearDuration": 37.0} and got["tsr"] == {"CurrentYearInstant": 2.022}
