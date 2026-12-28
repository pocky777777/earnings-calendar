"""ニュースの見出しに添えるイメージ画像を、見出しの言葉から選ぶ。

画像は docs/img/news/ に置いた、Wikimedia Commons の CC0・パブリックドメインの写真だけを使う
（作者と元のページは credits.json）。記事の写真は著作権があるので使わない。
足すときは、名前.webp（288×192）を置き、credits.json と下の表に名前を書く。
人物の顔がはっきり分かる写真や、記事と関係のない会社のロゴが目立つ写真は入れない。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "docs" / "img" / "news"

CHIP = "die1 die2 die3 die4 cpu board1 board2 wafer1 wafer2"

# 上から順に見て、最初に当たった行の画像から選ぶ（細かい話題ほど上に置く）
RULES = [(re.compile(p, re.I), v.split()) for p, v in [
    (r"軌道上|衛星|宇宙データ|orbital|satellite", "satellite"),
    (r"原発|原子力|nuclear", "nuclear"),
    (r"再生可能|再エネ|風力|太陽光|renewable|wind power|solar", "wind"),
    (r"コンデンサ|capacitor", "capacitor"),
    (r"光エンジン|光通信|光ファイバ|フォトニクス|photonic|optical|fiber", "fiber network"),
    (r"電力|電気代|発電|送電|VDC|power grid|electricity|gas plant|power demand", "power1 power2 substation"),
    (r"冷却|排熱|水が出ない|cooling|water", "cooling dcsite"),
    (r"日経平均|東証|東京株|Nikkei", "tokyo1 chart1 tokyo2 chart2"),
    (r"米国株|ダウ(?!ン)|ナスダック|ウォール街|Wall Street|Nasdaq|\bDow\b", "newyork chart1 chart2"),
    (r"株価|半導体株|ハイテク株|関連株|大きく動いた株|ETF|投資家|取引に注目|市場、|stocks?\b|shares|investors", "chart1 chart2 newyork"),
    (r"SSD|NAND|HBF|ストレージ|キオクシア|サンディスク|storage", "ssd board2"),
    (r"ウエハ|ウェーハ|wafer", "wafer1 wafer2 fab2"),
    (r"HBM|(?<![a-z])DRAM(?![a-z])|メモリ|memory", "ram1 ram2 seoul die3 wafer1"),
    (r"上院|下院|米議会|米議員|米国の法律|法案|Senate|(?<!White )House |Congress|lawmaker", "capitol gavel capitol port die4 ship whitehouse capitol wafer2"),
    (r"トランプ|大統領|ホワイトハウス|商務長官|Trump|White House|Lutnick", "whitehouse capitol"),
    (r"エンティティ|制裁|密輸|横流し|盗難|調査|捜査|提訴|訴訟|裁判|entity list|smuggl|sanction|lawsuit|probes? into", "gavel port ship die1"),
    (r"シンガポール|Singapore", "singapore port"),
    (r"輸出規制|半導体規制|輸出を?制限|export (control|curb|rule)", "port ship gavel die1 capitol"),
    (r"データセンター|data cent(er|re)", "dc1 dc2 dc3 dcsite network"),
    (r"欧州|(?<![a-z])EU(?![a-z])|オランダ|ASML|Europe|Dutch", "eu fab2 wafer1"),
    (r"インド(?!ネシア)|India\b", "india wafer2 fab1"),
    (r"サーバー|スーパーコンピュータ|server", "dc1 dc2 dc3 network"),
    (r"ロボット|フィジカルAI|robot", "robot1 robot2"),
    (r"台湾|TSMC|ウィストロン|クアンタ|エイスース|メディアテック|Taiwan|MediaTek", "taiwan1 taiwan2 wafer1 fab1"),
    (r"韓国|サムスン|SKハイニックス|Korea|Samsung|SK hynix", "seoul korea die3"),
    (r"中国|ファーウェイ|China|Chinese|Huawei|Beijing", "china shanghai beijing die2"),
    (r"ラピダス|地価|Rapidus", "fab1 wafer1 fab2"),
    (r"利益|決算|売上|賞与|出資|融資|億ドル|買収|earnings|revenue|profit|billion", "coins dollar chart2"),
    (r"工場|装置|製造|パッケージ|材料|検査|fab\b|factory|packaging|foundry", "fab1 fab2 wafer1 robot2 wafer2 robot1"),
    (r"iPhone|アップル|スマホ|インスタグラム|smartphone|Apple", "phone laptop"),
    (r"エージェント|OpenAI|モデル|ソフト|agent|model|software", "light1 light2 laptop"),
    (r"GPU|グラフィック", "gpu1 die4 board1"),
    (r"エヌビディア|フアン|NVIDIA|Jensen|Huang", "gpu2 siliconvalley die4 dc3 board1"),
    (r"日本|東京|Japan", "tokyo1 tokyo2 diet"),
]]

# どの行にも当たらないときは話題ごと
TOPICS = {k: v.split() for k, v in {
    "規制・政策": "gavel port ship die1",
    "株価・決算": "chart1 chart2 coins",
    "メモリ": "ram1 ram2 die3",
    "データセンター・電力": "dc1 dc2 dc3 network power1",
    "製造・装置": "fab1 fab2 wafer1 wafer2",
    "製品・企業": CHIP,
}.items()}
KEEP_APART = 6   # 直近のこの本数で使った画像は、ほかに候補があれば避ける


# 半導体・AI 以外の業種の表 {業種: (言葉の表, 話題ごとの画像, どれにも当たらないときの画像)}
INDUSTRY_TABLES = {
    "chem": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"関税|規制|政府|訴訟|PFAS|tariff|regulat|lawsuit|court|EPA", "gavel capitol energy_plant energy_fuel"),
        (r"タイヤ|ゴム|ブリヂストン|ミシュラン|\bt[iy]re|Goodyear|Michelin|Bridgestone|Pirelli", "chem_tire"),
        (r"リチウム|lithium|Albemarle", "quantum_mine quantum_powder"),
        (r"農薬|肥料|種子|fertili|potash|crop|pesticid|Corteva|Vylor|Nutrien|Mosaic|\bseeds?\b", "trade_wheat food_wheat"),
        (r"段ボール|包装|印刷|packag|corrugated|containerboard|Amcor|Smurfit|International Paper", "retail_box"),
        (r"製紙|パルプ|古紙|paper|pulp", "retail_box trade_yokohama"),
        (r"塗料|インキ|ペイント|paint|coating|Sherwin|Axalta|Akzo|PPG", "bio_tube1 bio_tube3"),
        (r"セメント|cement|Holcim|Cemex", "re_mixer re_dump"),
        (r"ガラス|硝子|glass|Corning", "light1 fiber"),
        (r"産業ガス|酸素|水素|窒素|Linde|Air Products|Air Liquide|industrial gas|hydrogen", "energy_lng trade_lng1"),
        (r"半導体|電子材料|レジスト|ウエハー|JSR|ＪＳＲ|信越|日東電工|semiconductor|photoresist|\bchips?\b|wafer|Qnity|Entegris", "chem_wafer chem_clean wafer1 bio_lab3 bio_tube2 bio_lab4"),
        (r"ナフサ|エチレン|石油化学|石化|原油|樹脂|naphtha|ethylene|petrochemical|Dow|Lyondell|BASF|resin", "energy_plant energy_fuel"),
        (r"繊維|東レ|帝人|東洋紡|textile|fib(?:er|re)", "chem_loom2 chem_loom1"),
        (r"株(?!式会社)|決算|純利益|営業利益|投資家|stocks?\b|shares|investors|earnings|profit", "chart1 chart2 newyork energy_plant energy_fuel"),
        (r"化学|素材|chemical|material", "bio_lab3 bio_tube2 bio_lab4 energy_plant energy_fuel"),
    ]], {}, "energy_plant trade_yokohama bio_tube1 chem_clean port".split()),
    "medical": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"介護報酬|診療報酬|厚労省|国会|政府|法案", "diet med_corridor1 med_corridor2"),
        (r"メディケア|メディケイド|Medicare|Medicaid|congress|senat|Obamacare", "capitol med_corridor2 whitehouse"),
        (r"FDA|訴訟|警告書|lawsuit|court|recall|回収", "gavel med_tools1 med_tools2"),
        (r"血糖|インスリン|glucose|insulin|CGM|Dexcom|デクスコム", "med_glucose"),
        (r"手術|ロボット|surg|robot|Intuitive|Stryker", "robot_surgery med_tools1 med_tools2"),
        (r"内視鏡|カテーテル|人工関節|テルモ|オリンパス|ニプロ|Medtronic|メドトロニック|Boston Scientific|Abbott|アボット|Edwards", "med_tools1 med_tools2 robot_surgery"),
        (r"画像|CT|MRI|フィリップス|ヘルシニアーズ|Philips|Healthineers|GE Health|imaging", "med_ct"),
        (r"検査|診断|遺伝子|研究|シスメックス|島津|diagnos|genom|Illumina|Labcorp|Quest", "bio_tube1 med_lab bio_tube2"),
        (r"介護|老人ホーム|訪問|障害福祉|nursing|home health", "med_corridor1 med_corridor2 med_ambulance"),
        (r"保険|insur|UnitedHealth|Humana|Cigna|Elevance|Centene|ユナイテッドヘルス", "newyork dollar med_corridor1"),
        (r"病院|hospital|HCA|Tenet", "med_corridor2 med_ambulance med_corridor1"),
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork tokyo1"),
    ]], {}, "med_corridor1 med_lab med_tools2 med_ct med_ambulance med_corridor2 bio_tube1 med_glucose".split()),
    "realestate": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"税制|減税|規制|法案|国交省|政府|\btax\b|congress|senat", "diet capitol tokyo1"),
        (r"住宅ローン|金利|日銀|利上げ|国債|mortgage|yields?|\bFed\b", "coins bank_yen bank_nihonbashi dollar"),
        (r"データセンター|data cent", "dcsite dc1 re_rebar"),
        (r"ショベル|建機|コマツ|日立建機|クボタ|excavator|Caterpillar|rental", "re_dig re_drill re_dump"),
        (r"道路|橋|トンネル|リニア|土木|舗装|\broads?\b|bridge|tunnel|infrastructure", "re_pave re_road1 re_road2 re_dump"),
        (r"セメント|砂利|鉄筋|資材|cement|aggregates|materials", "re_mixer re_dump re_rebar"),
        (r"再開発|渋谷|新宿|品川|八重洲|日本橋|redevelop", "re_crane1 re_crane2 re_crane3"),
        (r"ゼネコン|建設|工事|鹿島|大成|大林|清水|construction", "re_crane1 re_steel re_scaffold re_rebar re_crane3"),
        (r"中国|香港|恒大|万科|China|Hong Kong|Evergrande|Vanke", "shanghai beijing china"),
        (r"米住宅|米国|\bU\.?S\.?\b|homebuild|housing|home (?:sales|prices)|Lennar|Horton", "newyork re_rebar dollar"),
        (r"住宅|戸建|マンション|家賃|homes?\b", "re_roof1 re_roof2 re_scaffold tokyo2"),
        (r"株(?!式会社)|決算|ETF|REIT|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 tokyo1 re_crane3"),
        (r"オフィス|ビル|地価|賃料|不動産|office|property|real estate", "tokyo1 tokyo2 re_crane3 bank_manhattan"),
    ]], {}, "re_crane1 re_crane3 tokyo1 re_steel tokyo2 re_dig re_scaffold re_rebar".split()),
    "car": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"株|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork coins"),
        (r"提訴|訴訟|裁判|捜査|法案|lawsuit|probe|investigat|\bbills?\b", "gavel capitol"),
        (r"LiDAR|ＬｉＤＡＲ|センサー|レーダー|カメラ|sensor|radar|camera", "car_lidar1 car_lidar2"),
        (r"半導体|チップ|\bchips?\b|semiconductor", "car_ecu1 car_ecu2 die1"),
        (r"テスラ|Tesla|サイバーキャブ|cybercab|\bFSD\b", "car_ev car_inside car_charge"),
        (r"(?:日本|東京|国交省|都内).*(?:タクシー|バス)|日本交通|(?<![A-Za-z])GO(?![A-Za-z])|Tokyo|Japan", "car_taxi1 car_taxi2 car_taxi3"),
        (r"タクシー|taxi|Waymo|ウェイモ|Zoox|ズークス|Uber|ウーバー", "car_robotaxi car_lidar1 car_taxi1 car_lidar2 car_road"),
        (r"運転支援|手放し|ADAS|hands-free|driver assist", "car_inside car_road car_ev"),
        (r"電気自動車|充電|(?<![A-Za-z])EVs?(?![A-Za-z])", "car_charge car_ev"),
    ]], {}, "car_road car_lidar1 car_inside car_robotaxi car_ecu1".split()),
    "robot": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork coins"),
        (r"提訴|訴訟|法案|規制|lawsuit|probe|\bbills?\b|sanction|\bban\b|export", "gavel capitol port"),
        (r"手術|医療|病院|surg|medical|hospital", "robot_surgery"),
        (r"ロボット犬|四足|robot dog|quadruped|Boston Dynamics|ボストン・?ダイナミクス|\bSpot\b", "robot_dog3 robot_dog2 robot_dog4 robot_dog1"),
        (r"人型|ヒューマノイド|人間型|二足|humanoid|Optimus|オプティマス|Figure AI|Unitree|ユニツリー", "robot_human2 robot_human1 robot_android robot_dog3"),
        (r"物流|倉庫|搬送|配送|warehouse|logistic|Symbotic|Amazon", "robot_agv2 robot_agv1 robot_agv3 robot_port"),
        (r"減速機|モーター|部品|軸受|電池|actuator|motor|bearing|batter|supply chain|modules", "robot_bearing robot_servo robot_arm3"),
        (r"半導体|チップ|\bchips?\b|semiconductor|エヌビディア|Nvidia", "die1 board1 robot_arm1"),
        (r"工場|製造|産業用|協働|factory|factories|manufactur|industrial|ファナック|安川|川崎重工|Fanuc|Yaskawa|Kawasaki", "robot_line robot_arm2 robot_arm1 robot_arm3"),
    ]], {}, "robot_arm1 robot_agv2 robot_human1 robot_line robot_dog2 robot_servo".split()),
    "bio": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"株|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork coins"),
        (r"提訴|訴訟|裁判|特許|法案|lawsuit|probe|patent|\bbills?\b|senat|congress", "gavel capitol"),
        (r"関税|tariff|Trump|トランプ|White House", "whitehouse port"),
        (r"買収|提携|\bacqui|\bmerger|\bdeal\b", "dollar coins bio_reactor"),
        (r"iPS|ｉＰＳ|再生医療|細胞|\bcells?\b|CAR-T", "bio_dish bio_lab4"),
        (r"遺伝子|ゲノム|mRNA|抗体|核酸|\bgene\b|CRISPR|antibod", "bio_protein bio_lab4"),
        (r"肥満|糖尿|ワクチン|注射|obesity|weight-loss|GLP-1|insulin|vaccin|\bshots?\b", "bio_vial bio_tube1"),
        (r"工場|製造|受託|plant|manufactur|factory", "bio_reactor bio_vial"),
        (r"治験|臨床|\btrials?\b|\bphase\b|\bstud(?:y|ies)\b", "bio_tube1 bio_tube2 bio_tube3 bio_lab3"),
    ]], {}, "bio_lab3 bio_lab4 bio_tube1 bio_tube2 bio_tube3 bio_reactor bio_protein".split()),
    "ent": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork coins"),
        (r"提訴|訴訟|裁判|著作権|海賊版|規制|法案|lawsuit|\bsue[sd]?\b|copyright|antitrust|\bbills?\b", "gavel capitol"),
        (r"買収|統合|再編|\bacqui|\bmerger|takeover", "dollar coins ent_reel"),
        (r"ディズニーランド|ディズニーシー|テーマパーク|遊園地|theme park|amusement park|Six Flags|\bparks\b", "ent_wheel1 ent_wheel2 ent_fire"),
        (r"ゲームセンター|クレーンゲーム|アーケード|arcade", "ent_arcade ent_akiba1"),
        (r"ゲーム|スイッチ|Switch|プレイステーション|PlayStation|Xbox|Steam|\bgam(?:e|es|ing|ers?)\b|任天堂|Nintendo|Roblox", "ent_pad ent_keys ent_arcade ent_akiba2"),
        (r"アニメ|漫画|マンガ|キャラクター|グッズ|玩具|おもちゃ|VTuber|anime|manga|\btoys?\b", "ent_akiba1 ent_akiba2 ent_mic"),
        (r"ライブ|コンサート|ツアー|フェス|チケット|concert|\btours?\b|festival|ticket|Live Nation", "ent_live1 ent_live2 ent_live3 ent_hall ent_fire"),
        (r"音楽|楽曲|レコード|歌手|ストリーミング再生|music|\bsongs?\b|album|Spotify|record label", "ent_record ent_studio ent_piano ent_mixer ent_mic"),
        (r"映画|興行|劇場|配信|ドラマ|テレビ|放送|movie|film|box office|cinema|theater|streaming|Netflix|Disney|\bTV\b", "ent_reel ent_hall ent_mixer"),
    ]], {}, "ent_reel ent_pad ent_live1 ent_akiba1 ent_record ent_wheel1".split()),
    "space": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"宇宙(?:ごみ|ゴミ)|デブリ|アストロスケール|space (?:debris|junk)|Astroscale", "space_debris satellite"),
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork coins"),
        (r"ロケット|打ち上げ|打上げ|スターシップ|スペース[XＸ]|イプシロン|カイロス|\brockets?\b|\blaunch|Starship|Falcon|Rocket Lab", "space_rocket1 space_rocket2 space_rocket3 space_rocket4 space_heavy1 space_heavy2"),
        (r"衛星|スターリンク|satellite|Starlink", "space_smallsat1 space_clean1 space_smallsat2 space_clean2 space_smallsat3 satellite"),
        (r"月面|月着陸|月探査|宇宙船|宇宙ステーション|lunar|\bmoon\b|NASA|spacecraft|space station|Artemis", "satellite space_heavy1 space_heavy2 space_clean2"),
        (r"ドローン|無人機|\bdrones?\b|unmanned|autonomous", "space_drone2 space_drone4"),
        (r"戦闘機|空自|航空自衛隊|(?<![A-Za-z])GCAP|fighter|\bF-\d\d|\bjets?\b", "space_jet1 space_jet2"),
        (r"エンジン|チタン|材料|IHI|ＩＨＩ|engine|titanium|turbine", "space_blade space_jet2"),
        (r"予算|防衛費|安保|閣議|政府|増税|自衛隊|防衛省", "diet tokyo1 space_jet1"),
        (r"Pentagon|budget|congress|senat|Trump|トランプ|米国防|米議会|\bbills?\b", "capitol whitehouse"),
        (r"レーダー|ミサイル|防空|radar|missile", "space_radar space_jet1"),
        (r"潜水艦|護衛艦|軍艦|造船|submarine|warship|shipbuild|\bnavy\b", "ship port"),
    ]], {}, "space_rocket1 space_smallsat1 space_jet1 space_heavy1 space_clean1 space_rocket3 space_drone2".split()),
    "energy": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"電力株|株価|株高|株安|投資家|stocks?\b|shares|investors", "chart1 chart2 newyork coins"),
        (r"ウラン|核燃料|uranium|nuclear fuel|enrichment", "energy_fuel energy_nuc3"),
        (r"原発|原子力|再稼働|柏崎刈羽|核融合|フュージョン|nuclear|reactor|\bSMRs?\b|fusion", "nuclear energy_nuc1 energy_nuc2 energy_nuc3"),
        (r"データセンター|data cent(?:er|re)", "dc1 dc2 dcsite dc3"),
        (r"蓄電|電池|batter|storage", "energy_batt1 energy_batt2"),
        (r"地熱|geothermal", "energy_geo"),
        (r"風力|再エネ|再生可能|太陽光|\bwind\b|solar|renewable", "wind energy_wind1 energy_wind2"),
        (r"LNG|天然ガス|都市ガス|natural gas", "energy_lng"),
        (r"ガソリン|石油|原油|製油|gasoline|\boil\b|crude|refiner", "energy_pump"),
        (r"タービン|火力|turbine|gas[- ]fired|coal", "energy_turbine energy_plant"),
        (r"送電|変圧器|変電|系統|\bgrid\b|transformer|transmission|substation", "energy_line1 energy_line2 energy_trans energy_sub1 substation power1 power2"),
        (r"電気料金|電気代|electricity (?:price|bill)|power (?:price|bill)", "energy_meter"),
    ]], {}, "energy_line1 energy_line2 energy_trans energy_meter energy_turbine power1 power2 substation".split()),
    "cyber": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork coins"),
        (r"買収|統合|再編|\bacqui|\bmerger|takeover", "dollar coins cyber_vault2"),
        (r"起訴|逮捕|提訴|訴訟|裁判|lawsuit|charged|indict|arrest|sentenc", "gavel cyber_lock1"),
        (r"政府|自衛隊|警察庁|防衛省|能動的|閣議|国会|デジタル庁|経産省", "diet tokyo1 cyber_cam1"),
        (r"NSA|CISA|FBI|Pentagon|congress|senat|Trump|トランプ|White House|米政府", "capitol whitehouse"),
        (r"\bEU\b|欧州|Europe", "eu cyber_cam2"),
        (r"銀行|証券|金融|暗号資産|\bbanks?\b|crypto(?!graph)|financial", "cyber_vault1 cyber_vault2 dollar"),
        (r"暗号|電子証明書|認証|パスワード|quantum|encrypt|password|passkey|identity", "cyber_lock1 cyber_vault2 cyber_lock2"),
        (r"スマホ|アプリ|iPhone|Android|\bphones?\b", "phone laptop"),
        (r"クラウド|データセンター|サーバー|cloud(?!flare)|server|data cent", "dc1 dc2 dc3 network"),
        (r"脆弱性|ゼロデイ|vulnerab|zero[- ]day|patch|flaw|malware|マルウェア", "light1 light2 board1 laptop"),
        (r"ランサム|不正アクセス|攻撃|流出|漏|ransom|breach|hack|attack", "light2 light1 cyber_lock2 network cyber_cam2"),
    ]], {}, "light1 cyber_lock1 network cyber_cam1 light2 cyber_vault1 laptop cyber_lock2".split()),
    "quantum": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork coins"),
        (r"買収|統合|出資|\bacqui|\bmerger|takeover|\bstake\b", "dollar coins newyork"),
        (r"南鳥島|海底|深海|seabed|deep[- ]sea", "quantum_sea ship"),
        (r"磁石|モーター|magnet|motor", "quantum_motor robot_servo"),
        (r"鉱山|採掘|鉱床|\bmin(?:e|es|ing|er)\b", "quantum_mine"),
        (r"輸出|禁輸|中国|商務省|China|Beijing|export", "china port ship shanghai beijing"),
        (r"政府|首相|内閣府|経産省|予算|国会", "diet tokyo1"),
        (r"Pentagon|congress|senat|Trump|トランプ|White House|米政府", "capitol whitehouse"),
        (r"\bEU\b|欧州|Europe", "eu"),
        (r"レアアース|希土類|レアメタル|鉱物|rare[- ]earth|mineral", "quantum_powder quantum_mine quantum_motor port"),
        (r"暗号|encrypt|cryptograph|post[- ]quantum", "cyber_lock1 cyber_vault2 network"),
        (r"量子|quantum|qubit", "quantum_laser light1 fiber board1 die1 light2 cooling"),
    ]], {}, "quantum_laser quantum_powder light1 quantum_mine fiber quantum_motor board1".split()),
    "bank": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"日銀|日本銀行|Bank of Japan|\bBOJ\b", "bank_yen bank_nihonbashi tokyo1 tokyo2"),
        (r"FRB|ＦＲＢ|FOMC|ＦＯＭＣ|\bFed\b|Federal Reserve", "capitol dollar bank_manhattan"),
        (r"英中銀|英国|ロンドン|Bank of England|Barclays|HSBC|\bUK\b", "bank_boe eu"),
        (r"東証|日経平均|取引所グループ|Nikkei", "bank_tse chart1 tokyo1"),
        (r"保険|損保|生保|東京海上|insur", "bank_umbrella chart2 coins"),
        (r"カード|決済|キャッシュレス|ビザ|\bVisa\b|Mastercard|American Express|PayPal|credit card|payment", "bank_card phone"),
        (r"ビットコイン|暗号資産|ステーブルコイン|crypto|bitcoin|stablecoin", "phone cyber_vault2 coins"),
        (r"規制|訴訟|制裁|処分|lawsuit|regulat|senat|congress|settle|\bfined?\b", "gavel capitol cyber_vault1"),
        (r"トランプ|Trump|White House", "whitehouse capitol"),
        (r"欧州|\bEU\b|Europe|ドイツ|Deutsche|UBS|BNP", "eu bank_boe"),
        (r"シンガポール|DBS|Singapore", "singapore"),
        (r"中国|香港|China|Hong Kong", "shanghai chart2"),
        (r"地銀|地方銀行|統合|合併|merger|\bacqui", "bank_nihonbashi cyber_vault1 coins bank_yen"),
        (r"JPモルガン|ゴールドマン|モルガン・スタンレー|バンク・オブ|米銀|ウォール街|JP ?Morgan|Goldman|Morgan Stanley|Bank of America|Wells Fargo|Citigroup|Wall Street", "bank_nyse bank_manhattan newyork cyber_vault2 dollar"),
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork bank_nyse"),
        (r"円|金利|国債|yen|yields?", "bank_yen coins dollar"),
    ]], {}, "coins bank_yen cyber_vault1 bank_nihonbashi dollar bank_manhattan tokyo2 cyber_vault2".split()),
    "retail": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"すし|寿司|スシロー|くら寿司|はま寿司|sushi", "retail_sushi retail_kitchen"),
        (r"マクドナルド|ハンバーガー|モスバーガー|バーガー|McDonald|burger|Chipotle|Wendy", "retail_burger retail_kitchen"),
        (r"消費税|減税|レジ|\btax\b", "retail_register diet retail_vege coins"),
        (r"関税|最高裁|訴訟|裁判|tariff|lawsuit|court", "gavel port capitol"),
        (r"通販|ＥＣ|(?<![A-Za-z])EC(?![A-Za-z])|アマゾン|配送|宅配|ZOZO|メルカリ|アスクル|楽天|Amazon|e-commerce|online|delivery|eBay|Shopee|Temu", "retail_box phone retail_street"),
        (r"外食|牛丼|ファミレス|居酒屋|ラーメン|カフェ|コーヒー|すかいらーく|ゼンショー|吉野家|サイゼリヤ|restaurant|Starbucks|coffee|dining|pizza", "retail_restaurant retail_kitchen retail_bread"),
        (r"百貨店|高島屋|三越|伊勢丹|大丸|免税|インバウンド|訪日|高級ブランド|department store|Macy|luxury|LVMH|Herm", "retail_mall retail_street retail_clothes2"),
        (r"衣料|アパレル|ユニクロ|ファストリ|ファーストリテイリング|しまむら|ワークマン|無印|良品計画|Uniqlo|Inditex|Zara|H&M|Nike|Adidas|Lululemon|apparel|fashion|cloth", "retail_clothes1 retail_clothes2"),
        (r"野菜|果物|コメ|食品|食料|米価|grocer|food", "retail_vege retail_fruit retail_bread retail_shelf"),
        (r"スーパー|コンビニ|イオン|セブン|ドラッグ|ドンキ|トライアル|Walmart|Costco|Target|Kroger|supermarket", "retail_shelf retail_fruit retail_vege retail_bread"),
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork retail_street"),
        (r"消費|物価|統計|年末商戦|holiday|consumer|spending|retail sales", "retail_street retail_mall retail_register"),
    ]], {}, "retail_street retail_shelf retail_mall retail_fruit retail_box retail_register retail_clothes2".split()),
    "trade": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"スエズ|紅海|ホルムズ|海峡|運河|パナマ|Suez|Red Sea|Hormuz|canal|strait", "trade_crane1 trade_barge port"),
        (r"造船|ドック|船台|shipbuild|shipyard", "trade_yard trade_crane2"),
        (r"LNG|ＬＮＧ|液化天然ガス", "trade_lng1 trade_lng2"),
        (r"タンカー|原油|石油|tanker|crude|\boil\b", "trade_tanker1 trade_tanker2 trade_lng1"),
        (r"ばら積み|バルチック|dry bulk|bulker|Baltic", "trade_wheat ship trade_yokohama"),
        (r"鉄鉱石|iron ore|BHP|リオ・?ティント|Rio Tinto|ヴァーレ|\bVale\b", "quantum_mine port"),
        (r"石炭|原料炭|\bcoal\b", "quantum_mine trade_crane2"),
        (r"銅|非鉄|copper|Freeport|グレンコア|Glencore", "quantum_mine coins"),
        (r"金(?:価格|相場|先物)|gold|Newmont|Barrick", "coins dollar"),
        (r"関税|規制|制裁|訴訟|tariff|sanction|USTR|lawsuit|court", "gavel port capitol"),
        (r"トランプ|Trump|White House", "whitehouse capitol"),
        (r"物流|宅配|倉庫|トラック|ヤマト|佐川|日本通運|NIPPON EXPRESS|フェデックス|logistics|truck|FedEx|\bUPS\b|DHL|parcel", "retail_box trade_yokohama retail_box"),
        (r"商社|三菱商事|三井物産|伊藤忠|住友商事|丸紅|豊田通商|双日|兼松|trading house|Mitsubishi Corp|Mitsui & Co|Itochu|Marubeni", "tokyo1 tokyo2 bank_nihonbashi"),
        (r"コンテナ|海運|運賃|郵船|商船三井|川崎汽船|マースク|container|freight|shipping|Maersk|Hapag", "trade_crane1 trade_barge trade_crane2 port ship"),
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork tokyo1"),
    ]], {}, "trade_crane1 trade_yokohama trade_crane2 trade_wheat trade_tanker2 trade_barge ship".split()),
    "food": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"消費税|減税|増税|たばこ税|酒税|\btax\b", "coins diet retail_register"),
        (r"関税|訴訟|裁判|tariff|lawsuit|court", "gavel port capitol"),
        (r"化粧品|日用品|洗剤|歯|おむつ|花王|資生堂|ライオン|ユニ・?チャーム|コーセー|cosmetics|beauty|Procter|P&G|Unilever|Colgate|Kimberly|Lauder|Or[eé]al", "food_tooth retail_shelf retail_box"),
        (r"コーヒー|coffee|Keurig|Starbucks|ネスレ|Nestl", "food_coffee"),
        (r"カカオ|チョコ|菓子|cocoa|chocolate|Hershey|Mondelez|candy|snack|明治|森永|グリコ|カルビー", "food_choco retail_shelf"),
        (r"ウイスキー|焼酎|spirits|whisk|Diageo|Pernod|Brown-Forman|酒税|酒類|サントリー", "food_whisky food_wine"),
        (r"ワイン|ビール|アサヒ|キリン|サッポロ|beer|wine|Heineken|InBev|Constellation", "food_wine food_whisky"),
        (r"飲料|自販機|伊藤園|コカ・コーラ|ペプシ|Coca-Cola|Pepsi|soda|beverage", "food_vending food_cola"),
        (r"乳業|牛乳|チーズ|乳価|生乳|雪印|ヤクルト|dairy|cheese|milk|Danone", "food_cheese"),
        (r"水産|魚|マグロ|まぐろ|ニッスイ|マルハ|Umios|極洋|fish|seafood", "food_fish"),
        (r"小麦|製粉|パン|大豆|穀物|wheat|corn|soy|grain|Bunge|Archer", "food_wheat retail_bread"),
        (r"即席|ラーメン|カップ|日清食|東洋水産|三養|noodle|ramen|Nissin|Samyang", "food_noodle"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork retail_shelf"),
        (r"食品|値上げ|物価|food|inflation|prices?\b", "retail_shelf retail_vege food_noodle food_wheat"),
    ]], {}, "retail_shelf food_vending food_wheat food_noodle food_coffee food_fish food_choco food_cheese".split()),
    "rail": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"合併|審査|訴訟|規制|政府|国交省|認可|関税|merger|lawsuit|court|regulat|\bSTB\b|tariff", "gavel rail_freight capitol rail_track"),
        (r"燃油|燃料|原油|jet fuel|\boil\b", "air_engine air_wing air_wing2"),
        (r"空港|airport|羽田|成田|関空", "air_port air_wing2"),
        (r"航空|JAL|ANA|ＪＡＬ|ＡＮＡ|LCC|スカイマーク|airline|flight|Delta|Boeing|Ryanair|Lufthansa|Qantas|airfare", "air_wing air_wing2 air_port air_engine"),
        (r"クルーズ|cruise|Carnival|Royal Caribbean", "ship port"),
        (r"ホテル|旅館|宿泊|民泊|hotel|Airbnb|Marriott|Hilton|Hyatt", "trip_ryokan newyork retail_street"),
        (r"バス|タクシー|\bbus\b", "rail_bus rail_station"),
        (r"貨物|Union Pacific|Norfolk|CSX|Canadian|freight|railroad", "rail_freight rail_track"),
        (r"新幹線|リニア|JR|ＪＲ|鉄道|私鉄|地下鉄|メトロ|電鉄|駅|rail|train", "rail_station rail_track tokyo2 tokyo1"),
        (r"訪日|インバウンド|観光|旅行|travel|touris", "trip_ryokan retail_street air_port rail_station"),
        (r"株(?!式会社)|決算|ETF|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork tokyo1"),
    ]], {}, "rail_station air_wing trip_ryokan rail_track air_port rail_bus air_wing2 tokyo2".split()),
    "steel": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"関税|無税枠|規制|制裁|不当廉売|ダンピング|tariff|quota|dumping|duties|sanction|lawsuit|court", "steel_coil steel_rail gavel port capitol"),
        (r"トランプ|Trump|White House", "whitehouse capitol steel_coil steel_rail"),
        (r"スクラップ|リサイクル|scrap|recycl", "steel_mill steel_rebar steel_rail"),
        (r"電炉|electric arc|東京製鉄|共英|Nucor|ニューコア|Steel Dynamics", "steel_rebar steel_rail steel_mill steel_mill steel_coil"),
        (r"高炉|製鉄所|blast furnace|steelworks", "steel_mill steel_mill steel_coil"),
        (r"アルミ|alumini?um|UACJ|ＵＡＣＪ|日軽金|日本軽金属|Alcoa|アルコア|Hydro|Novelis", "steel_ingot"),
        (r"銅|copper|亜鉛|zinc|Aurubis", "steel_mill steel_ingot"),
        (r"鉄鉱石|原料炭|石炭|iron ore|coking coal|met(?:allurgical)? coal", "steel_ore"),
        (r"鋼管|パイプ|pipe|tube|Tenaris|Vallourec", "steel_coil"),
        (r"H形鋼|形鋼|鉄筋|鉄骨|建設|beam|rebar|construction", "steel_rebar steel_coil steel_rail"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings|profit", "chart1 chart2 steel_mill steel_coil newyork"),
        (r"鋼板|鋼材|薄板|厚板|値上げ|\bpric", "steel_coil steel_rail steel_rebar"),
    ]], {}, "steel_mill steel_coil steel_coil steel_rail steel_mill steel_rebar steel_rebar steel_rail steel_coil".split()),
    "software": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"裁判|訴訟|提訴|判決|独占禁止|独禁|関税|lawsuit|court|antitrust|\bsue[sd]?\b|tariff", "gavel capitol"),
        (r"\bEU\b|欧州|Europe|Brussels", "eu"),
        (r"トランプ|Trump|White House", "whitehouse capitol"),
        (r"iPhone|アイフォ|スマホ|アプリ|smartphone|app store|\bapps?\b|Snap|Reddit|Pinterest|LINE", "phone soft_phone1 soft_phone2 soft_phone3"),
        (r"カメラ|キヤノン|ニコン|Canon|Nikon", "ent_reel soft_office"),
        (r"複合機|プリンター|印刷|リコー|コニカ|ブラザー|TOPPAN|printer", "soft_office tokyo2"),
        (r"半導体|シノプシス|ケイデンス|Synopsys|Cadence|Cerebras|chips?\b", "cpu die1 board1"),
        (r"データセンター|サーバー|クラウド|data center|cloud|Snowflake|Datadog|Oracle", "dc1 dc2 network"),
        (r"ハードディスク|SSD|ストレージ|Seagate|Western Digital|NetApp|storage", "dc3 ssd"),
        (r"求人|人材|リクルート|パーソル|コンサル|アクセンチュア|Accenture|consult|layoffs?|job", "soft_office tokyo2"),
        (r"広告|電通|博報堂|\bads?\b|advertis", "soft_office phone"),
        (r"インド|Infosys|Wipro|Tata Consultancy", "india"),
        (r"中国|美団|快手|Lenovo|Meituan|Kuaishou|Chinese", "shanghai china"),
        (r"韓国|ネイバー|カカオ|Naver|Kakao", "seoul korea"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings", "chart1 chart2 newyork soft_code"),
        (r"ソフト|SaaS|システム|AI|ＡＩ|software", "soft_code soft_desk laptop"),
        (r"アップル|グーグル|マイクロソフト|Apple|Google|Microsoft|Salesforce|Adobe", "siliconvalley laptop soft_desk"),
    ]], {}, "soft_office soft_code soft_desk laptop siliconvalley network dc1 soft_phone2".split()),
    "water": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"超純水|半導体|ultrapure|semiconductor|\bchips?\b", "chem_wafer chem_clean fab1"),
        (r"PFAS|ＰＦＡＳ|水質|EPA|contamin|forever chemical|drinking water", "bio_tube1 bio_lab3 water_cover water_plant"),
        (r"下水|sewer|sewage|wastewater", "water_manhole water_plant water_manhole water_cover"),
        (r"水道管|管路|漏水|老朽|耐震|\bpipes?\b|\bmains?\b", "water_dig water_cover water_valve water_cover"),
        (r"淡水化|desalination", "water_plant water_valve water_plant"),
        (r"ポンプ|排水|酉島|鶴見|荏原|pump|stormwater|drainage", "water_valve water_plant water_valve water_cover"),
        (r"料金|値上げ|\bbills?\b|\brates?\b", "water_cover water_plant energy_meter water_cover"),
        (r"メーター|検針|meter", "energy_meter water_cover"),
        (r"ダム|貯水|渇水|drought|reservoir|scarcity", "water_dam"),
        (r"予算|国会|法改正|国交省", "diet water_manhole water_cover"),
        (r"Ofwat|Thames|Severn Trent|United Utilities|英国|\bUK\b", "bank_boe water_cover water_plant"),
        (r"工事|受注|施工|contract|construction", "re_dig water_dig water_cover re_road1"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings|profit", "chart1 chart2 newyork water_plant water_valve"),
        (r"浄水|水処理|water", "water_plant water_valve water_cover water_plant water_valve water_cover"),
    ]], {}, "water_plant water_valve water_dig water_cover water_cover water_plant water_valve water_plant water_valve water_cover water_dam".split()),
    "machine": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"関税|トランプ|USTR|tariff|Trump", "port ship capitol whitehouse"),
        (r"工作機械|牧野フライス|オークマ|アマダ|森精機|ツガミ|machine tool|Sandvik", "mk_shop mk_shop2 mk_mill mk_shop mk_sprocket"),
        (r"電動工具|マキタ|power tool|Makita|Stanley Black", "mk_mill"),
        (r"計測|横河|堀場|アズビル|センサー|Honeywell|ハネウェル|Emerson|sensor", "mk_shop robot_line robot_bearing mk_mill mk_shop robot_line robot_bearing mk_mill"),
        (r"電子部品|コネクタ|コンデンサ|ヒロセ|村田製作所|太陽誘電|ミネベア|component|connector|Amphenol|Jabil", "capacitor board1 board2"),
        (r"シマノ|自転車|Shimano|bicycle", "mk_bike mk_sprocket"),
        (r"アシックス|ミズノ|ランニング|シューズ|Deckers|On Holding|Asics|footwear|shoe", "mk_shop robot_line robot_bearing mk_mill"),
        (r"スポーツ|ヨネックス|ゴールドウイン|テニス|sport", "mk_shop robot_line robot_bearing mk_mill mk_shop robot_line robot_bearing mk_mill"),
        (r"文具|三菱鉛筆|パイロット|コクヨ|pen maker", "sv_pen"),
        (r"家具|オカムラ|イトーキ|furniture", "mk_shop robot_line robot_bearing mk_mill soft_office"),
        (r"時計|セイコー|シチズン|Swatch|watch", "mk_watch1 mk_watch2"),
        (r"自動車|新車|スズキ|マツダ|日産|ホンダ|トヨタ|SUBARU|三菱自|部品|automaker|carmaker|auto (?:parts|supplier)|Ferrari|truck|vehicle", "mk_car mk_engine mk_engine2 car_road car_inside"),
        (r"軸受|ベアリング|歯車|bearing|gear", "robot_bearing mk_sprocket"),
        (r"自動化|ロボット|automation|robot", "robot_arm1 robot_line robot_arm2"),
        (r"データセンター|data cent", "dc1 dc2"),
        (r"中国|China", "china shanghai"), (r"インド|India", "india"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings|profit", "chart1 chart2 tokyo1 newyork"),
        (r"受注|設備投資|工場|orders|factory|plant", "mk_mill mk_shop mk_shop mk_shop2 robot_line"),
    ]], {}, "mk_sprocket mk_mill mk_shop mk_shop mk_shop2 mk_shop robot_line robot_bearing mk_mill mk_engine mk_engine2 mk_car".split()),
    "service": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"FTC|裁判|訴訟|antitrust|lawsuit", "gavel capitol"),
        (r"塾|予備校|受験|入試|共通テスト|東進|tutor", "sv_class1 sv_class2 sv_class2 sv_class1 sv_meet soft_office soft_desk"),
        (r"教育|学研|educat|college|Coursera|Duolingo", "sv_meet soft_office soft_desk sv_class2 sv_class1"),
        (r"保育|子ども|こども|child ?care|Bright Horizons", "sv_park"),
        (r"葬|funeral", "sv_flower"),
        (r"ブライダル|結婚|wedding", "sv_ring sv_ring2 sv_ring2 sv_ring"),
        (r"フィットネス|ジム|スポーツクラブ|カーブス|RIZAP|ＲＩＺＡＰ|ザップ|gym|fitness", "sv_gym sv_dumbbell sv_dumbbell"),
        (r"スキー|リゾート|Vail|ski", "sv_ski1 sv_ski2"),
        (r"美容|hair", "sv_meet soft_office soft_desk"),
        (r"警備|セコム|ALSOK|ＡＬＳＯＫ|security", "cyber_cam1 cyber_cam2"),
        (r"清掃|ダスキン|害虫|Rollins|Rentokil|pest|clean", "sv_clean"),
        (r"M&A|Ｍ＆Ａ|仲介|買収|merger|acqui", "sv_hand sv_pen sv_meet sv_meet2"),
        (r"建設|技能実習|育成就労", "sv_meet soft_office soft_desk re_scaffold"),
        (r"雇用統計|米国の雇用|payroll|jobs report|jobless|labor market|unemployment", "newyork capitol dollar"),
        (r"有効求人|失業率|人手不足|派遣|人材|採用|staffing|hiring|worker", "soft_desk soft_office sv_meet sv_meet2"),
        (r"厚労省|文科省|国会|法改正", "diet"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings|profit", "chart1 chart2 tokyo1 newyork"),
    ]], {}, "sv_meet sv_meet2 soft_office sv_meet soft_office soft_desk sv_hand sv_pen tokyo2".split()),
    "telecom": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"オークション|周波数|電波|基地局|鉄塔|spectrum|auction|tower|C-band|5G|５Ｇ|6G", "tc_mast1 tc_mast2"),
        (r"テレビ|放送|フジ|broadcast|TV |Nexstar|Sinclair|Tegna", "tc_camera1 tc_camera2"),
        (r"ラジオ|radio|iHeart", "tc_radio"),
        (r"衛星|スターリンク|satellite|Globalstar|Starlink", "satellite satellite"),
        (r"海底ケーブル|subsea", "ship tc_cable1 tc_cable2 tc_cable3"),
        (r"光回線|光ファイバー|光通信|fiber|optical|Ciena|Lumentum|broadband", "fiber tc_cable1 tc_cable2 tc_cable3"),
        (r"データセンター|Equinix|エクイニクス|Digital Realty|data cent", "dc1 dc2 dc3"),
        (r"ルーター|ネットワーク|障害|router|network|outage", "tc_cable1 tc_cable2 tc_cable3 network"),
        (r"料金|携帯|ドコモ|KDDI|ソフトバンク|楽天|Verizon|T-Mobile|AT&T|wireless|subscriber", "tc_phone1 tc_phone2 tc_phone3 phone"),
        (r"総務省|国会|法", "diet"),
        (r"FCC|antitrust|court|裁判", "capitol gavel"),
        (r"中国|China", "china shanghai"),
        (r"韓国|SK Telecom|KT ", "seoul korea"),
        (r"欧州|Vodafone|Deutsche|Ericsson|Nokia", "eu"),
        (r"インド|India|Airtel", "india"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings|profit", "chart1 chart2 tokyo1 newyork"),
    ]], {}, "tc_mast1 tc_mast2 tc_cable1 tc_cable2 tc_cable3 satellite network".split()),
    "auto": ([(re.compile(p, re.I), v.split()) for p, v in [
        (r"関税|トランプ|USTR|tariff|Trump", "port trade_yokohama port capitol whitehouse"),
        (r"二輪|バイク|ヤマハ発|カワサキ|ハーレー|motorcycle|Harley", "au_moto1 au_moto2 au_moto3 au_moto4"),
        (r"トラック|いすゞ|日野|ふそう|アーチオン|truck|Paccar|Daimler Truck", "car_road"),
        (r"中古車|ネクステージ|IDOM|ガリバー|used[- ]car|Carvana|CarMax|dealer", "au_lot1 au_lot2"),
        (r"タイヤ|ブリヂストン|住友ゴム|横浜ゴム|tire|Goodyear|Bridgestone", "chem_tire"),
        (r"ランプ|小糸|スタンレー|ライト|headl", "au_light1 au_light2"),
        (r"ブレーキ|曙|Brembo|brake", "au_brake"),
        (r"EV|ＥＶ|電気自動車|充電|テスラ|BYD|electric|Tesla", "car_ev car_charge"),
        (r"電池|batter", "energy_batt1 energy_batt2"),
        (r"オートバックス|イエローハット|整備|用品|AutoZone|O'Reilly|parts", "mk_engine2 au_wheel1 au_wheel2"),
        (r"生産|工場|増産|減産|production|factory|plant", "robot_line robot_line"),
        (r"部品|デンソー|アイシン|supplier|BorgWarner|Valeo", "mk_engine mk_engine2 au_steer1 au_steer2"),
        (r"輸出|export", "port trade_yokohama"),
        (r"中国|China|Geely", "china shanghai beijing"),
        (r"インド|India|Maruti|Tata|Mahindra", "india"),
        (r"韓国|Hyundai|Kia", "seoul"),
        (r"欧州|EU|Volkswagen|BMW|Mercedes|Renault|Stellantis", "eu"),
        (r"税制|自動車税|重量税|国会", "diet"),
        (r"株(?!式会社)|決算|投資家|stocks?\b|shares|investors|earnings|profit", "chart1 chart2 tokyo1 newyork"),
    ]], {}, "mk_car robot_line au_steer1 au_steer2 au_wheel1 au_wheel2 car_road".split()),
}


def credits() -> dict:
    return json.loads((DIR / "credits.json").read_text(encoding="utf-8"))


def _tables(industry: str) -> tuple[list, dict, list[str]]:
    """その業種の（言葉の表、話題ごとの画像、どれにも当たらないときの画像）。"""
    return (RULES, TOPICS, CHIP.split()) if industry == "chip" else INDUSTRY_TABLES[industry]


def credits_for(industry: str) -> dict:
    """その業種のページに出ることがある写真の作者と出典。"""
    rules, topics, rest = _tables(industry)
    used = {n for _, v in rules for n in v} | {n for v in topics.values() for n in v} | set(rest)
    return {k: v for k, v in credits().items() if k in used}


def candidates(title: str, topic: str, industry: str = "chip") -> list[str]:
    rules, topics, rest = _tables(industry)
    for pat, names in rules:
        if pat.search(title):
            return names
    return topics.get(topic) or rest


def assign(items: list[dict], trans: dict, industry: str = "chip") -> dict[str, str]:
    """見出しのURL→画像の名前。古い順に決めるので、新しい見出しが増えても前の画像は変わりにくい。"""
    out: dict[str, str] = {}
    recent: list[str] = []
    for i in sorted(items, key=lambda i: (i["seen"], i["url"])):
        names = candidates(f'{trans.get(i["url"], "")} {i["title"]}', i["topic"], industry)
        start = int(hashlib.md5(i["url"].encode()).hexdigest(), 16) % len(names)
        order = names[start:] + names[:start]
        # 使っていないもの → 使ったのがいちばん前のもの、の順に選ぶ
        pick = min(order, key=lambda n: recent[::-1].index(n) * -1 if n in recent else -KEEP_APART - 1)
        out[i["url"]] = pick
        recent = (recent + [pick])[-KEEP_APART:]
    return out
