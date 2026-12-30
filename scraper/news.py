"""AI半導体のニュースの見出しを集めて docs/data/news.json に残し、docs/news.html を作る。

出どころは GDELT プロジェクト（https://www.gdeltproject.org/）の公開データ。世界のニュースを15分ごとに
まとめたファイルで、出典を示せば商用でも無料で使える。Google ニュースのRSSは個人の利用に限られるので使わない。
載せるのは見出し・媒体名・元記事へのリンクだけで、本文や要約は載せない。

使い方:
    python -m scraper.news            # 前回の続きから取り込み、ページを作る
    python -m scraper.news --no-fetch # 取り込まず、いまの news.json からページだけ作り直す
"""
from __future__ import annotations

import html
import io
import json
import re
import sys
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from scraper import news_images
from scraper.pages import BRAND, DOCS, DOW, INDUSTRY_NAV, JST, ROOT, SITE, esc, page_shell

CONFIG = ROOT / "news_config.json"
COMPANIES = ROOT / "companies.json"
STORE = DOCS / "data" / "news.json"
DIGEST = DOCS / "data" / "digest.json"   # 今日のポイント（scraper/digest.py を参照）
TRANS = DOCS / "data" / "news_ja.json"   # 英語の見出しの日本語訳 {URL: 訳}
IMPORTANCE = DOCS / "data" / "news_importance.json"   # 見出しの重要度 {URL: 3（大）・2（中）・1（小）}
IMP_NAME = {3: "大", 2: "中", 1: "小"}
MIN_DAY = 3   # 中以上がこれより少ない日は、「小」も足してこの本数まで載せる
NEW_MAX = 5   # まだ重要度が付いていない見出しを「新着」として載せる本数
PAGE = DOCS / "news.html"

BASE = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/"   # data.gdeltproject.org の実体（https で読める）
FEEDS = {   # 名前: (最新ファイルの案内, ファイル名の終わり)。translation は英語以外のニュース
    "en": ("lastupdate.txt", ".gkg.csv.zip"),
    "ja": ("lastupdate-translation.txt", ".translation.gkg.csv.zip"),
}
STEP = timedelta(minutes=15)
LOOKBACK = timedelta(hours=48)   # 初回と、長く止まっていたときにさかのぼる長さ
KEEP = timedelta(days=7)
TS = "%Y%m%d%H%M%S"

# ---------- どの見出しを載せるか ----------
CORE_JA = re.compile(r"半導体|データセンター|HBM|DRAM|NAND|GPU(?!S)|ラピダス|Rapidus|AIチップ|AIサーバー|先端パッケージ|露光装置|ファウンドリ", re.I)
CORE_EN = re.compile(r"\bsemiconductors?\b|\bchips?\b|\bchip-?mak|\bHBM\d*\b|\bDRAM\b|\bNAND\b|\bGPUs?\b|\bdata cent(?:er|re)s?\b|\bfoundry\b|\bAI (?:server|accelerator)s?\b", re.I)
NOISE = re.compile(
    # 調査会社の宣伝・通販・ゲーム機器・食べ物のチップなど
    r"市場規模|市場調査|市場動向|マーケットリサーチ|年平均成長率|CAGR|意識調査|キャンペーン|発売記念|ゲーミング|グラボ|グラフィックボード|"
    r"GeForce|Radeon|\bRTX\b|\bDLSS\b|\bFSR\b|\bgam(?:e|es|er|ers|ing)\b|laptop|modder|\bGPU monitor|\d+% off|\bdeals?\b.*\b(?:off|save|sold out)\b|"
    r"recipe|chipotle|potato|chocolate|poker|casino|Price, Quote|Jim Cramer|horoscope|NVIDIA drivers?\b", re.I)
PR_URL = re.compile(r"/(?:prwire|pr|release|releases|press_release|pressrelease)/", re.I)

TOPICS = [   # 上から順に、最初に当てはまったものにする
    ("規制・政策", re.compile(r"規制|輸出管理|法案|制裁|関税|議会|上院|下院|商務長官|補助金|密輸|流用|トランプ|"
                          r"\bexport(?:s|ed)?[ -](?:control|curb|restrict|ban|law|bill|legislation|polic|rule|to China)|\bbills?\b|senat|congress|lawmaker|\bcurbs?\b|restrict|tariff|sanction|entity list|blacklist|smuggl|legislation|Trump|\bban\b|MATCH Act", re.I)),
    ("株価・決算", re.compile(r"株(?!主)|日経平均|決算|業績|増益|減益|最高益|上方修正|下方修正|"
                          r"\bstocks?\b|\bshares?\b|wall street|earnings|profits?\b|revenue|investors?\b|sell-?off|rally|\bETFs?\b|markets?\b shrug", re.I)),
    ("メモリ", re.compile(r"HBM|DRAM|NAND|メモリ|キオクシア|ハイニックス|マイクロン|\bmemory\b|hynix|micron|kioxia", re.I)),
    ("データセンター・電力", re.compile(r"データセンター|電力|冷却|data cent(?:er|re)|\bpower grid|cooling|energy", re.I)),
    ("製造・装置", re.compile(r"TSMC|ファウンドリ|工場|製造装置|量産|パッケージ|ラピダス|Rapidus|露光|foundry|\bfabs?\b|packaging|wafer|equipment|\bASML\b|lithograph|manufactur|production", re.I)),
]
OTHER_TOPIC = "製品・企業"
TOPIC_ORDER = [t for t, _ in TOPICS] + [OTHER_TOPIC]

# 自動運転のニュース。会社名だけでは新車の話まで入って広すぎるので、自動運転の言葉がある見出しだけを載せる
CAR_JA = re.compile(r"自動運転|無人運転|ロボタクシー|無人タクシー|運転支援|先進運転|LiDAR|ＬｉＤＡＲ|ADAS|ウェイモ|Waymo|ティアフォー|モービルアイ|ズークス", re.I)
CAR_EN = re.compile(r"\brobo-?tax(?:i|is|ies)\b|\bself-driving\b|\bdriverless\b|\bautonomous (?:vehicle|driving|car|truck|taxi|ride)|\bWaymo\b|\bZoox\b|\bMobileye\b|\bADAS\b|\blidar\b|\bFull Self-Driving\b|\bFSD\b|\bcybercabs?\b|\bhands-free driving\b", re.I)
CAR_TOPICS = [
    ("規制・安全", re.compile(r"規制|許可|認可|法案|法改正|国交省|警察|事故|衝突|リコール|安全|調査|"
                         r"regulat|\bbills?\b|senat|congress|lawmaker|\bNHTSA\b|\bDMV\b|crash|collision|recall|\bsafety\b|lawsuit|\bsued?\b|probe|investigat|permit|approv|police|\bban\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("無人タクシー・バス", re.compile(r"タクシー|バス|トラック|配送|物流|tax(?:i|is|ies)\b|\bbus(?:es)?\b|shuttle|truck|freight|deliver|ride-?hail|Waymo|Zoox|Uber|Lyft|cybercab", re.I)),
    ("半導体・センサー", re.compile(r"半導体|チップ|センサー|LiDAR|カメラ|\bchips?\b|semiconductor|sensor|lidar|radar|camera", re.I)),
    ("車・運転支援", re.compile(r"新型|搭載|運転支援|レベル|\bADAS\b|\bFSD\b|Full Self-Driving|hands-free|driver assist|Level [234]|model", re.I)),
]

# フィジカルAIのニュース。掃除ロボットの安売りや「ロボット審判」のような話は載せない
ROBOT_JA = re.compile(r"フィジカルAI|フィジカルＡＩ|ヒューマノイド|人型ロボ|人間型ロボ|二足歩行|四足歩行ロボ|産業用ロボ|協働ロボ|物流ロボ|搬送ロボ|配膳ロボ|手術支援ロボ|自律ロボ|ロボット(?:開発|向け|事業|工場|メーカー|産業|基盤モデル|大手|新興|株|導入|市場|量産)|オプティマス|ファナック|安川電機|ユニツリー|宇樹|ボストン・?ダイナミクス")
ROBOT_EN = re.compile(r"\bphysical AI\b|\bembodied AI\b|\bhumanoids?\b|\bindustrial robots?\b|\bwarehouse robot|\brobotics\b|\brobot(?:s|ic)? (?:maker|startup|factory|arm|dog|worker|surgery)|\bcobots?\b|\bsurgical robot|\bUnitree\b|\bBoston Dynamics\b|\bFigure AI\b|\bOptimus\b(?! Prime)|\bFanuc\b|\bYaskawa\b|\bSymbotic\b", re.I)
ROBOT_NOISE = re.compile(r"掃除機|ロボット審判|ガンダム|競馬|ドローンショー|大会|コンテスト|ロボコン|映画|アニメ|おもちゃ|\bvacuums?\b|\bumpire|\bhigh school\b|\bstudents?\b|\bteam wins\b|\bcompetition\b|\bmovie\b|\btoys?\b|\bOptimus Prime\b|\bTransformers?\b", re.I)
ROBOT_TOPICS = [
    ("規制・政策", re.compile(r"規制|法案|政府|補助|経産省|戦略|安全保障|関税|制裁|regulat|\bbills?\b|senat|congress|lawmaker|government|tariff|sanction|restrict|\bban\b|national security|policy", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("人型ロボット", re.compile(r"ヒューマノイド|人型|人間型|二足|オプティマス|ユニツリー|humanoid|Optimus|Unitree|Figure AI|1X\b|Apptronik|Agility", re.I)),
    ("工場・物流", re.compile(r"工場|製造|物流|倉庫|搬送|産業用|協働|ファナック|安川|factory|factories|manufactur|warehouse|logistic|industrial|cobot|Fanuc|Yaskawa|Symbotic|Amazon", re.I)),
    ("医療・サービス", re.compile(r"手術|医療|介護|配膳|農業|建設|surg|medical|hospital|\bcare\b|restaurant|delivery|farm|construction", re.I)),
    ("頭脳・部品", re.compile(r"基盤モデル|半導体|センサー|減速機|モーター|部品|エヌビディア|foundation model|\bchips?\b|sensor|actuator|motor|Nvidia|world model", re.I)),
]

# 創薬のニュース。「薬」だけだと薬物事件やドラッグストアの話まで入るので、新薬・治験・製薬会社の言葉で選ぶ
BIO_JA = re.compile(r"創薬|製薬|新薬|治験|臨床試験|医薬品|バイオ医薬|抗体医薬|抗がん剤|がん治療薬|治療薬|肥満症|認知症薬|アルツハイマー|ｉＰＳ|(?<![A-Za-z])iPS|再生医療|遺伝子治療|ゲノム編集|mRNA|核酸医薬|薬価|"
                    r"武田薬品|第一三共|中外製薬|アステラス|エーザイ|塩野義|大塚(?:製薬|ホールディングス|ＨＤ|HD)|小野薬品|協和キリン|住友ファーマ|ペプチドリーム|ハートシード|オンコリス|サンバイオ|"
                    r"ノボ[ ・]?ノルディスク|イーライ[ ・]?リリー|ファイザー|モデルナ|ロシュ(?!ガ)|ノバルティス|アストラゼネカ", re.I)
BIO_EN = re.compile(r"\bFDA (?:approv|reject|accept|panel|decision|advis|clear|grant|delay|extend)\w*|\bclinical trials?\b|\bphase (?:[123]|I{1,3})\b|\bbiotechs?\b|\bpharma(?:ceuticals?)?\b|\bdrug-?mak\w*|\bobesity (?:drug|pill|shot)s?\b|"
                    r"\bweight-loss (?:drug|pill|shot)s?\b|\bGLP-1s?\b|\bEli Lilly\b|\bNovo Nordisk\b|\bPfizer\b|\bModerna\b|\bAstraZeneca\b|\bNovartis\b|\bRoche\b|\bGSK\b|\bAbbVie\b|\bAmgen\b|\bGilead\b|\bVertex\b|\bBioNTech\b|\bSanofi\b|"
                    r"\bTakeda\b|\bDaiichi Sankyo\b|\bAstellas\b|\bEisai\b|\bgene (?:therapy|editing)\b|\bcancer (?:drug|vaccine)s?\b", re.I)
BIO_NOISE = re.compile(r"覚醒剤|大麻|麻薬|薬物(?:事件|使用|所持)|違法薬物|ドラッグストア|薬局|薬剤師|農薬|募集|採用情報|健康食品|サプリ|化粧品|動物用|"
                       r"\bcannabis\b|\bmarijuana\b|\bfentanyl\b|\bcartels?\b|\boverdos|\bdrug (?:traffick|dealer|bust|smuggl)|\bsupplements?\b|\bpet (?:food|drug)|class action|law firm|shareholder alert|market size", re.I)
BIO_TOPICS = [
    ("承認・審査", re.compile(r"承認|申請|審査|厚労省|厚生労働省|部会|\bFDA\b|\bEMA\b|approv|reject|\bregulator|clearance", re.I)),
    ("治験・研究", re.compile(r"治験|臨床|第[123３２１]相|研究|開発|有効性|効果|\btrials?\b|\bphase\b|\bstud(?:y|ies)\b|\bresearch|\bdata\b|results show", re.I)),
    ("提携・買収", re.compile(r"買収|提携|合併|出資|ライセンス|導出|\bacqui|\bmerger|\bdeal\b|\bbuy(?:s|out|ing)?\b|licens|partner|collaborat", re.I)),
    ("薬価・政策", re.compile(r"薬価|関税|保険|政策|法案|\bprices?\b|pricing|tariff|Medicare|Medicaid|Trump|senat|congress|\bbills?\b|\bRFK\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
]

# エンタメのニュース。芸能ニュースや試合の結果、攻略記事まで入ると広すぎるので、会社の名前か「お金の動き」の言葉がある見出しに絞る
_ENT_CO_JA = (r"任天堂|ニンテンドー|ソニーグループ|ソニーＧ|ソニーG|プレイステーション|コナミ|カプコン|スクウェア|スクエニ|コーエーテクモ|ネクソン|セガサミー|(?<![ァ-ヶー])セガ(?![ァ-ヶー])|サイバーエージェント|DeNA(?!ベイ)|ディー・エヌ・エー|"
              r"バンダイナムコ|バンナム|サンリオ|タカラトミー|東映アニメ|KADOKAWA|ブシロード|ホロライブ|にじさんじ|ANYCOLOR|円谷プロ|ポップマート|"
              r"(?<!東)東宝(?!歌舞伎)|松竹|フジ・?メディア|フジテレビ|U-NEXT|WOWOW|ネットフリックス|Netflix|ディズニー|オリエンタルランド|パラマウント|スカイダンス|ワーナー|コムキャスト|"
              r"エイベックス|アミューズ(?!メント)|ラウンドワン|第一興商|GENDA|スポティファイ|Spotify|ライブ・?ネーション|ユニバーサル・?ミュージック|HYBE|ハイブ(?!リッド)|テンセント|ネットイース|ロブロックス|Roblox|テイクツー|クラフトン|ユービーアイ")
_ENT_BIZ_JA = (r"決算|業績|増益|減益|最高益|上方修正|下方修正|株価|株式|(?<!興行)売上|興行収入|興収|買収|出資|提携|値上げ|会員数|加入者|累計.{0,12}(?:万本|万台|億)|販売(?:台数|本数|計画|目標|が)|海外展開|市場|輸出|"
               r"訴訟|提訴|著作権|海賊版|規制|人員削減|リストラ|早期退職|上場|撤退|新社長|社長交代|投資|IP事業|知的財産|配信権|発売延期|発売日")
ENT_JA = re.compile(rf"(?=.*(?:{_ENT_CO_JA}|ゲーム(?:会社|業界|大手|市場|産業|事業)|アニメ(?:制作|業界|市場|産業|会社|海外)|コンテンツ産業|映画(?:会社|業界|市場|産業|興行)|動画配信|音楽(?:業界|市場|配信|産業)|VTuber))(?=.*(?:{_ENT_BIZ_JA}))|GTA ?(?:6|VI)|Switch ?2(?=.*(?:万台|値上げ|価格|販売))|コンテンツ産業|アニメ産業", re.I)
_ENT_CO_EN = (r"\bNintendo\b|\bPlayStation\b|\bSony\b|\bTake-Two\b|\bRoblox\b|\bUbisoft\b|\bKrafton\b|\bCapcom\b|\bKonami\b|\bSquare Enix\b|\bBandai Namco\b|\bSega\b|\bNexon\b|\bNetEase\b|\bSanrio\b|\bPop Mart\b|\bHasbro\b|\bMattel\b|"
              r"\bNetflix\b|\bDisney\b|\bSkydance\b|\bParamount\b|\bWarner (?:Bros|Music)|\bComcast\b|\bLionsgate\b|\bRoku\b|\bAMC Entertainment\b|\bCinemark\b|\bIMAX\b|\bSpotify\b|\bLive Nation\b|\bTicketmaster\b|\bUniversal Music\b|\bHYBE\b|\bTencent Music\b|"
              r"\b(?:video ?games?|gaming|streaming|box office|Hollywood|movie theaters?|theme parks?|anime|K-?pop|music) (?:industry|giant|maker|makers|company|companies|stocks?|market|business|studios?|service|services|sales|revenue)")
_ENT_BIZ_EN = (r"earnings|profits?\b|revenue|\bsales\b|\bshares?\b|\bstocks?\b|forecast|outlook|subscribers?|bookings|box office|\bacqui|\bmerger|\bdeal\b|takeover|\bbid\b|\bbuy(?:s|out|ing)?\b|layoffs?|job cuts|lawsuit|\bsue[sd]?\b|antitrust|regulat|"
               r"price (?:hike|increase|rise)|raises? prices|tariff|\bbillion\b|\bmillion\b|\bCEO\b|\bIPO\b|invest|license|copyright")
ENT_EN = re.compile(rf"(?=.*(?:{_ENT_CO_EN}))(?=.*(?:{_ENT_BIZ_EN}))|\bGTA (?:6|VI)\b|\bGrand Theft Auto VI\b|\bSwitch 2\b(?=.*(?:million|price|sales|sold))", re.I)
ENT_NOISE = re.compile(r"攻略|独占配信|紅白|伝統市場|ドラマ『|大賞|Tamron|タムロン|レビュー|予告(?:編|映像)|試写|プレゼント|ランキング|占い|イメージセンサー|センサー事業|競馬|野球|ベイスターズ|サッカー|ディズニー(?:コラボ|デザイン|グッズ)|コラボ(?:カフェ|商品|グッズ)|福袋|お得|セール|求人|"
                       r"\breview\b|\btrailer\b|\brecap\b|how to watch|\bquiz\b|\bbest (?:movies|shows|games)\b|\bwhat to (?:watch|stream)|\bCyber Monday\b|\bBlack Friday\b|\bcoupon|gift (?:guide|ideas)|Sony (?:camera|headphones|Bravia)|image sensor|class action|law firm|shareholder alert", re.I)
ENT_PR = re.compile(r"市場規模|市場調査|市場動向|マーケットリサーチ|年平均成長率|CAGR|意識調査|キャンペーン|発売記念|\d+% off|\bdeals?\b.*\b(?:off|save|sold out)\b|casino|Price, Quote|Jim Cramer|horoscope", re.I)
ENT_TOPICS = [
    ("買収・再編", re.compile(r"買収|統合|合併|出資|提携|上場|人員削減|リストラ|早期退職|\bacqui|\bmerger|takeover|\bbid\b|\bbuyout|layoffs?|job cuts|\bIPO\b", re.I)),
    ("規制・権利", re.compile(r"規制|著作権|海賊版|訴訟|提訴|独占禁止|lawsuit|\bsue[sd]?\b|antitrust|copyright|regulat|tariff|senat|congress", re.I)),
    ("ゲーム", re.compile(r"ゲーム|任天堂|Switch|プレイステーション|プレステ|カプコン|コナミ|スクエニ|スクウェア|セガ|ネクソン|GTA|\bgam(?:e|es|ing)\b|Nintendo|PlayStation|Xbox|Take-Two|Roblox|Ubisoft|Krafton|Capcom|Sega\b", re.I)),
    ("アニメ・キャラクター", re.compile(r"アニメ|漫画|マンガ|キャラクター|サンリオ|バンダイ|バンナム|タカラトミー|KADOKAWA|VTuber|ホロライブ|にじさんじ|ポップマート|anime|manga|Sanrio|Pop Mart|Labubu|Hasbro|Mattel|\btoys?\b", re.I)),
    ("音楽・ライブ", re.compile(r"音楽|ライブ|コンサート|HYBE|エイベックス|スポティファイ|カラオケ|\bmusic\b|concert|Spotify|Live Nation|Ticketmaster|K-?pop|\bHYBE\b|\btour\b", re.I)),
    ("映画・テレビ・配信", re.compile(r"映画|興収|興行|テレビ|放送|配信|東宝|松竹|ディズニー|ネットフリックス|Netflix|Disney|movie|\bfilm|box office|streaming|Hollywood|Paramount|Skydance|Warner|Comcast|Roku", re.I)),
    ("株価・決算", TOPICS[1][1]),
]

# 宇宙・防衛のニュース。戦況や外交の記事まで広げず、宇宙開発・防衛費・装備・会社の話を選ぶ
SPACE_JA = re.compile(r"ロケット(?!団|スタート|ニュース)|人工衛星|衛星(?:通信|画像|データ|打ち上げ|コンステ|網|を打ち上げ|の打ち上げ)|観測衛星|宇宙(?:開発|事業|産業|ビジネス|企業|船|ごみ|ゴミ|ステーション|飛行|旅行|関連|戦略|ベンチャー|軍|作戦|領域|港|機|基本計画|安全保障)|月面|月着陸|月探査|JAXA|ＪＡＸＡ|NASA|ＮＡＳＡ|"
                      r"防衛(?:費|関連|産業|装備|株|企業|大手|予算|力整備|事業|テック|増税)|安保(?:3|３|三)文書|次期戦闘機|(?<![A-Za-z])GCAP|装備品(?:の)?(?:輸出|移転)|軍需|迎撃ミサイル|防空システム|潜水艦|護衛艦|軍用ドローン|攻撃型ドローン|迎撃ドローン|軍用無人機|"
                      r"スペース[XＸ]|スターシップ|スターリンク|ロケットラボ|ispace|アストロスケール|シンスペクティブ|Synspective|QPS研究所|アクセルスペース|ブルーオリジン|ブルー・オリジン|三菱重工|(?<![A-Za-z])IHI(?![A-Za-z])|ロッキード|ノースロップ|ラインメタル|レイセオン|ハンファ・?エアロ|アンドゥリル", re.I)
SPACE_EN = re.compile(r"\bSpaceX\b|\bStarship\b|\bStarlink\b|\bRocket Lab\b|\bBlue Origin\b|\bNASA\b|\bJAXA\b|\brocket (?:launch|engine|maker|startup|company)|\bsatellites?\b|\bspacecraft\b|\bspace (?:station|force|economy|industry|stocks?|startup|company|launch|race)\b|\blunar (?:lander|mission)|\bmoon (?:landing|mission|lander)\b|\bArtemis\b|"
                      r"\bdefen[cs]e (?:stocks?|contractors?|spending|budget|industry|company|companies|firms?|tech|giant|contracts?|startup)\b|\bmissile (?:defen[cs]e|maker|production|contract)|\bfighter jets?\b|\bF-35s?\b|\bmilitary drones?\b|\bdrone (?:maker|startup|company|contract)|\bGolden Dome\b|"
                      r"\bLockheed\b|\bNorthrop\b|\bRaytheon\b|\bRheinmetall\b|\bBAE Systems\b|\bAnduril\b|\bPalantir\b|\bKratos\b|\bAeroVironment\b|\bGeneral Dynamics\b|\bL3Harris\b|\bMitsubishi Heavy\b", re.I)
SPACE_NOISE = re.compile(r"人民網|列島まるごと|列島全体|市民集会|映画|アニメ|ゲーム|ガンダム|プロ野球|サッカー|占い|星座|宇宙人|ＵＦＯ|UFO|花火|ペンシルロケット|鉛筆|プラモデル|展示会場|募集|求人|採用情報|事故で死亡|"
                         r"\bmovie\b|\bvideo game|\bfireworks?\b|\basteroid\b|\bUFOs?\b|\baliens?\b|\bhoroscope|\bsatellite (?:TV|radio|office|campus|dish)|\bNBA\b|\bHouston Rockets\b|class action|law firm|shareholder alert|market size", re.I)
SPACE_TOPICS = [
    ("ロケット・打ち上げ", re.compile(r"ロケット|打ち上げ|打上げ|スターシップ|イプシロン|カイロス|Ｈ３|(?<![A-Za-z])H3(?![0-9A-Za-z])|\brockets?\b|\blaunch(?:es|ed)?\b|Starship|Neutron|Falcon|New Glenn", re.I)),
    ("衛星・月・宇宙開発", re.compile(r"衛星|月面|月着陸|月探査|宇宙|スターリンク|satellite|Starlink|lunar|\bmoon\b|\bspace\b|NASA|JAXA|Artemis|orbit", re.I)),
    ("防衛費・政策", re.compile(r"防衛費|防衛予算|予算|政府|閣議|安保|輸出|規制|法案|増税|防衛力整備|budget|spending|congress|senat|Pentagon|tariff|\bNATO\b|policy|\bban\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("無人機・防衛テック", re.compile(r"ドローン|無人機|人工知能|(?<![A-Za-z])AI(?![A-Za-z])|パランティア|アンドゥリル|\bdrones?\b|unmanned|autonomous|Anduril|Palantir|Kratos|AeroVironment", re.I)),
    ("装備・受注", re.compile(r"戦闘機|ミサイル|潜水艦|護衛艦|装備|受注|契約|量産|fighter|missile|submarine|warship|contract|\border|\bF-35|production", re.I)),
]

# 電力・エネルギーのニュース。ガソリンの店頭の値段や、停電・電気代の節約の話は載せない
ENERGY_JA = re.compile(r"原発|原子力|核融合|フュージョンエネルギー|小型モジュール炉|小型原子炉|(?<![A-Za-z])SMR(?![A-Za-z])|ウラン|再稼働|"
                       r"電力(?:会社|需要|株|不足|供給|大手|網|市場|インフラ|設備|HD|ＨＤ|各社|10社)|送電|変圧器|変電|蓄電|発電|再エネ|再生可能エネルギー|洋上風力|ペロブスカイト|(?<![A-Za-z])LNG(?![A-Za-z])|ＬＮＧ|液化天然ガス|原油|ホルムズ|"
                       r"東京電力|東電|関西電力|関電(?!工業)|中部電力|九州電力|東北電力|北海道電力|中国電力|四国電力|北陸電力|沖縄電力|電源開発|東京ガス|大阪ガス|バイオ燃料|バイオエタノール|バイオディーゼル|持続可能な航空燃料|再生航空燃料|(?<![A-Za-z])SAF(?![A-Za-z])|INPEX|ENEOS|三菱重工|GEベルノバ|シーメンス・エナジー|オクロ(?=[、の株が])", re.I)
ENERGY_EN = re.compile(r"\bnuclear (?:power|plant|reactor|energy|fuel|fusion|startup|stocks?)|\bfusion (?:energy|power|startup|company|reactor|plant)|\bsmall modular reactor|\bSMRs?\b|\buranium\b|\bpower (?:grid|plant|demand|companies|producers?|prices?|deal|purchase|generation|crunch|supply)|"
                       r"\bpowerlines?\b|\belectric(?:ity)? (?:grid|demand|prices?|bills?|utility|supply)|\butilit(?:y|ies)\b|\bPJM\b|\bgas turbines?\b|\btransformers? (?:shortage|maker)|\benergy storage\b|\bgrid batter|\boffshore wind\b|\bwind (?:farm|power)|\bsolar (?:power|farm|panel|stocks?|maker)|"
                       r"\bbiofuels?\b|\bethanol\b|\bbiodiesel\b|\brenewable (?:diesel|fuels?|natural gas)\b|\bsustainable aviation fuel|\bgeothermal\b|\bLNG\b|\boil (?:prices?|futures|giant|major|supply|rises|falls|output)|\bcrude\b|\bBrent\b|\bOPEC|\bGE Vernova\b|\bSiemens Energy\b|\bConstellation Energy\b|\bVistra\b|\bOklo\b|\bNuScale\b|\bX-energy\b|\bCameco\b|\bBloom Energy\b|\bNextEra\b|\bFirst Solar\b|\bExxon\b|\bChevron\b", re.I)
ENERGY_NOISE = re.compile(r"核兵器|核実験|核弾頭|核合意|核ミサイル|原爆|節電術|節約|ポイント還元|キャンプ|ポータブル電源|モバイルバッテリー|充電器|オリーブ原油|募集|映画|アニメ|"
                          r"\bnuclear (?:weapon|warhead|missile|test|deal|talks|arsenal)|\bwarheads?\b|\bnuclear famil|\bportable power|\bpower bank|\bcooking oil\b|\bmovie\b|class action|law firm|shareholder alert|market size", re.I)
ENERGY_TOPICS = [
    ("原子力・核融合", re.compile(r"原発|原子力|核融合|フュージョン|小型モジュール炉|小型原子炉|ウラン|再稼働|柏崎刈羽|\bnuclear\b|\bfusion\b|reactor|\bSMRs?\b|uranium|Oklo|NuScale|X-energy|Cameco", re.I)),
    ("データセンターと電力", re.compile(r"データセンター|生成AI|AI向け|電力需要|電力不足|data cent(?:er|re)|\bAI\b|power demand|hyperscaler|\bPJM\b", re.I)),
    ("バイオ燃料", re.compile(r"バイオ燃料|バイオエタノール|バイオディーゼル|航空燃料|(?<![A-Za-z])SAF(?![A-Za-z])|biofuel|ethanol|biodiesel|renewable (?:diesel|fuel|natural gas)|sustainable aviation fuel", re.I)),
    ("石油・ガス", re.compile(r"原油|石油|LNG|ＬＮＧ|天然ガス|ホルムズ|\boil\b|\bcrude\b|\bBrent\b|\bOPEC|\bLNG\b|natural gas|Exxon|Chevron|Hormuz", re.I)),
    ("再エネ・蓄電池", re.compile(r"再エネ|再生可能|太陽光|風力|地熱|蓄電|ペロブスカイト|水素|solar|\bwind\b|geothermal|batter|storage|renewable|hydrogen", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("送電網・設備", re.compile(r"送電|変圧器|変電|系統|タービン|\bgrid\b|transformer|transmission|turbine|powerline", re.I)),
    ("政策・料金", re.compile(r"料金|規制|政府|経産省|補助|法案|法律|regulat|government|\bbills?\b|senat|congress|Trump|tariff|\bFERC\b|policy", re.I)),
]

# サイバーセキュリティのニュース。攻撃の被害・国の対策・会社の話を選び、製品の宣伝と個人の詐欺の事件は載せない
CYBER_JA = re.compile(r"サイバー(?:攻撃|セキュリティ|防御|防衛|対処|安全保障|犯罪|被害|空間|部隊|人材)|ランサム|不正アクセス|マルウェア|コンピュータ・?ウイルス|ハッカー|ハッキング|脆弱性|ゼロデイ|ゼロトラスト|フィッシング|情報漏[えい]|個人情報(?:が|の)?(?:流出|漏)|情報セキュリティ|セキュリティ(?:ー)?(?:企業|会社|株|大手|対策|評価|事業|ソフト)|"
                      r"(?:耐量子|ポスト量子|量子耐性)|電子証明書|SCS評価|"
                      r"サイバートラスト|FFRI|ＦＦＲＩ|トレンドマイクロ|HENNGE|グローバルサイン|デジタルアーツ|ソリトンシステムズ|クラウドストライク|パロアルト|フォーティネット|ゼットスケーラー|クラウドフレア", re.I)
CYBER_EN = re.compile(r"\bcyber ?-?(?:security|attacks?|criminals?|crime|defen[cs]e|espionage|threats?|incident|intrusion|insurance)\b|\bransomware\b|\bmalware\b|\bhack(?:ers?|ed|ing)\b|\bdata breach|\bzero[- ]day\b|\bzero[- ]trust\b|\bphishing\b|\bvulnerabilit(?:y|ies)\b|\bpost[- ]quantum\b|"
                      r"\bCrowdStrike\b|\bPalo Alto Networks\b|\bFortinet\b|\bZscaler\b|\bCloudflare\b|\bSentinelOne\b|\bOkta\b|\bRubrik\b|\bNetskope\b|\bSailPoint\b|\bCheck Point Software\b|\bTrend Micro\b", re.I)
CYBER_NOISE = re.compile(r"サイバーエージェント|サイバーマンデー|サイバーパンク|サイバーステーション|サイバーローン|ライフハック|募集|求人|セミナー|ウェビナー|無料(?:公開|配布|相談|診断)|映画|アニメ|ゲーム(?!会社)|チート|詐欺電話|闇バイト|小説|無料版|[0-9０-９]歳"
                         r"\bCyber Monday\b|\bCybertruck\b|\bCyberpunk\b|\blife ?hacks?\b|\bhacks? (?:to|for)\b|\bhackathon|\bgrowth hack|\bmovie\b|\bbest (?:VPN|antivirus)|\bVPN deals?\b|\bcoupon|\bcheat(?:s|ers)?\b|class action|law firm|shareholder alert|market size", re.I)
CYBER_TOPICS = [
    ("買収・提携", re.compile(r"買収|TOB|ＴＯＢ|合併|出資|提携|上場|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|partner", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("国の対策・政策", re.compile(r"能動的サイバー防御|政府|警察庁|防衛省|自衛隊|経産省|総務省|デジタル庁|国家サイバー|法案|法律|規制|制裁|義務|予算|\bNSA\b|\bCISA\b|\bFBI\b|government|sanction|regulat|senat|congress|Pentagon|Trump|policy|\blaws?\b|\bEU\b", re.I)),
    ("AI・量子", re.compile(r"(?<![A-Za-z])AI(?![A-Za-z])|人工知能|量子|\bAI\b|quantum|Anthropic|OpenAI", re.I)),
    ("攻撃・被害", re.compile(r"攻撃|被害|流出|漏[えい]|ランサム|不正アクセス|障害|停止|ウイルス|マルウェア|ハッカー|attack|breach|hack|ransom|stolen|leak|malware|outage|intrusion", re.I)),
    ("弱点・対策", re.compile(r"脆弱性|ゼロデイ|対策|修正|更新|vulnerab|zero[- ]day|patch|flaw|\bbugs?\b", re.I)),
]

# 量子・レアアースのニュース。量子コンピュータと暗号の話と、レアアース・磁石・重要な鉱物の話を選ぶ
QUANTUM_JA = re.compile(r"量子(?:コンピュータ|計算機|計算|ビット|技術|通信|暗号|センサ|関連|分野|産業|超越|ゲート|アニーリング|企業|銘柄|チップ|誤り)|耐量子|ポスト量子|光量子|"
                        r"レアアース|希土類|レアメタル|重要鉱物|南鳥島|ネオジム|ジスプロシウム|テルビウム|ガリウム(?!ひ素)|ゲルマニウム|アンチモン|永久磁石|都市鉱山|深海(?:採掘|資源|鉱物)|海底(?:資源|鉱物)|"
                        r"フィックスターズ|東洋エンジ|第一稀元素|アサカ理研", re.I)
QUANTUM_EN = re.compile(r"\bquantum (?:comput|processor|chip|technolog|network|comm|sensor|sensing|stock|error|advantage|startup|firm|compan|industry|encrypt|hardware|software)|\bqubits?\b|\bpost[- ]quantum\b|"
                        r"\bIonQ\b|\bRigetti\b|\bD-Wave\b|\bQuantinuum\b|\bInfleqtion\b|\bPasqal\b|\bPsiQuantum\b|"
                        r"\brare[- ]earths?\b|\bcritical minerals?\b|\bneodymium\b|\bdysprosium\b|\bterbium\b|\bgallium\b|\bgermanium\b|\bpermanent magnets?\b|\bdeep[- ]sea mining\b|\bseabed mining\b|"
                        r"\bMP Materials\b|\bLynas\b|\bEnergy Fuels\b", re.I)
QUANTUM_NOISE = re.compile(r"量子力学(?:で|的)|量子ドット(?:テレビ|液晶)|量子もつれ婚|量子医科学|スピリチュアル|占い|アニメ|ゲーム(?!理論)|映画|小説|募集|求人|セミナー|ウェビナー|クオンタム・オブ・|"
                           r"\bquantum (?:leap|healing|of solace|break)\b|\bQuantumania\b|\bmovie\b|class action|law firm|shareholder alert|market size|magnet (?:school|fishing)", re.I)
QUANTUM_TOPICS = [
    ("買収・提携・上場", re.compile(r"買収|TOB|ＴＯＢ|合併|出資|提携|上場|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|partner|\bstake\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("輸出規制・政策", re.compile(r"輸出|規制|禁輸|制裁|関税|政府|首相|大臣|経産省|内閣府|法案|予算|補助|会談|安全保障|備蓄|export|curbs?|\bban\b|tariff|sanction|government|Pentagon|Trump|congress|senat|policy|stockpil|Beijing|\bG7\b", re.I)),
    ("レアアース・鉱物", re.compile(r"レアアース|希土類|レアメタル|鉱物|鉱山|南鳥島|磁石|ネオジム|ガリウム|ゲルマニウム|海底|深海|rare[- ]earth|mineral|\bmin(?:e|es|ing|er)\b|magnet|gallium|germanium|seabed", re.I)),
    ("耐量子暗号", re.compile(r"暗号|encrypt|cryptograph|post[- ]quantum", re.I)),
    ("量子コンピュータ", re.compile(r"量子|quantum|qubit", re.I)),
]

# 小売・外食のニュース。会社の決算と値上げ、消費税、買収、消費の統計を選び、新商品・セール・閉店の街ネタは載せない
RETAIL_JA = re.compile(r"小売(?:業|株|大手|各社|売上|販売)|(?:外食|飲食)(?:産業|業界|株|大手|各社|チェーン|企業|支援|店の倒産)|百貨店|コンビニ(?:大手|各社|業界|の売上|既存店|3社|３社|売上高)|スーパー(?:大手|各社|業界|の売上|既存店|売上高|マーケット)|ドラッグストア|ネット通販|既存店(?:売上|客数)|免税(?:売上|販売|制度)|個人消費|消費支出|"
                       r"(?:食料品|食品|飲食料品)の?消費税|消費(?:税)?減税|"
                       r"イオン(?:が|は|、|の|HD|株|グループ)|セブン(?:＆|&|-|‐|－|ー|・)?(?:アイ|イレブン)|ローソン|ファミリーマート|ファミマ|ファーストリテイリング|ファストリ|ユニクロ|ニトリ|良品計画|無印良品|しまむら|ドン・?キホーテ|PPIH|パンパシ|トライアル(?:HD|ホールディングス)|三越伊勢丹|高島屋|大丸松坂屋|Jフロント|Ｊフロント|ヤマダHD|ビックカメラ|ツルハ|マツキヨ|ウエルシア|スギ薬局|コスモス薬品|"
                       r"メルカリ|ZOZO|楽天(?:グループ|市場)|すかいらーく|ガスト|ゼンショー|すき家|吉野家|松屋フーズ|スシロー|くら寿司|サイゼリヤ|丸亀製麺|トリドール|マクドナルド|壱番屋|ココイチ|ワタミ|スターバックス|スタバ|ウォルマート|コストコ|ナイキ", re.I)
RETAIL_EN = re.compile(r"\bretail(?:ers?| sales| stocks?| giant| chain| industry)\b|\bconsumer (?:spending|confidence)\b|\bholiday (?:sales|spending|shopping)\b|\bsame[- ]store sales\b|\brestaurant (?:chains?|stocks?|industry|sales)\b|\bfast[- ]food\b|\bdepartment stores?\b|\bsupermarkets?\b|\bgrocer(?:s|y chain|y stores?|y sales)\b|\be-?commerce\b|"
                       r"\bWalmart\b|\bCostco\b|\bTarget Corp|\bHome Depot\b|\bLowe['’]s\b|\bKroger\b|\bTJX\b|\bNike\b|\bLululemon\b|\bStarbucks\b|\bMcDonald['’]s\b|\bChipotle\b|\bYum (?:Brands|China)\b|\bDoorDash\b|\beBay\b|\bUniqlo\b|\bFast Retailing\b|\b(?:7|Seven)[- ]Eleven\b|\bSeven (?:&|and) i\b|\bInditex\b|\bZara\b|\bH&M\b|\bLVMH\b|\bJD\.com\b|\bPinduoduo\b|\bPDD Holdings\b|\bCoupang\b|\bTesco\b|\bCarrefour\b|\bSushiro\b", re.I)
RETAIL_NOISE = re.compile(r"【(?:本日から|きょうから|新発売|実食|吉野家|ガスト|すき家|スシロー)|実食|食べ比べ|新登場|再登場|グッズ|リュック|クッション|限定Tシャツ|トークショー|InBody|gift cards|LeBron|Durant|デュラント|新(?:商品|メニュー|作)|期間限定|数量限定|キャンペーン|クーポン|福袋|セール(?!ス)|コラボ|食べ放題|おすすめ|オススメ|ランキング|食べてみた|買ってみた|レビュー|開店|オープン(?!AI)|閉店|求人|募集|万引|強盗|窃盗|逮捕|事故|火災|クマ|レシピ|グルメ|プレゼント|お得|半額|イオンモール|イオンシネマ|イオン(?:注入|電池|交換|液体|チャネル)|リチウムイオン|マイナスイオン|献血|イベント|[0-9０-９]+歳|"
                          r"\bdeals?\b(?= (?:on|of the|at|from|you|under)|$)|\bbest (?:deals?|gifts?|sneakers?|items?|products?)|\bcoupons?\b|\bpromo codes?\b|\brecalls?\b|\bmenu items?\b|\bnew menu\b|\brecipes?\b|\bsneakers? (?:release|drop)|\bshooting\b|\bshoplift|\barrest|\bstore hours\b|\bopen on Christmas\b|\bwhat to buy\b|\bmarket size\b|class action|law firm|shareholder alert|\bplayers?\b|\bbasketball\b|\bfootball\b", re.I)
RETAIL_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場|売却|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|bankrupt|layoffs?|job cuts", re.I)),
    ("消費税・政策", re.compile(r"消費(?:税|減税)|軽減税率|減税|免税|関税|最低賃金|規制|政府|補助|経産省|公取委|公正取引|薬価|tariff|\btax|regulat|minimum wage|Trump|senat|congress|antitrust", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("売上・消費の統計", re.compile(r"既存店|売上高|販売額|個人消費|消費支出|訪日|インバウンド|月次|retail sales|consumer (?:spending|confidence)|holiday|same[- ]store|spending", re.I)),
    ("外食", re.compile(r"外食|飲食|すかいらーく|ゼンショー|すき家|吉野家|松屋|スシロー|くら寿司|サイゼリヤ|丸亀|トリドール|マクドナルド|スタバ|スターバックス|居酒屋|restaurant|fast[- ]food|Starbucks|McDonald|Chipotle|Yum |DoorDash", re.I)),
    ("ネット通販", re.compile(r"ネット通販|EC|ＥＣ|メルカリ|ZOZO|楽天|アマゾン|e-?commerce|online|Amazon|eBay|Coupang|JD\.com|PDD|Pinduoduo", re.I)),
    ("値上げ・店", re.compile(r"値上げ|値下げ|価格|出店|店舗|PB|無人|セルフレジ|prices?\b|pricing|stores?\b", re.I)),
]

# 不動産・建設のニュース。会社の決算と受注、再開発、地価と住宅の統計、金利と税制を選び、物件の宣伝と事件・事故は載せない
REALESTATE_JA = re.compile(r"不動産(?:業|株|大手|各社|会社|市況|投資|価格|市場|融資|取引|テック)|(?:公示|基準|路線|商業)地?価|地価|住宅(?:ローン|着工|価格|大手|各社|メーカー|市場|市況|販売|減税)|(?:新築|中古|分譲)(?:マンション|住宅|戸建)|マンション(?:価格|市場|販売|の?転売|規制|発売)|オフィス(?:ビル|賃料|空室|市況|市場)|空室率|再開発|ゼネコン|建設(?:業|株|大手|各社|会社|受注|費|コスト|投資|現場|機械|需要|技能|人材)|工事費|資材(?:高|価格)|(?:J-?|Ｊ)?REIT|リート指数|"
                           r"三井不動産?|三菱地所|菱地所|住友不(?:動産)?|住不|東急不(?:動産)?|野村不(?:動産)?|ヒューリック|東京建物|霞ヶ関キャピタル|大和ハウス|積水ハウス|積ハウス|住友林業|住友林|大東建(?:託)?|飯田(?:GHD|グループ)|オープンハウス|レオパレス|鹿島(?:が|は|、|の|建設)|大成建(?:設)?|大林組|清水建(?:設)?|竹中工務店|インフロニア|長谷工|戸田建(?:設)?|熊谷組|五洋建(?:設)?|西松建(?:設)?|高砂熱(?:学)?|日揮|千代田化工?|TOTO|ＴＯＴＯ|LIXIL|ＬＩＸＩＬ|リンナイ|太平洋セメント|ダイキン|日立建機|クボタ|コマツ(?!ナ)")
REALESTATE_EN = re.compile(r"\breal estate\b|\bhomebuild(?:er|ing)|\bhousing (?:market|starts?|stocks?|prices?|bubble|crisis|demand|supply)\b|\bhome (?:sales|prices?|builders?)\b|\bmortgage(?:s| rates?)?\b|\boffice (?:market|vacanc|rents?|buildings?|towers?)|\bREITs?\b|\bconstruction (?:spending|sector|stocks?|industry|costs?|firms?|compan)|\bproperty (?:developers?|market|sector|crisis|stocks?|prices?)\b|"
                           r"\bLennar\b|\bD\.?R\.? Horton\b|\bPulteGroup\b|\bToll Brothers\b|\bKB Home\b|\bCBRE\b|\bJones Lang LaSalle\b|\bPrologis\b|\bSimon Property\b|\bZillow\b|\bVonovia\b|\bEvergrande\b|\bVanke\b|\bCountry Garden\b|\bSun Hung Kai\b|\bSherwin-Williams\b|\bUnited Rentals\b|\bVulcan Materials\b|\bHolcim\b|\bHeidelberg Materials\b|\bSaint-Gobain\b|\bDaikin\b|\bMitsui Fudosan\b|\bMitsubishi Estate\b|\bDaiwa House\b|\bSekisui House\b|\bKajima\b|\bObayashi\b", re.I)
REALESTATE_NOISE = re.compile(r"モデルルーム|内覧|間取り|住みたい|住みやすい|引っ越し|インテリア|収納|リノベ術|おすすめ|オススメ|ランキング|キャンペーン|プレゼント|セール(?!ス)|コラボ|求人|募集|逮捕|容疑|死亡|転落|火災|事故(?!物件)|強盗|詐欺|鹿島アントラーズ|鹿島(?:が|は|の|、)?(?:J1|Ｊ１|優勝|監督|選手|勝利|鬼木)|サッカー|ラグビー|野球|献血|"
                              r"\blisted for\b|\bfor sale\b|\bmansion\b|\bcelebrity\b|\bfirst[- ]time buyer tips\b|\bhow to\b|\bbest mortgage\b|\bmortgage rates today\b|\brefinance rates\b|\bfor (?:January|February|March|April|May|June|July|August|September|October|November|December) \d|\bmarket size\b|class action|law firm|shareholder alert|\bmurder|\barrest|\bfire kills\b|\bplayers?\b|\bfootball\b", re.I)
REALESTATE_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場|売却|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|bankrupt|倒産|破綻", re.I)),
    ("金利・住宅ローン", re.compile(r"金利|利上げ|利下げ|住宅ローン|日銀|国債|mortgage|interest rates?|\bFed\b|yields?", re.I)),
    ("税制・規制", re.compile(r"税制|減税|増税|課税|規制|法案|法改正|政府|国交省|国土交通|補助|関税|tariff|\btax|regulat|zoning|senat|congress|Trump", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("再開発・工事", re.compile(r"再開発|着工(?!件数|戸数)|竣工|完成|受注|工事|建設|ゼネコン|データセンター|リニア|万博|construction|data cent(?:er|re)|builds?\b|project", re.I)),
    ("地価・住宅市場", re.compile(r"地価|マンション|住宅|戸建|賃料|家賃|空室|オフィス|housing|homes?\b|rents?\b|property|office|vacanc", re.I)),
]

# 商社・海運のニュース。商社の投資と自社株買い、運賃と海の通り道、造船、物流、資源の値段の話を選び、事故や地元の催し、荷物の届け方の案内は載せない
TRADE_JA = re.compile(r"(?:総合|大手|専門|５大|5大|五大)?商社(?:株|大手|が|は|の|、|各社|マン)|三菱商事|三井物産|伊藤忠|住友商事|丸紅|豊田通商|双日|兼松|阪和興業|長瀬産業|稲畑産業|"
                      r"海運|日本郵船|商船三井|川崎汽船|コンテナ(?:船|運賃|貨物|市況|輸送)|タンカー|ばら積み|バルチック|(?:海上|船舶)(?:運賃|輸送|保険)|運賃(?:指数|市況|上昇|下落|値上げ)|スエズ|ホルムズ|紅海|パナマ運河|国際海事機関|"
                      r"造船|名村|三井E&S|三井Ｅ＆Ｓ|ジャパンエンジン|LNG船|ＬＮＧ船|マースク|ハパック|"
                      r"物流(?:大手|会社|業界|株|費|危機|施設|企業|最大手|の)|宅配(?:大手|便|各社)|ヤマト(?:HD|ＨＤ|ホールディングス|運輸)|佐川急便|SGホールディングス|ＳＧホールディングス|NIPPON EXPRESS|日本通運|NXHD|ＮＸ|福山通運|西濃運輸|セイノー|上組|三菱倉庫|三井倉庫|住友倉庫|フェデックス|"
                      r"鉄鉱石|銅(?:価格|相場|鉱山|先物|製錬)|原料炭|石炭(?:価格|市況|鉱山)|資源(?:価格|高|株|大手|メジャー)|金(?:価格|相場|先物)|非鉄(?!道)|住友金属鉱山|三菱マテリアル|リオ・?ティント|BHP|ＢＨＰ|グレンコア|アングロ・アメリカン|フリーポート|ヴァーレ")
TRADE_EN = re.compile(r"\b(?:shipping|container|freight|charter|tanker|bulker) (?:rates?|stocks?|lines?|giants?|companies|firms?|index|market|costs?|industry)\b|\bcontainer ?ships?\b|\bcontainer (?:line|volumes?)\b|\btankers?\b|\bdry bulk\b|\bBaltic (?:Dry|Exchange|index)\b|\bSuez\b|\bRed Sea\b|\bHormuz\b|\bPanama Canal\b|\bshipbuild\w*|\bshipyards?\b|\bLNG carriers?\b|"
                      r"\biron ore\b|\bcopper (?:prices?|mines?|miners?|futures|output|supply|demand|smelt\w*|concentrate)\b|\bcoking coal\b|\bgold (?:prices?|miners?|futures)\b|\bmining (?:giants?|companies|company|stocks?|deals?|group)\b|\b(?:global |big )?miners?\b|\btrading houses?\b|\blogistics (?:firm|company|giant|group|provider)s?\b|\bfreight (?:forwarder|broker)s?\b|\btrucking\b|"
                      r"\bMitsubishi Corp|\bMitsui & Co|\bItochu\b|\bMarubeni\b|\bSumitomo Corp|\bSojitz\b|\bMaersk\b|\bHapag|\bCOSCO\b|\bEvergreen Marine\b|\bHMM\b|\bZIM\b|\bNippon Yusen\b|\bNYK\b|\bMitsui O\.?S\.?K|\bFedEx\b|\bUPS\b|\bDHL\b|\bDSV\b|\bC\.?H\.? Robinson\b|\bBHP\b|\bRio Tinto\b|\bGlencore\b|\bAnglo American\b|\bAnglo Teck\b|\bFreeport[- ]McMoRan\b|\bNewmont\b|\bBarrick\b", re.I)
TRADE_NOISE = re.compile(r"石綿|アスベスト|商社マン|宇宙戦艦|戦艦|ヤマト(?:運輸)?を(?:装|名乗)|日本郵船歴史|氷川丸|就活|採用|転職|年収|平均給与|インターン|求人|新卒|内定|人事異動|見学|体験|イベント|展示会のお知らせ|進水式を見|一般公開|寄贈|ボランティア|サッカー|野球|ラグビー|バレー|陸上部|駅伝|逮捕|窃盗|詐欺|不審メール|なりすまし|横転|追突|衝突事故|死亡|けが|[0-9０-９]+歳|"
                         r"コンテナ(?:ハウス|ホテル|ガーデン)|配達状況|再配達の方法|送料無料|年末年始の(?:営業|配達)|金メダル|銅メダル|銅像|金相場占い|きょうの(?:金|星)|オススメ|おすすめ|ランキング|"
                         r"\bminers?\b.*\b(?:trapped|killed|rescued|dead|bitcoin|crypto)|\b(?:bitcoin|crypto\w*|asteroid|data) min(?:er|ing)|\bfood container|\bholiday (?:hours|deadlines?|shipping)|\bshipping deadlines?|\bis (?:UPS|FedEx) (?:open|delivering|running)|\bopen on Christmas|\b(?:driver|worker)s? (?:killed|dies|arrested|shot)|\bporch pirate|\bscam|class action|law firm|shareholder alert|market size|\bUPS(?: battery| system)|\bcollege\b|\bfootball\b", re.I)
TRADE_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場(?!来)|売却|子会社|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|\bstake\b", re.I)),
    ("海の通り道・中東", re.compile(r"スエズ|ホルムズ|紅海|パナマ|フーシ|イラン|中東|海峡|運河|Suez|Red Sea|Hormuz|Panama|Houthi|\bIran|strait|canal", re.I)),
    ("関税・政策", re.compile(r"関税|規制|制裁|政府|国交省|経産省|法案|予算|補助|国際海事機関|IMO|トランプ|tariff|sanction|regulat|Trump|USTR|senat|congress|port fees?|\bIMO\b", re.I)),
    ("造船", re.compile(r"造船|船台|受注残|名村|三井E&S|ジャパンエンジン|shipbuild|shipyard", re.I)),
    ("運賃・海運", re.compile(r"海運|運賃|コンテナ|タンカー|バルチック|ばら積み|郵船|商船三井|川崎汽船|マースク|freight|shipping|tanker|container|Baltic|Maersk|Hapag|bulk", re.I)),
    ("資源の値段", re.compile(r"銅|鉄鉱石|石炭|原料炭|金(?:価格|相場|先物)|非鉄(?!道)|資源|鉱山|copper|iron ore|coal|gold|min(?:er|ing|e)s?\b|metals?", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("物流", re.compile(r"物流|宅配|倉庫|トラック|ヤマト|佐川|日本通運|フェデックス|logistics|trucking|FedEx|\bUPS\b|DHL|parcel|delivery", re.I)),
    ("商社の投資", re.compile(r"商社|三菱商事|三井物産|伊藤忠|住友商事|丸紅|豊田通商|双日|兼松|trading house|Mitsubishi|Mitsui|Itochu|Marubeni|Sumitomo", re.I)),
]

# 鉄道・航空・旅行のニュース。会社の決算、運賃、訪日客、再編を選び、遅れや事故の速報、車両の撮影、セールの宣伝は載せない
RAIL_JA = re.compile(r"鉄道(?:会社|各社|大手|株|事業|運賃|業界)|私鉄|(?:JR|ＪＲ)(?:東日本|東海|西日本|九州|北海道|四国|貨物|東(?=[がはのも、])|西(?=[がはのも、])|各社|グループ)|新幹線|リニア(?:中央)?|東京メトロ|地下鉄|運賃(?:改定|値上げ|の値上げ|引き上げ)|"
                     r"東急(?:電鉄)?(?=[がはの、])|阪急阪神|近鉄|東武(?:鉄道)?(?=[がはの、])|小田急|京王(?:電鉄)?(?=[がはの、])|京成|京急|相鉄|西武(?:HD|ホールディングス|鉄道)|京阪(?:HD|ホールディングス)|NANKAI|南海電|名鉄|西鉄|"
                     r"航空(?:会社|各社|大手|株|券|業界|需要|燃料|機)|(?<![A-Za-z])(?:JAL|ANA|LCC)(?![A-Za-z])|ＪＡＬ|ＡＮＡ|日本航空|全日空|スカイマーク|スターフライヤー|(?:デルタ|ユナイテッド|アメリカン|サウスウエスト|大韓|シンガポール|キャセイパシフィック|カンタス)航空|ルフトハンザ|ライアンエアー|燃油サーチャージ|羽田空港|成田空港|関西空港|関空|"
                     r"訪日(?:客|外国人|外客)|インバウンド|ホテル(?:株|大手|各社|業界|運営|の宿泊料|宿泊料|需要|開業|事業)|宿泊(?:税|料|者数|需要)|旅行(?:会社|大手|各社|需要|支出|予約)|HIS(?=[がはの、（])|エアトリ|共立メンテナンス|ドーミーイン|藤田観光|帝国ホテル|プリンスホテル|マリオット|ヒルトン|エアビー|ブッキング・ホールディングス|エクスペディア|クルーズ(?:船|会社|大手)|日本車両|アルストム|ユニオン・パシフィック", re.I)
RAIL_EN = re.compile(r"\bairlines?\b|\bairfares?\b|\bair travel\b|\bjet fuel\b|\brail(?:road|way)s?\b|\bhigh[- ]speed rail\b|\bshinkansen\b|\bbullet trains?\b|\bhotel (?:chain|operator|stocks?|demand|owner|giant)s?\b|\bcruise (?:line|operator|stock|ship operator)s?\b|\btravel (?:demand|stocks?|spending|bookings?)\b|\btourism\b|"
                     r"\bDelta (?:Air|Airlines|shares|profit|CEO|forecasts?|sees)\b|\bUnited Airlines\b|\bAmerican Airlines\b|\bSouthwest Airlines\b|\bJetBlue\b|\bAlaska Air(?:lines)?\b|\bRyanair\b|\bLufthansa\b|\beasyJet\b|\bBritish Airways\b|\bAir France\b|\bQantas\b|\bCathay Pacific\b|\bSingapore Airlines\b|\bKorean Air\b|\bJapan Airlines\b|\bAll Nippon Airways\b|\bAerCap\b|"
                     r"\bUnion Pacific\b|\bNorfolk Southern\b|\bCSX\b|\bCanadian (?:National|Pacific)\b|\bAlstom\b|\bWabtec\b|\bBooking Holdings\b|\bBooking\.com\b|\bAirbnb\b|\bExpedia\b|\bMarriott\b|\bHilton\b|\bHyatt\b|\bRoyal Caribbean\b|\bCarnival Corp|\bTrip\.com\b", re.I)
RAIL_NOISE = re.compile(r"きっぷ|ツアー|機内食|お土産|駅舎|待合室|ラーケーション|臨時(?:列車|特急)|スポニチ|録音|流出|処分|人身事故|運転(?:見合わせ|再開|取りやめ)|遅(?:延|れ)(?:が|の|、|発生|情報)|運休|脱線|衝突|墜落|不時着|緊急着陸|引き返|踏切|遮断機|痴漢|盗撮|逮捕|容疑|書類送検|死亡|けが|事故|火災|クマ|大雪|台風|撮り鉄|鉄道ファン|鉄道模型|プラレール|駅弁|スタンプラリー|ラッピング|引退|ラストラン|撮影会|お得|セール(?!ス)|クーポン|キャンペーン|プレゼント|福袋|割引きっぷ|青春18|グッズ|コラボ|イベント|レビュー|乗ってみた|泊まってみた|おすすめ|オススメ|ランキング|客室乗務員の|ディナー|ビュッフェ|アフタヌーンティー|宿泊プラン|求人|募集|戦闘機|航空自衛隊|防衛航空|ライオンズ|タイガース|宝塚歌劇|バファローズ|選手権|駅伝|[0-9０-９]+歳|"
                        r"\bcrash|\bderail|\bkilled\b|\bdead\b|\bdies\b|\binjur|\bemergency landing\b|\bturbulence\b.*\binjur|\bunruly\b|\barrest|\bpassenger (?:removed|sues)\b|\bbest (?:hotels?|deals?|time)\b|\bpromo\b|\bcoupons?\b|\bpoints? and miles\b|\bcredit card offers?\b|\bParis Hilton\b|\bPerez Hilton\b|\bwhat to pack\b|\bmarket size\b|class action|law firm|shareholder alert", re.I)
RAIL_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場|売却|子会社|\bacqui|\bmerger|\bmerge\b|takeover|\bbuyout|\bto buy\b|\bIPO\b|bankrupt|\bstake\b", re.I)),
    ("運賃・燃料", re.compile(r"運賃|値上げ|値下げ|サーチャージ|燃油|燃料|原油|料金|airfares?|\bfares?\b|fuel|\boil\b|\bpric", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("訪日客・旅行", re.compile(r"訪日|インバウンド|観光|旅行|宿泊|ホテル|クルーズ|旅館|民泊|HIS|hotel|travel|touris|cruise|Airbnb|Booking|Expedia|Marriott|Hilton|Hyatt", re.I)),
    ("航空", re.compile(r"航空|空港|JAL|ANA|ＪＡＬ|ＡＮＡ|LCC|羽田|成田|便|airline|airport|flight|\bjet|\bAir\b|Ryanair|Lufthansa|Qantas|Delta", re.I)),
    ("鉄道・再開発", re.compile(r"鉄道|新幹線|リニア|私鉄|地下鉄|メトロ|JR|ＪＲ|駅|再開発|ダイヤ|電鉄|東急|小田急|京王|西武|\brail|train|Union Pacific|Norfolk|CSX|Alstom", re.I)),
]

# 鉄鋼・金属のニュース。鉄鋼・アルミ・銅の会社の決算と投資、鋼材の値段、関税、再編を選び、工場の事故や鉄道、部活動の記事は載せない
STEEL_JA = re.compile(r"鉄鋼|日本製鉄|日鉄|(?<![A-Za-z])JFE|ＪＦＥ|神戸製鋼|神鋼|USスチール|ＵＳスチール|USスティール|製鉄(?:所|大手|会社|株)|高炉|電炉|粗鋼|鋼材|鋼板|厚板|形鋼|鉄筋(?:価格|の値|相場)|特殊鋼|ステンレス(?:鋼|大手|の値|価格|関税)|鉄スクラップ|東京製鉄|東京製鐵|共英製鋼|大同特殊鋼|愛知製鋼|日本冶金|淀川製鋼|丸一鋼管|大和工業|"
                      r"アルミ(?!ホイル|缶バッジ)(?:の|価格|地金|相場|製錬|圧延|大手|関税|材|事業|ニウム(?:価格|大手|製錬|関税|地金))|UACJ|ＵＡＣＪ|日本軽金属|日軽金|大紀アルミ|アルコア|チタン(?:大手|の値|材料|価格)|東邦チタニウム|大阪チタニウム|銅(?:製錬|加工|管|価格|相場|関税)|伸銅|"
                      r"ニッパツ|日本発条|東洋製罐|品川リフラ|黒崎播磨|(?:原料炭|鉄鉱石)|アルセロール|ティッセン|ポスコ|(?<![A-Za-z])POSCO|宝武|宝山鋼鉄|現代製鉄|タタ・?スチール|ニューコア|クリーブランド・?クリフス|高麗亜鉛")
STEEL_EN = re.compile(r"\bsteel(?:maker|making|works|makers)\b|\bsteel (?:prices?|tariffs?|stocks?|imports?|exports?|output|production|demand|mills?|industry|sector|plant|giant|producers?|quota|safeguards?|scrap|capacity)\b|\bcrude steel\b|\bgreen steel\b|\bstainless steel (?:prices?|imports?|maker|producer)|\bblast furnaces?\b|\belectric arc furnaces?\b|\bscrap (?:steel|metal prices)\b|"
                      r"\bU\.?S\.? Steel\b|\bNippon Steel\b|\bJFE\b|\bKobe Steel\b|\bNucor\b|\bSteel Dynamics\b|\bCleveland[- ]Cliffs\b|\bArcelorMittal\b|\bThyssenkrupp Steel\b|\bPOSCO\b|\bHyundai Steel\b|\bBaosteel\b|\bBaowu\b|\bTata Steel\b|\bJSW Steel\b|\bJindal Steel\b|\bBlueScope\b|\bGerdau\b|\bSalzgitter\b|\bvoestalpine\b|\bSSAB\b|\bOutokumpu\b|\bTernium\b|\bTenaris\b|"
                      r"\balumini?um (?:prices?|tariffs?|smelters?|producers?|stocks?|imports?|output|supply|premiums?|giant|maker)\b|\bAlcoa\b|\bCentury Aluminum\b|\bNorsk Hydro\b|\bNovelis\b|\bHindalco\b|\bConstellium\b|\bAurubis\b|\bKorea Zinc\b|\bcopper (?:tariffs?|smelt\w*)\b|\bmet(?:allurgical)? coal\b|\bcoking coal\b", re.I)
STEEL_NOISE = re.compile(r"日鉄ソリューションズ|social contribution|ラグビー|野球|サッカー|バレー|バスケ|陸上部|駅伝|鹿島アントラーズ|スティーラーズ|ブレイブルーパス|選手|監督|試合|逮捕|容疑|書類送検|死亡|けが|重傷|労災|火災|爆発|求人|募集|採用|転職|年収|就活|インターン|人事異動|年金|老後|見学|体験|イベント|世界遺産|遺構|観光|イルミネーション|夜景|"
                         r"フライパン|水筒|タンブラー|鍋|包丁|キッチン|ボトル|腕時計|時計|アクセサリー|セール(?!ス)|おすすめ|オススメ|ランキング|レビュー|プレゼント|"
                         r"\bSteelers?\b|\bPittsburgh\b.*\b(?:game|coach|quarterback)|\bMan of Steel\b|\bsteel drum|\bdamascus\b|\bstainless steel (?:watch|cookware|bottle|appliance|sink|tumbler|pan)|\bcookware\b|\bknife\b|\bknives\b|\bnerves of steel\b|\bsteelhead|\bReal Steel\b|\bfootball\b|\bkilled\b|\bdies\b|\bexplosion\b|\bfire at\b|class action|law firm|shareholder alert|market size|\bbest \d", re.I)
STEEL_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場(?!来)|売却|子会社化|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bstake\b|joint venture|\bbid\b", re.I)),
    ("関税・政策", re.compile(r"関税|無税枠|規制|制裁|不当廉売|ダンピング|政府|経産省|補助|トランプ|セーフガード|tariff|sanction|dumping|quota|safeguard|\bCBAM\b|Trump|\bEU\b|Brussels|senat|congress|\bduty\b|\bduties\b", re.I)),
    ("鋼材の値段", re.compile(r"値上げ|値下げ|価格|相場|市況|販価|\bpric|premium", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("アルミ・銅・その他の金属", re.compile(r"アルミ|銅|チタン|亜鉛|ニッケル|UACJ|日軽金|日本軽金属|alumini?um|copper|zinc|titanium|nickel|Alcoa", re.I)),
    ("工場・脱炭素", re.compile(r"高炉|電炉|水素|脱炭素|設備|投資|新設|休止|工場|製鉄所|furnace|hydrogen|green steel|\bplant\b|\bmill|invest|capacity", re.I)),
    ("生産・需要", re.compile(r"粗鋼|生産|需要|輸出|輸入|減産|output|production|demand|export|import", re.I)),
]

# 医療機器・医療サービスのニュース。会社の決算、製品の承認、介護報酬・診療報酬、米国の医療保険、買収を選び、薬の話（創薬の業種）、事件・事故、健康の豆知識は載せない
MEDICAL_JA = re.compile(r"医療機器|医療用?ロボット|手術(?:支援)?ロボット|内視鏡(?!検査を)|人工関節|ペースメーカー|カテーテル|補聴器|コンタクトレンズ|血糖(?:測定|値測定|センサー|値センサー)|人工呼吸器|画像診断|(?:検査薬|検査キット|臨床検査|遺伝子検査)(?:大手|会社|の|が|を)|電子カルテ|オンライン診療|遠隔(?:医療|診療)|医療(?:DX|ＤＸ|IT|AI|ＡＩ|データ|法人|費(?:率|抑制|の伸び|の増加)|保険(?:大手|会社|株))|"
                        r"診療報酬|介護(?:報酬|事業者?|大手|会社|業界|保険|施設|ロボット|株|職員?|人材|サービス)|障害福祉(?:サービス|報酬)|老人ホーム|訪問(?:看護|介護)|病院(?:経営|グループ|の?赤字|の?倒産|大手|チェーン|再編)|調剤(?:薬局|大手|報酬)|薬局(?:大手|各社|再編|チェーン)|"
                        r"テルモ|オリンパス|シスメックス|ニプロ|日本光電|朝日インテック|メニコン|フクダ電子|日本ライフライン|島津製作所|HOYA|ＨＯＹＡ|エムスリー|(?<![A-Za-z])JMDC|メドレー(?=[がはの、（])|H\.?U\.?グループ|栄研化学|アンビス|サンウェルズ|シーユーシー|シップヘルスケア|クオール|アインHD|アインホールディングス|日本調剤|"
                        r"メドトロニック|アボット|ストライカー(?=.*(?:医療|人工|買収|決算))|ボストン・サイエンティフィック|インテュイティブ・サージカル|ダビンチ|デクスコム|GEヘルスケア|ＧＥヘルスケア|シーメンス・?ヘルシニアーズ|フィリップス(?!曲線)|エシロール|イルミナ(?=[がはの、])|ユナイテッドヘルス|エレバンス|シグナ(?=[がはの、（])|ヒューマナ|センティーン|メディケア|メディケイド|マッケソン|テンパスAI", re.I)
MEDICAL_EN = re.compile(r"\bmedical devices?\b|\bmedtech\b|\bdevice ?makers?\b(?=.*\b(?:medical|heart|surgical|FDA)\b)|\bsurgical robots?\b|\brobotic surgery\b|\bpacemakers?\b|\bheart valves?\b|\bglucose monitors?\b|\bCGMs?\b|\binsulin pumps?\b|\bhearing aids?\b|\bdiagnostics (?:maker|company|firm|giant)s?\b|\btelehealth\b|\bdigital health\b|\bhospital (?:operator|chain|stocks?|system|giant)s?\b|\bhealth ?care stocks?\b|"
                        r"\bhealth insurers?\b|\bhealth insurance (?:stocks?|giant|premiums?|subsid\w+)\b|\bmanaged[- ]care\b|\bMedicare\b|\bMedicaid\b|\bObamacare\b|\bAffordable Care Act\b|\bdrug (?:distributor|wholesaler)s?\b|\bnursing homes?\b(?=.*\b(?:operator|rule|stock|deal)\b)|"
                        r"\bUnitedHealth\w*\b|\bElevance\b|\bCigna\b|\bHumana\b|\bCentene\b|\bMolina Healthcare\b|\bOscar Health\b|\bHCA Healthcare\b|\bTenet Healthcare\b|\bDaVita\b|\bMcKesson(?! & )\b|\bCencora\b|\bCardinal Health\b|\bMedtronic\b|\bAbbott (?:Lab\w*|shares|stock|to|raises|cuts|profit|wins|says|beats)\b|\bStryker\b|\bBoston Scientific\b|\bEdwards Lifesciences\b|\bIntuitive Surgical\b|\bBecton Dickinson\b|\bGE Health ?Care\b|\bSiemens Healthineers\b|\bPhilips(?:'s?|’s?)? (?:shares|stock|profit|CEO|recall\w*|raises|cuts|sees|forecasts?|earnings|sales|orders|respiron\w+|health\w*|medical|to (?:buy|sell|cut|invest))\b|\bEssilorLuxottica\b|\bDexcom\b|\bInsulet\b|\bHologic\b|\bIllumina\b|\bGuardant\b|\bNatera\b|\bTempus AI\b|\bLabcorp\b|\bQuest Diagnostics\b|\bHims & Hers\b|\bTeladoc\b|\bDoximity\b|\bVeeva\b|\bOlympus Corp|\bTerumo\b|\bSysmex\b", re.I)
MEDICAL_NOISE = re.compile(r"絶縁|泣き崩|[0-9０-９]+歳(?!以上)|ちゃんねる|知恵袋|発言小町|友達|逮捕|容疑|書類送検|起訴|虐待|殺人|死亡|事故死|医療事故|医療ミス|横領|着服|クラスター|食中毒|火災|転倒|行方不明|看護師の[^。]*(?:告白|悩み|本音)|体験談|闘病|芸能|タレント|俳優|女優|訃報|クリニック(?:院長|が開院|開院)|開院|内覧会|募集|求人|採用情報|セミナー|講座|シンポジウム|見学|寄贈|表彰|コンクール|(?:防ぐ|予防する)(?:方法|コツ|食)|おすすめ|オススメ|ランキング|レビュー|キャンペーン|プレゼント|クーポン|福袋|医療費控除|確定申告|カラコン|カラーコンタクト|(?<!高)介護(?:体験|日記|離職を防ぐ方法)|親の介護|老後の?(?:お金|資金)|オリンパス(?:の)?(?:カメラ|ペン|OM)|競馬|スポニチ|日刊スポーツ|目標株価|投資判断|レーティング|"
                           r"\bOLED\b|\bTVs?\b|\bespresso\b|\bBoxing Day\b|\bshavers?\b|\btoothbrush|\bprice targets?\b|\b(?:upgrades?|downgrades?|initiates?|reiterates)\b|\barrest|\bmurder|\bkilled\b|\bshot\b|\bshooting\b|\bdies\b|\bobituar|\bMangione\b|\bhow to (?:sign up|enroll|choose|pick)\b|\bopen enrollment (?:tips|guide|deadline)|\bbest (?:Medicare|hearing aids?|health insurance|telehealth)\b|\bMedicare (?:Part B )?premiums? (?:will|in) (?:cost|20\d\d)[^.]*\bretire|\bretirees?\b|\bSocial Security\b|\bscam|\bscholarship|\bstadium\b|\bsponsor|\bmarathon\b|\bLee Jin-man\b|class action|law firm|shareholder alert|investor alert|market size|market report|\bMack Trucks?\b|\bPhilips Hue\b|\bBryce\b", re.I)
MEDICAL_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場(?!企業)|売却|子会社化|分社|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|\bstake\b|spin[- ]?off", re.I)),
    ("介護・診療報酬", re.compile(r"介護|診療報酬|障害福祉|老人ホーム|訪問看護|調剤報酬|nursing home|home health", re.I)),
    ("米国の医療保険", re.compile(r"ユナイテッドヘルス|エレバンス|シグナ|ヒューマナ|センティーン|メディケア|メディケイド|医療保険|UnitedHealth|Elevance|Cigna|Humana|Centene|Molina|Oscar Health|Medicare|Medicaid|Obamacare|Affordable Care|insurers?|insurance|managed care", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("承認・規制・品質", re.compile(r"承認|認可|規制|回収|リコール|警告書|薬事|厚労省|FDA|関税|訴訟|\bapprov|\bclear(?:s|ed|ance)\b|\brecalls?\b|warning letter|regulat|tariff|lawsuit|\bCMS\b", re.I)),
    ("検査・医療IT", re.compile(r"検査|診断|遺伝子|電子カルテ|オンライン診療|遠隔|医療(?:DX|ＤＸ|IT|AI|ＡＩ|データ)|エムスリー|JMDC|メドレー|シスメックス|diagnos|genom|telehealth|digital health|Labcorp|Quest|Illumina|Tempus|Veeva|Doximity|Hims|Teladoc", re.I)),
    ("病院・薬局", re.compile(r"病院|薬局|調剤|クリニック|hospital|pharmac|HCA|Tenet|DaVita|McKesson|Cencora|Cardinal", re.I)),
    ("医療機器", re.compile(r"医療機器|内視鏡|カテーテル|手術|ロボット|人工|補聴器|レンズ|血糖|テルモ|オリンパス|メドトロニック|アボット|device|medtech|surgical|surgery|glucose|insulin|valve|hearing|Medtronic|Abbott|Stryker|Boston Scientific|Edwards|Intuitive|Philips|Dexcom", re.I)),
]

# 素材・化学のニュース。会社の決算、原料の値段、買収と設備の集約、半導体の材料の話を選び、事故や学校の実験、商品の宣伝は載せない
CHEM_JA = re.compile(r"化学(?:大手|メーカー|各社|会社|業界|株|品|工業|事業|・素材)|総合化学|石油化学|石化(?!石|燃料)|素材(?:大手|メーカー|各社|株|産業|業界)|ナフサ|エチレン|ポリエチレン|塩ビ|塩化ビニ|合成ゴム|樹脂(?:大手|メーカー|の値上げ|事業)|"
                     r"半導体(?:の)?(?:材料|素材)|電子材料|フォトレジスト|封止材|電池(?:の)?(?:材料|素材)|炭素繊維|リチウム(?!イオン電池(?:を|が|から)(?:発火|火災))|カーボンブラック|"
                     r"塗料|インキ|香料|産業ガス|工業ガス|農薬|化学肥料|肥料(?:価格|大手|高|の)|製紙|段ボール|(?:古紙|パルプ)価格|セメント|板ガラス|ガラス基板|タイヤ(?:大手|メーカー|各社|の値上げ|事業|工場|関税)|"
                     r"三菱ケミカル|住友化学|旭化成|三井化学|東ソー|信越化学|レゾナック|クラレ|カネカ|トクヤマ|日本触媒|日東電工|東レ|帝人|東洋紡|ユニチカ|日産化学|JSR|ＪＳＲ|富士フイルム|日本ペイント|関西ペイント|エア・ウォーター|日本酸素|AGC|ＡＧＣ|日本板硝子|日本電気硝子|太平洋セメント|日本ガイシ|日本特殊陶業|ブリヂストン|横浜ゴム|住友ゴム|TOYO ?TIRE|王子(?:HD|ホールディングス|製紙)|日本製紙|レンゴー|TOPPAN|大日本印刷|"
                     r"BASF|ダウ・ケミカル|デュポン|リンデ|エア・リキード|スリーエム|米3M|コーニング|アルベマール|ミシュラン|グッドイヤー")
CHEM_EN = re.compile(r"\b(?:petro|agro|specialty )?chemicals? (?:makers?|companies|company|giants?|industry|producers?|stocks?|sector|prices?|firms?|group|maker's|plants?)\b|\bpetrochemicals?\b|\bnaphtha\b|\bethylene\b|\bpolyethylene\b|\bpolypropylene\b|\bPVC (?:prices?|makers?)\b|\bresin prices?\b|\bindustrial gas(?:es)?\b|\bphotoresists?\b|\bspecialty materials?\b|\bcarbon fib(?:er|re)\b|"
                     r"\blithium (?:prices?|producers?|miners?|giant|supply|demand|stocks?|output|market)\b|\bfertili[sz]ers?\b|\bpotash\b|\bcrop (?:protection|chemicals?)\b|\bpesticides?\b|\bpaints? (?:makers?|giants?|companies|company)\b|\bcoatings? (?:makers?|giants?|companies|company|merger)\b|\bpackaging (?:makers?|giants?|companies|company|firm|group)\b|\bcorrugated\b|\bcontainerboard\b|\bcement (?:makers?|prices?|producers?)\b|\btire ?makers?\b|\btyre ?makers?\b|\btire (?:companies|company|tariffs?|prices?)\b|"
                     r"\bBASF\b|\bDow (?:Inc|Chemical|to (?:cut|close|shut|sell))\b|\bLyondellBasell\b|\bDuPont\b|\bQnity\b|\bLinde\b|\bAir Products\b|\bAir Liquide\b|\b3M(?:'s| Co| to| raises| cuts| shares| stock| profit| beats)\b|\bCorning\b|\bAlbemarle\b|\bCorteva\b|\bVylor\b|\bNutrien\b|\bMosaic Co|\bCF Industries\b|\bSherwin[- ]Williams\b|\bPPG\b|\bAkzo ?Nobel\b|\bAxalta\b|\bEcolab\b|\bEvonik\b|\bArkema\b|\bSolvay\b|\bLG Chem\b|\bAsahi Kasei\b|\bMitsui Chemicals\b|\bMitsubishi Chemical\b|\bSumitomo Chemical\b|\bShin-Etsu\b|\bInternational Paper\b|\bSmurfit\b|\bAmcor\b|\bMichelin\b|\bGoodyear\b|\bBridgestone\b|\bPirelli\b", re.I)
CHEM_NOISE = re.compile(r"ミシュラン(?:掲載|ガイド|の?星|[一二三]つ星)|人事、|お蔵入り|ファインダー|(?i:\b(?:blast|explosion|missing|killed|injured)\b)|化学(?:賞|の授業|反応(?:が|する)?(?:起き|バツグン|抜群)|実験|部|兵器|療法|物質過敏)|ノーベル化学|生化学|入試|高校|中学|大学受験|理科|自由研究|石綿|アスベスト|異臭|爆発|火災|火事|出火|けが|死亡|書類送検|逮捕|訴えた|[0-9０-９]+歳|"
                        r"タイヤ(?:交換|チェーン|の選び方|館)|スタッドレス|冬用タイヤ|パンク|脱輪|雪道|セール|おすすめ|オススメ|ランキング|新発売|キャンペーン|プレゼント|駅伝|陸上|バレー|ラグビー|ゴルフ|テニス|野球|サッカー|サンガスタジアム|"
                        r"就活|採用|転職|年収|インターン|新卒|内定|人事異動|求人|DIY|塗り替え|香水|手荒れ|折り紙|和紙|"
                        r"\bchemical (?:weapons?|spill|leak|attack|peel|romance|burns?)|\bexplosion|\bfire at\b|\bkilled\b|\bdies\b|\binjur|\barrest|\bpainting\b|\bpaint colou?rs?\b|\bhow to\b|\bbest (?:tires?|paint)|\bwinter tires?\b|\bblack friday|\bclass action|law firm|shareholder alert|market size|\bCAGR\b|\bGoodyear blimp|\bblimp\b|\bfootball\b|\bMichelin[- ](?:star|guide|restaurant|chef)|\bstarred\b|ミシュラン(?:ガイド|の星|.{0,3}つ星)|星付き|ビブグルマン|\bCorning,? (?:N\.?Y|New York|city|school|police|museum)", re.I)
CHEM_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|集約|再編|出資|提携|売却|撤退|子会社|\bacqui|\bmerg|takeover|\bbuyout|\bto buy\b|\bspin[- ]?off|\bstake\b|\bdivest|\bto sell\b", re.I)),
    ("原料・値上げ", re.compile(r"ナフサ|エチレン|値上げ|値下げ|原料|市況|価格|原油|リチウム|naphtha|ethylene|\bprices?\b|\bpricing\b|feedstock|\boil\b|lithium|\bresin", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("半導体・電池の材料", re.compile(r"半導体|電子材料|フォトレジスト|封止材|基板|電池|ウエハー|AI(?![a-z])|ＡＩ|semiconductor|\bchips?\b|photoresist|batter|wafer|data ?cent", re.I)),
    ("政策・関税", re.compile(r"関税|規制|政府|経産省|環境省|補助|PFAS|ＰＦＡＳ|脱炭素|tariff|regulat|\bEPA\b|sanction|forever chemicals|lawsuit", re.I)),
    ("農薬・肥料", re.compile(r"農薬|肥料|fertili|potash|crop|pesticid|herbicid|\bseeds?\b", re.I)),
    ("紙・包装・タイヤ", re.compile(r"製紙|段ボール|紙|包装|印刷|タイヤ|ゴム|ガラス|セメント|paper|packag|\bt[iy]res?\b|tiremaker|glass|cement", re.I)),
    ("設備・技術", re.compile(r"工場|設備|増産|新素材|開発|量産|plant|factory|capacity|expan", re.I)),
]

# 水インフラのニュース。上下水道の会社の決算と投資、古い管の更新、超純水、水の規制を選び、断水の案内や水道の詐欺、水回りの商品の記事は載せない
WATER_JA = re.compile(r"上下水道|水道(?:管|料金|事業|会社|網|インフラ|施設|メーター|代)|下水(?:道|管|処理|汚泥)|水インフラ|水ビジネス|水処理|超純水|浄水場|海水淡水化|淡水化|管路|漏水|水質(?:基準|規制|検査)|ＰＦＡＳ|PFAS|ウォーターPPP|ウォーターＰＰＰ|水関連株|排水(?:機場|処理|ポンプ)|スマート(?:水道)?メーター|"
                      r"栗田工業|オルガノ|野村マイクロ|メタウォーター|月島(?:HD|ＨＤ|ホールディングス)|三菱化工機|前澤(?:HD|ＨＤ|ホールディングス|工業|化成|給装)|日水コン|(?<![A-Za-z])NJS(?![A-Za-z])|ＮＪＳ|オリジナル設計|日本ヒューム|日本鋳鉄管|栗本鉄工|栗本鐵工|酉島製作所|鶴見製作所|キッツ(?!カ)|ヴェオリア|ザイレム|アメリカン・ウォーター|テムズ・?ウォーター|セバーン・トレント|サベスプ")
WATER_EN = re.compile(r"\bwater (?:utilit\w+|compan(?:y|ies)|infrastructure|treatment|stocks?|mains?|pipes?|bills?|rates?|sector|industry|reuse|recycling|supplier|regulator|systems?|technolog\w+|scarcity|shortage)\b|\bwastewater\b|\bsewage\b|\bsewer(?:s|age)?\b|\bultrapure water\b|\bdesalination\b|\bdrinking water\b|\blead pipes?\b|\bstormwater\b|\bPFAS\b|\bOfwat\b|"
                      r"\bXylem\b|\bVeralto\b|\bPentair\b|\bEcolab\b|\bAmerican Water\b|\bEssential Utilities\b|\bAmerican States Water\b|\bCalifornia Water Service\b|\bBadger Meter\b|\bMueller Water\b|\bCore & Main\b|\bAdvanced Drainage\b|\bWatts Water\b|\bZurn Elkay\b|\bEnergy Recovery\b|\bVeolia\b|\bThames Water\b|\bSevern Trent\b|\bUnited Utilities\b|\bPennon\b|\bSabesp\b|\bKurita\b|\bGeberit\b|\bGeorg Fischer\b|\bTetra Tech\b", re.I)
WATER_NOISE = re.compile(r"断水のお知らせ|米軍|(?:PFAS|ＰＦＡＳ)(?:の)?汚染|fell into|断水情報|給水車|水道水で|洗い方|掃除|節約(?:術|法)|浄水器おすすめ|おすすめ|オススメ|ランキング|レビュー|セール(?!ス)|詐欺|悪質|逮捕|容疑|書類送検|死亡|けが|重傷|転落|水難|プール(?:で|の事故)|水泳|選手|監督|試合|求人|採用|転職|年収|人事異動|募集|イベント|見学|体験|"
                         r"化粧|フライパン|消火器|テフロン|イルミネーション|温泉|水族館|銭湯|"
                         r"\bboil[- ]water\b|\bhot water bottle|\bwater bottle|\bswim|\bdrown|\bpool party|\bkilled\b|\bdies\b|\bdied\b|\barrest|\bfootball\b|\bgame\b|\bcoach\b|\brecipe|\bweight loss\b|class action|law firm|shareholder alert|market size|\bbest \d|\bwater main break (?:closes|floods|shuts)|\bcookware\b|\bmakeup\b|\bcosmetics?\b", re.I)
WATER_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|売却|子会社化|民営化|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bstake\b|joint venture|\bbid\b|privati[sz]", re.I)),
    ("超純水・半導体", re.compile(r"超純水|半導体|TSMC|データセンター|ultrapure|semiconductor|\bchips?\b|data cent", re.I)),
    ("水質・PFAS", re.compile(r"PFAS|ＰＦＡＳ|水質|有機フッ素|汚染|\bEPA\b|drinking water|lead pipe|pollution|contamin|forever chemical", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("料金・政策", re.compile(r"料金|値上げ|予算|補助|法改正|下水道法|国交省|国土交通省|政府|自治体|規制|\brates?\b|\bbills?\b|Ofwat|regulator|congress|senat|commission|government|\bfine[ds]?\b", re.I)),
    ("老朽化・工事", re.compile(r"老朽|更新|耐震|点検|陥没|漏水|工事|受注|ドローン|\bpipes?\b|\bmains?\b|replace|infrastructure|contract|sewer", re.I)),
    ("淡水化・海外の水", re.compile(r"淡水化|海外|インド|中東|サウジ|desalination|\bIndia\b|Saudi|Middle East|drought|scarcity|shortage", re.I)),
]

# 機械・ものづくりのニュース。工作機械と設備の投資、電子部品、自動車メーカーと部品、スポーツ用品の会社の決算と再編を選ぶ。
# 新車の試乗や商品の紹介、事故は載せない（自動運転・ロボットは別の業種のページ）
MACHINE_JA = re.compile(r"工作機械|機械受注|産業機械|建設機械|農業機械|設備投資|自動車部品|自動車(?:大手|メーカー|各社|業界|関税|生産|株)|新車販売|電子部品|コネクター|コンデンサ|計測機器|ベアリング|軸受|電動工具|プレス機|機械株|部品メーカー|スポーツ用品|"
                        r"アマダ|マキタ(?![ぁ-ん])|DMG森精機|ＤＭＧ森精機|オークマ|牧野フライス|ツガミ|芝浦機械|ホシザキ|オーエスジー|横河電機|堀場製作所|アズビル|アンリツ|日置電機|ヒロセ電機|村田製作所|太陽誘電|ミネベア|ニデック|スズキ(?:、|が|の(?:株|純|営業|決算|インド)|株)|マツダ|三菱自(?!衛)|日産自|日産、|SUBARU|ホンダ(?:、|が|の)|トヨタ紡織|豊田合成|トヨタ系|東海理化|テイ・エス|スタンレー電気|小糸製作所|アイシン|デンソー|シマノ(?:、|が|の|株)|アシックス|ミズノ(?:、|が|の|株)|ゴールドウイン|ヨネックス|ハネウェル|エマソン|キャタピラー|フェラーリ|ダイムラー・トラック")
MACHINE_EN = re.compile(r"\bmachine tools?\b|\bmachinery orders\b|\bindustrial (?:machinery|automation|stocks?|giant|conglomerate)\b|\bauto parts?\b|\bauto suppliers?\b|\bautomakers?\b|\bcarmakers?\b|\bfactory orders\b|\bdurable goods\b|\bcapital goods\b|\bpower tools?\b|\btruck ?makers?\b|\belectronic components?\b|"
                        r"\bHoneywell\b|\bEmerson Electric\b|\bParker[- ]Hannifin\b|\bIllinois Tool Works\b|\bIngersoll Rand\b|\bStanley Black\b|\bJohnson Controls\b|\bFastenal\b|\bGrainger\b|\bAmphenol\b|\bJabil\b|\bBorgWarner\b|\bAutoliv\b|\bPACCAR\b|\bFerrari (?:shares|profit|earnings|raises|cuts|forecast)|\bHarley-Davidson\b|\bAutoZone\b|\bDeckers\b|\bOn Holding\b|\bAmer Sports\b|\bAsics\b|\bShimano\b|\bMakita\b|\bSuzuki Motor\b|\bMazda\b|\bAtlas Copco\b|\bSandvik\b|\bWhirlpool\b|\bSharkNinja\b", re.I)
MACHINE_NOISE = re.compile(r"試乗|内装|外観|発売記念|新型.{0,12}(?:登場|公開|発表|デビュー)|特別仕様|限定(?:モデル|カラー|発売)|レビュー|おすすめ|ランキング|中古|カスタム|キャンペーン|プレゼント|コラボ|着こなし|スニーカー|セール(?!ス)|事故|衝突|逮捕|容疑|書類送検|死亡|けが|重傷|横転|火災|盗難|盗ま|試合|優勝|選手|監督|代表|Jリーグ|Ｊリーグ|Fリーグ|F1|Ｆ１|MotoGP|モトGP|レース|ラリー|サーキット|ゴルフ(?:場|ツアー|女子)|駅伝|マラソン大会|部活|野球|サッカー|求人|採用|年収|人事異動|"
                           r"\breview\b|test drive|first drive|\brecall(?:s|ed)?\b|\bcrash|\bkilled\b|\barrest|\bFormula (?:1|One)\b|\bGrand Prix\b|\bF1\b|\bMotoGP\b|\bNASCAR\b|\bdeals?\b.*\boff\b|\d+% off|\bbest \d|sneaker release|colou?rway|class action|law firm|shareholder alert|market size|\bCAGR\b|\bcoupon|\bgift\b", re.I)
MACHINE_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|売却|子会社化|非公開化|分社|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bstake\b|joint venture|\bspin-?off", re.I)),
    ("関税・政策", re.compile(r"関税|トランプ|USTR|ＵＳＴＲ|規制|輸出管理|政府|補助|経産省|経済産業省|tariff|Trump|\btrade (?:war|deal|talks)|sanction|government|congress|subsid", re.I)),
    ("受注・設備投資", re.compile(r"受注|設備投資|工作機械|増産|新工場|投資|\borders?\b|capital (?:spending|goods|expenditure)|\bcapex\b|backlog|factory|new plant", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("自動車・部品", re.compile(r"自動車|新車|スズキ|マツダ|日産|ホンダ|トヨタ|三菱自|SUBARU|部品|automaker|carmaker|\bcars?\b|vehicle|truck|auto ", re.I)),
    ("電子部品・計測", re.compile(r"電子部品|コネクタ|コンデンサ|計測|センサー|半導体|データセンター|component|connector|sensor|semiconductor|data cent", re.I)),
    ("スポーツ・暮らし", re.compile(r"アシックス|ミズノ|シマノ|ゴールドウイン|ヨネックス|スポーツ|文具|家具|時計|家電|shoe|sneaker|footwear|sport|appliance|watch", re.I)),
]

# サービス・教育のニュース。学習塾・人材・フィットネス・葬儀・警備・M&A仲介の会社と、雇用の統計、働き方の法律を選ぶ。事件と求人の案内は載せない
SERVICE_JA = re.compile(r"学習塾|予備校|進学塾|個別指導|教育(?:サービス|大手|関連株|費)|有効求人倍率|完全失業率|失業率|雇用統計|人手不足|人材(?:派遣|紹介|サービス|大手|会社)|派遣(?:会社|大手|社員|労働)|技能実習|育成就労|同一労働同一賃金|フィットネス|スポーツクラブ|スポーツジム|ブライダル|結婚式場|葬儀(?:大手|会社|社)|葬祭|保育(?:大手|所の運営|事業)|警備(?:大手|会社|業)|ビル管理|M&A仲介|Ｍ＆Ａ仲介|日本版DBS|日本版ＤＢＳ|こども性暴力防止法|"
                        r"ナガセ(?:、|の|が)|東進ハイスクール|早稲田アカデミー|リソー教育|明光ネットワーク|学研(?:HD|ＨＤ|ホールディングス)|ベネッセ|メイテック|オープンアップ|パソナ|パーソル|リクルート(?:HD|ＨＤ|ホールディングス)|カーブス(?:HD|ＨＤ|ホールディングス|、|の)|ルネサンス(?:、|の株)|chocoZAP|チョコザップ|ＲＩＺＡＰ|RIZAP|ダスキン|セコム|ALSOK|ＡＬＳＯＫ|日本M&A|日本Ｍ＆Ａ|ストライク(?:、|の株)|M&Aキャピタル|Ｍ＆Ａキャピタル|ユー・エス・エス|シンタス|アデコ|ランスタッド|マンパワー(?:グループ|G)")
SERVICE_EN = re.compile(r"\bstaffing (?:firm|compan|industry|stocks?|agenc)\w*|\btemp(?:orary)? (?:staffing|workers?|agenc\w+|help)\b|\bjobs report\b|\bnonfarm payrolls?\b|\bjobless claims\b|\blabor market\b|\bunemployment rate\b|\bhiring (?:slow|pick|freez|fall|ris)\w*|\buniform rental\b|\bpest control\b|\bgym (?:chain|operator|stocks?)\b|\bfitness (?:chain|operator|stocks?)\b|\bfuneral (?:home operator|compan\w+|operator)\b|\bfor-profit (?:college|education)\b|\bonline education\b|\btutoring (?:firm|compan\w+)\b|\bchild ?care provider\b|"
                        r"\bCintas\b|\bUniFirst\b|\bRollins\b|\bManpowerGroup\b|\bRobert Half\b|\bKorn Ferry\b|\bAdecco\b|\bRandstad\b|\bUpwork\b|\bPlanet Fitness\b|\bLife Time Group\b|\bVail Resorts\b|\bSix Flags\b|\bH&R Block\b|\bBright Horizons\b|\bAramark\b|\bCompass Group\b|\bSodexo\b|\bRentokil\b|\bSecuritas\b|\bEquifax\b|\bTransUnion\b|\bExperian\b|\bVerisk\b|\bCopart\b|\bCoursera\b|\bTAL Education\b|\bNew Oriental\b|\bDuolingo\b", re.I)
SERVICE_NOISE = re.compile(r"逮捕|容疑|書類送検|起訴|殺害|死亡|けが|重傷|転落|事件|窃盗|盗撮|詐欺|脅迫|暴行|わいせつ|家族葬で|葬儀で|葬儀に|の葬儀|葬儀・告別式|通夜|弔問|国葬|求人情報|アルバイト募集|採用情報|募集中|参加者募集|体験談|体験会|おすすめ|オススメ|ランキング|口コミ|キャンペーン|プレゼント|コラボ|筋トレ(?:法|メニュー)|ダイエット|合格体験|講座の案内|セミナー(?:開催|を開催)|人事異動|試合|優勝|野球|サッカー|ボウリング|"
                           r"\barrest|\bkilled\b|\bmurder|\bshooting\b|\bdies\b|\bdied\b|\bobituar|\bworkout\b|\bweight loss\b|\bbest \d|\bcoupon|\d+% off|data breach.*class action|class action|law firm|shareholder alert|market size|\bCAGR\b|\bfootball\b|\bbasketball\b|\bcoach\b", re.I)
SERVICE_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|売却|子会社化|非公開化|M&A|Ｍ＆Ａ|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bstake\b|\bFTC\b|antitrust", re.I)),
    ("雇用の統計", re.compile(r"有効求人倍率|失業率|雇用統計|payroll|jobs report|jobless|unemployment|labor market", re.I)),
    ("法律・制度", re.compile(r"法改正|施行|制度|厚労省|厚生労働省|文科省|政府|育成就労|技能実習|同一労働|最低賃金|DBS|ＤＢＳ|無償化|\blaw\b|\brule\b|regulat|government|minimum wage", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("教育・学習塾", re.compile(r"塾|予備校|教育|受験|入試|学研|ナガセ|東進|リソー|早稲田アカデミー|educat|tutor|college|Coursera|Duolingo|TAL|Oriental", re.I)),
    ("人材・人手不足", re.compile(r"人材|派遣|人手不足|採用|賃上げ|リクルート|パーソル|パソナ|メイテック|staffing|hiring|Manpower|Adecco|Randstad|Robert Half|Upwork|worker", re.I)),
    ("フィットネス・暮らし", re.compile(r"フィットネス|ジム|スポーツクラブ|カーブス|ブライダル|葬|保育|ダスキン|警備|セコム|ALSOK|清掃|gym|fitness|funeral|resort|uniform|pest|child ?care", re.I)),
]

# 通信・放送のニュース。携帯と光回線の料金・契約、電波の割り当て、通信の設備、テレビ局の決算と再編を選ぶ。
# スマホの機種や番組・出演者の話、プロ野球の球団は載せない
TELECOM_JA = re.compile(r"携帯(?:大手|料金|各社|キャリア|事業|電話(?:大手|料金|会社))|通信(?:大手|料金|各社|会社|障害|事業|株|インフラ|網)|格安スマホ|格安SIM|基地局|光回線|光ファイバー|光通信|海底ケーブル|周波数|電波(?:オークション|の割り当て|割り当て|法|利用料)|プラチナバンド|5G|５Ｇ|6G|６Ｇ|IOWN|ＩＯＷＮ|衛星通信|スマホ直接通信|スターリンク|放送(?:局|法|大手|事業)|テレビ局|民放|在京キー局|"
                        r"NTT|ＮＴＴ|ドコモ|KDDI|ＫＤＤＩ|ソフトバンク(?!グループ|Ｇ|G|ホークス)|楽天モバイル|フジ・メディア|フジHD|フジテレビ|日本テレビHD|日テレHD|TBSHD|TBSホールディングス|テレビ朝日HD|テレビ東京HD|AT&T|ＡＴ＆Ｔ|ベライゾン|Tモバイル|ノキア|エリクソン|シエナ(?:、|が|の|株)|ルメンタム|エクイニクス|アメリカン・タワー|ボーダフォン|ドイツテレコム|チャイナモバイル|中国移動")
TELECOM_EN = re.compile(r"\btelecom(?:s|munications)?\b|\bwireless (?:carriers?|spectrum|service|subscribers?|customers?)\b|\bspectrum (?:auction|sale|deal|licen[cs]es?)\b|\bC-band\b|\bbroadband\b|\bfiber (?:network|internet|business|expansion|deal)\b|\bcable (?:operator|company|giant)\b|\bcell towers?\b|\btower (?:operator|company|REIT)\b|\bsubsea cables?\b|\bbroadcasters?\b|\blocal TV stations?\b|\bTV station owner|\b[56]G\b|"
                        r"\bAT&T\b|\bVerizon\b|\bT-Mobile\b|\bCharter Communications\b|\bComcast\b|\bLumen Technologies\b|\bAmerican Tower\b|\bCrown Castle\b|\bEquinix\b|\bDigital Realty\b|\bCiena\b|\bLumentum\b|\bNokia\b|\bEricsson\b|\bMotorola Solutions\b|\bNexstar\b|\bTegna\b|\bSinclair\b|\bVodafone\b|\bDeutsche Telekom\b|\bTelefonica\b|\bBT Group\b|\bSK Telecom\b|\bGlobalstar\b|\bEchoStar\b|\bFCC\b", re.I)
TELECOM_NOISE = re.compile(r"ホークス|プロ野球|スポニチ|スポーツ報知|日刊スポーツ|デイリースポーツ|サンスポ|西スポ|投手|打者|捕手|野手|セーブ王|守備率|来季|コーチ|球場|地上波(?:初)?放送|ドラマ|共演|アニメ|劇場版|芸人|ドコモ調査|モバイル社会研究所|推し活|Amazonセール|％オフ|%オフ|円引き|値下げセール|球団|先発|本塁打|移籍|リーグワン|ラグビー|バレー|新ドラマ|主演|出演|俳優|女優|アナ(?:ウンサー)?(?:が|の|、)|タレント|番組表|見逃し配信|紅白|視聴者プレゼント|機種変更|新機種|ケース|レビュー|おすすめ|ランキング|使ってみた|比較してみた|キャンペーン|クーポン|ポイント還元|お得|無料で|殺害|逮捕|容疑|詐欺|書類送検|死亡|人事異動|求人|フィッシング|迷惑メール|NTTコノキュー|美術館|展覧会|駅伝|"
                           r"\breview\b|\bbest \d|\bbest (?:plans?|phones?|deals?)\b|\bdeals?\b.*\b(?:iphone|galaxy|pixel|phone)|\bfree (?:iphone|phone|galaxy)|\bhow to\b|\bcoupon|\d+% off|\bAT&T (?:Stadium|Park|Pebble)|\bT-Mobile (?:Arena|Center|Park)|\bVerizon Center\b|\bJerome Powell\b|class action|law firm|shareholder alert|market size|\bCAGR\b|\barrest|\bkilled\b|\bshooting\b|\bfootball\b|\bNFL\b", re.I)
TELECOM_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|売却|子会社化|非公開化|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bstake\b|joint venture|antitrust|spin-?off", re.I)),
    ("電波・規制", re.compile(r"周波数|電波|総務省|再免許|放送法|規制|政府|オークション|spectrum|auction|\bFCC\b|regulat|government|C-band", re.I)),
    ("料金・契約", re.compile(r"料金|値上げ|値下げ|プラン|契約|格安|解約|subscriber|price (?:hike|increase)|customers?\b|\bplans?\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("データセンター・光", re.compile(r"データセンター|光通信|光ファイバー|海底ケーブル|AI|IOWN|ＩＯＷＮ|data cent|fiber|optical|subsea|network", re.I)),
    ("テレビ・放送", re.compile(r"テレビ|放送|民放|広告|フジ|broadcast|\bTV\b|Nexstar|Sinclair|Tegna", re.I)),
    ("基地局・衛星", re.compile(r"基地局|5G|５Ｇ|6G|６Ｇ|衛星|スターリンク|障害|ノキア|エリクソン|satellite|tower|Nokia|Ericsson|outage", re.I)),
]

# 自動車・バイクのニュース。メーカーと部品、タイヤ、中古車の会社の決算と再編、販売台数、関税と環境の決まりを選ぶ。
# 試乗や新型の紹介、事故とレースは載せない（自動運転は「自動運転」のページ）
AUTO_JA = re.compile(r"自動車(?:大手|メーカー|各社|業界|関税|生産|株|部品|販売|税|産業|輸出|重量税)|新車販売|中古車(?:販売|大手|価格|相場|市場|輸出)|国内販売台数|世界販売|世界生産|二輪(?:車|事業|大手)|バイク(?:大手|メーカー|事業)|EV(?:販売|大手|事業|戦略|シフト|投資|補助)|ＥＶ(?:販売|大手|事業|戦略|投資|補助)|電気自動車|ハイブリッド車|HV(?:販売|の販売|が好調)|車載電池|タイヤ(?:大手|メーカー|各社)|部品メーカー|カー用品|レンタカー|整備士|"
                     r"トヨタ(?!スタジアム|紡織杯)|ホンダ(?:、|が|の|と)|日産(?:自|、|が|の|と)|マツダ|SUBARU|スバル(?:、|が|の)|三菱自(?!衛)|スズキ(?:、|が|の(?:株|純|営業|決算|インド)|株)|ダイハツ|ヤマハ発|カワサキモータース|いすゞ|日野自|三菱ふそう|アーチオン|ブリヂストン|住友ゴム|横浜ゴム|デンソー|アイシン|小糸製作所|豊田合成|東海理化|テイ・エス|スタンレー電気|ジヤトコ|マレリ|ネクステージ|IDOM|ＩＤＯＭ|ガリバー|オートバックス|イエローハット|ビッグモーター|WECARS|テスラ|BYD|ＢＹＤ|フォルクスワーゲン|ＶＷ|BMW|ＢＭＷ|メルセデス|ポルシェ|フェラーリ|ステランティス|ルノー|フォード|ゼネラル・モーターズ|GM、|米GM|現代自動車|マルチ・スズキ|カーバナ|ハーレー")
AUTO_EN = re.compile(r"\bautomakers?\b|\bcarmakers?\b|\bauto (?:parts?|suppliers?|sales|tariffs?|industry|dealers?|stocks?|loans?)\b|\bcar (?:sales|prices|makers?|dealers?|tariffs?|rental)\b|\bused[- ]cars?\b|\bvehicle (?:sales|deliveries|production)\b|\bEV (?:sales|makers?|demand|tax credit|market|plans?|startup)\b|\belectric vehicles?\b|\bhybrids?\b.*\b(?:sales|demand|cars?|vehicles?)\b|\bmotorcycles?\b|\btruck ?makers?\b|\btire ?makers?\b|"
                     r"\bToyota\b|\bHonda\b|\bNissan\b|\bMazda\b|\bSubaru\b|\bSuzuki Motor\b|\bMitsubishi Motors\b|\bYamaha Motor\b|\bBridgestone\b|\bGoodyear\b|\bFord Motor\b|\bFord(?:'s)? (?:shares|profit|earnings|raises|cuts|recalls|to|CEO|sales)\b|\bGeneral Motors\b|\bGM(?:'s)? (?:shares|profit|earnings|raises|cuts|to|CEO|sales)\b|\bStellantis\b|\bVolkswagen\b|\bBMW\b|\bMercedes(?:-Benz)?\b|\bPorsche\b|\bRenault\b|\bVolvo Cars\b|\bFerrari\b|\bAston Martin\b|\bBYD\b|\bGeely\b|\bHyundai Motor\b|\bKia\b|\bTesla\b|\bCarvana\b|\bCarMax\b|\bAutoNation\b|\bAutoZone\b|\bO'Reilly Auto\w*|\bAdvance Auto\b|\bHertz\b|\bAvis\b|\bHarley-Davidson\b|\bPaccar\b|\bBorgWarner\b|\bVisteon\b|\bValeo\b|\bContinental AG\b|\bMaruti Suzuki\b|\bTata Motors\b|\bMahindra\b", re.I)
AUTO_NOISE = re.compile(r"試乗|愛車|乗ってみた|試した|快適さ|芸人|タレント|内装を|外観|発売記念|新型.{0,12}(?:登場|公開|デビュー)|特別仕様|限定(?:モデル|カラー|発売)|レビュー|おすすめ|オススメ|ランキング|カスタム(?:車|カー)|キャンペーン|プレゼント|コラボ|ミニカー|プラモ|トミカ|事故|衝突|逮捕|容疑|書類送検|死亡|けが|重傷|横転|炎上|火災|盗難|盗ま|ひき逃げ|試合|優勝|選手|監督|Jリーグ|Ｊリーグ|F1|Ｆ１|MotoGP|モトGP|WRC|ル・マン|レース|ラリー|サーキット|駅伝|部活|野球|サッカー|ラグビー|求人|年収|人事異動|旧車|名車|懐かし|"
                        r"\breview\b|test drive|first drive|\brecall(?:s|ed|ing)?\b|\bcrash|\bkilled\b|\barrest|\bFormula (?:1|One)\b|\bGrand Prix\b|\bF1\b|\bMotoGP\b|\bNASCAR\b|\bIndyCar\b|\bLe Mans\b|\d+% off|\bbest \d|\bcoupon|class action|law firm|shareholder alert|market size|\bCAGR\b|robotaxi|\bHonda Center\b|\bToyota Center\b|\bMercedes-Benz (?:Stadium|Superdome)\b", re.I)
AUTO_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|売却|子会社化|非公開化|分社|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bstake\b|joint venture|\bspin-?off|partnership", re.I)),
    ("関税・規制・税金", re.compile(r"関税|トランプ|USTR|規制|政府|補助|減税|税制|自動車税|重量税|環境省|国交省|経産省|tariff|Trump|\btrade (?:war|deal|talks)|sanction|government|congress|regulat|emission|tax credit", re.I)),
    ("販売・生産の台数", re.compile(r"販売台数|新車販売|世界販売|世界生産|国内販売|増産|減産|生産(?:台数|停止|再開)|工場|\bsales\b|deliver|production|factory|plant", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("電気自動車・ハイブリッド", re.compile(r"EV|ＥＶ|電気自動車|ハイブリッド|HV|電池|electric|hybrid|batter|Tesla|BYD", re.I)),
    ("中古車・用品・タイヤ", re.compile(r"中古車|ネクステージ|IDOM|ガリバー|オートバックス|イエローハット|タイヤ|カー用品|レンタカー|used[- ]car|Carvana|CarMax|AutoZone|dealer|tire|Hertz|Avis", re.I)),
    ("メーカー・部品", re.compile(r"自動車|二輪|バイク|部品|トヨタ|ホンダ|日産|マツダ|SUBARU|スズキ|automaker|carmaker|vehicle|motorcycle|truck|auto ", re.I)),
]

# 半導体・AI 以外の業種のニュースのページ。ファイルは、見出しが news_業種.json、今日のポイントが digest_業種.json、
# 日ごとの記録が data/news_業種/ と 業種-news/ にある（業種の名前は companies.json の industries の id）
# noise（任意）に当たる見出しは載せない
# 銀行・保険のニュース。金利・銀行・保険・証券・決済の会社の話を選び、詐欺や強盗の事件、キャンペーンの宣伝は載せない
BANK_JA = re.compile(r"日銀|日本銀行|利上げ|利下げ|政策金利|長期金利|国債(?:利回り|の利回り)|(?<![A-Za-z])FRB(?![A-Za-z])|ＦＲＢ|FOMC|ＦＯＭＣ|雇用統計|消費者物価|住宅ローン|金融庁|金融政策|"
                     r"メガバンク|地銀|地方銀行|銀行株|銀行(?:の|が|は|に|と|、|大手|グループ|業界|持ち株)|ネット銀行|信託銀行|損保|生保|生命保険|損害保険|保険(?:会社|大手|株|業界|料率)|証券(?:会社|大手|株|業界)|ネット証券|"
                     r"三菱(?:UFJ|ＵＦＪ)|三井住友(?:FG|ＦＧ|フィナンシャル|銀行|海上|カード)|みずほ|りそな|ゆうちょ|かんぽ生命|東京海上|第一生命|第一ライフ|日本生命|野村(?:HD|ＨＤ|ホールディングス|証券)|大和証券|SBI(?:HD|ホールディングス|新生|証券)|ＳＢＩ|楽天銀行|楽天証券|オリックス|クレディセゾン|PayPay|"
                     r"JPモルガン|ゴールドマン|モルガン・スタンレー|バンク・オブ・アメリカ|シティグループ|ウェルズ・ファーゴ|ブラックロック|バークシャー|ドイツ銀行|HSBC|UBS|米?ビザ(?:、|と|が|は)(?=.*(?:決済|カード))|マスターカード|ステーブルコイン|キャッシュレス")
BANK_EN = re.compile(r"\b(?:Federal Reserve|FOMC|Bank of Japan|BOJ|interest rates?|rate (?:hike|cut)s?|Treasury yields?|jobs report|consumer price index|CPI)\b|\bbank (?:stocks?|shares|earnings|merger|regulat\w+|capital)\b|\b(?:big|regional|megabank|investment|Wall Street) banks?\b|\bbanking (?:sector|industry|giant)\b|\binsurers?\b|\binsurance (?:stocks?|giant|industry|premiums?)\b|"
                     r"\bJP ?Morgan\b|\bBank of America\b|\bBofA\b|\bWells Fargo\b|\bCitigroup\b|\bGoldman Sachs\b|\bMorgan Stanley\b|\bBlackRock\b|\bBlackstone\b|\bBerkshire Hathaway\b|\bCharles Schwab\b|\bRobinhood\b|\bCoinbase\b|\bVisa Inc\b|\bMastercard\b|\bAmerican Express\b|\bPayPal\b|\bSoFi\b|\bCapital One\b|"
                     r"\bHSBC\b|\bUBS\b|\bBarclays\b|\bDeutsche Bank\b|\bBNP Paribas\b|\bMUFG\b|\bMizuho\b|\bNomura\b|\bstablecoins?\b", re.I)
BANK_NOISE = re.compile(r"バファローズ|プロ野球|スポニチ|日刊スポーツ|スポーツ報知|投手|打点|本塁打|契約更改|(?:GG|ゴールデングラブ|ゴールデン・グラブ)賞|球団|プレゼント|円還元|都道府県ランキング|交通安全|役員人事について|ドラフト|FA宣言|強盗|特殊詐欺|詐欺(?:容疑|の疑い)|闇バイト|ひったくり|着服|血液銀行|人材バンク|キャンペーン|ポイント(?:還元|アップ|付与)|クーポン|お得|募集|求人|セミナー|占い|宝くじ|目標株価|投資判断|レーティング|"
                        r"\bprice targets?\b|\b(?:upgrades?|downgrades?|initiates?|raises|cuts|lowers|reiterates)\b.*\b(?:rating|target|to (?:buy|sell|hold|neutral|overweight|underweight|outperform))\b|\bbank robber|\bfood banks?\b|\bblood banks?\b|\bWest Bank\b|\bbest (?:credit cards?|savings|CD rates|mortgage)|\bmortgage rates today\b|\bCD rates\b|\bscholarship|\bstadium\b|\bmarathon\b|\bdowngrades?\b|\bupgrades\b|Credit Card Review|class action|law firm|shareholder alert|market size", re.I)
BANK_TOPICS = [
    ("金利・中央銀行", re.compile(r"日銀|日本銀行|利上げ|利下げ|金利|利回り|FRB|ＦＲＢ|FOMC|ＦＯＭＣ|雇用統計|消費者物価|\bFed\b|Federal Reserve|FOMC|Bank of Japan|\bBOJ\b|interest rates?|rate (?:hike|cut)|yields?|jobs report|\bCPI\b", re.I)),
    ("買収・統合", re.compile(r"買収|TOB|ＴＯＢ|統合|合併|出資|提携|上場|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|\bstake\b", re.I)),
    ("規制・政策", re.compile(r"金融庁|規制|法案|改正|制裁|処分|行政|資本|課徴金|訴訟|regulat|capital (?:rule|requirement|surcharge)|senat|congress|lawsuit|\bfined?\b|settle|Trump|\bSEC\b|\bCFPB\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("カード・決済", re.compile(r"決済|カード|キャッシュレス|ステーブルコイン|PayPay|暗号資産|ビットコイン|payments?|credit cards?|\bVisa\b|Mastercard|PayPal|stablecoin|crypto|bitcoin", re.I)),
    ("保険", re.compile(r"保険|損保|生保|東京海上|生命|insur", re.I)),
]

# 食品・日用品のニュース。会社の決算と値上げ、原料の値段、税金、買収を選び、新商品・レシピ・回収・食中毒の話は載せない
FOOD_JA = re.compile(r"食品(?:株|大手|各社|業界|メーカー|の値上げ|値上げ|の消費税|卸|最大手)|飲食料品|飲料(?:大手|メーカー|各社|の値上げ)|食料品の?消費税|ビール(?:大手|各社|[0-9４四]社|販売|市場|会社|の販売)|酒税|酒類|たばこ(?:税|大手|の?値上げ|会社|増税)|たばこの?増税|加熱式たばこ|"
                     r"(?:製粉|製パン|製菓|菓子|乳業|化粧品|日用品|製糖|水産|食肉|即席めん|即席麺|冷凍食品|紙おむつ|洗剤)(?:大手|各社|業界|メーカー|最大手|株|市場|の値上げ|会社)|(?:輸入)?小麦(?:価格|の?売り?渡|粉|相場|先物)|カカオ(?:豆|の?価格|相場|先物|高)|コーヒー豆|大豆(?:価格|相場|先物)|生乳|乳価|鶏卵|卵(?:の?価格|の?値)|食用油|マグロ|まぐろ|食料自給|"
                     r"日本たばこ|(?<![A-Za-zＡ-Ｚ])(?:JT|ＪＴ)(?:が|は|、|の|株)|アサヒ(?:グループ|ビール|飲料|GHD|ＧＨＤ)|キリン(?:HD|ＨＤ|ホールディングス|ビール|ビバレッジ)|サッポロ(?:HD|ＨＤ|ホールディングス|ビール)|サントリー|伊藤園|コカ・コーラ|味の素|キッコーマン|キユーピー|キューピー|カゴメ|ハウス食品|日清食品|日清食|東洋水産|ニチレイ|明治(?:HD|ＨＤ|ホールディングス)|森永(?:乳業|製菓)|雪印メグミルク|ヤクルト本社|カルビー|江崎グリコ|山崎製パン|日本ハム(?:が|は|、)(?=.*(?:決算|益|売上|値上げ|株|買収|工場))|伊藤ハム|プリマハム|ニッスイ|マルハニチロ|Umios|日清製粉|ニップン|不二製油|日清オイリオ|"
                     r"花王|ユニ・?チャーム|ライオン(?:が|は|、)(?=.*(?:決算|益|売上|値上げ|株|買収|洗剤|歯))|資生堂|コーセー|ポーラ・?オルビス|小林製薬|アース製薬|ピジョン|大王製紙|王子(?:HD|ＨＤ|ホールディングス)|PALTAC|ネスレ|ユニリーバ|ペプシコ|P&G|Ｐ＆Ｇ|P＆G|ロレアル|エスティローダー|エスティ・ローダー|ダノン|モンデリーズ|ハインツ|フィリップ・?モリス|ハイネケン|インベブ|ディアジオ", re.I)
FOOD_EN = re.compile(r"\bpackaged[- ]food\b|\bfood (?:maker|company|companies|giant|stocks?|prices?|inflation)\b|\bconsumer (?:goods|staples|products)\b|\b(?:cocoa|coffee|wheat|sugar|soybean|corn|beef|egg) (?:prices?|futures)\b|\b(?:beer|spirits|soda|snack|tobacco|cigarette|cosmetics|beauty|chocolate|candy|meat|dairy|beverage) (?:maker|company|companies|giant|group|stocks?|sales|industry|demand)s?\b|\bmeatpack|"
                     r"\bCoca-Cola\b|\bPepsiCo\b|\bProcter & Gamble\b|\bP&G\b|\bNestl[eé]\b|\bUnilever\b|\bL['’]Or[eé]al\b|\bEst[eé]e Lauder\b|\bMondelez\b|\bHershey\b|\bKraft Heinz\b|\bGeneral Mills\b|\bConagra\b|\bMcCormick\b|\bTyson Foods\b|\bPhilip Morris\b|\bAltria\b|\bBritish American Tobacco\b|\bAB InBev\b|\bAnheuser-Busch\b|\bHeineken\b|\bDiageo\b|\bPernod\b|\bDanone\b|\bKimberly-Clark\b|\bColgate\b|\bKeurig\b|\bMonster Beverage\b|\bConstellation Brands\b|\be\.l\.f\.|\bCoty\b|\bReckitt\b|\bHaleon\b|\bHenkel\b|\bBeiersdorf\b|\bAsahi (?:Group|Breweries)\b|\bKirin Holdings\b|\bSuntory\b|\bJapan Tobacco\b|\bShiseido\b|\bUnicharm\b|\bKao Corp|\bAjinomoto\b|\bKikkoman\b|\bNissin\b|\bSamyang\b|\bAmorepacific\b|\bMoutai\b", re.I)
FOOD_NOISE = re.compile(r"競馬|記念】|有馬記念|騎手|調教師|Ｇ１|プロ野球|スポニチ|日刊スポーツ|スポーツ報知|ファイターズ|新庄|投手|打点|本塁打|契約更改|球団|球場|サッカー|ラグビー|駅伝|箱根|マラソン|バレーボール|Ｖリーグ|Vリーグ|SVリーグ|明治(?:大学?|神宮|時代|安田|維新)|明大|新(?:商品|発売|作|フレーバー|味)|期間限定|数量限定|限定(?:品|発売|デザイン|パッケージ)|新登場|キャンペーン|プレゼント|クーポン|コラボ|レシピ|食べ比べ|飲み比べ|実食|食べてみた|飲んでみた|レビュー|おすすめ|オススメ|ランキング|お得|半額|福袋|セール(?!ス)|グッズ|自主回収|リコール|異物|食中毒|逮捕|万引|窃盗|強盗|火災|求人|工場見学|イベント|CM(?:に|出演|公開)|ＣＭ|出演|女優|俳優|アイドル|アンバサダー|起用|インスタ|美容液.*発売|発売(?:へ|する|開始|決定)$|献血|クリスマスケーキ|"
                        r"\brecipes?\b|\brecalls?\b|\bbest (?:deals?|gifts?|snacks?|beers?|products?|makeup|skincare)|\bcoupons?\b|\bbowl game\b|\bstadium\b|\bplayers?\b|\bfootball\b|\bbasketball\b|\bcoach\b|\bNASCAR\b|\bHersheypark\b|\bHershey (?:Bears|Theatre|Medical)|\bClint Dyson\b|\bnew flavou?rs?\b|\blimited[- ]edition\b|\btaste test\b|\bshooting\b|\barrest|class action|law firm|shareholder alert|\bmarket size\b|\bprice targets?\b|\bNissin (?:Kogyo|Electric)\b", re.I)
FOOD_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場|売却|分社|\bacqui|\bmerger|takeover|\bbuyout|\bto buy\b|\bIPO\b|spin[- ]?off|\bsplit|layoffs?|job cuts", re.I)),
    ("税金・政策", re.compile(r"消費(?:税|減税)|酒税|たばこ税|増税|減税|関税|規制|政府|農水省|厚労省|補助|公取委|tariff|\btax|regulat|\bFDA\b|\bban\b|Trump|senat|congress|antitrust", re.I)),
    ("値上げ・原料の値段", re.compile(r"値上げ|値下げ|価格|相場|先物|高騰|原料|円安|prices?\b|pricing|futures|inflation|costs?\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("お酒・飲料・たばこ", re.compile(r"ビール|酒|飲料|たばこ|JT|ＪＴ|アサヒ|キリン|サッポロ|サントリー|伊藤園|beer|spirits|soda|tobacco|cigarette|Coca-Cola|Pepsi|Philip Morris|InBev|Heineken|Diageo", re.I)),
    ("日用品・化粧品", re.compile(r"化粧品|日用品|洗剤|おむつ|花王|資生堂|ユニ・?チャーム|コーセー|ライオン|cosmetics|beauty|Procter|P&G|Unilever|Or[eé]al|Lauder|Kimberly|Colgate", re.I)),
    ("食品", re.compile(r"食品|菓子|パン|乳業|製粉|水産|食肉|food|snack|chocolate|cocoa|meat|dairy|Nestl|Mondelez|Hershey", re.I)),
]

# IT・ソフトウェアのニュース。会社の決算と買収、AIとソフトの競争、企業のIT投資を選び、使い方・新機種のレビュー・割引・不具合の話は載せない
SOFTWARE_JA = re.compile(r"ソフトウ[エェ]ア|SaaS|ＳａａＳ|(?:IT|ＩＴ)(?:大手|企業|株|投資|サービス|業界|予算|人材|コンサル)|システム(?:開発|構築|会社|大手|統合)|SI(?:er|大手)|(?:生成|業務用?|企業向け)(?:AI|ＡＩ)|(?:AI|ＡＩ)(?:エージェント|サービス|の?新興|ソフト)|クラウド(?:サービス|大手|事業|会計|市場)|基幹システム|(?:DX|ＤＸ)(?:支援|投資|需要|人材)|電子契約|ネット広告|広告(?:大手|市場|費)|人材(?:大手|サービス|派遣)|求人サイト|"
                         r"(?<![ァ-ヶー])アップル(?![ァ-ヶー])|マイクロソフト|グーグル|アルファベット|セールスフォース|アドビ|サービスナウ|インテュイット|ワークデイ|オラクル|パランティア|スノーフレイク|データドッグ|ショッピファイ|オートデスク|シノプシス|ケイデンス|アクセンチュア|インフォシス|アップラビン|レディット|ピンタレスト|スナップチャット|デュオリンゴ|SAP|ＳＡＰ|レノボ|ノキア|エリクソン|シーゲイト|ウエスタン・?デジタル|"
                         r"富士通|NEC|ＮＥＣ|NTTデータ|ＮＴＴデータ|野村総合研究所|野村総研|オービック|TIS|ＴＩＳ|日鉄ソリューションズ|BIPROGY|SCSK|ＳＣＳＫ|ベイカレント|シンプレクス|三菱総合研究所|SHIFT(?:が|は|、)|大塚商会|Sansan|マネーフォワード|freee|ラクス(?:が|は|、)|サイボウズ|リクルート(?![ァ-ヶー])|エムスリー|電通|博報堂|パーソル|ビズリーチ|タイミー(?:が|は|、)|LINEヤフー|ＬＩＮＥヤフー|カカクコム|スマートニュース|キヤノン|リコー(?![ァ-ヶー])|コニカミノルタ|ブラザー工業|ニコン(?![ァ-ヶー])|シャープ(?:が|は|、)|TOPPAN|大日本印刷|ワコム|電通総研", re.I)
SOFTWARE_EN = re.compile(r"\bsoftware (?:stocks?|makers?|company|companies|firms?|giants?|sector|industry|shares|spending|deal|group|provider)s?\b|\bSaaS\b|\bSaaSpocalypse\b|\benterprise (?:software|AI|tech)\b|\bAI agents?\b|\bagentic\b|\bcloud (?:software|computing|revenue|services?|unit|business|growth)\b|\bIT (?:services|spending|consulting)\b|\b(?:app store|digital ads?|ad[- ]tech|online advertising)\b|\bPC (?:makers?|shipments|market|demand)\b|\bsmartphone (?:makers?|shipments|market|sales)\b|"
                         r"\bApple(?:['’]s)?\b|\biPhone\b|\bMicrosoft\b|\bGoogle\b|\bAlphabet\b|\bSalesforce\b|\bAdobe\b|\bServiceNow\b|\bIntuit\b|\bWorkday\b|\bOracle\b|\bPalantir\b|\bSnowflake\b|\bDatadog\b|\bShopify\b|\bAutodesk\b|\bSynopsys\b|\bCadence Design\b|\bAtlassian\b|\bMongoDB\b|\bUiPath\b|\bFigma\b|\bTwilio\b|\bHubSpot\b|\bDocu[Ss]ign\b|\bDropbox\b|\bAccenture\b|\bCognizant\b|\bInfosys\b|\bWipro\b|\bTata Consultancy\b|\bCapgemini\b|\bGartner\b|\bAppLovin\b|\bReddit\b|\bPinterest\b|\bSnap Inc\b|\bDuolingo\b|\bKlarna\b|\bBending Spoons\b|\bCerebras\b|(?-i:\bSAP\b)|\bDassault Syst|\bThomson Reuters Corp|\bHP Inc\b|\bHewlett Packard\b|\bDell\b|\bSeagate\b|\bWestern Digital\b|\bNetApp\b|\bLogitech\b|\bLenovo\b|\bNokia\b|\bEricsson\b|\bMeituan\b|\bKuaishou\b|\bNaver\b|\bKakao\b|\bCanon Inc\b|\bRecruit Holdings\b|\bDentsu\b", re.I)
SOFTWARE_NOISE = re.compile(r"過労死|過労自|改札|都道府県検索|純正|修理(?:が|を|に|終了)|実力は|超軽量|[0-9０-９.]+(?:型|インチ)|万[0-9０-９]*円(?:以下|台|！|$)|ゴキブリ|.結婚式.|つなぐ力|使い方|活用術|裏ワザ|裏技|小技|便利(?:な|技)|設定(?:方法|する|を)|やり方|方法(?:を|は|と)|レビュー|実機|開封|比較してみた|使ってみた|試してみた|おすすめ|オススメ|ランキング|セール(?!ス)|割引|お得|クーポン|キャンペーン|プレゼント|(?:円|％|%)(?:オフ|OFF)|値引き|中古|ケース(?:が|を)発売|新色|壁紙|噂|うわさ|リーク|発売日(?:は|が)いつ|不具合|障害(?:が|は|で)発生|アップデート(?:方法|できない)|求人|採用情報|転職(?:体験|のコツ)|セミナー|ウェビナー|無料公開|開催(?:します|のお知らせ)|導入事例|アップルパイ|アップルティー|サッカー|ラグビー|野球|投手|選手|監督|駅伝|バスケ|バレーボール|ブラックラムズ|イーグルス|グリーンロケッツ|写真展|撮影会|フォトコン|逮捕|詐欺|偽サイト|フィッシング|[0-9０-９]+歳|"
                            r"\bhow to\b|\bbuy points?\b|\bBullish\b|\bBlack Friday\b|\bfor Christmas\b|\bthis Christmas\b|\bsave up to\b|\bsettings\b|\bnew iPhone\?|\bbattery\b|things you should|\bways\b.*\b(?:iPhone|Apple|Mac)|I(?:['’]ve| spent)\b|\bpoet\b|\bhands[- ]on\b|\breview\b|\bbest (?:deals?|apps?|laptops?|phones?|iphone|gifts?)|\bdeals\b(?= (?:on|of the|at|from|you|under)|$)|\bdeal (?:on|of the day|you)\b|\bdiscount|\bcoupon|\brumou?rs?\b|\bleak(?:s|ed)?\b|\bwallpapers?\b|\btips\b|\btricks\b|\bApple (?:Watch bands?|TV\+? (?:shows?|series|movies?)|Music playlist|pie|cider|orchard)|\bbeta \d|\boutage\b|\brecipe|\bscam|\barrest|class action|law firm|shareholder alert|\bmarket size\b|\bprice targets?\b|\bNFL\b|\bFormula 1\b|\bNokia Arena\b|\bplayers?\b|\bfootball\b|\bbasketball\b", re.I)
SOFTWARE_TOPICS = [
    ("買収・再編", re.compile(r"買収|TOB|ＴＯＢ|MBO|ＭＢＯ|統合|合併|出資|提携|上場(?!企業)|売却|子会社|人員削減|\bacqui|\bmerger|takeover|\bbuyout|take[- ]private|\bto buy\b|\bIPO\b|\bstake\b|layoffs?|job cuts", re.I)),
    ("規制・裁判", re.compile(r"規制|裁判|訴訟|提訴|判決|独占禁止|独禁|公取委|公正取引|政府|法案|関税|regulat|lawsuit|\bsue[sd]?\b|court|antitrust|\bEU\b|tariff|Trump|senat|congress|\bban\b", re.I)),
    ("株価・決算", TOPICS[1][1]),
    ("AIとソフト", re.compile(r"AI|ＡＩ|エージェント|agent|artificial intelligence|Copilot|Gemini|Claude|ChatGPT", re.I)),
    ("スマホ・パソコン", re.compile(r"アップル|iPhone|アイフォ[ーン]|スマホ|パソコン|PC|プリンター|複合機|カメラ|キヤノン|リコー|Apple|smartphone|\bPCs?\b|laptop|Lenovo|\bHP\b|Dell|Logitech", re.I)),
    ("システム開発・IT投資", re.compile(r"システム|IT投資|ＩＴ投資|DX|ＤＸ|富士通|NEC|コンサル|アクセンチュア|IT services|IT spending|Accenture|Infosys|consulting", re.I)),
    ("ネット・広告・人材", re.compile(r"広告|求人|人材|リクルート|電通|博報堂|アプリ|SNS|LINEヤフー|\bads?\b|advertis|app store|Reddit|Pinterest|Snap|AppLovin", re.I)),
    ("ソフト・クラウド", re.compile(r"ソフト|クラウド|SaaS|software|cloud", re.I)),
]

INDUSTRY_NEWS = {
    "chem": {
        "ja": CHEM_JA, "en": CHEM_EN, "noise": CHEM_NOISE, "topics": CHEM_TOPICS, "about": "化学・素材の会社の決算、ナフサなど原料の値段、買収と設備の集約、半導体と電池の材料",
        "title": "化学株・素材株・ナフサ・半導体材料", "examples": "買収・再編、原料・値上げ、株価・決算",
    },
    "medical": {
        "ja": MEDICAL_JA, "en": MEDICAL_EN, "noise": MEDICAL_NOISE, "topics": MEDICAL_TOPICS, "about": "医療機器と検査の会社の決算と承認、介護報酬と診療報酬、米国の医療保険の会社、病院と薬局の再編、買収",
        "title": "医療機器株・介護株・米国の医療保険", "examples": "買収・再編、介護・診療報酬、米国の医療保険",
    },
    "trade": {
        "ja": TRADE_JA, "en": TRADE_EN, "noise": TRADE_NOISE, "topics": TRADE_TOPICS, "about": "商社の投資と自社株買い、船の運賃とスエズ・ホルムズの状況、造船、物流の買収、銅や鉄鉱石の値段",
        "title": "商社株・海運株・運賃・資源", "examples": "海の通り道・中東、運賃・海運、買収・再編",
    },
    "car": {
        "ja": CAR_JA, "en": CAR_EN, "topics": CAR_TOPICS, "about": "自動運転と無人タクシー、運転支援",
        "title": "無人タクシー・運転支援・LiDAR", "examples": "規制・安全、株価・決算、センサー",
    },
    "robot": {
        "ja": ROBOT_JA, "en": ROBOT_EN, "noise": ROBOT_NOISE, "topics": ROBOT_TOPICS, "about": "フィジカルAIと人型ロボット、工場や物流の自動化",
        "title": "人型ロボット・産業用ロボット・自動化", "examples": "人型ロボット、工場・物流、株価・決算",
    },
    "bio": {
        "ja": BIO_JA, "en": BIO_EN, "noise": BIO_NOISE, "topics": BIO_TOPICS, "about": "新薬の承認や治験、製薬会社とバイオ企業",
        "title": "新薬の承認・治験・製薬会社", "examples": "承認・審査、治験、株価・決算",
    },
    "ent": {
        "ja": ENT_JA, "en": ENT_EN, "noise": ENT_NOISE, "topics": ENT_TOPICS, "about": "ゲーム、アニメ、映画、音楽の会社の業績や買収",
        "title": "ゲーム・アニメ・映画・音楽の会社", "examples": "ゲーム、アニメ・キャラクター、買収・再編",
    },
    "space": {
        "ja": SPACE_JA, "en": SPACE_EN, "noise": SPACE_NOISE, "topics": SPACE_TOPICS, "about": "ロケットや衛星、月の探査と、防衛費や防衛の会社",
        "title": "ロケット・衛星・防衛費・防衛株", "examples": "ロケット・打ち上げ、防衛費・政策、株価・決算",
    },
    "cyber": {
        "ja": CYBER_JA, "en": CYBER_EN, "noise": CYBER_NOISE, "topics": CYBER_TOPICS, "about": "サイバー攻撃の被害、国の対策、セキュリティ会社の決算と買収",
        "title": "サイバー攻撃・国の対策・セキュリティ株", "examples": "攻撃・被害、国の対策・政策、株価・決算",
    },
    "quantum": {
        "ja": QUANTUM_JA, "en": QUANTUM_EN, "noise": QUANTUM_NOISE, "topics": QUANTUM_TOPICS, "about": "量子コンピュータの開発と会社、レアアースの輸出規制、南鳥島の開発、磁石と重要な鉱物",
        "title": "量子コンピュータ・レアアース・輸出規制", "examples": "量子コンピュータ、輸出規制・政策、レアアース・鉱物",
    },
    "energy": {
        "ja": ENERGY_JA, "en": ENERGY_EN, "noise": ENERGY_NOISE, "topics": ENERGY_TOPICS, "about": "原発の再稼働、データセンターの電力需要、送電網、再エネ、原油とガス",
        "title": "原発・電力需要・再エネ・原油", "examples": "原子力・核融合、データセンターと電力、石油・ガス",
    },
    "bank": {
        "ja": BANK_JA, "en": BANK_EN, "noise": BANK_NOISE, "topics": BANK_TOPICS, "about": "日銀やFRBの金利の判断、銀行の統合、保険・証券・決済の会社の決算と買収",
        "title": "金利・銀行の統合・保険と証券の株", "examples": "金利・中央銀行、買収・統合、株価・決算",
    },
    "retail": {
        "ja": RETAIL_JA, "en": RETAIL_EN, "noise": RETAIL_NOISE, "topics": RETAIL_TOPICS, "about": "小売と外食の会社の決算と値上げ、食品の消費税、買収、毎月の消費の統計",
        "title": "小売株・外食株・消費税・買収", "examples": "消費税・政策、株価・決算、売上・消費の統計",
    },
    "realestate": {
        "ja": REALESTATE_JA, "en": REALESTATE_EN, "noise": REALESTATE_NOISE, "topics": REALESTATE_TOPICS, "about": "不動産と建設の会社の決算と受注、再開発、地価と住宅市場、住宅ローンの金利と税制",
        "title": "不動産株・建設株・地価・住宅ローン", "examples": "金利・住宅ローン、株価・決算、再開発・工事",
    },
    "food": {
        "ja": FOOD_JA, "en": FOOD_EN, "noise": FOOD_NOISE, "topics": FOOD_TOPICS, "about": "食品・飲料・たばこ・日用品・化粧品の会社の決算と値上げ、原料の値段、税金の変更、買収",
        "title": "食品株・飲料株・日用品株・値上げ", "examples": "値上げ・原料の値段、株価・決算、税金・政策",
    },
    "rail": {
        "ja": RAIL_JA, "en": RAIL_EN, "noise": RAIL_NOISE, "topics": RAIL_TOPICS, "about": "鉄道・航空・ホテルと旅行の会社の決算、運賃の改定、訪日客の数、買収と再編",
        "title": "鉄道株・航空株・運賃・訪日客", "examples": "運賃・燃料、訪日客・旅行、株価・決算",
    },
    "software": {
        "ja": SOFTWARE_JA, "en": SOFTWARE_EN, "noise": SOFTWARE_NOISE, "topics": SOFTWARE_TOPICS, "about": "ソフトの会社の決算と買収、AIとの競争、企業のIT投資、スマホとパソコン、ネット広告、規制と裁判",
        "title": "IT株・ソフトウェア株・AI・クラウド", "examples": "AIとソフト、買収・再編、規制・裁判",
    },
    "steel": {
        "ja": STEEL_JA, "en": STEEL_EN, "noise": STEEL_NOISE, "topics": STEEL_TOPICS, "about": "鉄鋼・アルミ・銅の会社の決算と投資、鋼材の値上げ、関税と安い輸入品への対策、買収と再編",
        "title": "鉄鋼株・鋼材の値段・関税", "examples": "関税・政策、鋼材の値段、買収・再編",
        "en_sources": {"mining.com": "MINING.COM", "argusmedia.com": "Argus"},   # この業種だけで読む英語の専門媒体
    },
    "water": {
        "ja": WATER_JA, "en": WATER_EN, "noise": WATER_NOISE, "topics": WATER_TOPICS, "about": "上下水道と水処理の会社の決算と受注、古い水道管の更新、半導体の工場の超純水、水道料金と水質の規制",
        "title": "水道株・水処理・超純水・下水道", "examples": "老朽化・工事、超純水・半導体、水質・PFAS",
        "en_sources": {"smartwatermagazine.com": "Smart Water Magazine", "waterworld.com": "WaterWorld", "wwdmag.com": "Wastewater Digest"},   # この業種だけで読む英語の専門媒体
    },
    "machine": {
        "ja": MACHINE_JA, "en": MACHINE_EN, "noise": MACHINE_NOISE, "topics": MACHINE_TOPICS, "about": "工作機械と設備投資、電子部品、自動車メーカーと部品、スポーツ用品や文具の会社の決算と再編、米国の関税",
        "title": "機械株・自動車部品・電子部品・工作機械", "examples": "受注・設備投資、関税・政策、自動車・部品",
    },
    "service": {
        "ja": SERVICE_JA, "en": SERVICE_EN, "noise": SERVICE_NOISE, "topics": SERVICE_TOPICS, "about": "学習塾、人材、フィットネス、葬儀、警備、M&A仲介の会社の決算と再編、雇用の統計、働き方の法律",
        "title": "学習塾・人材・フィットネス・M&A仲介", "examples": "雇用の統計、教育・学習塾、人材・人手不足",
    },
    "telecom": {
        "ja": TELECOM_JA, "en": TELECOM_EN, "noise": TELECOM_NOISE, "topics": TELECOM_TOPICS, "about": "携帯と光回線の料金と契約、電波の割り当て、鉄塔・データセンター・通信機器、テレビ局の会社の決算と再編",
        "title": "通信株・携帯料金・電波・テレビ局", "examples": "料金・契約、電波・規制、テレビ・放送",
    },
    "auto": {
        "ja": AUTO_JA, "en": AUTO_EN, "noise": AUTO_NOISE, "topics": AUTO_TOPICS, "about": "自動車とバイクのメーカー、部品、タイヤ、中古車の会社の決算と再編、販売台数、米国の関税、税金と環境の決まり",
        "title": "自動車株・バイク・部品・中古車", "examples": "販売・生産の台数、関税・規制・税金、電気自動車・ハイブリッド",
    },
}


def topic_order(industry: str) -> list[str]:
    return TOPIC_ORDER if industry == "chip" else [t for t, _ in INDUSTRY_NEWS[industry]["topics"]] + [OTHER_TOPIC]


def store_path(industry: str) -> Path:
    return STORE if industry == "chip" else DOCS / "data" / f"news_{industry}.json"


def digest_path(industry: str) -> Path:
    return DIGEST if industry == "chip" else DOCS / "data" / f"digest_{industry}.json"


def load_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def load_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


# 短いカタカナの社名。前後にカタカナが続くとき（「アマダ」と「アマダレ」など）は、別の言葉として扱う
KATAKANA_WHOLE = frozenset("""
    アイスコ アイスタイル アイナボ アイモバイル アクシネット アクシージア アグコ アサガミ アサックス アシックス アジアパイル アジュバン アスカネット アステナ
    アズーム アップワーク アデコ アドヴァン アマダ アミファ アメテック アラマーク アルインコ アルトナー アルピコ アルメディオ アンリツ アヴネット
    アークランズ アーバネット イトーキ インテージ イントラスト イートアンド ウイルテック ウイルプラス エイチーム エクセディ エコモット エステール エスプール エスペック
    エディア エニグモ エヌジェイ エフテック エリアリンク エンプラス エータイ オイシックス オプティマス オプテックス オプトラン オンザページ オーイズミ オーウエル
    オーエスジー オークネット オークマ オークワ オーケーエム オーテック オートゾーン オートリブ オーナンバ カカクコム カネミツ カヤバ カーブス キムラタン
    キャンドゥ キングジム ギグワークス クックパッド クラウディア クラシコム クラダシ クリナップ クロスプラス クロップス グラコ ケイティケイ ケーユー ゲームカード
    ココイチ コパート コラントッテ コンヴァノ コーセラ コーセル サイオス サイネックス サイプレス サックスバー サノヤス サンクゼール サンゲツ サンテック
    サンドビック サンネクスタ サンマルク サンメッセ シキボウ シナネン シノブフーズ シマダヤ シマノ シモジマ シャルレ ショクブン シンタス シーイーシー
    ジェイック ジェイド ジェイビル ジェイリース ジェコス ジェーソン ジオリーブ ジャノメ ジャパニアス ジャフコ スウォッチ スズキ スナップオン スプリックス
    スポーツデポ セイヒョー セキュリタス セプテーニ セルシス セレスポ セーフィー ソディック ソデクソ ソラコム ソルクシーズ ソーダニッカ ソーバル タカキュー
    タカショー タキヒヨー タチエス タムロン ダイセキ ダイナパック ダイニック ダスキン ダブルエー ダントー ツインバード ティアック ティムコ ティラド
    ティーライフ テクニスコ テンアライド テーオーシー デジタリフト デッカーズ デリカフーズ デンヨー トスネット トランヴィア トリネット トレイダーズ トーカロ ドウシシャ
    ドリコム ナガホリ ニチコン ニチリョク ニチリン ニチレキ ニッチツ ニーズウェル ネクステージ ノースサンド ノードソン ハネウェル ハルメク ハークスレイ
    ハーレー バルテス バルニバービ パイロット パッカー ヒーハイスト ビシェイ ビズメイツ ビーウィズ ピエトロ ピックルス ファスナル ファブリカ ファンペップ
    フェスタリア フェラーリ フェリシモ フォーシーズ フォーティブ フォーバル フジオフード フジプレアム フジマック フリービット フルキャスト フージャース ブックオフ プロクレア
    プロシップ プロネクサス プロパスト ベイシス ベステラ ベリスク ベルテックス ベルパーク ベルーナ ベースフード ペイクラウド ペットゴー ホシザキ ホシデン
    ホットランド ボードルア マイクロアド マキタ マツダ マミーマート マルマエ ミダック ミニストップ ミラーノル ムーンバット メイテック メガチップス ヤシマキザイ
    ヤマウラ ヤマタネ ユタカフーズ ユニカフェ ユニシア ユニソル ユニリタ ユーソナー ヨシックス ヨネックス ヨンキュウ ヨンドシー ライフフーズ ラクーン
    ラックランド ランサーズ ランシステム ランスタッド リアルゲイト リックス リベルタ リログループ リンクバル ルグラン レントキル ローツェ ローランド ローリンズ
    ワコム ワコール ワタミ ワンキャリア ワールプール
    ウィネベーゴ エクイニクス カーバナ カーマックス カーメイト シングテル ジーエムビー ジーリー スイスコム セルネックス テルストラ テレノール テレフォニカ トレイトン
    ネットギア ビンファスト ピアッジオ ファルテック フォルビア ブレンボ ベライゾン ボーダフォン ポルシェ ポールスター マヒンドラ ミリコム ユニバンス ルノー
    ルメンタム
""".split())


# 見出しでよく使う短い社名と、うしろに続いたら別の会社や球団になる言葉
NOT_FOLLOWED = {
    "トヨタ": "紡織|系|不動産|ホーム|生協|モビリティ|スタジアム|ヴェルブリッツ|[ァ-ヶー]", "日産": "化学|証券|東京|車体|[0-9０-９一二三四五六七八九十]|スタジアム",
    "ソフトバンク": "グループ|Ｇ|G|ホークス|・|テクノロジー|[ァ-ヶー]", "ＮＴＴ": "データ|都市開発|[ァ-ヶー]", "NTT": "データ|都市開発|[A-Za-z0-9ァ-ヶー]", "ドコモ": "[ァ-ヶー]",
    "フォード": "[ァ-ヶー]", "オートバックス": "[ァ-ヶー]", "三菱自": "衛", "シエナ": "[ァ-ヶー]",
}


def _alias_regex(alias: str) -> re.Pattern:
    # 英数字の名前は前後が英数字でないときだけ（KLA が OKLAHOMA に当たらないように）
    a = re.escape(alias)
    if re.fullmatch(r"[\x20-\x7e]+", alias):
        flags = 0 if len(alias) <= 5 else re.I   # 短い名前（Meta, Intel, Dell など）は大文字小文字も合わせる
        return re.compile(rf"(?<![A-Za-z0-9]){a}(?![A-Za-z0-9])", flags)
    if alias in ("メタ", "アップル", "ラクス", "メドレー", "プレイド", "オプティム", "アステリア", "タイミー", "クラシル", "ビジョナル", "メンバーズ", "クレスコ", "アイネス", "インソース", "コネクティ", "リコー", "ニコン", "シャープ", "グローリー", "ネイバー", "リクルート", "オービック", "キヤノン", "ロシュ", "シスコ", "ガスト", "カスミ", "ツルハ", "テスコ", "ナイキ", "ニトリ", "ノジマ", "コメリ", "コメダ", "ジンズ", "パルコ", "スタバ", "クボタ"):   # 「メタバース」「ゼロシュガー」「サンフランシスコ」「ニトリル」などに当たらないように
        return re.compile(rf"(?<![ァ-ヶー]){a}(?![ァ-ヶー])")
    if alias in ("デンカ", "カネカ", "クラレ", "クレハ", "グンゼ", "リンデ", "ピレリ", "トクヤマ", "バルカー", "コルテバ"):
        return re.compile(rf"(?<![ァ-ヶー]){a}(?![ァ-ヶー])")
    if alias in KATAKANA_WHOLE:
        return re.compile(rf"(?<![ァ-ヶー]){a}(?![ァ-ヶー])")
    if alias in NOT_FOLLOWED:
        return re.compile(rf"(?<![A-Za-z0-9ァ-ヶー]){a}(?!{NOT_FOLLOWED[alias]})")
    if alias == "東電":   # 「日東電工」に当たらないように
        return re.compile(rf"(?<!日){a}")
    if alias.startswith("イオン"):   # 「タイオン」（ダウンの会社）などに当たらないように
        return re.compile(rf"(?<![ァ-ヶー]){a}")
    return re.compile(a)


class Rules:
    def __init__(self, cfg: dict, industry: str = "chip"):
        self.cfg = cfg
        self.industry = industry
        self.aliases = {cid: [_alias_regex(a) for a in al] for cid, al in cfg["company_aliases"].items()}
        self.chip = set(cfg["chip_companies"])

    def companies(self, title: str) -> list[str]:
        found = [cid for cid, rs in self.aliases.items() if any(r.search(title) for r in rs)]
        # 「ディスコ」は踊る場所のことが多いので、会社の話と分かるときだけ
        if "6146" in found and "DISCO Corp" not in title and not re.search(r"半導体|製造装置|株|決算|東京エレクトロン|アドバンテスト", title):
            found.remove("6146")
        return found

    def excluded(self, url: str) -> bool:
        """規約で載せないと決めた媒体か（言語は問わない）。"""
        host = urlparse(url).hostname or ""
        return any(host == k or host.endswith("." + k) for k in self.cfg["ja_exclude_domains"])

    def source(self, lang: str, domain: str) -> str | None:
        """載せてよい媒体なら表示名、載せないなら None。"""
        def lookup(table: dict) -> str | None:
            return next((v for k, v in table.items() if domain == k or domain.endswith("." + k)), None)
        if lookup(self.cfg["ja_exclude_domains"]):
            return None
        if lang == "en":   # 英語は数が多く質もばらつくので、決めた媒体だけ
            return lookup(self.cfg["en_sources"])
        return lookup(self.cfg["ja_names"]) or domain

    def pick(self, lang: str, domain: str, url: str, title: str) -> dict | None:
        if not re.match(r"https?://", url) or PR_URL.search(urlparse(url).path):
            return None
        own = INDUSTRY_NEWS.get(self.industry)
        extra = (own or {}).get("en_sources", {}) if lang == "en" else {}
        name = self.source(lang, domain) or next((v for k, v in extra.items() if domain == k or domain.endswith("." + k)), None)
        if not name:
            return None
        title = clean_title(title)
        # どの業種でも外す言葉には「ゲーム」もあるので、エンタメでは PR と調査会社の宣伝だけを外す
        if len(title) < 10 or (ENT_PR if self.industry == "ent" else NOISE).search(title):
            return None
        comps = self.companies(title)
        if own:
            if not own[lang].search(title) or ("noise" in own and own["noise"].search(title)):
                return None
            topics = own["topics"]
        else:
            if not (CORE_JA if lang == "ja" else CORE_EN).search(title) and not self.chip & set(comps):
                return None
            topics = TOPICS
        topic = next((t for t, r in topics if r.search(title)), OTHER_TOPIC)
        return {"title": title, "url": url, "source": name, "lang": lang, "topic": topic, "companies": comps}


_SITE_WORD = r"(?:新聞|ニュース|Web|デジタル|オンライン|ワイヤー|日報|新報|ONLINE|NEWS)"


def clean_title(t: str) -> str:
    """「見出し：中日新聞Web」「見出し | 岩手日報ONLINE」のような、うしろの媒体名を取る。"""
    t = re.sub(r"\s+", " ", html.unescape(t).replace("\u3000", " ")).strip()
    t = re.sub(r"^ASCII\.jp[：:]\s*", "", t)
    head = re.split(r"\s*[|｜]\s*", t)[0]
    if len(head) >= 10:
        t = head
    while True:
        s = re.sub(rf"\s*[：:][^：:]*{_SITE_WORD}[^：:]*$|[：:](?:主要|全国|経済)$", "", t)
        s = re.sub(rf"\s+-\s+[^-]*(?:{_SITE_WORD}|The [A-Z][\w ]*Times|CNBC|Reuters|Bloomberg)[^-]*$", "", s)
        if s == t or len(s) < 10:
            return t
        t = s


# ---------- 同じニュースをまとめる ----------
def _grams(t: str) -> set[str]:
    if re.search(r"[ぁ-んァ-ヶ一-龠]", t):
        s = re.sub(r"[\W_]+", "", t.lower())
        return {s[i:i + 2] for i in range(len(s) - 1)}
    return set(re.findall(r"[a-z0-9]+", t.lower())) - {"the", "a", "an", "to", "of", "in", "on", "for", "and", "as", "s", "with", "by"}


def similar(a: set[str], b: set[str]) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) >= 0.6


def merge(items: list[dict], new: list[dict]) -> list[dict]:
    """新しい見出しを足す。配信記事などほぼ同じ見出しは、最初に見つけた1本にまとめて媒体名を others に残す。"""
    items = [dict(i, others=list(i.get("others", []))) for i in items]
    grams = [_grams(i["title"]) for i in items]
    urls = {i["url"] for i in items}
    for n in sorted(new, key=lambda n: n["seen"]):
        if n["url"] in urls:
            continue
        urls.add(n["url"])
        g = _grams(n["title"])
        same = next((i for i, h in zip(items, grams) if i["lang"] == n["lang"] and similar(g, h)
                     and abs(_t(n["seen"]) - _t(i["seen"])) <= timedelta(days=3)), None)
        if same is None:
            items.append(dict(n, others=[]))
            grams.append(g)
        elif n["source"] != same["source"] and n["source"] not in same["others"]:
            same["others"].append(n["source"])
    return items


# ---------- 取り込み ----------
def _t(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def parse_gkg(lines, lang: str, seen: datetime, rules: Rules) -> list[dict]:
    out = []
    for line in lines:
        if lang == "ja" and "srclc:jpn" not in line:
            continue
        m = re.search(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", line)
        if not m:
            continue
        col = line.split("\t")
        if len(col) < 27:
            continue
        p = re.search(r"<PAGE_PRECISEPUBTIMESTAMP>(\d{14})<", line)
        if p:
            try:   # 古い記事があとから拾われることがあるので外す
                if seen - datetime.strptime(p[1], TS).replace(tzinfo=timezone.utc) > timedelta(days=3):
                    continue
            except ValueError:
                pass
        item = rules.pick(lang, col[3].lower(), col[4], html.unescape(m[1]))
        if item:
            out.append(dict(item, seen=seen.strftime("%Y-%m-%dT%H:%M:%SZ")))
    return out


def _get(url: str):
    import requests
    last = None
    for _ in range(3):
        try:
            r = requests.get(url, timeout=60)
            if r.status_code in (200, 404):
                return r
            last = RuntimeError(f"HTTP {r.status_code}: {url}")
        except requests.RequestException as e:
            last = e
    raise last


def fetch_feed(lang: str, cursor: str | None, now: datetime, rules: Rules) -> tuple[list[dict], str | None]:
    """cursor（前回最後に読んだ時刻）の次から最新までを読む。読めないファイルがあれば、その手前までで止めて次回に回す。"""
    guide, suffix = FEEDS[lang]
    r = _get(BASE + guide)
    m = re.search(r"/(\d{14})\S*gkg\.csv\.zip", r.text) if r.status_code == 200 else None
    if not m:
        raise RuntimeError(f"{guide} を読めませんでした")
    latest = datetime.strptime(m[1], TS).replace(tzinfo=timezone.utc)
    start = now - LOOKBACK
    start -= timedelta(minutes=start.minute % 15, seconds=start.second, microseconds=start.microsecond)
    if cursor:
        start = max(start, _t(cursor) + STEP)
    times = []
    while start <= latest:
        times.append(start)
        start += STEP

    def one(t: datetime):
        try:
            r = _get(BASE + t.strftime(TS) + suffix)
            if r.status_code == 404:   # GDELT 側でその回のファイルが無い
                return []
            z = zipfile.ZipFile(io.BytesIO(r.content))
            with z.open(z.namelist()[0]) as f:
                return parse_gkg(io.TextIOWrapper(f, "utf-8", errors="replace"), lang, t, rules)
        except Exception as e:   # 1つの失敗で全体は止めない
            print(f"[NG] {lang} {t:%Y-%m-%d %H:%M} {e}")
            return None

    found: list[dict] = []
    with ThreadPoolExecutor(4) as ex:
        for t, items in zip(times, ex.map(one, times)):
            if items is None:
                break
            found += items
            cursor = t.strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[OK] {lang}: {len(times)}ファイル、{len(found)}本")
    return found, cursor


# ---------- ページ ----------
def _hm(t: datetime) -> str:
    return f"{t.hour}:{t.minute:02d}"


def shown(items: list[dict], importance: dict) -> list[dict]:
    """載せると決めた見出し。重要度が中以上のものと、まだ重要度のない新しい日本語のもの数本。並びは items のまま。"""
    keep: set[str] = set()
    days: dict[date, list[dict]] = {}
    for i in items:
        days.setdefault(_t(i["seen"]).astimezone(JST).date(), []).append(i)
    for v in days.values():
        main = [i for i in v if importance.get(i["url"], 0) >= 2]
        small = [i for i in v if importance.get(i["url"]) == 1]
        small.sort(key=lambda i: i["seen"], reverse=True)
        small.sort(key=lambda i: (i["lang"] != "ja", -len(i["others"])))   # 訳のいらない日本語を先に
        keep |= {i["url"] for i in main + small[:max(0, MIN_DAY - len(main))]}
    new = sorted((i for i in items if i["url"] not in importance and i["lang"] == "ja"), key=lambda i: i["seen"], reverse=True)
    keep |= {i["url"] for i in new[:NEW_MAX]}
    return [i for i in items if i["url"] in keep]


def on_page(items: list[dict], importance: dict, trans: dict) -> list[dict]:
    """いまページに出す見出し。英語のものは、日本語訳が付くまで出さない。"""
    return [i for i in shown(items, importance) if i["lang"] != "en" or trans.get(i["url"])]


def digest_panel(digest: dict, comp: dict[str, str], heading: str, root: str = "") -> str:
    if not digest.get("points"):
        return ""
    t = _t(digest["updated_at"]).astimezone(JST)
    lis = ""
    for p in digest["points"]:
        chips = "".join(f'<a class="news-co" href="{root}c/{esc(c)}.html">{esc(comp[c])}</a>' for c in p.get("companies", []) if c in comp)
        links = "、".join(f'<a href="{esc(x["url"])}" target="_blank" rel="noopener">{esc(x["source"])}</a>'
                         for x in p["links"] if re.match(r"https?://", x["url"]))
        lis += (f'<li><h3>{esc(p["title"])}</h3><div data-fold="続きを読む"><p>{esc(p["body"])}</p>'
                f'<div class="news-meta"><span>元の記事：{links}</span>{chips}</div></div></li>')
    return f"""
      <section class="panel news-points" aria-labelledby="digest-h">
        <div class="panel-head"><h2 id="digest-h">{esc(heading)}</h2><span class="muted small">{t.month}月{t.day}日 {_hm(t)} 時点</span></div>
        <ol class="digest">{lis}</ol>
      </section>"""


def digest_html(digest: dict, comp: dict[str, str], now: datetime) -> str:
    """今日のポイント。2日より古いものは「今日」と言えないので出さない。"""
    if not digest.get("points") or now - _t(digest["updated_at"]) > timedelta(hours=48):
        return ""
    return digest_panel(digest, comp, "今日のポイント")


def news_li(i: dict, comp: dict[str, str], ja: str | None, imp: int, image: str | None, root: str = "") -> str:
    """見出し1本。root はサイトのトップまでの道のり（日ごとのページでは "../"）。"""
    t = _t(i["seen"]).astimezone(JST)
    chips = "".join(f'<a class="news-co" href="{root}c/{esc(c)}.html">{esc(comp[c])}</a>' for c in i["companies"] if c in comp)
    others = f'<span title="{esc("、".join(i["others"]))}">ほか{len(i["others"])}媒体</span>' if i["others"] else ""
    lang = "<span>英語</span>" if i["lang"] == "en" else ""
    ja = ja if i["lang"] == "en" else None
    attr = ' lang="en"' if i["lang"] == "en" and not ja else ""
    orig = f'<div class="news-orig" lang="en">{esc(i["title"])}</div>' if ja else ""
    label = {3: "重要", 0: "新着"}.get(imp)   # 0 は、まだ重要度が付いていない見出し
    imp_html = f'<span class="badge imp-{imp}">{label}</span>' if label else ""
    pic = (f'<a class="news-img" href="{esc(i["url"])}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true"><img src="{root}img/news/{image}.webp" width="96" height="64" alt="" loading="lazy" decoding="async"></a>'
           if image else "")
    return (f'<li data-topic="{esc(i["topic"])}" data-lang="{i["lang"]}" data-imp="{imp}">'
            f'{pic}'
            f'<div class="news-text"><div class="news-kick">{imp_html}<span>{esc(i["topic"])}</span></div><a class="news-title"{attr} href="{esc(i["url"])}" target="_blank" rel="noopener">{esc(ja or i["title"])}</a>{orig}'
            f'<div class="news-meta"><span>{esc(i["source"])}</span><time datetime="{esc(i["seen"])}">{_hm(t)}</time>{lang}{others}</div>'
            + (f'<div class="news-cos">{chips}</div>' if chips else "") + "</div></li>")


def filters_html(order: list[str] = TOPIC_ORDER) -> str:
    buttons = "".join(f'<button type="button" data-topic="{esc(t)}" aria-pressed="false">{esc(t)}</button>' for t in order)
    return f"""
      <div class="filters" id="news-filters" hidden>
        <div class="filter-group" role="group" aria-label="重要度"><span class="filter-label">重要度</span><button type="button" data-imp="0" aria-pressed="true">すべて</button><button type="button" data-imp="3" aria-pressed="false">重要だけ</button></div>
        <div class="filter-group" role="group" aria-label="話題"><span class="filter-label">話題</span><button type="button" data-topic="" aria-pressed="true">すべて</button>{buttons}</div>
        <div class="filter-group" role="group" aria-label="言語"><span class="filter-label">言語</span><button type="button" data-lang="" aria-pressed="true">すべて</button><button type="button" data-lang="ja" aria-pressed="false">日本語</button><button type="button" data-lang="en" aria-pressed="false">英語</button></div>
      </div>
      <p class="panel next-body muted" id="news-empty" hidden>この条件のニュースはありません。</p>"""


def notes_html(industry: str = "chip") -> str:
    credit_html = "".join(f'<li><a href="{esc(c["source"])}" target="_blank" rel="noopener">{esc(c["title"])}</a>（{esc(c["author"])}、{esc(c["license"])}）</li>'
                          for c in news_images.credits_for(industry).values())
    return f"""      <p class="note">見出しを押すと元の記事が開きます（会員限定の記事もあります）。時刻は記事が見つかった日本時間で、公開から少し遅れることがあります。話題と会社名は見出しの言葉から自動で付けているので、まちがうことがあります。集めた見出しのうち、業界や会社の動きに関わるものを選んで載せ、論評や読み物などは原則として省いています。「重要」は業界全体や多くの銘柄に関わるものの目安です。「新着」はまだ選び分けていない新しい日本語の見出しで、数本だけ載せています。ニュースのデータは <a href="https://www.gdeltproject.org/" target="_blank" rel="noopener">The GDELT Project</a> を利用しています。</p>
      <details class="note news-credits"><summary>見出しの横の写真について</summary><p>内容に合わせて自動で選んだイメージ画像で、記事の写真ではありません。写っている製品・建物・場所が、その記事のものとは限りません。すべて Wikimedia Commons の、自由に使える写真（CC0・パブリックドメイン）を小さく切り抜いて使っています。</p><ul>{credit_html}</ul></details>"""


def news_page(store: dict, companies: list[dict], digest: dict | None = None, trans: dict | None = None,
              importance: dict | None = None, archived: list[date] | tuple = (), industry: str = "chip") -> str:
    trans = trans or {}
    importance = importance or {}
    comp = {c["id"]: c["name"] for c in companies}
    gen = _t(store["generated_at"]).astimezone(JST)
    items = on_page(sorted(store["items"], key=lambda i: i["seen"], reverse=True), importance, trans)
    order = topic_order(industry)
    images = news_images.assign(items, trans, industry)
    nav = INDUSTRY_NAV[industry]
    pre, name = nav["pre"], nav["news"]
    recent = [i for i in items if _t(store["generated_at"]) - _t(i["seen"]) <= timedelta(hours=24)]

    def li(i: dict) -> str:
        return news_li(i, comp, trans.get(i["url"]), importance.get(i["url"], 0), images.get(i["url"]))

    # この24時間のまとめ
    topics = Counter(i["topic"] for i in recent)
    cos = Counter(c for i in recent for c in i["companies"] if c in comp).most_common(8)
    big = sorted((i for i in recent if i["others"]), key=lambda i: -len(i["others"]))[:5]
    t_txt = "、".join(f"{t} {topics[t]}本" for t in order if topics[t]) or "まだありません"
    co_html = "".join(f'<a class="news-co" href="c/{esc(c)}.html">{esc(comp[c])} {n}本</a>' for c, n in cos)
    big_html = f'<h3 class="wk-day">複数の媒体が伝えたニュース</h3><ul class="news-list">{"".join(li(i) for i in big)}</ul>' if big else ""
    summary = f"""
      <section class="panel news-sum" aria-labelledby="sum-h">
        <div class="panel-head"><h2 id="sum-h">この24時間のまとめ</h2><span class="muted small">{len(recent)}本</span></div>
        <div class="next-body"><p>{esc(t_txt)}</p>{f'<p class="news-cos"><span class="muted small">よく出た会社</span>{co_html}</p>' if co_html else ""}</div>{big_html}
      </section>"""

    days: dict = {}
    for i in items:
        days.setdefault(_t(i["seen"]).astimezone(JST).date(), []).append(i)
    day_html = "".join(f"""
      <section class="panel news-day" aria-labelledby="d-{d}">
        <div class="panel-head"><h2 id="d-{d}">{d.month}月{d.day}日<small>{DOW[d.weekday()]}曜日</small></h2><span class="muted small"><span class="news-count">{len(v)}</span>本{f'・<a href="{pre}news/{d}.html">この日のページ</a>' if d in archived else ""}</span></div>
        <ul class="news-list">{"".join(li(i) for i in v)}</ul>
      </section>""" for d, v in days.items()) or '<section class="panel"><p class="next-body muted">まだニュースがありません。</p></section>'

    archive_html = f"""
      <section class="panel" aria-labelledby="arc-h">
        <div class="panel-head"><h2 id="arc-h">過去のニュース</h2><a class="small" href="{pre}news/">日付の一覧</a></div>
        <p class="next-body news-cos">{"".join(f'<a class="news-co" href="{pre}news/{d}.html">{d.month}月{d.day}日</a>' for d in archived[:14])}</p>
      </section>""" if archived else ""
    from scraper import drug_news   # 創薬だけ、会社の重要な発表をいちばん上に出す
    announced = drug_news.news_panel(drug_news.load(), comp, gen.date()) if industry == "bio" else ""
    when = f"{gen.year}年{gen.month}月{gen.day}日 {_hm(gen)}"
    title = f"AI半導体ニュースまとめ（{gen.month}月{gen.day}日更新）｜エヌビディア・TSMC・メモリ・データセンター｜{BRAND}"
    desc = ("AI半導体とデータセンターのニュースの見出しを、国内外の媒体から2時間ごとに自動で集めています。毎日の「今日のポイント」と英語の見出しの日本語訳つき。"
            "輸出規制、株価・決算、メモリ、製造装置などの話題ごとに絞り込め、関連する会社の決算発表日も確認できます。")
    lead = "AI半導体とデータセンター"
    if own := INDUSTRY_NEWS.get(industry):
        lead = own["about"]
        title = f"{name}まとめ（{gen.month}月{gen.day}日更新）｜{own['title']}｜{BRAND}"
        desc = (f"{lead}のニュースの見出しを、国内外の媒体から2時間ごとに自動で集めています。毎日の「今日のポイント」と英語の見出しの日本語訳つき。"
                f"{own['examples']}などの話題ごとに絞り込め、関連する会社の決算発表日も確認できます。")
    body = f"""    <nav class="crumbs small"><a href="./{nav["home"]}">カレンダー</a> › {name}</nav>
    <h1>{name}</h1>
    <p class="lead">国内外の媒体から、{lead}に関する大事な見出しを選んで載せています。</p>
    <p class="news-when">最終更新 <time datetime="{esc(store["generated_at"])}">{when}</time></p>
    <div class="news-page">
      <div class="news-main">{announced}{digest_html(digest or {}, comp, _t(store["generated_at"]))}{filters_html(order)}{day_html}
      </div>
      <aside class="news-side" aria-label="まとめと過去のニュース">{summary}{archive_html}
      </aside>
      <div class="news-notes">
      <p class="note">「今日のポイント」と海外ニュースの日本語訳の更新は、日曜から金曜の夕方18時ごろです（日本時間。土曜はお休みで、日曜にまとめて更新します）。このページには新しいものから7日分を載せ、それより前は<a href="{pre}news/">日ごとのページ</a>に残します。会社名を押すと決算発表日のページが開きます。</p>
{notes_html(industry)}
      </div>
    </div>
    <script src="news.js?v=5" defer></script>"""
    return page_shell(title, desc, f"{SITE}{pre}news.html", body, depth="", industry=industry)


def refresh(path: Path, rules: Rules, fetch: bool) -> dict | None:
    """前回の続きから見出しを取り込んで保存し、返す。どの言語も読めなければ None。"""
    store = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"cursor": {}, "items": []}
    if not fetch:
        return store if "generated_at" in store else None
    now = datetime.now(timezone.utc)
    new: list[dict] = []
    ok = 0
    for lang in FEEDS:
        try:
            found, store["cursor"][lang] = fetch_feed(lang, store["cursor"].get(lang), now, rules)
            new += found
            ok += 1
        except Exception as e:
            print(f"[NG] {lang}: {e}")
    if not ok:
        return None
    store["items"] = [i for i in merge(store["items"], new) if now - _t(i["seen"]) <= KEEP and not rules.excluded(i["url"])]
    store["generated_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text(json.dumps(store, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return store


def main(argv: list[str]) -> int:
    fetch = "--no-fetch" not in argv
    cfg = load_config()
    companies = json.loads(COMPANIES.read_text(encoding="utf-8"))
    companies = companies if isinstance(companies, list) else companies["companies"]
    trans, importance = load_json(TRANS, {}), load_json(IMPORTANCE, {})
    from scraper import news_archive   # news_archive もこのファイルを使うので、ここで読み込む
    for industry in ["chip", *INDUSTRY_NEWS]:
        nav = INDUSTRY_NAV[industry]
        store = refresh(store_path(industry), Rules(cfg, industry), fetch)
        if store is None:   # 読めなかったときは前回のページを残す
            if industry == "chip":
                return 1   # Actions を失敗にして気づけるようにする
            continue
        digest = load_json(digest_path(industry), {})
        days = news_archive.update(store, companies, digest, trans, importance, KEEP, industry=industry)
        (DOCS / f"{nav['pre']}news.html").write_text(news_page(store, companies, digest, trans, importance, days, industry), encoding="utf-8")
        print(f"{nav['news']} {len(store['items'])}本のページを書き出しました")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
