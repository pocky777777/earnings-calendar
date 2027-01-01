"""業種の切り替え（自動運転など）のテスト。"""
import json

from scraper.pages import DOCS, INDUSTRY_NAV, INDUSTRY_PAGE, SITE, ROOT, only

CFG = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))


def test_categories_belong_to_one_industry():
    cats = [c for i in CFG["industries"] for c in i["categories"]]
    assert len(cats) == len(set(cats))
    by = {i["id"]: i["categories"] for i in CFG["industries"]}
    assert by["chip"] == CFG["categories"]
    for c in CFG["companies"]:
        assert c["category"] in by[c.get("industry", "chip")], c["id"]
        for ind, cat in c.get("also", {}).items():
            assert cat in by[ind] and ind != c.get("industry", "chip"), c["id"]


def test_only_picks_the_industry():
    data = {**CFG, "events": [{"company": "NVDA"}, {"company": "7203"}, {"company": "MU"}]}
    car, chip = only(data, "car"), only(data, "chip")
    assert {e["company"] for e in car["events"]} == {"NVDA", "7203"}
    assert {e["company"] for e in chip["events"]} == {"NVDA", "MU"}
    assert next(c for c in car["companies"] if c["id"] == "NVDA")["category"] == "車の頭脳（半導体）"
    assert next(c for c in chip["companies"] if c["id"] == "NVDA")["category"] == "AI半導体"


def test_industry_pages():
    for ind in CFG["industries"]:
        if ind["id"] == "chip":
            continue
        assert ind["id"] in INDUSTRY_PAGE
        html = (DOCS / ind["page"]).read_text(encoding="utf-8")
        assert f'data-industry="{ind["id"]}"' in html
        assert f'href="{SITE}{ind["page"]}">' in html      # canonical
        head = html.split("</header>")[0]
        assert 'href="week.html"' not in head and "76社" not in html.split("<!-- about:start")[0]   # 下の説明は会社の数を数えて書くので、たまたま76になる業種がある


def test_every_section_can_switch_industry():
    """どの種類のページでも業種を切り替えられ、同じ種類のページへ移ること。"""
    import re

    from scraper.pages import INDUSTRY_NAV, SITE, page_shell, section_url
    assert [(i["id"], i["name"]) for i in CFG["industries"]] == [(k, v["name"]) for k, v in INDUSTRY_NAV.items()]
    for sec, depth in [("analysis.html", ""), ("news.html", ""), ("week.html", ""), ("ranking.html", ""), ("c/", "../")]:
        paths = {i: section_url(sec, i) for i in INDUSTRY_NAV}
        for ind, path in paths.items():
            h = page_shell("題", "説明", SITE + path, "", depth=depth, industry=ind)
            sw = h[h.index('<nav class="industries"'):h.index("</header>")]
            root = depth or "./"
            assert re.findall(r'href="([^"]+)"', sw) == [root + p for p in paths.values()]
            assert re.search(r'aria-current="true"><img[^>]+>([^<]+)<', sw)[1] == INDUSTRY_NAV[ind]["name"]
    h = page_shell("題", "説明", SITE + "c/TSLA.html", "", industry="car")
    assert 'href="../car.html#month"' in h and 'href="../car-week.html"' in h
    assert 'href="../c/" aria-current' not in h and 'aria-current="true">銘柄一覧' in h


def test_menu_is_the_same_on_every_page():
    """メニューの項目と並びが、カレンダーでもほかのページでも、どの業種でも同じこと。"""
    import re

    from scraper.pages import DOCS, INDUSTRY_NAV, SITE, industry_page, page_shell, section_url
    index = (DOCS / "index.html").read_text(encoding="utf-8")

    def names(h):
        return re.findall(r"<(?:a|button) [^>]*>([^<]+)</", h[h.index('<nav class="tabs"'):h.index("</nav>")].split('<div class="own-menu">')[0])
    want = names(index)
    assert want[:2] == ["今日・明日の決算", "注目銘柄"] and "今週の決算" not in want and "カレンダー" not in want
    for ind in CFG["industries"]:
        if ind["id"] != "chip":
            assert names(industry_page(index, ind, 10)) == want
        for sec in ("week.html", "news.html", "c/"):
            assert names(page_shell("題", "説明", SITE + section_url(sec, ind["id"]), "", industry=ind["id"])) == want
        if "pipeline" in INDUSTRY_NAV[ind["id"]] and ind["id"] != "chip":   # 業種だけのページは、カレンダーの下から行ける
            h = industry_page(index, ind, 10)
            assert f'href="{ind["id"]}-pipeline.html"' in h[h.index('class="own-pages"'):h.index('id="movers"')]
            for x in (h, page_shell("題", "説明", SITE + section_url("news.html", ind["id"]), "", industry=ind["id"])):   # メニューのいちばん下の枠からも行ける
                own = x[x.index('<div class="own-menu">'):x.index("</nav>")]
                assert f'{INDUSTRY_NAV[ind["id"]]["name"]}だけのページ' in own and f'{ind["id"]}-pipeline.html"' in own
    for path in ("kessan/today.html", "picks.html", "my.html", "about.html"):
        assert names(page_shell("題", "説明", SITE + path, "", industry="")) == want


def test_two_calendars_stand_side_by_side_on_every_page():
    """決算と権利落ち日の切り替えが、手で書く index.html と自動で作るページで同じ形で、今いるほうに印が付くこと。"""
    import re

    from scraper.pages import DOCS, SITE, page_shell
    index = (DOCS / "index.html").read_text(encoding="utf-8")

    def tabs(h):
        return re.findall(r"<a .*</a>", h[h.index('<nav class="wrap pillars"'):h.index("</nav>", h.index('<nav class="wrap pillars"'))])

    def inside(h):
        return [re.sub(r"^<a [^>]*>", "", x).replace("./img/", "img/") for x in tabs(h)]
    for path, industry, want in (("dividend.html", "", [False, True]), ("week.html", "chip", [True, False]), ("kessan/", "", [True, False]),
                                 ("kessan/today.html", "", [False, False]), ("news.html", "chip", [False, False]), ("my.html", "", [False, False])):
        h = page_shell("題", "説明", SITE + path, "", depth="", industry=industry)
        assert inside(h) == inside(index) and len(tabs(h)) == 2
        assert ["aria-current" in x for x in tabs(h)] == want, path
    h = page_shell("題", "説明", SITE + "c/TSLA.html", "", industry="car")
    assert 'href="../car.html#month"><img src="../img/3d/tab-earnings.webp"' in h and 'href="../dividend.html"><img src="../img/3d/tab-rights.webp"' in h


def test_next_days_for_the_switch():
    """切り替えに出す「次の日付」は今日から先だけで、時期しか分からない決算は数えない。"""
    from datetime import date

    from scraper.pages import next_days
    ev = [{"date": "2026-12-25"}, {"date": "2026-12-28"}, {"date": "2026-12-27", "jst": "2026-12-28T06:00"}, {"date": "2026-12-29", "approx": "下旬"}]
    assert next_days({"events": ev}, [("2026-12-28", 156)], date(2026, 12, 27)) == {"earnings": [("2026-12-28", 2)], "rights": [("2026-12-28", 156)]}


def test_every_header_has_the_list_of_all_industries():
    """「全業種」のボタンと一覧の入れ物が、カレンダーとほかのページの両方にあること。"""
    from scraper.pages import ASSET_V, DOCS, SITE, page_shell
    index = (DOCS / "index.html").read_text(encoding="utf-8")
    for h, depth in [(index, ""), (page_shell("題", "説明", SITE + "c/TSLA.html", "", industry="car"), "../"),
                     (page_shell("題", "説明", SITE + "my.html", "", depth="", industry=""), "./")]:
        assert 'aria-controls="ind-panel"' in h and 'id="ind-panel" hidden' in h and 'class="ind-strip"' in h
        assert f'<script src="{depth}industries.js?v={ASSET_V}"></script>' in h


def test_car_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "car")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("ウェイモ、東京で無人タクシーの試験を拡大へ")
    assert got and got["topic"] == "無人タクシー・バス"
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None
    assert pick("Tesla robotaxi crash prompts NHTSA investigation", "en")["topic"] == "規制・安全"


def test_robot_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "robot")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("川崎重工と鴻海、フィジカルAIで合弁設立へ 工場や病院に導入")
    assert got and got["topic"] == "工場・物流" and "7012" in got["companies"]
    assert pick("ロボット掃除機がセールで半額、人気の5機種") is None
    assert pick("Unitree humanoid robots head to factories", "en")["topic"] == "人型ロボット"
    assert pick("High school students win robotics competition", "en") is None


def test_companies_without_estimate_stay_undecided():
    """estimate: false の会社（上場したばかりなど）には、推定の決算日を出さない。"""
    data = json.loads((DOCS / "data" / "earnings.json").read_text(encoding="utf-8"))
    off = {c["id"] for c in CFG["companies"] if c.get("estimate") is False}
    assert off and not [e for e in data["events"] if e["company"] in off and e["status"] == "estimated"]


def test_bio_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "bio")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    assert pick("中外製薬の肺がん治療薬、厚労省が承認")["topic"] == "承認・審査"
    assert pick("FDA approves Gilead's cell therapy for multiple myeloma", "en")["companies"] == ["GILD"]
    assert pick("覚醒剤所持の疑いで会社員を逮捕、薬物の入手先を調べる") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_ent_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "ent")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("任天堂、スイッチ2の販売が計画を上回る")
    assert got and got["topic"] == "ゲーム" and got["companies"] == ["7974"]
    assert pick("Netflix raises prices as streaming competition grows", "en")["companies"] == ["NFLX"]
    assert pick("東京エレクトロン、新型の製造装置を発表") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_space_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "space")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("H3ロケット12号機、2月27日に打ち上げ 三菱重工")
    assert got and got["topic"] == "ロケット・打ち上げ" and "7011" in got["companies"]
    assert pick("防衛費、5年で66兆円に 政府が閣議決定")["topic"] == "防衛費・政策"
    assert pick("Lockheed wins missile defense contract", "en")["companies"] == ["LMT"]
    assert pick("Houston Rockets beat Lakers behind rocket launch from three", "en") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_energy_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "energy")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("東京電力、柏崎刈羽原発の7号機の準備を急ぐ")
    assert got and got["topic"] == "原子力・核融合" and "9501" in got["companies"]
    assert pick("Vistra signs power purchase deal for Texas data center", "en")["topic"] == "データセンターと電力"
    assert pick("北朝鮮の核実験をめぐり各国が協議、原子力機関も参加") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_cyber_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "cyber")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("サイバートラスト、耐量子暗号の証明書を金融機関に提供")
    assert got and got["topic"] == "AI・量子" and "4498" in got["companies"]
    assert pick("病院にランサムウェア攻撃、電子カルテが停止")["topic"] == "攻撃・被害"
    assert pick("CrowdStrike to buy Zscaler in $43.9 billion deal", "en")["topic"] == "買収・提携"
    assert pick("サイバーエージェント、新しいゲームを発表") is None
    assert pick("Best Cyber Monday deals on laptops", "en") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_quantum_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "quantum")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("東洋エンジニアリング、南鳥島のレアアース泥の採鉱装置を受注")
    assert got and got["topic"] == "レアアース・鉱物" and "6330" in got["companies"]
    assert pick("中国、レアアースの輸出規制を延長")["topic"] == "輸出規制・政策"
    assert pick("理研、新しい量子コンピュータを公開")["topic"] == "量子コンピュータ"
    assert pick("Infleqtion to acquire Rydberg Technologies in quantum sensing deal", "en")["topic"] == "買収・提携・上場"
    assert pick("映画『クオンタム・オブ・ソレス』を放送") is None
    assert pick("A quantum leap for school lunches", "en") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_every_industry_has_the_same_depth():
    """どの業種にも、解説・ニュースの決まりがそろっていて、解説に出てくる会社はサイトにある。"""
    from datetime import date
    from scraper.news import INDUSTRY_NEWS
    from scraper.news_images import DIR, INDUSTRY_TABLES, credits
    from scraper.pages import INDUSTRY_NAV, MORE
    more = json.loads(MORE.read_text(encoding="utf-8"))
    ids = {c["id"] for c in CFG["companies"]}
    seen = set()
    for i in set(INDUSTRY_NAV) - {"chip"}:
        assert i in INDUSTRY_NEWS and i in INDUSTRY_TABLES and i in more, i
        rules, topics, rest = INDUSTRY_TABLES[i]
        for n in {n for _, v in rules for n in v} | {n for v in topics.values() for n in v} | set(rest):
            assert n in credits() and (DIR / f"{n}.webp").exists(), n
        for a in more[i]["items"]:
            assert a["id"] not in seen, a["id"]
            seen.add(a["id"])
            date.fromisoformat(a["date"])
            assert set(a["companies"]) <= ids and 1 <= len(a["watch"]) <= 3 and a["impact"], a["id"]
            assert {n["id"] for x in a["impact"] for n in x["names"]} <= ids, a["id"]
            assert not a["done"] or (a["verdict"]["grade"] in ("good", "mixed", "bad") and a["reaction"]["grade"] in ("good", "mixed", "bad") and a["result"]), a["id"]
        assert all(s["url"].startswith("https://") for s in more[i]["sources"])


def test_analysis_from_other_industry_links_to_its_page():
    from scraper.pages import all_analysis, company_analysis
    item = {"id": "x1", "date": "2026-11-05", "name": "見本", "when": "", "kind": "earnings", "companies": ["7203"], "done": True, "watch": ["a"], "impact": [],
            "verdict": {"grade": "good", "label": "b", "text": "c"}, "reaction": {"grade": "good", "label": "b", "text": "c"}, "result": "d"}
    html = company_analysis({"id": "7203"}, all_analysis({"items": []}, {"car": {"items": [item]}}))
    assert "../car-analysis.html#x1" in html


def test_bank_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "bank")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("三菱UFJ、中小企業向けの預金サービスを強化")
    assert got and "8306" in got["companies"]
    assert pick("日銀、政策金利を1.5%に引き上げ")["topic"] == "金利・中央銀行"
    assert pick("JPMorgan to buy stake in UK payments firm", "en")["topic"] == "買収・統合"
    assert pick("東京海上、米保険会社に出資へ最終調整")["topic"] == "買収・統合"
    assert pick("オリックス・バファローズ、新外国人投手を獲得") is None
    assert pick("オリックス太田椋が増額で更改 来季は100打点目指す（スポニチ）") is None
    assert pick("オリックス、4〜9月期の純利益が3倍")["companies"] == ["8591"]
    assert pick("Volunteers pack holiday meals at the city food bank", "en") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_trade_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "trade")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("三菱商事、1兆円の自社株買いを発表")
    assert got and "8058" in got["companies"]
    assert pick("上組、サンリツをTOBで完全子会社化へ")["topic"] == "買収・再編"
    assert pick("コンテナ船各社、スエズ運河への復帰を急ぐ")["topic"] == "海の通り道・中東"
    assert pick("Maersk raises outlook as container freight rates climb", "en")["companies"] == ["MAERSK-B.CO"]
    assert pick("Copper prices hit record as mine supply tightens", "en")["topic"] == "資源の値段"
    assert pick("元商社マンが教える面接のコツ、就活生に人気") is None
    assert pick("Bitcoin miners rally as crypto prices jump", "en") is None
    assert pick("UPS holiday shipping deadlines: when to send your gifts", "en") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_medical_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "medical")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("テルモ、通期の純利益予想を下方修正")
    assert got and "4543" in got["companies"]
    assert pick("介護報酬、2027年度に3.71%引き上げ")["topic"] == "介護・診療報酬"
    assert pick("Boston Scientific wins EU approval to buy Penumbra", "en")["topic"] == "買収・再編"
    assert "UNH" in pick("UnitedHealth raises profit outlook as medical costs ease", "en")["companies"]
    assert pick("介護施設で入所者を虐待した疑い、元職員を逮捕") is None
    assert pick("How to choose the best Medicare plan for retirees", "en") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_retail_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "retail")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("ニトリ、都心の小型店を2倍に")
    assert got and "9843" in got["companies"]
    assert pick("食品の消費税1%、レジの改修急ぐスーパー")
    assert pick("Walmart raises outlook as holiday sales grow", "en")["companies"] == ["WMT"]
    assert not (pick("ニトリル手袋の値上がりが続く") or {"companies": []})["companies"]   # 「ニトリ」に当たらない
    assert not (pick("消費減税で注目、タイオンのインナーダウン") or {"companies": []})["companies"]   # 「イオン」に当たらない
    assert pick("【実食レポ】くら寿司「年末年始」フェア8品を食べ比べ") is None
    assert pick("三菱重工、新型ロケットの打ち上げに成功") is None
    assert pick("Boeing wins new order from Gulf airline", "en") is None


def test_food_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "food")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    assert pick("ＪＴ、通期純利益を6620億円に上方修正")["companies"] == ["2914"]
    assert pick("カカオ価格が下落、菓子メーカーの利益に追い風")
    assert "KO" in pick("Coca-Cola raises outlook after profit beats estimates", "en")["companies"]
    assert "KO" not in (pick("コカ・コーラ ボトラーズジャパン、通期の利益予想を引き上げ") or {"companies": []})["companies"]
    assert pick("日本ハム、新外国人投手を獲得") is None
    assert pick("明治大学が箱根駅伝の予選会を突破") is None
    assert pick("ライオンの赤ちゃん、動物園で公開") is None
    assert pick("【有馬記念】ダノンデサイルは狙い通りの仕上げ 安田調教師") is None
    assert pick("カルビー、期間限定のポテトチップスを新発売") is None
    assert pick("三菱重工、新型ロケットの打ち上げに成功") is None


def test_realestate_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "realestate")
    assert r.companies("キュウソネコカミ、カワクボタクロウが脱退") == []   # 人の名前
    assert r.companies("クボタ、農機の新製品を発表") == ["6326"]
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("三井不動産、日本橋の再開発ビルを着工")
    assert got and "8801" in got["companies"]
    assert pick("大手ゼネコン4社、通期の利益予想を上方修正")
    assert pick("Lennar shares fall as housing market weakens", "en")["companies"] == ["LEN"]
    assert pick("鹿島アントラーズ、来季の新監督を発表") is None
    assert pick("ソニー、新型ゲーム機を来春に発売すると発表") is None
    assert pick("Boeing wins new order from Gulf airline", "en") is None


def test_rail_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "rail")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("JR西日本、運賃を平均10%値上げへ 28年3月に")
    assert got and got["topic"] == "運賃・燃料" and "9021" in got["companies"]
    assert pick("JAL、4〜9月期の純利益42%減 燃料高が響く")["companies"] == ["9201"]
    assert pick("Union Pacific and Norfolk Southern defend merger plan", "en")["topic"] == "買収・再編"
    assert pick("訪日客、11月は362万人で過去最多")["topic"] == "訪日客・旅行"
    assert pick("JR東日本の山手線、人身事故で運転見合わせ") is None
    assert pick("ホテルのクリスマスディナーおすすめ10選を紹介") is None
    assert pick("三菱重工、新型ロケットの打ち上げに成功") is None
    assert pick("Walmart raises outlook as holiday sales grow", "en") is None


def test_steel_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "steel")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("日本製鉄、薄板を5000円値上げへ 1月から")
    assert got and got["topic"] == "鋼材の値段" and "5401" in got["companies"]
    assert pick("日軽金HDと神戸製鋼、アルミ押し出し事業を統合")["topic"] == "買収・再編"
    assert pick("EU、日本の鉄鋼の無税枠を1割拡大")["topic"] == "関税・政策"
    assert pick("Nucor sees higher fourth-quarter profit on steel prices", "en")["companies"] == ["NUE"]
    assert pick("Alcoa shares jump as aluminum prices rise", "en")["companies"] == ["AA"]
    assert pick("コベルコ神戸スティーラーズ、開幕3連勝 ラグビー") is None
    assert pick("Steelers beat Ravens in overtime thriller", "en") is None
    assert pick("ステンレスの水筒おすすめ10選") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_software_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "software")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("リクルート、27年3月期の純利益予想を引き上げ")
    assert got and got["companies"] == ["6098"]
    assert pick("アップル、裁判所の判決を不服として上告")["topic"] == "規制・裁判"
    assert pick("Salesforce to buy AI startup in $2 billion deal", "en")["topic"] == "買収・再編"
    assert "AAPL" in pick("Apple tops revenue estimates on iPhone demand", "en")["companies"]
    assert pick("パイナップルの輸入が増加、スーパーの売り場に変化") is None
    assert pick("アップルウォッチの便利な使い方10選") is None
    assert pick("Best deals on laptops this weekend", "en") is None
    assert pick("リコーブラックラムズ、開幕戦に勝利") is None
    assert pick("トヨタ自動車、新型SUVを来春に発売すると発表") is None


def test_chem_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "chem")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("三井化学、JSRを1.8兆円で買収 半導体材料を強化")
    assert got and got["topic"] == "買収・再編" and "4183" in got["companies"]
    assert pick("ナフサ高で化学各社が値上げ、包装材にも波及")["topic"] == "原料・値上げ"
    assert pick("日東電工、4〜9月期の営業利益12%増")["companies"] == ["6988"]
    assert pick("Linde raises full-year profit forecast on strong pricing", "en")["companies"] == ["LIN"]
    assert pick("ノーベル化学賞に日本の研究者") is None
    assert pick("化学工場で爆発、2人けが") is None
    assert pick("ミシュランガイド東京、三つ星は12軒") is None
    assert pick("スタッドレスタイヤの選び方と交換の時期") is None
    assert pick("Best paint colors for your living room", "en") is None


def test_energy_news_picks_biofuel():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "energy")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    assert pick("バイオエタノール混合ガソリン、沖縄で先行導入へ")["topic"] == "バイオ燃料"
    got = pick("Valero profit beats as renewable diesel margins improve", "en")
    assert got["topic"] == "バイオ燃料" and got["companies"] == ["VLO"]
    assert pick("新型SAFARIカメラを発売") is None


def test_water_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "water")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("栗田工業、通期の純利益予想を下方修正 米国の案件で損失")
    assert got and "6370" in got["companies"]
    assert pick("下水道管の点検を強化、改正下水道法が施行")
    assert pick("オルガノ、台湾で超純水の装置を増産")["topic"] == "超純水・半導体"
    got = pick("American Water and Essential Utilities win approval for merger", "en")
    assert got["topic"] == "買収・再編" and set(got["companies"]) == {"AWK", "WTRG"}
    assert pick("Xylem cuts full-year profit outlook", "en")["companies"] == ["XYL"]
    assert pick("水道の点検を装う詐欺に注意") is None
    assert pick("沖縄米軍ＰＦＡＳ汚染 飲用の180万人超に影響") is None
    assert pick("PFASの水質基準、2026年度から義務に 水道事業者の検査")
    assert pick("City issues boil-water notice after water main break", "en") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_machine_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "machine")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("工作機械受注、11月は46%増 アマダは予想を引き上げ")
    assert got["topic"] == "受注・設備投資" and "6113" in got["companies"]
    assert pick("自動車部品各社、米関税の影響を価格に転嫁")["topic"] == "関税・政策"
    assert "7936" in pick("アシックス、1〜9月期は37%営業増益 株価は急落")["companies"]
    assert pick("Honeywell raises full-year profit outlook", "en")["companies"] == ["HON"]
    assert pick("マツダの新型SUVに試乗 内装を確認") is None
    assert pick("アシックスのスニーカーおすすめ10選") is None
    assert pick("Ferrari wins Formula One Grand Prix", "en") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_service_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "service")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    assert pick("有効求人倍率、11月は1.18倍 前月から横ばい")["topic"] == "雇用の統計"
    got = pick("早稲田アカデミー、学習塾の生徒が増え最高益")
    assert "4718" in got["companies"]
    got = pick("FTC sues to block Cintas acquisition of UniFirst", "en")
    assert got["topic"] == "買収・再編" and got["companies"] == ["CTAS"]
    assert pick("ManpowerGroup profit rises as staffing demand improves", "en")["companies"] == ["MAN"]
    assert pick("学習塾の講師を盗撮の疑いで逮捕") is None
    assert pick("元首相の葬儀に3000人 ") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_calendar_data_is_a_light_copy(tmp_path):
    from scraper.pages import web_files
    (tmp_path / "data").mkdir()
    data = {"generated_at": "x", "companies": [{"id": "A", "name": "a", "ir_url": "https://a/", "manual": True}],
            "events": [{"company": "A", "date": "2026-01-05", "time": None, "status": "done", "source": "https://a/", "checked_at": "y"},
                       {"company": "A", "date": "2026-04-05", "status": "confirmed", "source": "https://b/"}]}
    web_files(data, {"A|2026-01-05": {"company": "A", "change": 0.1, "eps": None}}, tmp_path)
    cal = json.loads((tmp_path / "data" / "cal.json").read_text(encoding="utf-8"))
    assert cal["companies"] == [{"id": "A", "name": "a", "ir_url": "https://a/"}]
    assert cal["events"] == [{"company": "A", "date": "2026-01-05", "status": "done"},
                             {"company": "A", "date": "2026-04-05", "status": "confirmed", "source": "https://b/"}]
    assert json.loads((tmp_path / "data" / "cal_results.json").read_text(encoding="utf-8"))["results"] == {"A|2026-01-05": {"change": 0.1}}


def test_telecom_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "telecom")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("ドコモ、携帯料金を12月に値上げ 全56プラン")
    assert got["topic"] == "料金・契約"
    assert "9433" in pick("KDDI、4〜9月期は14%営業増益")["companies"]
    assert pick("AT&T raises profit forecast as fiber customers grow", "en")["companies"] == ["T"]
    assert pick("FCC sets April date for upper C-band spectrum auction", "en")["topic"] == "電波・規制"
    assert pick("ソフトバンクホークス、開幕戦に勝利") is None
    assert pick("ソフトバンク・今宮健太 来年は信念を貫き通す レギュラー奪還へ（スポニチ）") is None
    assert pick("ソフトバンク、通期の純利益の予想を引き上げ")["companies"] == ["9434"]
    assert pick("フジテレビの新ドラマに人気俳優が主演") is None
    assert pick("Best 10 T-Mobile phone deals this week", "en") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_auto_news_rules():
    from scraper.news import Rules, load_config
    r = Rules(load_config(), "auto")
    pick = lambda t, lang="ja": r.pick(lang, "asahi.com" if lang == "ja" else "reuters.com", "https://example.com/a", t)
    got = pick("マツダ、4〜9月期は591億円の営業黒字 米国の関税の影響が一巡")
    assert "7261" in got["companies"] and got["topic"] == "関税・規制・税金"
    assert pick("11月の国内新車販売、3カ月連続で増加")["topic"] == "販売・生産の台数"
    assert pick("Carvana shares jump after record used-car sales", "en")["companies"] == ["CVNA"]
    assert "7203" in pick("トヨタ、通期の営業利益の予想を3.9兆円に上方修正")["companies"]
    assert pick("マツダの新型SUVに試乗 内装を確認") is None
    assert pick("トヨタ、F1の新チームと契約") is None
    assert pick("Ferrari wins Formula One Grand Prix", "en") is None
    assert pick("ニトリ、都心の小型店を2倍に") is None


def test_menu_links_open_real_pages():
    """どの業種のページのメニューからも、あるページへ移れること（2027-01-01 に「株価の目安」が業種ごとの無いページを指していた）。"""
    import re
    from scraper.pages import DOCS, INDUSTRY_NAV, menu
    for i in INDUSTRY_NAV:
        for url in re.findall(r'href="([^"#:]+)["#]', menu("x.html", i, "")):
            assert (DOCS / (url + "index.html" if url.endswith("/") else url)).exists(), (i, url)


def test_industry_about_is_written_once_per_page():
    from scraper.pages import put_about
    page = "a<!-- about:start x --><p>old</p><!-- about:end -->b"
    once = put_about(page, "<p>new</p>")
    assert once == put_about(once, "<p>new</p>") and "old" not in once
    for i, n in INDUSTRY_NAV.items():
        h = (DOCS / (n["home"] or "index.html")).read_text(encoding="utf-8")
        assert h.count('id="ind-about-h"') == 1 and f"{n['name']}株の決算の見どころ" in h, i
