"""会社ごとの決算発表日のページ（docs/c/<id>.html）と、その一覧・サイトマップを作る。

カレンダー本体（docs/index.html）は JavaScript で表示するので、検索エンジンには中身が伝わりにくい。
そこで、毎晩の更新のあとに会社ごとの「◯◯の決算発表日」という普通の HTML ページを書き出し、
「会社名 決算発表日」のような検索で見つけてもらえるようにする。データは earnings.json だけを使う。

使い方:
    python -m scraper.pages
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from scraper import guide_art, habit, notes
from scraper import milestones as ms   # 決算以外の予定（承認申請・審査の期限・治験の結果・学会）

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
DATA = DOCS / "data" / "earnings.json"
RESULTS = DOCS / "data" / "results.json"   # 発表済みの決算への株価の反応（scraper/results.py が作る）
OUT = DOCS / "c"
SITE = "https://hitokuchi-kessan.com/"
BRAND = "ひとくち決算カレンダー"
BRAND_SHORT = "ひとくち決算"   # 上の帯に出す名前。決算と権利落ち日の2つのカレンダーを、その下に同じ大きさで並べる
YOUTUBE = "https://www.youtube.com/@hitokuchi_kessan"
X_URL = "https://x.com/hitokuchikessan"
ANALYSIS = DOCS / "data" / "analysis.json"   # 決算の解説（毎週月曜に更新。scraper/analysis.py が作る）
MORE = DOCS / "data" / "analysis_more.json"   # 半導体以外の業種の決算の解説 {業種: {updated, items, sources}}。形は analysis.json と同じ
ASSET_V = "20270101about"   # style.css を変えたら上げる（ブラウザの古いキャッシュを使わせないため。docs/index.html も同じ値に）
# AdSense のコード。全ページの head に入れる（docs/index.html は手書きで同じもの、docs/ads.txt も同じIDに）。
# my.html だけは入れない。共有リンク（my.html#c=7203,NVDA）に会社のコードが入り、外部に送らないと決めているため
ADSENSE = '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8999542425749563" crossorigin="anonymous"></script>'
JST = ZoneInfo("Asia/Tokyo")
DOW = "月火水木金土日"
OG_DEFAULT = f"{SITE}og.png?v=3"   # 共有したときの画像。会社と今週の決算のページは scraper/og.py が専用の画像を作る

# 業界マップと同じ分野の説明（docs/app.js の CAT_INFO と合わせる）
CAT_DESC = {
    "国内の医療機器": "内視鏡のオリンパス、カテーテルのテルモなど、世界で売れる医療機器をつくる日本の会社。海外の売上が多く、円相場と品質の問題が材料になります。",
    "海外の医療機器": "心臓の機器、人工関節、手術ロボット、画像の機器の大手。新しい製品の承認と、手術の件数が見どころです。",
    "検査・診断・研究": "血液や遺伝子を調べる会社と、研究所の機器の会社。感染症の流行と、がんの検査の広がりで利益が動きます。",
    "医療IT・人材": "医師向けの情報サイト、電子カルテ、遠隔の診療、看護師の紹介などの会社。国の医療のデジタル化が追い風です。",
    "病院・介護": "病院や老人ホーム、透析の施設などを運営する会社。国が決める診療報酬・介護報酬と、人手の確保が利益を左右します。",
    "薬局・卸・医療保険": "薬と医療用品を届ける会社、調剤薬局、米国の医療保険の大手。薬の値段の見直しと、米国の公的な保険の支払いが材料です。",
    "AIの買い手": "データセンターに投資する側。設備投資の見通しが、ほかの分野の需要の目安になります。",
    "AIサーバー・ネットワーク": "サーバーを組み立て、つなぐ会社。買い手の投資が最初に売上になる分野です。",
    "光・電線": "サーバー同士や建物をつなぐ光ファイバーと電線の会社です。",
    "電力・冷却": "データセンターの電源と冷却設備の会社です。",
    "AI半導体": "GPUや専用チップを設計・製造する会社です。",
    "メモリ・素材": "HBMなどのメモリと、ウエハーや化学材料の会社です。",
    "製造装置": "チップを作る・検査する装置の会社。日本企業が強い分野です。",
    "基板・電子部品": "チップを載せる基板と、その材料・部品の会社です。",
    "自動運転サービス": "無人タクシーや自動運転トラック・バス、運転ソフトの会社です。",
    "車をつくる": "自動運転や運転支援の機能を車に載せて売る会社です。",
    "車の頭脳（半導体）": "周りを見て判断し、車を動かすための半導体の会社です。",
    "センサー・部品": "カメラやLiDAR、地図、ハンドルなど、車の目や手足になる部品とデータの会社です。",
    "ロボットをつくる": "人型ロボットや産業用ロボット、手術支援ロボットなどを作って売る会社です。",
    "工場・物流の自動化": "工場や倉庫の機械とロボットをまとめて動かす会社。企業の設備投資が売上になります。",
    "関節・部品": "減速機、モーター、ベアリングなど、ロボットの関節を動かす部品の会社。日本企業が強い分野です。",
    "ロボットの頭脳と目": "ロボットが周りを見て、考えて動くための半導体、AI、センサーの会社です。",
    "国内の製薬大手": "日本の製薬会社。いまの主力薬の売れ行きと、次の薬の承認や治験の結果で株価が動きます。",
    "海外の製薬大手": "米国や欧州の製薬会社。肥満症やがんの薬の売れ行きと、有望な薬の買収が注目されます。",
    "バイオベンチャー": "新しい薬の種を見つけて育てる会社。赤字の会社が多く、決算よりも治験の結果や承認で大きく動きます。",
    "製造の受託・装置": "薬の製造や治験を請け負う会社と、その装置・材料の会社です。",
    "ゲーム会社": "家庭用ゲーム、スマホゲーム、オンラインゲームを作って売る会社です。新作の発売日と売れ行きで業績が動きます。",
    "アニメ・キャラクター": "アニメや漫画、キャラクターを生み出し、グッズや使用権で稼ぐ会社です。",
    "映画・テレビ・配信": "映画会社、テレビ局、動画配信の会社です。ヒット作と会員数、広告の売上で業績が動きます。",
    "音楽・ライブ・レジャー": "音楽、ライブ、カラオケ、テーマパークなど、出かけて楽しむ場をつくる会社です。",
    "ロケット・月探査": "ロケットを打ち上げる会社と、月着陸船や宇宙ごみの除去など宇宙で新しい仕事をつくる会社です。打ち上げの成否で株価が大きく動きます。",
    "衛星・宇宙データ": "通信や地球の観測をする衛星をつくり、動かす会社。衛星の数と、国や企業との契約が業績を決めます。",
    "防衛の大手": "戦闘機、軍艦、ミサイルなどをつくる大きな会社。国の防衛費と受注残が業績の目安です。宇宙の仕事も持つ会社が多い分野です。",
    "無人機・防衛テック": "無人機（ドローン）や、防衛に使うAIと電子機器の会社。小型株が多く、受注のニュースで大きく動きます。",
    "エンジン・部品・素材": "ロケットや航空機のエンジン、チタンや炭素繊維、固体燃料などを作る会社。日本企業が強い分野です。",
    "電力・ガス会社": "電気とガスを届ける会社。燃料の値段、原発の稼働、データセンターの新設で利益が動きます。",
    "原子力・核融合": "原発の部品と保守、小型原子炉、ウラン、核融合の会社です。",
    "発電・送電の設備": "ガスタービン、変圧器、配電盤、電気工事の会社。電力会社とデータセンターの投資が売上になります。",
    "再エネ・蓄電池": "太陽光、風力、地熱と、電気をためる電池の会社です。",
    "石油・天然ガス・燃料": "原油、天然ガス、LNG、水素などの燃料の会社。原油とガスの値段で利益が動きます。",
    "バイオ燃料": "トウモロコシ、植物油、廃油、ごみや牛のふんのガスなどから燃料をつくる会社。国の混合の義務と税の優遇、原料の値段で利益が動きます。",
    "端末・ネットワークを守る": "パソコンやサーバー、会社の通信を攻撃から守る会社。大きな事件や国の警告が出ると、まとめて動きやすい分野です。",
    "認証・電子証明書": "ログインする人や端末、サイトが本物かを確かめる会社。量子コンピュータに備える新しい暗号への切り替えも関わります。",
    "データ・メールを守る": "データの控えと復旧、情報の持ち出し対策、メールの守りの会社。ランサムウェアの被害が増えると注目されます。",
    "監視・診断・運用": "システムの弱点を探し、24時間見張り、事故の対応を手伝う会社。国の仕事を受ける会社も多い分野です。",
    "大手IT・警備": "通信、IT、警備の大手で、セキュリティの大きな事業や子会社を持つ会社です。決算はほかの事業の影響が大きくなります。",
    "量子コンピュータをつくる": "量子コンピュータの機械を作る会社。専業の会社は売上がまだ小さく、国の支援や技術の発表で株価が大きく動きます。",
    "量子のソフト・通信・暗号": "量子コンピュータを使うためのソフトと、量子の時代に備える通信と暗号の会社。日本では、ほかの事業が本業の会社が多い分野です。",
    "量子を支える装置・部品": "レーザー、冷凍機、計測器など、量子コンピュータを組み立てるのに欠かせない道具の会社。どの方式が勝っても仕事が入りやすい分野です。",
    "レアアースを掘る・精製する": "鉱山や深い海からレアアースを掘り、使える形に分ける会社。中国の輸出規制と、南鳥島の開発のニュースで動きます。",
    "磁石・調達・リサイクル": "レアアースで強い磁石を作る会社、海外から運ぶ商社、使い終わった製品から取り出す会社です。",
    "大手銀行": "国の金利の影響をいちばん受けやすい、規模の大きな銀行グループ。金利が上がると貸し出しの利息が増えます。",
    "地方銀行・ネット銀行": "地域の会社や家庭にお金を貸す銀行と、店舗を持たないネットの銀行。県をまたぐ統合が続いています。",
    "保険": "事故や災害に備える損害保険と、生命保険の会社。集めた保険料の運用と、大きな災害の支払いで利益が動きます。",
    "証券・資産運用": "株の売買の仲介や会社の上場の手伝い、お金の運用を行う会社と取引所。株の売買が増えると手数料が増えます。",
    "カード・決済・ローン": "買い物の支払い、分割払い、ローン、リースの会社。使われた金額と、返せない人の割合が業績を左右します。",
    "スーパー・コンビニ": "毎日の食品と日用品を売る会社。値上げ、お米や電気の値段、食品の消費税の引き下げが利益に響きます。",
    "ドラッグストア": "薬と化粧品に加えて、食品でも客を集める会社。合併と、国が決める薬の値段の見直しが大きな材料です。",
    "衣料・家具・専門店": "服、家具、家電、ホームセンター、中古品などの店。毎月の売上の発表と円相場で、株価がよく動きます。",
    "百貨店・ネット通販": "百貨店は訪日客と高額品、ネット通販は取扱高の伸びが見どころ。株高のときに高額品が売れやすくなります。",
    "外食チェーン": "回転ずし、牛丼、ファミレス、カフェなどの会社。客の数、食材と人件費、海外の出店が利益を左右します。",
    "総合商社": "資源から食品、発電、コンビニまで何でも手がける大きな商社。銅や鉄鉱石の値段と円相場で利益が動き、自社株買いも注目されます。",
    "専門商社": "鉄、化学品、機械、電子部品、薬など、決まった分野の品物を仕入れて売る会社。配当が高めの会社が多くあります。",
    "海運": "コンテナや鉄鉱石、原油、自動車を船で運ぶ会社。運賃の上げ下げと、スエズ運河などの通りやすさで利益が大きく変わります。",
    "造船・船のエンジン": "船と、船のエンジンや機器をつくる会社。注文は数年先まで埋まり、国の支援と鉄の値段が見どころです。",
    "物流・倉庫": "荷物の配達、倉庫、港の荷役、輸出入の手配をする会社。運賃の値上げと人件費、企業どうしの買収が材料です。",
    "資源・鉱山": "鉄鉱石、銅、金、石炭を掘る会社。日本の商社も同じ鉱山に出資していて、資源の値段で一緒に動きやすくなります。",
    "飲料・お酒・たばこ": "お茶、ビール、たばこなどの会社。値上げのあとに売れる量が減らないかと、天気、税金の変更が利益を動かします。",
    "調味料・加工食品": "しょうゆ、即席めん、冷凍食品などの会社。原料の値段と円安を、値上げで取り戻せるかが見どころです。",
    "お菓子・パン・乳製品": "チョコレート、スナック、パン、牛乳、ヨーグルトの会社。カカオ、小麦、お米の値段が利益を左右します。",
    "肉・魚・食品の原料": "肉、魚、小麦粉、油、砂糖、種などの会社。穀物や魚の相場と、国が決める小麦の値段に業績が左右されます。",
    "日用品・化粧品": "洗剤、おむつ、化粧品の会社。値上げと、中国や訪日客への売れ行きが株価を動かします。",
    "食品・日用品の卸": "メーカーと店の間で、食品や日用品を集めて届ける会社。利益の幅がうすく、値上げと配送の費用が業績を左右します。",
    "総合不動産・ビル": "オフィスビルや商業施設を持って貸し、街の再開発を手がける会社。借金が多いので、金利と賃料の値上げで株価が動きます。",
    "住宅・マンション": "家やマンションを建てて売る会社と、賃貸を管理する会社。住宅ローンの金利と、材料や土地の値段が利益に響きます。",
    "ゼネコン・土木": "ビル、工場、道路、トンネルなどの工事をまとめて請け負う会社。工事の利益率と、受注した工事の残りの量が見どころです。",
    "設備工事・プラント": "空調、電気、通信の工事と、工場を建てる会社。データセンターと半導体の工場の建設で、仕事が増えています。",
    "建材・住宅設備・建機": "窓、トイレ、エアコン、セメント、塗料、建設機械の会社。新築の家の数と、米国の住宅市場が売上を左右します。",
    "高炉・電炉": "鉄鉱石と石炭から鉄をつくる高炉の会社と、鉄スクラップを電気で溶かす電炉の会社。鋼材の値段と原料の値段の差が利益になります。",
    "特殊鋼・ステンレス": "ニッケルやクロムなどを混ぜて、さびにくさや強さを高めた鋼の会社。自動車、航空機、半導体の工場で使われます。",
    "鋼管・線材・鋳物": "鉄をパイプや線にしたり、型に流して部品にしたりする会社。水道、橋、石油の井戸、自動車などに使われます。",
    "アルミ・銅・チタン": "鉄以外の金属をつくり、加工する会社。飲み物の缶、航空機、電線などに使われ、アルミや銅の値段で利益が動きます。",
    "ばね・ボルト・金属製品": "金属を加工して、ばね、ねじ、車体の骨組み、缶、工具などをつくる会社。自動車と建設の需要、材料の値上がりが見どころです。",
    "原料・耐火物・鉄の流通": "製鉄用の石炭やコークス、炉の内側の耐火物、鉄スクラップ、鋼材の商社。製鉄所がどれだけ動くかで売上が変わります。",
    "業務ソフト・クラウド": "会計や営業、人事の仕事を、ネット上で使えるようにするソフトの会社。毎月の利用料が積み上がるため、解約の少なさと、AIに仕事を取られないかが見どころです。",
    "設計・業界向けソフト": "半導体や建物の設計、銀行、病院、役所など、決まった仕事に欠かせないソフトの会社。他社に乗りかえにくく、業績が安定しやすい分野です。",
    "AI・データ・開発の道具": "会社のデータを集めて分析したり、アプリを開発したりする道具の会社。AIの利用が増えるほど、使われる量が伸びます。",
    "システム開発・コンサル": "会社や役所のシステムをつくり、動かし続ける会社。受注の残りと、技術者の人数と給料が利益を左右します。",
    "ネットサービス・広告・人材": "アプリやSNS、ネット広告、求人サイトの会社。景気と広告費、利用者の数で業績が動きます。",
    "パソコン・IT機器": "iPhoneやパソコン、プリンター、データの保管装置の会社。メモリーの値段と関税、円相場が利益を動かします。",
    "総合化学・石油化学": "石油からできるナフサなどを原料に、プラスチックやゴムのもとをつくる会社。原料の値段と、製品との値段の差で利益が大きく動きます。",
    "電子材料・機能材料": "半導体や電子基板、ディスプレー、電池に使う特別な薬品とフィルムの会社。AI向けの半導体が増えると売上が伸びやすい分野です。",
    "塗料・香料・添加剤": "塗料、インキ、香料、洗剤や樹脂に混ぜる薬品をつくる会社。値上げが通るかと、住宅や自動車の動きが見どころです。",
    "産業ガス・農薬・肥料": "工場や病院に酸素や窒素を届ける会社と、農薬・肥料の会社。ガスは安定した利益、農薬と肥料は穀物の値段と季節が見どころです。",
    "繊維・紙・包装": "服や車に使う繊維、紙、段ボール、缶やフィルムの包装をつくる会社。段ボールの量は景気の目安にもなります。",
    "ガラス・セメント・タイヤ": "ガラス、セメント、セラミック、炭素製品、タイヤやゴム製品の会社。建設と自動車の動き、燃料の値段で利益が変わります。",
    "水処理・超純水": "水をきれいにする設備と薬品の会社。浄水場や下水処理場のほか、半導体の工場で使う、不純物をほとんど含まない超純水の装置もつくります。",
    "水道管・継手・バルブ": "水を運ぶ管と、つなぐ継手、流れを止めるバルブの会社。古い水道管と下水管の取り替えが需要になります。",
    "ポンプ・水の機械": "水をくみ上げて送るポンプや、熱や圧力を扱う機械の会社。雨水の排水、下水、海水を真水にする施設で使われます。",
    "計測・水の薬品": "水道メーターや水質を測る装置と、消毒などに使う薬品の会社。自動で検針するスマートメーターが広がっています。",
    "設計・工事・点検": "上下水道の設計と工事、古い管の点検をする会社。国や自治体の予算と、点検の決まりの変更で仕事の量が変わります。",
    "上下水道の運営": "水道と下水道を動かし、料金を受け取る会社。海外では株式を上場した会社が多く、料金の改定と設備への投資が見どころです。",
    "工作機械・産業機械": "工場で使う機械の会社。金属を削る工作機械、包装や食品の機械、農業の機械、電動工具など。企業の設備の投資が増えると受注が伸びます。",
    "電機・計測機器": "工場を動かす制御の機器と、ものを測る装置、カメラや音響の機器の会社。自動化と品質の検査の需要で動きます。",
    "電子部品・電気の商社": "コネクターやコンデンサーなどの電子部品をつくる会社と、部品を仕入れて売る商社。車とスマホの生産の量が業績を左右します。",
    "自動車メーカー・部品": "車とバイクをつくる会社と、シートやランプ、エンジンの部品をつくる会社。円安と、米国やインドの販売が利益に響きます。",
    "スポーツ・文具・楽器": "靴やゴルフ、釣りの道具、ペンやノート、楽器の会社。海外で人気のブランドを持つ会社が多い分野です。",
    "印刷・家具・その他の製品": "印刷、オフィスの家具、時計、家電など、暮らしと仕事の道具をつくる会社です。",
    "学習塾・教育": "学習塾と、大人の学び直し、英会話の会社。子どもの数は減る一方で、1人あたりの教育費は増えています。",
    "人材・派遣": "働く人を企業に紹介したり、派遣したりする会社。人手不足と景気の動きが業績を左右します。",
    "フィットネス・美容・レジャー施設": "スポーツクラブ、美容室、温浴施設、スキー場、遊園地の会社。会員の数と天気が業績に響きます。",
    "ブライダル・葬儀・保育": "結婚式、葬儀、保育所、写真館など、人生の節目と子育てを支える会社。高齢化で葬儀の件数は増えています。",
    "警備・清掃・施設管理": "警備、ビルの清掃、害虫の駆除、給食など、会社と施設を裏側から支える会社。景気に左右されにくい仕事です。",
    "コンサル・M&A・調査": "経営の相談、会社の売買の仲介、イベント、情報の調査の会社。後継ぎのいない会社が増え、M&Aの需要が続いています。",
    "国内の携帯・通信": "ドコモを持つNTT、KDDI、ソフトバンクと、回線を借りて安く売る会社、マンションのネットの会社。料金の値上げと契約の数が業績を左右します。",
    "米国の携帯・ケーブルテレビ": "米国の携帯の3強と、ケーブルテレビ、光回線の会社。毎月払う契約の人が何人増えたかで、決算の日に株価が動きます。",
    "世界の携帯・通信": "欧州、アジア、中南米などの通信の会社。毎月の料金が入る安定した仕事で、配当の高い会社が多い分野です。",
    "鉄塔・データセンター・衛星": "電波の鉄塔やデータセンターを貸す会社と、衛星で通信をつなぐ会社。長い契約の家賃が入る一方、金利の動きに株価が反応します。",
    "通信機器・工事": "基地局、光の部品、ルーターをつくる会社と、通信の工事の会社。AIのデータセンターをつなぐ光の機器の注文が増えています。",
    "テレビ・ラジオ局": "テレビとラジオの局、番組をつくる機器の会社。広告が売上の柱で、選挙や大きなスポーツの大会の年に増えます。",
    "自動車メーカー": "乗用車をつくる会社。円安と円高、米国の関税、中国での販売、電気自動車への投資が利益に響きます。",
    "トラック・バイク・特装車": "トラック、バイク、キャンピングカー、消防車などの会社。トラックは荷物の量、バイクはインドと東南アジアの販売で動きます。",
    "エンジン・足まわりの部品": "エンジン、変速機、ブレーキ、サスペンションの部品の会社。取引先の自動車メーカーの生産の台数が、そのまま売上に響きます。",
    "内装・ランプ・電装の部品": "シート、ランプ、ハンドル、エアバッグ、配線など、車の内と外の部品の会社。新しい車種に採用されると、数年続けて売上になります。",
    "タイヤ・カー用品": "タイヤと、交換の部品やカー用品の店の会社。長く乗る人が増えると、修理と交換の部品がよく売れます。",
    "中古車・販売店・レンタカー": "新車と中古車を売る店、オークション、レンタカー、駐車場の会社。中古車の値段と、車を買うローンの金利で動きます。",
}

# 市場の表示名。INTL は米国・日本以外（中国・台湾・韓国・欧州など）の会社
MARKET_NAME = {"JP": "日本株", "US": "米国株", "INTL": "海外株"}

STATUS = {
    "confirmed": ("確定", "b-conf", "会社が発表した日付です。"),
    "estimated": ("予想", "b-est", "会社の発表をまだ確かめられていないため、過去の発表日や Yahoo Finance の予定日をもとにした目安です。確実な日付ではなく、実際の発表日と違うことがあります。会社の発表を確かめると置き換わります。"),
    "done": ("発表済み", "b-done", ""),
}


def status_name(ev: dict) -> str:
    """「確定」「予想」「発表済み」。報道の記事で確かめた日付は、会社の発表と区別して「報道による」と出す。"""
    return "報道による" if ev["status"] == "estimated" and ev.get("press") else STATUS[ev["status"]][0]


def status_note(ev: dict, market: str) -> str:
    """次の決算の日付についての説明。会社の発表で確かめていない日付には、見る人が自分で確かめる方法を添える。"""
    if ev["status"] != "estimated":
        return STATUS[ev["status"]][2]
    how = "正確な日付は、証券会社のアプリや、東京証券取引所の「決算発表予定日」の一覧で確かめてください。" if market == "JP" else "正確な日付は、証券会社のアプリや会社の発表で確かめてください。"
    if ev.get("press"):
        return f"{ev['press']}の報道による日付です。会社の発表ではまだ確かめられていないため、実際の発表日と違うことがあります。" + how
    return STATUS["estimated"][2] + how


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def jp_date(d: date) -> str:
    return f"{d.year}年{d.month}月{d.day}日（{DOW[d.weekday()]}）"


def place(ev: dict) -> date:
    """カレンダーに置く日付。時刻が分かっていれば日本時間の日付、なければ現地の日付。"""
    return date.fromisoformat((ev.get("jst") or ev["date"])[:10])


def jst_time(ev: dict) -> str:
    """日本時間の時刻。会社が時刻を出していないときは、いつもの時刻から出した目安なので「頃（例年）」と添える。"""
    t = (ev.get("jst") or "")[11:16]
    if not t:
        return ""
    t = str(int(t[:2])) + t[2:]
    return f"{t}頃（例年の時刻）" if ev.get("jst_guess") else t


def when_text(ev: dict, company: dict) -> str:
    """「2027年1月27日（水）15:30」のような表示。海外の会社は日本時間を書き、現地の日付も添える。"""
    if ev.get("approx"):
        return esc(ev["approx"])
    d = place(ev)
    t = jst_time(ev)
    s = jp_date(d) + (f" {t}" if t else "")
    if company["market"] != "JP":
        local = date.fromisoformat(ev["date"])
        s += "（日本時間）" if t else ""
        s += f"<br><span class=\"muted small\">現地 {local.month}月{local.day}日{(' ' + ev['time']) if ev.get('time') else ''}</span>"
    return s


def badge(ev: dict) -> str:
    if ev.get("approx") and ev["status"] != "done":
        return '<span class="badge b-approx">時期のみ</span>'
    label, cls = "報道" if ev.get("press") and ev["status"] == "estimated" else STATUS[ev["status"]][0], STATUS[ev["status"]][1]
    return f'<span class="badge {cls}">{label}</span>'


# 1株利益が市場予想を上回れば「好決算」。予想が取れない決算は判定しない（株価の動きでは決めない）
VERDICT = {"beat": ("好決算", "b-up"), "miss": ("予想未達", "b-down"), "inline": ("予想どおり", "b-flat")}
EPS_TEXT = {"beat": "予想を上回る", "miss": "予想を下回る", "inline": "予想どおり"}


def pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def result_badge(r: dict) -> str:
    label, cls = VERDICT[r["eps"]] if r.get("eps") else ("発表済み", "b-done")
    return f'<span class="badge {cls}">{label}</span>'


def eps_cell(r: dict | None) -> str:
    if not r or not r.get("eps"):
        return '<span class="muted small">予想のデータなし</span>'
    nums = f'<br><span class="muted small">実績 {r["eps_actual"]}／予想 {r["eps_estimate"]}</span>' if r.get("eps_actual") is not None else ""
    return result_badge(r) + nums


def reaction_summary(name: str, rs: list[dict]) -> str:
    """過去の決算のあとの値動きと、予想を上回った回数を1〜3文で。rs は新しい順。"""
    beats = [r for r in rs if r.get("eps")]
    rs = [r for r in rs if "change" in r]
    if not rs:
        return ""
    n = len(rs)
    up = sum(r["change"] > 0 for r in rs)
    avg = sum(abs(r["change"]) for r in rs) / n
    big = max(rs, key=lambda r: abs(r["change"]))
    bd = date.fromisoformat(big["react_date"])
    s = (f"{name}の株価は、直近{n}回の決算発表のあと{up}回上がり、{n - up}回下がりました。"
         f"上げ下げの大きさは平均{avg * 100:.1f}%で、いちばん大きく動いたのは{bd.year}年{bd.month}月{bd.day}日の{pct(big['change'])}です。")
    if beats:
        b = sum(r["eps"] == "beat" for r in beats)
        s += f"1株利益は{len(beats)}回のうち{b}回で市場予想を上回りました。"
    return s


def next_event(events: list[dict], today: date) -> dict | None:
    future = [e for e in events if e["status"] != "done" and place(e) >= today]
    return min(future, key=place) if future else None


# 業種ごとのページの置き場所。どの業種にも同じ種類のページがあり、名前の前に pre を付けて分ける。
# 業種を足すときは companies.json の industries と INDUSTRY_PAGE、index.html の切り替え、印の絵（docs/img/icon/<id>.webp）も足す
INDUSTRY_NAV = {
    "chip": {"name": "半導体・AI", "home": "", "pre": "", "list": "c/", "news": "AI半導体ニュース", "brand": "AI半導体・データセンター関連", "short": "AI半導体関連"},
    "car": {"name": "自動運転", "home": "car.html", "pre": "car-", "list": "c/car.html", "news": "自動運転ニュース", "brand": "自動運転関連", "short": "自動運転関連"},
    "robot": {"name": "フィジカルAI", "home": "robot.html", "pre": "robot-", "list": "c/robot.html", "news": "フィジカルAIニュース", "brand": "フィジカルAI関連", "short": "フィジカルAI関連"},
    # pipeline: 決算以外の予定（milestones.json）のページがある業種だけに書く。メニューに出る名前
    "bio": {"name": "創薬", "home": "bio.html", "pre": "bio-", "list": "c/bio.html", "news": "創薬ニュース", "brand": "創薬関連", "short": "創薬関連",
            "pipeline": "申請・承認の予定", "guide": "薬の解説", "road": "薬の段階の説明"},   # guide: 銘柄ごとのくわしい解説（drug_guides.json）。road: 予定のページにある、発売までの流れの図
    "ent": {"name": "エンタメ", "home": "ent.html", "pre": "ent-", "list": "c/ent.html", "news": "エンタメニュース", "brand": "ゲーム・アニメ・映画・音楽関連", "short": "エンタメ関連",
            "pipeline": "発売・公開の予定"},
    "space": {"name": "宇宙・防衛", "home": "space.html", "pre": "space-", "list": "c/space.html", "news": "宇宙・防衛ニュース", "brand": "宇宙・防衛関連", "short": "宇宙・防衛関連",
              "pipeline": "打ち上げ・国会の予定"},
    "energy": {"name": "電力・エネルギー", "home": "energy.html", "pre": "energy-", "list": "c/energy.html", "news": "電力・エネルギーニュース", "brand": "電力・エネルギー関連", "short": "電力・エネルギー関連",
               "pipeline": "原発・制度の予定"},
    "cyber": {"name": "サイバーセキュリティ", "home": "cyber.html", "pre": "cyber-", "list": "c/cyber.html", "news": "サイバーセキュリティニュース", "brand": "サイバーセキュリティ関連", "short": "サイバーセキュリティ関連",
              "pipeline": "法律・催しの予定"},
    "bank": {"name": "銀行・保険", "home": "bank.html", "pre": "bank-", "list": "c/bank.html", "news": "銀行・保険ニュース", "brand": "銀行・保険関連", "short": "銀行・保険関連",
             "pipeline": "日銀・統計の予定"},
    "quantum": {"name": "量子・レアアース", "home": "quantum.html", "pre": "quantum-", "list": "c/quantum.html", "news": "量子・レアアースニュース", "brand": "量子・レアアース関連", "short": "量子・レアアース関連",
                "pipeline": "輸出規制・試験の予定"},
    "retail": {"name": "小売・外食", "home": "retail.html", "pre": "retail-", "list": "c/retail.html", "news": "小売・外食ニュース", "brand": "小売・外食関連", "short": "小売・外食関連",
               "pipeline": "消費税・統計の予定"},
    "trade": {"name": "商社・海運", "home": "trade.html", "pre": "trade-", "list": "c/trade.html", "news": "商社・海運ニュース", "brand": "商社・海運・物流・資源関連", "short": "商社・海運関連",
              "pipeline": "運河・関税の予定"},
    "food": {"name": "食品・日用品", "home": "food.html", "pre": "food-", "list": "c/food.html", "news": "食品・日用品ニュース", "brand": "食品・日用品関連", "short": "食品・日用品関連",
             "pipeline": "値上げ・税金の予定"},
    "realestate": {"name": "不動産・建設", "home": "realestate.html", "pre": "realestate-", "list": "c/realestate.html", "news": "不動産・建設ニュース", "brand": "不動産・建設関連", "short": "不動産・建設関連",
                   "pipeline": "税制・統計の予定"},
    "rail": {"name": "鉄道・航空", "home": "rail.html", "pre": "rail-", "list": "c/rail.html", "news": "鉄道・航空・旅行ニュース", "brand": "鉄道・航空・旅行関連", "short": "鉄道・航空関連",
             "pipeline": "運賃・訪日客の予定"},
    "software": {"name": "IT・ソフトウェア", "home": "software.html", "pre": "software-", "list": "c/software.html", "news": "IT・ソフトウェアニュース", "brand": "IT・ソフトウェア関連", "short": "IT・ソフトウェア関連",
                 "pipeline": "発表会・買収の予定"},
    "chem": {"name": "素材・化学", "home": "chem.html", "pre": "chem-", "list": "c/chem.html", "news": "素材・化学ニュース", "brand": "素材・化学関連", "short": "素材・化学関連",
             "pipeline": "再編・統計の予定"},
    "steel": {"name": "鉄鋼・金属", "home": "steel.html", "pre": "steel-", "list": "c/steel.html", "news": "鉄鋼・金属ニュース", "brand": "鉄鋼・アルミ・金属製品関連", "short": "鉄鋼・金属関連",
              "pipeline": "関税・値上げの予定"},
    "medical": {"name": "医療機器・医療サービス", "home": "medical.html", "pre": "medical-", "list": "c/medical.html", "news": "医療機器・医療サービスニュース", "brand": "医療機器・医療サービス関連", "short": "医療機器・医療関連",
                "pipeline": "介護報酬・買収の予定"},
    "water": {"name": "水インフラ", "home": "water.html", "pre": "water-", "list": "c/water.html", "news": "水インフラニュース", "brand": "上下水道・水処理・超純水関連", "short": "水インフラ関連",
              "pipeline": "法律・合併の予定"},
    "machine": {"name": "機械・ものづくり", "home": "machine.html", "pre": "machine-", "list": "c/machine.html", "news": "機械・自動車部品ニュース", "brand": "機械・電子部品・自動車・スポーツ用品関連", "short": "機械・ものづくり関連",
                "pipeline": "統計・関税・見本市の予定"},
    "service": {"name": "サービス・教育", "home": "service.html", "pre": "service-", "list": "c/service.html", "news": "サービス・教育ニュース", "brand": "学習塾・人材・フィットネス・警備関連", "short": "サービス・教育関連",
                "pipeline": "雇用統計・法律・入試の予定"},
    "telecom": {"name": "通信・放送", "home": "telecom.html", "pre": "telecom-", "list": "c/telecom.html", "news": "通信・放送ニュース", "brand": "携帯・通信・放送関連", "short": "通信・放送関連",
                "pipeline": "電波・見本市・買収の予定"},
    "auto": {"name": "自動車・バイク", "home": "auto.html", "pre": "auto-", "list": "c/auto.html", "news": "自動車・バイクニュース", "brand": "自動車・バイク・部品・販売店関連", "short": "自動車・バイク関連",
             "pipeline": "自動車ショー・規制・販売統計の予定"},
}
# メニュー。どのページ・どの業種でも同じ項目を同じ順に出す（docs/index.html も同じ並び。tests/test_industries.py が見る）。
# 業種によってあったりなかったりするページ（決算以外の予定・薬の解説）と、カレンダーと重なる週のページは、ここに入れない
MENU = [("kessan/today.html", "今日・明日の決算"), ("picks.html", "注目銘柄"), ("nedan.html", "株価の目安"), ("events.html", "注目の予定"), ("ipo.html", "上場予定"), ("my.html", "マイ銘柄"), ("news.html", "ニュース")]
MENU_MORE = [("learn/", "決算の読み方"), ("analysis.html", "決算の解説"), ("ranking.html", "株価の反応"), ("c/", "銘柄一覧"), ("#map", "業界マップ")]
SECTIONS = ("analysis.html", "news.html", "week.html", "ranking.html", "pipeline.html", "guide.html")


def section_of(path: str, industry: str) -> str:
    """そのページがメニューのどの項目の中にあるか（会社ごとのページは銘柄一覧、日ごとのニュースはニュース、速報は決算の解説）。"""
    path = path.removeprefix(INDUSTRY_NAV[industry]["pre"])
    if path in SECTIONS:
        return path
    return {"c": "c/", "news": "news.html", "flash": "analysis.html", "drug": "guide.html"}.get(path.split("/")[0], "")


def section_url(section: str, industry: str) -> str:
    """その業種の、同じ種類のページ。"""
    nav = INDUSTRY_NAV[industry]
    if section in ("pipeline.html", "guide.html") and section.removesuffix(".html") not in nav:
        section = ""   # このページがない業種へは、カレンダーに移る
    return nav["list"] if section == "c/" else nav["pre"] + section if section else nav["home"]


def industry_switch(path: str, industry: str, depth: str) -> str:
    """見出しの下の業種の切り替え。同じ種類のページの、ほかの業種に移る。「全業種」の一覧と固定は docs/industries.js。"""
    sec = section_of(path, industry) if industry else ""   # 全業種のページからは、その業種のカレンダーへ
    links = "".join(f'\n          <a href="{depth}{section_url(sec, i)}" data-industry-link="{i}"{" aria-current=" + chr(34) + "true" + chr(34) if i == industry else ""}><img src="{depth}img/icon/{i}.webp" alt="" width="20" height="20">{n["name"]}</a>'
                    for i, n in INDUSTRY_NAV.items())
    return f"""
    <nav class="industries" aria-label="業種の切り替え">
      <div class="wrap ind-row">
        <div class="ind-strip">{links}
        </div>
        <button type="button" class="ind-all" aria-expanded="false" aria-controls="ind-panel">全業種</button>
      </div>
      <div class="wrap" id="ind-panel" hidden></div>
    </nav>
    <script src="{depth}industries.js?v={ASSET_V}"></script>"""


def menu_here(path: str, industry: str) -> str:
    """そのページが、メニューか2つのカレンダーのどれに当たるか。"""
    here = section_of(path, industry) if industry else path
    if path.startswith("dividend/"):
        return "dividend.html"   # 会社ごとの配当・優待のページ
    if path.startswith("learn/"):
        return "learn/"   # 読み物
    if path in ("kessan/today.html", "kessan/tomorrow.html"):
        return "kessan/today.html"
    if here in ("week.html", "pipeline.html", "guide.html") or path.startswith("kessan/"):
        return "#month"   # 週・月ごとの決算と、業種ごとの予定のページは、決算カレンダーの仲間
    return here


def pillars(path: str, industry: str, depth: str) -> str:
    """上の帯の、決算カレンダーと権利落ち日カレンダーの切り替え（docs/index.html も同じ形）。次の日付は docs/site.js が data/next.json から入れる。"""
    here = menu_here(path, industry)

    def tab(link: str, url: str, key: str, name: str, sub: str) -> str:
        cur = "" if here != link else ' aria-current="page"' if path == url else ' aria-current="true"'
        return (f'<a href="{depth}{url}"{cur}><img src="{depth}img/3d/tab-{key}.webp" alt="" width="84" height="56">'
                f'<b>{name}<i>カレンダー</i></b><small data-next="{key}">{sub}</small></a>')
    return f"""
    <nav class="wrap pillars" aria-label="カレンダーの切り替え">
      {tab("#month", INDUSTRY_NAV[industry or "chip"]["home"] + "#month", "earnings", "決算", "発表日がわかる")}
      {tab("dividend.html", "dividend.html", "rights", "権利落ち日", "権利の日がわかる")}
    </nav>"""


def next_days(data: dict, rights: list[tuple[str, int]], today: date) -> dict:
    """上の帯に出す「次の日付と社数」。更新が遅れても次へ進めるよう、先の分まで入れる。"""
    n = Counter(place(e).isoformat() for e in data["events"] if not e.get("approx") and place(e) >= today)
    return {"earnings": sorted(n.items())[:30], "rights": rights[:12]}


def menu(path: str, industry: str, depth: str) -> str:
    """上の帯のメニュー。industry が空なら業種をまたぐページで、行き先は半導体・AI のページにする。"""
    ind = industry or "chip"
    here = menu_here(path, industry)

    def item(link: str, name: str) -> str:
        if link.startswith("#"):
            url = INDUSTRY_NAV[ind]["home"] + link
        else:
            url = link if link in ("kessan/today.html", "picks.html", "nedan.html", "events.html", "ipo.html", "dividend.html", "my.html", "learn/") else section_url(link, ind)
        cur = "" if here != link else ' aria-current="page"' if path == url else ' aria-current="true"'
        return f'<a href="{depth}{url}"{cur}>{name}</a>'

    top = "".join(f"\n        {item(*x)}" for x in MENU)
    more = "".join(f"\n          {item(*x)}" for x in MENU_MORE)
    return f"""<nav class="tabs" id="site-menu" aria-label="メニュー">{top}
        <button type="button" class="more-btn" data-opens="more-list" aria-expanded="false" aria-controls="more-list">もっと見る</button>
        <div class="more-list" id="more-list">{more}
          <a href="{depth}my.html#home" class="home-link">ホーム画面に追加</a>
          <a href="{YOUTUBE}" class="yt-link" target="_blank" rel="noopener">YouTube</a>
          <a href="{X_URL}" target="_blank" rel="noopener">X（旧Twitter）</a>{own_menu(industry, depth, path)}
        </div>
      </nav>"""


def own_menu(industry: str, depth: str, path: str = "") -> str:
    """メニューのいちばん下の「○○だけのページ」。共通の項目の並びを変えずに、その業種にだけあるページを足す。ない業種では何も出さない。"""
    own = own_pages(industry, depth, path) if industry else ""
    return f'<div class="own-menu"><p>{esc(INDUSTRY_NAV[industry]["name"])}だけのページ</p>{own}</div>' if own else ""


def own_pages(industry: str, depth: str, path: str = "") -> str:
    """その業種にだけあるページ（決算以外の予定、薬の解説など）へのリンク。path は今のページ。"""
    nav = INDUSTRY_NAV[industry]
    links = [(f'{nav["pre"]}{url}', nav[k]) for k, url in (("guide", "guide.html"), ("road", "pipeline.html#road"), ("pipeline", "pipeline.html")) if k in nav]
    return "".join(f'<a href="{depth}{url}"{" aria-current=" + chr(34) + "page" + chr(34) if url == path else ""}>{name}</a>' for url, name in links)


def page_shell(title: str, description: str, canonical: str, body: str, depth: str = "../", jsonld: list | None = None,
               image: str | None = None, industry: str = "chip", switch: str | None = None) -> str:
    """switch を渡すと、業種の切り替えの代わりに出す（権利落ち日カレンダーの月の切り替え）。"""
    depth = depth or "./"   # 空のままだと「#month」がカレンダーではなく今のページの中を指し、押しても動かない
    path = canonical.removeprefix(SITE)
    whole = not industry   # 業種をまたぐページ（scraper/kessan.py）
    switch = industry_switch(path, industry, depth) if switch is None else switch
    both = pillars(path, industry, depth)
    industry = industry or "chip"
    nav = INDUSTRY_NAV[industry]
    home = depth + nav["home"]
    own = "" if whole else (own_pages(industry, depth) + f'<a href="{depth}{section_url("week.html", industry)}">今週の決算</a>').replace("</a><a", "</a> ・ <a")

    ld = "".join(f'\n  <script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (jsonld or []))
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{esc(canonical)}">
  <link rel="icon" href="{depth}favicon.png" type="image/png">
  <link rel="apple-touch-icon" href="{depth}img/icon-180.png">
  <link rel="manifest" href="{depth}manifest.webmanifest">
  <meta name="theme-color" content="#12306e">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="{BRAND}">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(canonical)}">
  <meta property="og:image" content="{esc(image or OG_DEFAULT)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:locale" content="ja_JP">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@400;700&amp;display=swap">
  <link rel="stylesheet" href="{depth}style.css?v={ASSET_V}">
  <script src="{depth}analytics.js" defer></script>{"" if path == "my.html" else chr(10) + "  " + ADSENSE}
  <script src="{depth}fav.js?v={ASSET_V}" defer></script>
  <script src="{depth}site.js?v={ASSET_V}" defer></script>
  <script src="{depth}movers.js?v={ASSET_V}" defer></script>{ld}
</head>
<body>
  <header class="site-header">
    <div class="wrap header-row">
      <a class="brand" href="{home}"><span class="brand-name">{BRAND_SHORT}</span></a>
      <div class="head-btns">
        <button type="button" data-opens="search" aria-expanded="false" aria-controls="search" class="find-btn">探す</button>
        <a class="my-link" href="{depth}my.html">マイ銘柄<span class="my-n" hidden></span></a>
        <button type="button" data-opens="site-menu" aria-expanded="false" aria-controls="site-menu">メニュー</button>
      </div>
      {menu(path, "" if whole else industry, depth)}
      <form class="search" id="search" role="search">
        <input type="search" id="search-input" placeholder="会社名・コードで探す…" aria-label="会社を探す" autocomplete="off">
        <div class="search-panel" id="search-panel" hidden></div>
      </form>
    </div>{both}{switch}
  </header>
  <main class="wrap main company-page">
{body}
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <p>日付は各社のIRページから毎日自動で取得しています。会社が日付を出しているか確かめられないときは、Yahoo Finance の決算予定日などをもとに「予想」として出します。<b>会社が発表日をホームページなどで公開していない場合や、公開を確かめられない場合、「予想」の日付は確実なものではなく、実際の発表日と違うことがあります。</b>報道の記事で確かめた日付は「報道」と表示します。正確な日付は、証券会社のアプリや、東京証券取引所の「決算発表予定日」の一覧でも確かめられます。確定した日付も会社の都合で変わることがあるので、最終確認は出典でお願いします。投資の助言ではありません。</p>
      <p><a href="{YOUTUBE}" target="_blank" rel="noopener">YouTube「ひとくち決算」</a>で、決算から見る値動きを短い動画で解説しています。<a href="{X_URL}" target="_blank" rel="noopener">X</a>でも発信しています。</p>
      <p>決算の中身と日本株への影響は<a href="{depth}{section_url("analysis.html", industry)}">決算の解説ページ</a>に、決算短信の読み方や言葉の意味は<a href="{depth}learn/">決算の読み方</a>にまとめています。</p>
{f"      <p>{nav['name']}のページ：{own}</p>" + chr(10) if own else ""}      <p>全業種の決算予定：<a href="{depth}kessan/today.html">今日の決算</a> ・ <a href="{depth}kessan/tomorrow.html">明日の決算</a> ・ <a href="{depth}kessan/">今週の決算</a> ・ <a href="{depth}kessan/next-week.html">来週の決算</a> ・ <a href="{depth}kessan/{datetime.now(JST):%Y-%m}.html">今月の決算</a></p>
      <p class="footer-links"><a href="{depth}about.html">運営者情報・お問い合わせ</a> ・ <a href="{depth}privacy.html">プライバシーポリシー・免責事項</a></p>
    </div>
  </footer>
</body>
</html>
"""


# フォームの近くに置くお願いの文（2026-12-30 yuhoの依頼）。app.js の REPORT_ASK と同じ文
REPORT_ASK = "会社がまだ発表していない場合や、各種サービスの利用規約により、正確な日付を載せられない会社があります。正しい日付をご存じでしたら、お知らせください。"


def report_url(c: dict) -> str:
    """日付の間違いを知らせるフォーム。会社名（コード）は入れておく。app.js の REPORT_FORM と同じ形。"""
    return f"{REPORT_FORM}{quote(f'{c["name"]}（{c["id"]}）', safe='')}"


def report_link(c: dict, nxt: dict | None) -> str:
    """次の決算日のすぐ下に出す、日付を知らせるリンク。確かめられていない日付では、正しい日付をたずねる。"""
    sure = nxt and nxt["status"] == "confirmed" and not nxt.get("approx")
    link = lambda text: f'<a href="{esc(report_url(c))}" target="_blank" rel="noopener">{text}</a>'
    note = '<span class="small muted">（お名前やメールアドレスは要りません）</span>'
    if sure:
        return f'<p>{link("日付の間違いを知らせる")}{note}</p>'
    return f'<p class="small report-ask">{REPORT_ASK}</p><p>{link("正しい日付を知らせる")}{note}</p>'


def past_events(events: list[dict], today: date) -> list[dict]:
    """発表が終わった決算（新しい順）。"""
    return sorted([e for e in events if e["status"] == "done" or place(e) < today], key=place, reverse=True)


def recent_results(code: str, events: list[dict], results: dict, today: date) -> list[dict]:
    """その会社の直近8回までの結果（新しい順）。"""
    keys = [f"{code}|{e['date']}" for e in past_events(events, today)]
    return [results[k] for k in keys if k in results][:8]


def company_page(c: dict, events: list[dict], peers: list[tuple[dict, dict | None]], today: date, generated: str,
                 results: dict | None = None, analysis: dict | None = None, image: str | None = None,
                 flash: dict | None = None, plans: list[dict] = (), guide: dict | None = None, stage: dict | None = None, matome_html: str = "", peer_results: list[list[dict]] = (), dividend_html: str = "",
                 own_note: dict | None = None, nedan_html: str = "", drug_news_html: str = "", facts_html: tuple[str, str] = ("", "")) -> str:
    """facts_html は（売上と利益の5期分, 発表日のくせ）。"""
    results = results or {}
    industry = c.get("industry", "chip")   # その会社が主に載っている業種
    home = "../" + INDUSTRY_NAV[industry]["home"]
    lst = INDUSTRY_NAV[industry]["list"].removeprefix("c/") or "./"
    code = c["id"]
    name = c["name"]
    nxt = next_event(events, today)
    past = past_events(events, today)
    market = MARKET_NAME.get(c["market"], "日本株")
    res = {e["date"]: results[f"{code}|{e['date']}"] for e in past if f"{code}|{e['date']}" in results}
    recent = recent_results(code, events, results, today)
    moved = [r for r in recent if "change" in r]
    summary = reaction_summary(name, recent)
    move = f"過去の決算では株価が平均{sum(abs(r['change']) for r in moved) / len(moved) * 100:.1f}%動いています。" if len(moved) >= 2 else ""

    # 検索結果で目に入るのはタイトルの前半（約30字）なので、「会社名・決算発表日・次回の日付」を先頭に置く。
    # 米国株は「米国株」「日本時間」で探す人が多いので、その言葉をタイトルと説明に入れる。
    us = c["market"] != "JP"   # 米国株と海外株（中国・台湾・韓国・欧州など）
    en = c.get("name_en") or ""
    alias = f"{en}・{code}" if us and en and en != name else code
    if nxt:
        head_date = nxt.get("approx") or jp_date(place(nxt)).split("（")[0]
        state = "時期のみ発表" if nxt.get("approx") else status_name(nxt)
        t = jst_time(nxt) if not nxt.get("approx") else ""
        if us:
            # 日付は日本時間（時刻が出ていなければいつもの発表時刻から出した日本の日付。place() を参照）
            tz = "・日本時間" if nxt.get("jst") else ""
            title = f"{name}（{code}）の決算発表日はいつ？次回は{head_date}（{state}{tz}）｜{market} 決算スケジュールと株価の反応"
            when = f"日本時間で{head_date} {t}" if t else f"現地の日付で{head_date}"
            desc = (f"{name}（{alias}）の次回の決算発表日は{when}（{state}）。"
                    f"{move}{market}・{c['category']}の決算スケジュールを、過去の発表日と株価の反応、同じ分野の会社の予定と一緒にまとめています。毎晩更新。")
        else:
            title = f"{name}（{code}）の決算発表日はいつ？次回は{head_date}（{state}）｜決算後の株価の反応｜{BRAND}"
            desc = (f"{name}（{code}）の次回の決算発表日は{head_date}{(' ' + t) if t else ''}（{state}）。"
                    f"{move}{c['category']}の{market}。過去の決算発表日と株価の反応、同じ分野の会社の予定もまとめています。毎晩更新。")
    else:
        title = f"{name}（{code}）の決算発表日はいつ？｜{market + ' 決算スケジュール' if us else BRAND}"
        desc = f"{name}（{alias}）の決算発表日。{c['category']}の{market}。"

    # 治験や承認の予定がある会社は「会社名 治験 いつ」で探す人が多いので、その言葉をタイトル・説明・見出しに入れる
    ahead = [x for x in plans if code in x["companies"] and x["state"] != "done"]
    words = ms.WORDS[ahead[0]["industry"] if ahead else "bio"]
    trials = bool(guide or (ahead and words["title"]))
    topic = f"{words['what']}の予定と決算発表日" if trials else "決算発表日"
    if trials:
        title = f"{name}（{code}）の{topic}はいつ？" + (f"次回決算は{head_date}（{state}）" if nxt else "") + f"｜{BRAND}"
        near = f"{name}（{alias}）の{words['what']}の予定は、{plan_text(ahead[:2])}。" if ahead else f"{name}（{alias}）の治験・承認の時期と薬の効果を解説しています。"
        desc = near + (f"次回の決算発表日は{head_date}（{state}）。" if nxt else "") + "過去の決算発表日と株価の反応もまとめています。毎晩更新。"

    # 開いてすぐ「いつ？」の答えが分かるように、見出しの下の1文で答える
    if nxt:
        day = nxt.get("approx") or jp_date(place(nxt)) + (f" {jst_time(nxt)}" if jst_time(nxt) else "")
        zone = "日本時間で" if us and nxt.get("jst") and not nxt.get("approx") else ""
        answer = f"{name}の次の決算発表日は、{zone}{day}の予定です（{state}）。{move}"
    else:
        answer = f"{name}の次の決算発表日は、まだ発表されていません。" + (f"前回は{jp_date(place(past[0]))}でした。" if past else "")

    # 次回の決算（紺のカード）。「あと何日」は見る日で変わるので docs/site.js が入れる
    if nxt:
        note = status_note(nxt, c["market"])
        if nxt.get("approx"):
            note = "会社が時期だけを発表しています。日付が決まると自動で置き換わります。"
        basis = f'<p class="small">推定の根拠：{esc(nxt["basis"])}</p>' if nxt.get("basis") else ""
        src_label = ("報道の記事を見る" if nxt["status"] == "estimated" and nxt.get("press") else
                     "Yahoo Finance で確認する" if nxt["status"] == "estimated" and nxt.get("via") == "yahoo" else
                     "IRページで確認する" if nxt["status"] == "estimated" else
                     "出典（会社の発表）")
        left = "" if nxt.get("approx") else f' <span data-days-to="{place(nxt)}"></span>'
        day_html, _, rest = when_text(nxt, c).partition("）")
        big = f"{day_html}）" if rest or day_html.endswith(tuple(DOW)) else day_html
        next_html = f"""
        <section class="co-next" data-pic="{c.get('industry', 'chip')}" aria-labelledby="next-h">
          <h2 id="next-h">次の決算発表{left}</h2>
          <p class="next-date">{big}</p>
          {f"<p>{rest.strip()}</p>" if rest.strip() else ""}
          <p><b>{"時期のみ" if nxt.get("approx") else status_name(nxt)}</b>{"・" + esc(nxt["label"]) if nxt.get("label") else ""}</p>
          <p class="small">{esc(note)}</p>
          {basis}
          <p><a href="{esc(nxt.get("source") or c["ir_url"])}" target="_blank" rel="noopener">{src_label}</a></p>
          {report_link(c, nxt)}
        </section>"""
    else:
        next_html = f"""
        <section class="co-next" data-pic="{c.get('industry', 'chip')}"><h2>次の決算発表</h2><p>日付はまだ分かっていません。</p>
          {report_link(c, nxt)}
        </section>"""

    # 過去の決算。値動きは左右に伸びる棒（右の赤=上げ、左の青=下げ）で並べる。棒の長さはこの会社の中での比べやすさで決める
    shown = past[:8]
    scale = max([0.1] + [abs(r["change"]) for r in recent if "change" in r])

    def past_row(e: dict) -> str:
        r = res.get(e["date"])
        if r and "change" in r:
            b, a, v = date.fromisoformat(r["base_date"]), date.fromisoformat(r["react_date"]), r["change"]
            way = "down" if v < 0 else "up"
            bar = f'<span class="react-bar" aria-hidden="true"><i class="{way}" style="width: {abs(v) / scale * 50:.0f}%"></i></span>'
            move_html = f'<b class="{way}">{pct(v).replace("-", "−")}</b><span class="muted small">{b.month}/{b.day}→{a.month}/{a.day}</span>'
        else:
            bar, move_html = "", '<span class="muted">—</span>'
        src = f'<a href="{esc(e["source"])}" target="_blank" rel="noopener">出典</a>' if e.get("source") else ""
        label = f'<span class="muted small">{esc(e["label"])}</span>' if e.get("label") else ""
        return (f'<tr><td class="pr-day">{jp_date(place(e))}{label}</td><td class="pr-eps">{eps_cell(r)}</td>'
                f'<td class="pr-bar">{bar}</td><td class="pr-move">{move_html}</td><td class="pr-src">{src}</td></tr>')

    summary_html = f'<p class="sec-lead">{esc(summary)}</p>' if summary else ""
    past_html = f"""
      <section class="panel" aria-labelledby="past-h">
        <div class="panel-head"><h2 id="past-h">過去の決算と株価の反応</h2></div>{summary_html}
        <table class="past-table"><thead><tr><th>発表日</th><th>1株利益と市場予想</th><th colspan="2">発表後の株価</th><th><span class="sr-only">出典</span></th></tr></thead>
        <tbody>{"".join(map(past_row, shown)) or '<tr><td colspan="5">まだ記録がありません</td></tr>'}</tbody></table>
        <p class="note"><a href="../learn/numbers.html#reaction">「好決算」「予想未達」と値動きの数え方</a>（株価と市場予想は Yahoo Finance）</p>
      </section>"""

    # よくある質問（検索結果に出やすい「いつ？」「何時？」「株価は？」の形。構造化データにも同じ内容を入れる）
    faq: list[tuple[str, str]] = []
    if ahead:
        faq.append((f"{name}の{words['what']}の予定はいつですか？", f"{plan_text(ahead[:4])}です。会社や{'当局' if words is ms.WORDS['bio'] else '国の機関'}の発表による予定で、変わることがあります。"))
    if guide:
        faq += [tuple(x) for x in guide["faq"][:2]]
    if nxt:
        nd = nxt.get("approx") or jp_date(place(nxt))
        faq.append((f"{name}の次の決算発表日はいつですか？",
                    f"{nd}の予定です（{'時期のみ発表' if nxt.get('approx') else status_name(nxt)}）。{'会社の発表ではまだ確かめられていません。' if nxt.get('press') else '会社の発表をまだ確かめられていないため、' + ('Yahoo Finance の決算予定日' if nxt.get('via') == 'yahoo' else '前年同期の発表日') + 'をもとにした目安です。' if nxt['status'] == 'estimated' else ''}"))
        tt = jst_time(nxt) if not nxt.get("approx") else ""
        if tt:
            faq.append((f"{name}の決算発表は何時ですか？",
                        f"日本時間の{tt}です。" + ("米国の取引時間の後の発表なので、日本では朝になります。" if c["market"] == "US" and tt[:2].rstrip(":").isdigit() and int(tt.split(":")[0]) < 9 else "")))
    if recent:
        faq.append((f"{name}の株価は決算のあとどう動きますか？", summary))
    if own_note:   # 会社ごとの解説（company_notes.json）
        faq += [tuple(x) for x in own_note["faq"]]
    note_html = notes.section(name, own_note, max((e["date"] for e in past), default=None), res.get(own_note["after"]) if own_note else None)
    faq_html = "".join(f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in faq)
    faq_block = f"""
      <section class="panel" aria-labelledby="faq-h">
        <div class="panel-head"><h2 id="faq-h">よくある質問</h2></div>
        <dl class="faq">{faq_html}</dl>
      </section>""" if faq else ""
    jsonld = [{
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "カレンダー", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": "銘柄一覧", "item": f"{SITE}c/"},
            {"@type": "ListItem", "position": 3, "name": f"{name}の決算発表日", "item": f"{SITE}c/{code}.html"},
        ]}]
    if faq:
        jsonld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})

    peer_rows = "".join(
        f'<li><a href="{esc(p["id"])}.html">{esc(p["name"])}</a>'
        f'<span class="muted small">{(" " + (e.get("approx") or jp_date(place(e)))) if e else " 未定"}</span></li>'
        for p, e in peers
    )
    body = f"""    <nav class="crumbs small"><a href="{home}">カレンダー</a> › <a href="{lst}">銘柄一覧</a> › {esc(name)}</nav>
    <h1>{esc(name)}（{esc(code)}）の{topic}はいつ？</h1>
    <p class="answer">{esc(answer)}</p>
    <p class="lead">{esc(c["name_en"])} ・ {market} ・ {esc(c["category"])}{"（業界をけん引する会社）" if c.get("role") == "leader" else ""}</p>
    {f'<div class="flat dn-top-of-page">{drug_news_html}</div>' if drug_news_html else ""}
    <div class="company-grid flat co">
      <div class="company-main">{matome_html}{nedan_html}{facts_html[0]}{note_html}{past_html}{habit.section(name, c["category"], recent, peer_results)}{facts_html[1]}{company_plans(c, plans, industry, guide, stage)}
{company_analysis(c, analysis, flash)}
{faq_block}
      </div>
      <aside class="company-side">{next_html}
        <p class="co-fav" data-fav="{esc(code)}" data-name="{esc(name)}" data-ind="{esc(c.get("industry", "chip"))}" hidden></p>{dividend_html}
        <section class="panel" aria-labelledby="about-h">
          <div class="panel-head"><h2 id="about-h">{esc(name)}について</h2></div>
          <div class="next-body"><p>{esc(c.get("about") or "")}</p></div>
        </section>
        <section class="panel" aria-labelledby="cat-h">
          <div class="panel-head"><h2 id="cat-h">{esc(c["category"])}</h2></div>
          <div class="next-body">
            <p>{esc(CAT_DESC.get(c["category"], ""))}</p>
            <p class="small"><a href="{home}#map">業界マップで流れを見る</a></p>
          </div>
        </section>
        <section class="panel" aria-labelledby="peer-h">
          <div class="panel-head"><h2 id="peer-h">同じ分野の会社の次回</h2></div>
          <ul class="peer-list">{peer_rows}</ul>
        </section>
        <section class="panel" aria-labelledby="link-h">
          <div class="panel-head"><h2 id="link-h">あわせて見る</h2></div>
          <div class="next-body">
            <p class="small"><a href="../{section_url("week.html", industry)}">今週の決算発表スケジュール</a></p>
            <p class="small"><a href="../kessan/">全業種の今週の決算</a></p>
            <p class="small"><a href="../{section_url("ranking.html", industry)}">決算後の株価の反応ランキング</a></p>
            <p class="small"><a href="{esc(c["ir_url"])}" target="_blank" rel="noopener">{esc(name)}のIRページ</a></p>
            <p class="small muted">このページの更新：{esc(generated)}（日本時間）</p>
          </div>
        </section>
      </aside>
    </div>"""
    return page_shell(title, desc, f"{SITE}c/{code}.html", body, jsonld=jsonld, image=image, industry=industry)


MS_STATE = {"plan": "b-ms", "check": "b-approx", "done": "b-done"}


def plan_rows(plans: list[dict], names: dict[str, str], depth: str = "") -> str:
    """決算以外の予定の一覧の中身。names は会社の id → 名前（書かない会社は渡さない）。"""
    out = []
    for x in plans:
        who = "・".join(f'<a href="{depth}c/{esc(i)}.html">{esc(names[i])}</a>' for i in x["companies"] if i in names)
        policy = x["kind"] == "policy"   # 国が決めることなので、会社を主語にしない
        result = f'<br><b>{esc(x["result"])}</b>' if x.get("result") else "<br><b>結果を確認中</b>" if x["state"] == "check" else ""
        local = f' <span class="muted small">{esc(ms.local(x))}</span>' if ms.local(x) else ""
        out.append(
            f'<li id="{esc(x["id"])}"><p class="ms-when">{esc(ms.when(x))}{local} <span class="badge {MS_STATE[x["state"]]}">{esc(x["kind_name"])}</span></p>'
            f'<p class="ms-title">{(who + "：") if who and not policy else ""}{esc(x["title"])}</p>'
            f'<p class="small">{esc(x["note"])}{f"関わる会社は{who}など。" if who and policy else ""}{result} <a href="{esc(x["source"])}" target="_blank" rel="noopener">出典（{esc(x["source_name"])}）</a></p></li>')
    return f'<ul class="ms-list">{"".join(out)}</ul>'


def plan_text(plans: list[dict]) -> str:
    """予定を1つの文にする。「2027年内に「…の承認」、…」"""
    return "、".join(f"{ms.when(x)}に「{x['title']}」" for x in plans)


NO_STAGE = "ほかの会社の薬づくりを手伝う会社のため、段階の表示はありません。"   # docs/app.js の NO_STAGE と同じ


ROAD_HELP = f'<details class="road-help"><summary>各段階の意味を見る</summary>{guide_art.road()}</details>'   # docs/app.js の stageBlock と同じ


def stage_block(st: dict, depth: str = "../") -> str:
    """中心の薬が今どの段階かの絵と説明（docs/app.js の stageBlock と同じ並び）。"""
    more = (f'<a href="{depth}{esc(st["page"])}">くわしい解説</a>' if st.get("page") else
            f'<a href="{esc(st["source"])}" target="_blank" rel="noopener">出典（{esc(st["source_name"])}）</a>')
    return (f'<div class="co-stage"><p class="co-drug"><b>{esc(st["drug"])}</b><span class="muted small">{esc(st["what"])}</span></p>{guide_art.strip(st["stage"])}{ROAD_HELP}'
            f'<p class="small"><b>次は：</b>{esc(st["next"])}</p><p class="small">{esc(st["note"])}{"ほかに発売中の薬があります。" if st.get("sold") else ""} {more}</p></div>')


def company_plans(c: dict, plans: list[dict], industry: str, guide: dict | None = None, stage: dict | None = None) -> str:
    """会社ページに載せる、その会社の申請・承認・治験の予定。guide があれば、くわしい解説への案内も出す。"""
    mine = [x for x in plans if c["id"] in x["companies"]]
    if not mine and not guide and not stage:
        return ""
    more = f'<p><a href="../drug/{esc(c["id"])}.html"><b>{esc(c["name"])}の{esc(guide["heading"])}</b></a></p>' if guide else ""
    ahead, done = [x for x in mine if x["state"] != "done"], [x for x in mine if x["state"] == "done"][::-1]
    body = (plan_rows(ahead, {}, "../") if ahead else "") + (f'<h3 class="ms-sub">最近の結果</h3>{plan_rows(done, {}, "../")}' if done else "")
    of = mine[0]["industry"] if mine else industry   # 予定の業種（also で載る会社は、会社の主な業種と違うことがある）
    return f"""
      <section class="panel" aria-labelledby="ms-h">
        <div class="panel-head"><h2 id="ms-h">{esc(c["name"])}{ms.WORDS[of]["ask"]}</h2><span class="muted small">決算以外の予定</span></div>
        <div class="next-body">{stage_block(stage) if stage else ""}{more}{body}
          <p class="small"><a href="../{section_url("pipeline.html", of)}">ほかの会社の予定も見る</a></p>
        </div>
      </section>"""


# 決算以外の予定のページの文章（業種ごと）。first は説明文の頭に出す予定の種類
PIPELINE_TEXT = {
    "realestate": {
        "first": "policy",
        "title": "住宅着工・公示地価・不動産の税制などの予定カレンダー",
        "desc": "住宅着工の統計、公示地価、2027年度の不動産の税制改正、米国の住宅着工、建設の展示会など、不動産株・建設株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "不動産・建設の税制・住宅の統計・買収などの予定",
        "lead": "次の公示地価の発表は2027年3月の見込みです。不動産・建設株は、決算のほかに住宅の統計や税金の変更、買収でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("住宅着工", "新しく建て始めた家の数です。住宅会社のほか、窓やトイレ、木材の会社の売上の先ぶれになります。"),
            ("公示地価", "国が毎年1月1日の土地の値段を調べ、3月に発表するものです。土地の取引の目安になります。"),
            ("受注残", "契約したけれど、まだ終わっていない工事の量です。ゼネコンの1〜2年先の売上が分かります。"),
            ("税制改正大綱", "与党が12月に決める、翌年度の税金の変更の方針です。国会で法律が成立してから実際に変わります。"),
            ("ゼネコン", "設計から工事までをまとめて請け負う、大きな建設会社のことです。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資や税金の助言ではありません。",
    },
    "bio": {
        "first": "review",
        "ask": True,
        "title": "新薬の治験結果・承認はいつ？承認申請・審査の期限（PDUFA）の予定カレンダー",
        "desc": "製薬会社とバイオ株の、承認申請・FDAの審査の期限（PDUFA）・承認・治験の結果・学会の予定を日本時間で一覧に。",
        "desc_end": "すべて会社や当局の発表へのリンクつき。",
        "h1": "新薬の治験結果・承認はいつ？申請・審査の予定",
        "lead": "決算以外で、製薬会社やバイオ株が動きやすい予定をまとめています。日付は日本時間です（{generated} 時点）。会社や当局が発表した日付・時期だけを載せ、発表のないものは載せていません。",
        "terms": [
            ("承認申請", "会社が国に「この薬を売りたい」と申し出ることです。申請が受け付けられると審査が始まります。"),
            ("審査の期限", "米国のFDAが、承認するかどうかを決める目標の日（PDUFA）です。期限より早く決まることも、延びることもあります。"),
            ("国の審議会", "日本で、専門家が承認してよいかを話し合う会議です。ここで了承されると、1か月ほどあとに正式に承認されるのが一般的です。日程は約2週間前に発表されます。"),
            ("治験の結果", "第3相は、申請の前の大きな治験です。よい結果なら申請に進みます。"),
        ],
        "note": "審査の期限は米国の日付が多く、日本では翌日になることがあります。予定は変わることがあるので、最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "space": {
        "first": "launch",
        "ask": True,
        "title": "ロケットの打ち上げ予定はいつ？H3・スターシップと防衛費・国会の予定カレンダー",
        "desc": "ロケットの打ち上げと、防衛費の予算案・国会・宇宙基本計画・米国の予算の予定を、関わる上場企業と一緒に日本時間で一覧に。",
        "desc_end": "出典の発表へのリンクつき。",
        "h1": "ロケットの打ち上げ予定はいつ？国会・予算の予定も",
        "lead": "宇宙株はロケットの打ち上げの成否で、防衛株は国の予算や国会での議論で、決算のほかにも大きく動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        # split: 別のまとまりにして出す予定（見出し, 種類）。month / rough は残りの予定の見出し
        "split": ("国会・予算・展示会の予定", ("policy", "meeting")),
        "month": "{}の打ち上げ",
        "rough": "時期だけ発表されている打ち上げ",
        "terms": [
            ("通常国会", "毎年1月に始まる国会です。会期は150日間で、4月からの1年間の予算を話し合います。防衛費も予算の一部です。"),
            ("安保3文書", "国の守り方と、5年間の防衛費を決める3つの計画です。2026年12月に改定されました。"),
            ("宇宙基本計画", "国が宇宙にどう取り組むかを決める計画です。毎年の「工程表」で、衛星やロケットの予定を見直します。"),
            ("つなぎ予算", "米国で正式な予算が決まるまで、前の年と同じくらいのお金で政府を動かすしくみです。新しい事業は始めにくくなります。"),
            ("国防権限法", "米国が毎年、国防の方針と使ってよい金額の上限を決める法律です。実際のお金は、別の予算の法律で決まります。"),
            ("予備期間", "天気や機体の都合で延びたときに、代わりに打ち上げられる期間です。打ち上げの延期はよくあります。"),
            ("基幹ロケット", "国が自前で衛星を打ち上げるためのロケットです。日本では大型のH3と、小型のイプシロンSがあります。"),
            ("SDA（宇宙領域把握）", "ほかの国の衛星や宇宙ごみの動きを見張ることです。防衛省が力を入れています。"),
            ("月着陸船", "荷物や探査車を月面に届ける無人の船です。NASAは民間の会社に輸送を頼んでいます。"),
        ],
        "note": "打ち上げは天気や点検で直前に延びることがよくあります。国会の日程も、話し合いしだいで変わります。「例年」と書いた時期は、発表ではなく、これまでの流れからの目安です。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "ent": {
        "first": "release",
        "ask": True,
        "split": ("催し・見本市と、裁判・会社の分割の予定", ("event", "deal")),
        "title": "新作ゲームの発売日・映画の公開日はいつ？予定カレンダー（任天堂・スクエニ・東宝・ディズニー）",
        "desc": "株価が動きやすい新作ゲームの発売日、映画の公開日、見本市や裁判の予定を、関わる上場企業と一緒に日本時間で一覧に。",
        "desc_end": "出典の発表へのリンクつき。",
        "h1": "新作ゲームの発売日・映画の公開日はいつ？関わる会社も",
        "lead": "ゲームや映画の会社は、新作の売れ行きや発売の延期でも株価が動きます。決算の数字に関わる大きな新作と、見本市、裁判などの予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("発売日と決算", "新作の売上は、発売した四半期の決算に入ります。発売が次の期にずれると、会社の見通しも変わることがあります。"),
            ("ブッキング", "ゲームの会社がその期間に売った金額の合計です。会計の売上より早く、売れ行きの勢いが分かります。"),
            ("興行収入", "映画館の入場料の合計です。映画会社の取り分は、そのうちの一部です。"),
            ("米国での公開", "題名に「米国で公開」とあるものは米国の日付です。日本の公開日は違うことがあります。"),
        ],
        "note": "発売日と公開日は延期されることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "energy": {
        "first": "ruling",
        "title": "原発の再稼働はいつ？電力の入札・OPECプラス会合の予定カレンダー",
        "desc": "原発の再稼働と審査、国の電力入札、米国の規制委員会、産油国の会合など、電力株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "原発の再稼働はいつ？電力の制度・産油国の会合の予定も",
        "lead": "電力・エネルギー株は、決算のほかに原発の再稼働や国の決定、原油の生産量を決める会合でも大きく動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("容量市場", "4年後に必要な発電能力を、前もって入札で確保する国のしくみです。値段が高いほど、発電所を持つ会社の収入が増えます。"),
            ("長期脱炭素電源オークション", "原発や蓄電池など、CO2を出さない電源への投資を促す入札です。落札すると、原則20年の固定収入が得られます。"),
            ("PJM", "米東部13州などの送電網を動かす、米国最大の組織です。データセンターが多く、電気が足りなくなるおそれが出ています。"),
            ("FERC", "米国で、州をまたぐ電気とガスの決まりを作る役所です。データセンターのつなぎ方の決まりも受け持ちます。"),
            ("OPECプラス", "サウジアラビアやロシアなどの産油国の集まりです。原油をどれだけ生産するかを話し合います。"),
        ],
        "note": "原発の再稼働や審査は、工事や点検、裁判で遅れることがよくあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "cyber": {
        "first": "policy",
        "title": "サイバー対処能力強化法・SCS評価制度・RSACなどの予定カレンダー",
        "desc": "能動的サイバー防御の法律、企業の対策を星で示すSCS評価制度、米国の新しい暗号の決まり、大きな展示会など、セキュリティ株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "サイバーセキュリティの法律・制度・催しの予定",
        "lead": "セキュリティ株は、決算のほかに国の新しい法律や制度、大きな事件、業界の催しでも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("能動的サイバー防御", "攻撃を受ける前に、国が通信の情報から兆しを見つけ、攻撃元のサーバーを止めるしくみです。2025年に成立した「サイバー対処能力強化法」で決まりました。"),
            ("基幹インフラ", "電気、水道、鉄道、金融など、止まると暮らしに響く事業です。攻撃を受けたときに国へ報告する義務があります。"),
            ("SCS評価制度", "会社のセキュリティ対策を星の数で示す、国の新しい制度です。取引先を選ぶときの目安に使われます。"),
            ("耐量子暗号", "将来の量子コンピュータでも破られにくい新しい暗号です。米国は国の安全に関わるシステムから切り替えを進めています。"),
            ("ランサムウェア", "データを読めなくして、元に戻す代わりにお金を要求するウイルスです。"),
        ],
        "note": "法律や制度の日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "quantum": {
        "first": "policy",
        "title": "中国のレアアース輸出規制・南鳥島の採鉱試験・量子の会議などの予定カレンダー",
        "desc": "中国のレアアース輸出規制の期限、南鳥島沖の採鉱試験、米軍の磁石の新しい決まり、量子コンピュータの会議や新しい機械の稼働など、関連株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "量子・レアアースの輸出規制・試験・催しの予定",
        "lead": "量子とレアアースの株は、決算のほかに国の政策や試験の結果でも大きく動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("レアアース", "強い磁石や蛍光材料に使う17種類の金属です。電気自動車のモーターや風力発電、ミサイルにも使われます。採る量も、使える形に分ける量も、中国が大半を占めます。"),
            ("重レアアース", "ジスプロシウムやテルビウムなど、磁石を熱に強くする種類です。採れる場所が限られ、特に中国への依存が大きくなっています。"),
            ("南鳥島のレアアース泥", "日本の東の端の島の沖、深さ約6,000mの海の底にある、レアアースを多く含む泥です。国が引き上げの試験をしています。"),
            ("量子ビット", "量子コンピュータの計算の単位です。数だけでなく、間違いの少なさも大事です。"),
            ("誤り訂正", "量子コンピュータの計算の間違いを、たくさんの量子ビットを使って直すしくみです。実用化のかぎとされています。"),
        ],
        "note": "政策や試験の日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "bank": {
        "first": "central",
        "title": "日銀の金融政策決定会合・FOMC・米雇用統計はいつ？予定カレンダー（日本時間）",
        "desc": "日銀の会合、米国のFOMC、雇用統計と消費者物価指数の発表日、地方銀行の統合の日程など、銀行株と保険株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "日銀の会合・FOMC・米国の統計はいつ？銀行の統合の予定も",
        "lead": "銀行や保険の株は、決算のほかに金利の動きで大きく変わります。金利を決める会合と、その手がかりになる統計、会社どうしの統合の予定をまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("政策金利", "日銀やFRBが決める、短い期間の金利の目安です。上がると、銀行が貸し出しで受け取る利息が増えます。"),
            ("金融政策決定会合", "日銀が年8回開き、政策金利などを決める会合です。2日目の昼ごろに結果が出て、15時半から総裁が会見します。"),
            ("FOMC", "米国の中央銀行FRBが、年8回開いて金利を決める会合です。結果は日本時間の未明に出ます。"),
            ("雇用統計", "米国で働く人の増え方と失業率をまとめた統計です。毎月、原則として第1金曜日に出ます。"),
            ("消費者物価指数（CPI）", "買い物の値段がどれだけ上がったかを示す統計です。強く出ると、利上げが続くとの見方につながります。"),
            ("利ざや", "お金を貸して受け取る利息と、預金などで払う利息の差です。銀行のもうけの柱です。"),
        ],
        "note": "会合や統計、統合の日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "retail": {
        "first": "policy",
        "title": "食品の消費税1%はいつから？小売売上高・百貨店売上などの予定カレンダー",
        "desc": "食料品の消費税が1%になる日、米国の小売売上高、小売の展示会、外食の買収など、小売株・外食株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "食品の消費税1%はいつから？売上の統計・買収の予定も",
        "lead": "食品の消費税が1%になるのは2027年4月1日からです。小売・外食株は、決算のほかに税金の変更や消費の統計、買収でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("食品の消費税1%", "2027年4月1日から2年間、食料品の消費税が8%から1%に下がります。店で食べる外食とお酒は10%のままです。"),
            ("既存店売上高", "開店から1年ほどたった店だけの売上です。新しい店の分を除くので、店の実力が分かります。"),
            ("月次", "売上を毎月発表することです。日本の小売・外食の会社の多くが、翌月の初めから20日ごろに出します。"),
            ("米国の小売売上高", "米国の店とネット通販、外食の売上をまとめた国の統計です。景気と金利の見方にも響きます。"),
            ("インバウンド", "日本に来た外国人の買い物や食事です。百貨店とドラッグストアで割合が大きくなります。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "food": {
        "first": "policy",
        "title": "たばこの増税・食品の消費税1%・小麦の値段はいつ変わる？食品と日用品の予定カレンダー",
        "desc": "たばこ税の引き上げ、食料品の消費税1%、国が決める輸入小麦の値段、消費者物価指数、食品の見本市など、食品株・日用品株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "たばこの増税・食品の消費税1%・小麦の値段はいつ変わる？",
        "lead": "2027年4月は、たばこ税の引き上げと食品の消費税の引き下げが重なります。食品・日用品株は、決算のほかに税金、原料の値段、物価の統計でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("たばこ税の引き上げ", "国のたばこ税が、2027年4月から3年続けて1本あたり0.5円ずつ上がります。1箱20本なら毎回10円です。"),
            ("食品の消費税1%", "2027年4月1日から2年間、食料品の消費税が8%から1%に下がります。お酒は10%のままです。"),
            ("輸入小麦の売り渡し価格", "国が海外から買った小麦を製粉会社に売る値段です。4月と10月に見直され、小麦粉やパン、めんの値段に響きます。"),
            ("消費者物価指数（CPI）", "買い物の値段がどれだけ上がったかを示す統計です。食品の値上げの進み具合が分かります。"),
            ("値上げと数量", "値上げをすると1個あたりの売上は増えますが、売れる数が減ることがあります。決算では両方を見ます。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "trade": {
        "first": "policy",
        "title": "スエズ運河の再開・米国の関税・海運の新しい決まりはいつ？予定カレンダー",
        "desc": "スエズ運河へ船が戻る時期、米国の追加関税の公聴会、船の温室効果ガスの国際会議、物流会社の買収など、商社株・海運株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "スエズ運河の再開・米国の関税・国際会議の予定",
        "lead": "商社と海運の株は、決算のほかに、船の通り道、関税、船の環境の決まり、買収でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("スエズ運河", "アジアと欧州を結ぶ近道です。通れないと船はアフリカを回るので、日数が延びて船が足りなくなり、運賃が上がります。"),
            ("ホルムズ海峡", "中東の原油とLNG（液化天然ガス）を積んだ船が通る、せまい海の道です。通れないと燃料の値段が上がります。"),
            ("コンテナ運賃指数", "コンテナ1本を運ぶ値段の平均です。上がると、日本の海運大手3社が出資するONEの利益が増えます。"),
            ("バルチック海運指数（BDI）", "鉄鉱石や石炭、穀物をそのまま積む船の運賃の目安です。世界の景気の先回りの数字ともいわれます。"),
            ("持分法", "出資した会社のもうけを、持ち株の割合だけ自分の利益に入れる計算です。商社と海運の利益に多く含まれます。"),
            ("IMO（国際海事機関）", "船の安全や環境の国際的な決まりをつくる国連の機関です。船の温室効果ガスに料金をかける仕組みを話し合っています。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "rail": {
        "first": "fare",
        "title": "運賃の値上げ・訪日客・ダイヤ改正はいつ？鉄道・航空株の予定カレンダー",
        "desc": "JR西日本の運賃の値上げ、国際線の燃油サーチャージ、訪日客の消費の統計、2027年3月のダイヤ改正、米国の鉄道の合併審査など、鉄道・航空・旅行株に関わる予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "運賃の値上げ・訪日客の統計・ダイヤ改正はいつ？",
        "lead": "鉄道・航空・旅行の株は、決算のほかに運賃の改定や燃料の値段、訪日客の数でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("運賃改定", "鉄道の運賃の上限を変えるには、国の認可がいります。申請から実施まで1年ほどかかることが多く、利益への影響を前もって考えやすい値上げです。"),
            ("燃油サーチャージ", "燃料の値上がり分を、航空券の代金とは別に受け取るお金です。国際線は、ふつう2か月ごとに見直します。"),
            ("インバウンド", "日本に来る外国人の旅行です。ホテル、新幹線、空港の売店の売上に響きます。"),
            ("ダイヤ改正", "列車の時刻や本数の見直しです。JR各社は毎年3月にそろって行います。"),
            ("RevPAR", "客室1室あたりの売上です。部屋の値段と、埋まった割合をかけて出します。ホテル株の決算でいちばん見られる数字です。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "steel": {
        "first": "policy",
        "title": "鉄鋼の関税・値上げ・不当廉売の調査はいつ？鉄鋼株の予定カレンダー",
        "desc": "EUの鉄鋼の輸入の枠と炭素の国境調整、日本の安い輸入鋼材への調査、日本製鉄や神戸製鋼の値上げ、粗鋼の生産量の発表など、鉄鋼株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "鉄鋼の関税・値上げ・生産量の発表の予定",
        "lead": "鉄鋼と金属の株は、決算のほかに関税、鋼材の値上げ、世界の生産量でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("粗鋼（そこう）", "形を整える前の、できたばかりの鋼です。その量は、鉄鋼業の忙しさをはかる基本の数字です。"),
            ("高炉と電炉", "高炉は鉄鉱石と石炭から、電炉は鉄スクラップを電気で溶かして鋼をつくります。電炉のほうが二酸化炭素が少なくなります。"),
            ("マージン（スプレッド）", "鋼材の値段から、鉄鉱石や石炭など原料の値段を引いた差です。鉄鋼会社の利益は、この差でほぼ決まります。"),
            ("アンチダンピング関税", "自国より安すぎる値段で輸出された品物に、上乗せする関税です。不当廉売関税ともいい、国内の会社を守るために使います。"),
            ("CBAM（炭素国境調整）", "二酸化炭素を多く出してつくった鉄やアルミなどをEUに入れるとき、その分のお金を払う仕組みです。"),
            ("在庫評価差", "原料や製品の値段が動いたとき、持っている在庫の値打ちが変わって出る利益や損です。日本製鉄やJFEは、これを除いた「実力」の利益も出します。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "medical": {
        "first": "policy",
        "title": "介護報酬改定・米国の医療保険・買収はいつ？医療機器・医療サービス株の予定カレンダー",
        "desc": "2027年6月の介護報酬の改定、米国の高齢者向け医療保険（メディケア）の支払いの発表、血糖の測定器の保険の対象、ボストン・サイエンティフィックの買収など、医療機器株・介護株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "介護報酬の改定・米国の医療保険・買収の予定",
        "lead": "2027年6月に、介護報酬がプラス3.71％（2年度の平均）で改定される予定です。医療機器や介護の株は、決算のほかに国が決める値段や、大きな買収でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("介護報酬", "介護のサービスの値段です。国が3年に1度見直します。上がると、老人ホームや訪問介護の会社の売上が増えます。"),
            ("診療報酬", "病院や薬局で受ける医療の値段です。国が2年に1度見直します。次は2028年度の予定です。"),
            ("メディケア・アドバンテージ", "米国の65歳以上の人向けの公的な保険を、民間の保険会社が引き受ける仕組みです。国が払う単価が、ユナイテッドヘルスやヒューマナの利益を左右します。"),
            ("医療費率", "保険会社が受け取った保険料のうち、医療費の支払いに使った割合です。低いほど、保険会社の利益が増えます。"),
            ("CGM（持続血糖測定）", "体に小さなセンサーを貼って、血糖を一日中測る機械です。アボットとデクスコムが2大メーカーです。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資や医療の助言ではありません。",
    },
    "software": {
        "first": "event",
        "title": "CES・アップルWWDC・マイクロソフトBuild・IT企業の買収はいつ？IT株の予定カレンダー",
        "desc": "CES 2027、MWC、Microsoft Build、アップルのWWDCなどの発表会、アップルの裁判、EUのAIの規制、PTCやカカクコムなどの買収の期限を日本時間で一覧に。IT株・ソフトウェア株が動きやすい予定です。",
        "desc_end": "出典へのリンクつき。",
        "h1": "CES・WWDC・Buildの発表会と、IT企業の買収の予定",
        "lead": "IT・ソフトウェアの株は、決算のほかに、新製品の発表会、AIの規制、裁判、買収でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("SaaS（サース）", "ソフトを買い切るのではなく、ネット上で使って毎月の利用料を払う形です。契約が続くかぎり売上が積み上がります。"),
            ("AIエージェント", "人の代わりに、調べものや入力などの仕事を最後まで進めるAIです。ソフトの会社の新しい売り物であり、強い競争相手でもあります。"),
            ("ARR（年間の経常収益）", "いまの契約が1年続いたときの売上です。ソフトの会社の伸びを見る、いちばん大事な数字です。"),
            ("受注残", "契約が済んでいて、まだ売上になっていない金額です。多いほど、先の売上が見通しやすくなります。"),
            ("SIer（エスアイヤー）", "会社や役所のシステムを、設計から運用まで引き受ける会社です。日本のIT企業に多い形です。"),
            ("TOB（株式の公開買い付け）", "値段と期限を決めて、株主から株を買い集めることです。成立して完全子会社になると、上場廃止になります。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "chem": {
        "first": "plan",
        "title": "エチレン設備の停止・大型の買収はいつ？素材・化学株の予定カレンダー",
        "desc": "三井化学によるJSRの買収、千葉と水島のエチレン設備の集約、アクゾノーベルとアクサルタの合併、貿易統計（ナフサの輸入）、素材の展示会など、素材・化学株に関わる予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "化学業界の再編・設備の停止・統計の予定",
        "lead": "素材・化学の株は、決算のほかに、原料のナフサの値段、設備の集約、大きな買収でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("ナフサ", "原油からつくる、プラスチックや合成ゴムの大もとの原料です。日本は多くを中東からの輸入に頼っています。"),
            ("エチレン設備", "ナフサを熱で分解して、化学品のもとになるエチレンをつくる大きな設備です。国内では使われる割合が低く、数を減らす計画が進んでいます。"),
            ("在庫評価益", "安いときに仕入れた原料の在庫が、値上がりで利益に見えるものです。値段が下がると、反対に損になります。"),
            ("スプレッド", "製品の値段と原料の値段の差です。石油化学の会社の利益を左右します。"),
            ("機能化学品", "半導体の材料や特殊なフィルムなど、量は少なくても値段の高い化学品です。景気の波を受けにくいとされます。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "water": {
        "first": "policy",
        "title": "下水道法の改正・水道会社の合併はいつ？水インフラ株の予定カレンダー",
        "desc": "2027年1月の改正下水道法の施行、下水管の工事の補助の条件の変更、米国の水道会社の大型合併、水の国際会議など、水インフラ株に関わる予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "上下水道の法律・合併・国際会議の予定",
        "lead": "水インフラの株は、決算のほかに、上下水道の法律と国の予算、水道会社の合併でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("超純水", "不純物をほとんど取り除いた水です。半導体の工場で、ウエハーを洗うために大量に使います。"),
            ("ウォーターPPP", "自治体が、上下水道の運営や管理を、長い期間まとめて民間の会社に任せる方式です。原則10年で、管の更新まで含むものもあります。"),
            ("管路（かんろ）", "水道管や下水管と、そのつなぎ目やマンホールをまとめた呼び方です。"),
            ("PFAS（ピーファス）", "水や油をはじく有機フッ素化合物の総称です。自然に分解されにくく、水道水に含まれる量の規制が各国で始まっています。"),
            ("海水淡水化", "海水から塩分を除いて真水にすることです。細かい膜に強い圧力で水を通す方法が主流で、ポンプと膜の会社の仕事になります。"),
            ("規制料金", "国や州が認めた水道料金です。米国や英国の水道会社は、設備への投資に見合う料金を認めてもらって利益を伸ばします。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "machine": {
        "first": "stats",
        "title": "機械受注統計・工作機械の受注・米国の関税はいつ？機械株の予定カレンダー",
        "desc": "内閣府の機械受注統計、工作機械の受注の発表、米国の関税の公聴会、アシックスの分社化、ジャパンモビリティショーなど、機械株・自動車株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "機械受注の統計・関税・見本市の予定",
        "lead": "機械と自動車の株は、決算のほかに、工場の設備の注文の統計、米国の関税、大きな見本市でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("機械受注統計", "国内の機械メーカーが受けた注文の合計です。内閣府が毎月発表します。船と電力を除いた民間の注文が、半年ほど先の設備の投資の目安とされます。"),
            ("工作機械の受注", "金属を削って部品をつくる機械の注文です。日本工作機械工業会が毎月発表し、世界の工場の景気を早くつかむ数字として見られます。"),
            ("設備投資", "企業が工場や機械にお金を使うことです。増える時期は、機械の会社の受注が先に伸び、売上は数か月から1年ほど遅れて増えます。"),
            ("受注残", "注文を受けたが、まだ納めていない分です。多いほど、これからの売上が見込みやすくなります。"),
            ("想定為替レート", "会社が予想をつくるときに置いた、1ドルや1ユーロの円の値段です。実際がそれより円安だと、輸出の多い会社の利益は増えます。"),
            ("通商法301条", "米国が、公正でないと見る国の輸入品に関税をかけられる法律です。2027年1月に、工業製品の作りすぎを理由にした案の公聴会があります。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "service": {
        "first": "stats",
        "title": "米国の雇用統計・共通テスト・育成就労はいつ？サービス・教育株の予定カレンダー",
        "desc": "米国の雇用統計、有効求人倍率、大学入学共通テスト、技能実習に代わる育成就労の開始、M&Aの新しい資格試験など、人材・学習塾・サービス株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "雇用の統計・新しい法律・入試の予定",
        "lead": "人材や学習塾、サービスの株は、決算のほかに、雇用の統計、法律の変更、入試の時期でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("有効求人倍率", "仕事を探す人1人に、いくつ求人があるかの数字です。1倍を超えると、人手が足りない状態です。"),
            ("米国の雇用統計", "米国で働く人の増え方と失業率です。毎月はじめに発表され、世界の株と円の値段が大きく動くことがあります。"),
            ("育成就労", "技能実習に代わり、2027年4月に始まる制度です。外国人が働きながら技能を身につけ、条件を満たせば働く会社を変えられます。"),
            ("日本版DBS", "子どもと関わる仕事に就く人の、性犯罪歴を確かめる仕組みです。2026年12月25日に始まりました。学習塾は、国の認定を受けた会社が行います。"),
            ("M&A仲介", "会社を売りたい人と買いたい人の間に入る仕事です。まとまったときの手数料が売上になるので、件数と大きさで業績が動きます。"),
            ("稼働率", "会社に所属する技術者のうち、実際に客先で働いている人の割合です。技術者を送る会社の利益は、この数字で大きく変わります。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "telecom": {
        "first": "event",
        "title": "MWC・米国の電波オークション・6Gの電波はいつ？通信株・放送株の予定カレンダー",
        "desc": "世界最大の携帯の見本市MWC、米国のCバンドの電波オークション、ネクスターとテグナの裁判、アマゾンのグローバルスター買収、携帯の電波の再免許など、通信株・放送株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "電波のオークション・見本市・買収の予定",
        "lead": "通信と放送の株は、決算のほかに、国が電波を割り当てる日、大きな見本市、会社どうしの買収でも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("電波オークション", "携帯などに使う電波の権利を、国が競りで売る仕組みです。米国では大手が何兆円も払うことがあり、借金の増え方に注目が集まります。"),
            ("Cバンド", "携帯の5Gによく使われる、およそ4ギガヘルツ前後の電波です。遠くまで届く力と、速さのバランスがよいとされます。"),
            ("ポストペイド", "使ったあとに毎月払う契約です。途中でやめる人が少ないので、米国の携帯会社の決算でいちばん見られる数字です。"),
            ("ARPU", "契約1件あたりの、1か月の売上です。値上げや大きなプランへの変更で上がります。"),
            ("解約率", "1か月のうちに契約をやめた人の割合です。低いほど、毎月の収入が安定します。"),
            ("AFFO", "鉄塔やデータセンターを貸す会社が、配当の元になるお金を見るための数字です。純利益の代わりによく使われます。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
    "auto": {
        "first": "event",
        "title": "東京オートサロン・上海モーターショー・自動車税の改正はいつ？自動車株の予定カレンダー",
        "desc": "東京オートサロン、モーターサイクルショー、北京と上海のモーターショー、国内の新車の販売台数、日産の新しい事業計画、自動車税の改正など、自動車株・バイク株が動きやすい予定を日本時間で一覧に。",
        "desc_end": "出典へのリンクつき。",
        "h1": "自動車ショー・販売の統計・規制の予定",
        "lead": "自動車とバイクの株は、決算のほかに、毎月の販売の台数、自動車ショー、税金と環境の決まりでも動きます。その予定を、関わる上場企業と一緒にまとめました。日付は日本時間です（{generated} 時点）。",
        "terms": [
            ("新車販売台数", "1か月に売れた新車の数です。日本では、軽自動車とそれ以外が別の団体から月のはじめに発表されます。"),
            ("想定為替レート", "会社が予想をつくるときに置いた、1ドルの円の値段です。実際がそれより円安だと、輸出の多い会社の利益は増えます。"),
            ("販売奨励金", "車を売りやすくするために、メーカーが販売店に出すお金です。増えると、1台あたりの利益が減ります。"),
            ("ハイブリッド車", "エンジンとモーターの両方で走る車です。電気自動車の伸びが鈍った国で売れ、日本のメーカーの利益を支えています。"),
            ("サプライヤー", "自動車メーカーに部品を納める会社です。メーカーが生産を減らすと、部品の会社の売上も減ります。"),
            ("アフターマーケット", "車を売ったあとの、修理や交換の部品、用品の市場です。新車が売れない時期も、比較的安定しています。"),
        ],
        "note": "日程は変わることがあります。最終確認は出典でお願いします。投資の助言ではありません。",
    },
}


def pipeline_page(data: dict, plans: list[dict], today: date, generated: str, industry: str, image: str | None = None) -> str:
    """決算以外の予定の一覧（docs/bio-pipeline.html、docs/space-pipeline.html）。"""
    nav = INDUSTRY_NAV[industry]
    names = {c["id"]: c["name"] for c in data["companies"]}
    ahead = [x for x in plans if x["state"] != "done"]
    done = sorted((x for x in plans if x["state"] == "done"), key=lambda x: x["end"], reverse=True)
    t = PIPELINE_TEXT[industry]
    split_name, split_kinds = t.get("split", ("", ()))
    apart = [x for x in ahead if x["kind"] in split_kinds]
    month, rough_name = t.get("month", "{}"), t.get("rough", "時期だけ発表されている予定")
    groups: dict[str, list[dict]] = {}
    for x in (x for x in ahead if x not in apart):   # 日付があるものは月ごと、時期だけのものは別にまとめる
        d = max(date.fromisoformat(x["start"]), today)
        groups.setdefault(month.format(f"{d.year}年{d.month}月") if x.get("day") else rough_name, []).append(x)
    if rough := groups.pop(rough_name, []):
        groups[rough_name] = rough
    if apart:
        groups[split_name] = apart

    def section(n: int, title: str, xs: list[dict]) -> str:
        return f"""
      <section class="panel" aria-labelledby="pl-{n}">
        <div class="panel-head"><h2 id="pl-{n}">{esc(title)}</h2><span class="muted small">{len(xs)}件</span></div>
        <div class="next-body">{plan_rows(xs, names)}</div>
      </section>"""

    secs = "".join(section(n, t, xs) for n, (t, xs) in enumerate(groups.items()))
    if done:
        secs += section(99, "最近の結果", done)
    toc = "".join(f'<li><a href="#pl-{n}">{esc(t)}</a><span class="muted small">{len(xs)}件</span></li>' for n, (t, xs) in enumerate(groups.items()))
    first = [x for x in ahead if x.get("day") and x["kind"] == t["first"] and x["companies"]][:3]
    lead = "、".join(f"{names.get(x['companies'][0], '')}の{x.get('short') or x['title']}（{md(date.fromisoformat(x['day']))}）" for x in first)
    title = f"{t['title']}｜{nav['brand']}株｜{BRAND}"
    desc = f"{t['desc']}{lead + 'など。' if lead else ''}{t['desc_end']}"
    road = (f"""
    <section class="panel road-panel" id="road"><details class="more wide"><summary>薬が発売されるまでの流れを図で見る</summary><div class="next-body">{guide_art.road()}</div></details></section>"""
            if industry == "bio" else "")
    dated = sorted((x for x in ahead if x.get("day") and x["until"] >= today.isoformat()), key=lambda x: x["day"])
    # 見出しで「打ち上げはいつ？」のように聞いている業種（ask）は、その種類の予定で答える
    main = [x for x in dated if x["kind"] == t["first"]] if t.get("ask") else []
    soon, what = (main, main[0]["kind_name"]) if main else (dated, "予定")
    answer = f'\n    <p class="answer">次の{what}は、{esc(ms.when(soon[0]))}の「{esc(soon[0]["title"].replace("「", "『").replace("」", "』"))}」です。</p>' if soon else ""
    jump = f'<p class="small"><a href="#pl-{len(groups) - 1}">{esc(split_name)}へ進む（{len(apart)}件）</a></p>' if apart else ""
    terms = "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in t["terms"])
    body = f"""    <nav class="crumbs small"><a href="./{nav["home"]}">カレンダー</a> › {nav["pipeline"]}</nav>
    <h1>{t["h1"]}</h1>{answer}
    <p class="lead">{t["lead"].format(generated=esc(generated))}</p>{jump}{road}
    <div class="company-grid">
      <div class="company-main">{secs}
      </div>
      <aside class="company-side">
        <section class="panel"><div class="panel-head"><h2>目次</h2></div><ul class="peer-list">{toc}</ul></section>
        <section class="panel"><div class="panel-head"><h2>言葉の説明</h2></div><div class="next-body"><dl class="faq">{terms}</dl></div></section>
        <section class="panel"><p class="note">{t["note"]}</p></section>
      </aside>
    </div>"""
    return page_shell(title, desc, SITE + section_url("pipeline.html", industry), body, depth="", image=image, industry=industry)


def analysis_date(item: dict) -> str:
    return jp_date(date.fromisoformat(item["date"])) if item.get("date") else "日付未定"


def analysis_body(item: dict, depth: str) -> str:
    """解説1件の中身。docs/app.js の openAnalysis と同じ並びにする。"""
    def box(title: str, g: dict) -> str:
        return (f'<div class="an-box {esc(g["grade"])}"><span class="an-cap">{title}</span>'
                f'<b>{esc(g["label"])}</b><p>{esc(g["text"])}</p></div>')

    def name(n: dict) -> str:
        return f'<a href="{depth}c/{esc(n["id"])}.html">{esc(n["name"])}</a>' if n.get("id") else esc(n["name"])

    boxes = (f'<div class="an-boxes">{box("決算の中身", item["verdict"])}{box("株価の反応", item["reaction"])}</div>'
             if item.get("verdict") else "")
    result = f'<h4>結果のくわしい数字</h4><p>{esc(item["result"])}</p>' if item.get("result") else ""
    watch = "".join(f"<li>{esc(w)}</li>" for w in item["watch"])
    impact = "".join(f'<dt>{"・".join(name(n) for n in x["names"])}</dt><dd>{esc(x["reason"])}</dd>' for x in item["impact"])
    points = f'<h4>{"見られていた点" if item["done"] else "注目する点"}</h4><ul>{watch}</ul>'
    return (f'<div class="analysis">{boxes}{"" if boxes else points}<div data-fold="{"くわしい数字と、関係の深い会社" if boxes else "関係の深い会社"}">{result}{points if boxes else ""}'
            f'<h4>関係の深い会社</h4><dl class="an-impact">{impact}</dl></div></div>')


def company_analysis(c: dict, analysis: dict | None, flash: dict | None = None) -> str:
    """会社ページに載せる、いちばん新しい決算の解説。"""
    items = [i for i in (analysis or {}).get("items", []) if i["done"] and i["kind"] == "earnings" and c["id"] in i["companies"]]
    if not items:
        return ""
    item = max(items, key=lambda i: i["date"])
    link = f'<a href="../flash/{esc(flash["company"])}-{esc(flash["date"])}.html">グラフで見る決算速報</a> ・ ' if flash else ""
    return f"""
      <section class="panel" aria-labelledby="an-h">
        <div class="panel-head"><h2 id="an-h">前回の決算の解説</h2><span class="muted small">{esc(item["name"])}</span></div>
        <div class="next-body">{analysis_body(item, "../")}
          <p class="small">{link}<a href="../{item.get("page", "analysis.html")}#{esc(item["id"])}">ほかの決算の解説と出典</a></p>
        </div>
      </section>"""


def flash_list(flashes: list[dict], names: dict[str, str]) -> str:
    """決算の解説ページのいちばん上に置く、決算速報の一覧（新しい順に8件）。"""
    if not flashes:
        return ""
    lis = "".join(
        f'<li><a href="flash/{esc(f["company"])}-{esc(f["date"])}.html">{esc(names[f["company"]])}：{esc("、".join(h.rstrip("、。") for h in f["headline"]))}</a>'
        f'<span class="muted small">{jp_date(date.fromisoformat(f["published"]))}</span></li>' for f in flashes[:8])
    return f"""
        <section class="panel" aria-labelledby="flash-h"><div class="panel-head"><h2 id="flash-h">決算速報</h2><span class="muted small">発表の翌朝に、市場予想との比較をグラフで</span></div><ul class="peer-list">{lis}</ul></section>"""


def all_analysis(analysis: dict | None, more: dict | None) -> dict:
    """全部の業種の解説を1つにまとめる。page はその解説が載っているページ。"""
    items = [{**i, "page": section_url("analysis.html", k)} for k, a in {"chip": analysis or {}, **(more or {})}.items() for i in a.get("items", [])]
    return {"items": items}


# 決算の解説ページの文章。{names} は新しい順に4社
ANALYSIS_TEXT = {
    "chip": {
        "lead": "日本株に影響が大きい決算の中身と株価の反応をまとめています。{updated}時点の情報で、毎週月曜に更新します。このページの日付は、日本株が反応する日です（米国の引け後や、アジア・欧州の午後の発表は日本の翌営業日になるため、カレンダーと1日ほどずれることがあります）。",
        "desc": "{names}など、AI半導体・データセンター関連の決算の中身と株価の反応、関係の深い会社を1件ずつ解説。毎週月曜更新（{updated}時点）。",
    },
    "other": {
        "lead": "{brand}の会社の決算の中身と、株価の反応、関係の深い会社をまとめています。{updated}時点の情報で、大きな決算があるたびに更新します。このページの日付は、日本株が反応する日です（米国の引け後や、アジア・欧州の午後の発表は日本の翌営業日になるため、カレンダーと1日ほどずれることがあります）。",
        "desc": "{names}など、{brand}の決算の中身と株価の反応、関係の深い会社を1件ずつ解説（{updated}時点）。これからの決算の見どころもまとめています。",
    },
}


def analysis_page(analysis: dict, flashes: list[dict] = (), company_names: dict[str, str] | None = None,
                  industry: str = "chip", shared: list[dict] = (), ahead_events: list[tuple[dict, dict]] = ()) -> str:
    """決算の解説の一覧（analysis.html、car-analysis.html など）。終わった決算は新しい順、これからの決算は近い順。
    shared はほかの業種のページに載せた解説のうち、この業種にも入っている会社の分（リンクだけ並べる）。"""
    nav = INDUSTRY_NAV[industry]
    done = sorted((i for i in analysis["items"] if i["done"]), key=lambda i: i["date"], reverse=True)
    ahead = sorted((i for i in analysis["items"] if not i["done"]), key=lambda i: i["date"] or "9999")
    updated = jp_date(date.fromisoformat(analysis["updated"])).split("（")[0]

    def card(i: dict) -> str:
        return f"""
      <section class="panel an-card" id="{esc(i["id"])}">
        <div class="panel-head"><h3>{esc(i["name"])}</h3><span class="muted small">{analysis_date(i)}</span></div>
        <div class="next-body"><p class="muted small">{esc(i["when"])}</p>{analysis_body(i, "")}</div>
      </section>"""

    def toc(items: list[dict]) -> str:
        return "".join(f'<li><a href="{esc(i.get("page", ""))}#{esc(i["id"])}">{esc(i["name"])}</a><span class="muted small">{analysis_date(i)}</span></li>' for i in items)

    sources = "・".join(f'<a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["name"])}</a>' for s in analysis["sources"])
    names = "、".join(re.split("（", i["name"])[0] for i in done[:4])
    text = {k: v.format(names=names, updated=updated, brand=nav["brand"]) for k, v in ANALYSIS_TEXT["chip" if industry == "chip" else "other"].items()}
    label = f"{nav['name']}の"
    title = f"{label}決算の解説｜{names}の決算の中身・株価の反応・日本株への影響｜{BRAND}"
    shared_html = f"""
        <section class="panel"><div class="panel-head"><h2>ほかの業種のページにある解説</h2></div><ul class="peer-list an-toc">{toc(sorted(shared, key=lambda i: i["date"], reverse=True))}</ul></section>""" if shared else ""
    rows = "".join(f'<li><a href="c/{esc(c["id"])}.html">{esc(c["name"])}</a><span class="small">{esc(e.get("approx") or jp_date(place(e)))} {badge(e)}</span></li>' for c, e in ahead_events)
    cal = f"""
        <section class="panel"><div class="panel-head"><h2>次の決算発表</h2><span class="muted small">日付は日本時間</span></div><ul class="peer-list">{rows}</ul></section>""" if rows else ""
    body = f"""    <nav class="crumbs small"><a href="./{nav["home"]}">カレンダー</a> › 決算の解説</nav>
    <h1>{label}決算の解説</h1>
    <p class="lead">{text["lead"]}</p>
    <div class="company-grid flat an-page">
      <div class="company-main">{flash_list(flashes, company_names or {})}
        <h2 id="done">終わった決算</h2>{"".join(card(i) for i in done)}
        <h2 id="ahead">これからの決算の見どころ</h2>{"".join(card(i) for i in ahead)}
        <section class="panel"><p class="note">日本株への影響は、取引のつながりや同じ需要を見ているかから「動きやすい」銘柄を挙げたもので、必ずそう動くという意味ではありません。その日は相場全体も動くので、決算だけが値動きの理由とは限りません。投資の助言ではありません。</p>
        <details class="note"><summary>出典（{len(analysis["sources"])}件）</summary><p>{sources}</p></details></section>
      </div>
      <aside class="company-side">
        <section class="panel an-own"><div class="panel-head"><h2>終わった決算</h2></div><ul class="peer-list an-toc">{toc(done)}</ul></section>
        <section class="panel an-own"><div class="panel-head"><h2>これからの決算</h2></div><ul class="peer-list an-toc">{toc(ahead)}</ul></section>{shared_html}{cal}
      </aside>
    </div>"""
    return page_shell(title, text["desc"], SITE + section_url("analysis.html", industry), body, depth="", industry=industry)


MARKET_SHORT = {"JP": "日本", "US": "米国", "INTL": "海外"}


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def md(d: date) -> str:
    return f"{d.month}月{d.day}日"


def week_page(data: dict, results: dict, today: date, generated: str, image: str | None = None, industry: str = "chip",
              plans: list[dict] = ()) -> str:
    """今週・来週の決算発表と、先週の決算が市場予想を上回ったかをまとめたページ（docs/week.html）。"""
    nav = INDUSTRY_NAV[industry]
    comp = {c["id"]: c for c in data["companies"]}
    ws = week_start(today)
    weeks = [("先週", ws - timedelta(days=7)), ("今週", ws), ("来週", ws + timedelta(days=7))]

    def prev_reaction(cid: str, before: date) -> dict | None:
        rs = [r for k, r in results.items() if r["company"] == cid and date.fromisoformat(r["date"]) < before]
        return max(rs, key=lambda r: r["date"]) if rs else None

    def avg_move(cid: str) -> str:
        rs = [r for r in results.values() if r["company"] == cid and "change" in r]
        return f"平均±{sum(abs(r['change']) for r in rs) / len(rs) * 100:.1f}%" if len(rs) >= 2 else ""

    sections, counts = [], {}
    for label, start in weeks:
        end = start + timedelta(days=6)
        evs = [e for e in data["events"] if start <= place(e) <= end and e["company"] in comp and not (e.get("approx") and e["status"] != "done")]
        evs.sort(key=lambda e: (place(e), (e.get("jst") or "")[11:16] or "99", e["company"]))
        counts[label] = len(evs)
        days = []
        for i in range(7):
            d = start + timedelta(days=i)
            todays = [e for e in evs if place(e) == d]
            if not todays:
                continue
            items = []
            for e in todays:
                c = comp[e["company"]]
                r = results.get(f"{e['company']}|{e['date']}") if e["status"] == "done" else None
                t = jst_time(e)
                extra = ""
                if r:
                    extra = result_badge(r)
                else:
                    pr = prev_reaction(e["company"], d)
                    am = avg_move(e["company"])
                    bits = [f"前回は{VERDICT[pr['eps']][0]}" if pr and pr.get("eps") else "", am]
                    extra = badge(e) + (f' <span class="muted small">{esc("・".join(b for b in bits if b))}</span>' if any(bits) else "")
                items.append(
                    f'<li><a href="c/{esc(c["id"])}.html">{esc(c["name"])}</a>'
                    f'<span class="muted small">（{MARKET_SHORT.get(c["market"], "")}・{esc(c["category"])}{("・" + t) if t else ""}）</span>'
                    f'<span class="wk-extra">{extra}</span></li>')
            days.append(f'<h3 class="wk-day">{jp_date(d)}</h3><ul class="peer-list wk-list">{"".join(items)}</ul>')
        body = "".join(days) or '<p class="next-body muted">この週の決算発表の予定はありません。</p>'
        this = [x for x in plans if x.get("day") and x["day"] <= end.isoformat() and x["until"] >= start.isoformat()]
        if this:
            body += f'<h3 class="wk-day">{ms.WORDS[industry]["list"]}</h3>{plan_rows(this, {k: c["name"] for k, c in comp.items()})}'
        note = "「好決算」は1株利益が市場予想を上回った決算、「予想未達」は下回った決算です。予想のデータがないものは「発表済み」とだけ表示します。" if label == "先週" else "「前回」は前回の1株利益が市場予想を上回ったかどうか、「平均」は過去の決算での値動きの大きさです。"
        sections.append(f"""
      <section class="panel" aria-labelledby="wk-{start.isoformat()}">
        <div class="panel-head"><h2 id="wk-{start.isoformat()}">{label}の決算（{md(start)}〜{md(end)}）</h2><span class="muted small">{len(evs)}社</span></div>
        <div class="wk-body">{body}</div>
        <p class="note">{note}</p>
      </section>""")
    this_end = ws + timedelta(days=6)
    names = [comp[e["company"]]["name"] for e in data["events"]
             if ws <= place(e) <= this_end and e["company"] in comp and not (e.get("approx") and e["status"] != "done")][:6]
    span = f"{ws.month}/{ws.day}〜{this_end.month}/{this_end.day}"
    title = f"今週の{nav['name']}株の決算予定（{span}）｜日本株・米国株の決算発表スケジュール｜{BRAND}"
    if names:
        answer = f"今週（{span}）に決算を発表する{nav['name']}株は、{'、'.join(names)}{'など' if counts['今週'] > len(names) else 'の'}{counts['今週']}社です。"
    else:
        later = min((e for e in data["events"] if place(e) > this_end and e["company"] in comp and not e.get("approx") and e["status"] != "done"), key=place, default=None)
        answer = (f"今週（{span}）に決算を発表する{nav['name']}株は、掲載している{len(comp)}社の中にはありません。"
                  + (f"次は{jp_date(place(later))}の{comp[later['company']]['name']}です{'（予想）' if later['status'] == 'estimated' else ''}。" if later else ""))
    desc = (f"{md(ws)}〜{md(this_end)}の決算発表予定（日本時間）。"
            + (f"{'、'.join(names)}など{counts['今週']}社。" if names else "")
            + f"米国株・日本株・海外株の{nav['brand']}の決算スケジュールと、前回の決算が市場予想を上回ったかをまとめています。毎晩更新。")
    page = f"""    <nav class="crumbs small"><a href="./{nav["home"]}">カレンダー</a> › 今週の決算</nav>
    <h1>今週の{nav["name"]}株の決算予定</h1>
    <p class="answer">{esc(answer)}</p>
    <p class="lead">{nav["brand"]}の日米と海外{len(comp)}社のうち、{md(ws)}〜{md(this_end)}に決算を発表する会社です。日付と時刻は日本時間（{esc(generated)} 時点）。</p>
    <div class="company-main">{"".join(sections[1:2] + sections[2:] + [weeks_ahead(data, today)] + sections[:1])}
    </div>"""
    return page_shell(title, desc, SITE + section_url("week.html", industry), page, depth="", image=image, industry=industry)


def reaction_facts(name: str, rs: list[dict]) -> str:
    """その業種の決算のあとの値動きを、記録から数えた文。rs は値動きの分かる結果。"""
    if len(rs) < 30:
        return ""
    share = lambda v, f: f"{sum(map(f, v)) / len(v) * 100:.0f}%"
    size = sorted(abs(r["change"]) for r in rs)
    text = (f"{name}株の決算{len(rs):,}回の記録では、発表のあとに株価が上がったのは{share(rs, lambda r: r['change'] > 0)}でした。"
            f"値動きの大きさは真ん中の値で{size[len(size) // 2] * 100:.1f}%、10%以上動いた決算は{share(rs, lambda r: abs(r['change']) >= .1)}です。")
    beat, miss = ([r for r in rs if r.get("eps") == k] for k in ("beat", "miss"))
    if len(beat) >= 20:
        text += f"1株利益が市場予想を上回った決算（{len(beat):,}回）のあと上がったのは{share(beat, lambda r: r['change'] > 0)}"
        text += f"、下回った決算（{len(miss):,}回）のあと上がったのは{share(miss, lambda r: r['change'] > 0)}でした。" if len(miss) >= 20 else "でした。"
    return text


def weeks_ahead(data: dict, today: date, n: int = 6) -> str:
    """これから6週間の、週ごとの決算の数と主な会社。"""
    comp = {c["id"]: c for c in data["companies"]}
    ws = week_start(today)
    weeks = []
    for i in range(1, n + 1):
        a, b = ws + timedelta(days=7 * i), ws + timedelta(days=7 * i + 6)
        evs = sorted((e for e in data["events"] if e["company"] in comp and e["status"] != "done" and not e.get("approx") and a <= place(e) <= b),
                     key=lambda e: (comp[e["company"]].get("role") != "leader", place(e), e["company"]))
        weeks.append((a, b, evs))
    if not any(v for _, _, v in weeks):
        return ""
    a, b, most = max(weeks, key=lambda w: len(w[2]))
    first = min((e for _, _, v in weeks for e in v), key=lambda e: (place(e), e["company"]))
    text = (f"来週から{n}週間では、{md(a)}〜{md(b)}の週がいちばん多く、{len(most)}社が発表する見込みです。"
            f"いちばん早いのは{jp_date(place(first))}の{comp[first['company']]['name']}です{'（予想）' if first['status'] == 'estimated' else ''}。")
    rows = "".join(f'<tr><td>{md(x)}〜{md(y)}</td><td>{len(v)}社</td><td>{"、".join(f"""<a href="c/{esc(e["company"])}.html">{esc(comp[e["company"]]["name"])}</a>""" for e in v[:5]) or "—"}{" ほか" if len(v) > 5 else ""}</td></tr>'
                   for x, y, v in weeks)
    return f"""
      <section class="panel" aria-labelledby="ahead-h">
        <div class="panel-head"><h2 id="ahead-h">これから{n}週間の決算の山</h2></div><p class="sec-lead">{esc(text)}</p>
        <div class="scroll-x"><table class="status-table rank-table"><thead><tr><th>週</th><th>発表</th><th>主な会社</th></tr></thead><tbody>{rows}</tbody></table></div>
      </section>"""


def list_facts(data: dict, nexts: dict[str, dict | None], today: date) -> str:
    """銘柄一覧の上に出す、その業種の顔ぶれと近い決算を数えた文。"""
    n = Counter(MARKET_NAME.get(c["market"], "日本株") for c in data["companies"])
    cats = Counter(c["category"] for c in data["companies"]).most_common(3)
    days = {c["id"]: place(e) for c in data["companies"] if (e := nexts.get(c["id"])) and not e.get("approx")}
    near = [d for d in days.values() if today <= d <= today + timedelta(days=45)]
    text = f"内訳は{'、'.join(f'{k}{v}社' for k, v in n.most_common())}です。分野では{'、'.join(f'「{k}」{v}社' for k, v in cats)}が多くなっています。"
    if near:
        day, k = Counter(near).most_common(1)[0]
        text += f"これから45日のあいだに決算を発表する見込みの会社は{len(near)}社で、{jp_date(day)}の{k}社がいちばん多い日です。"
    return text


def ranking_page(data: dict, results: dict, today: date, generated: str, industry: str = "chip") -> str:
    """決算のあとの株価の反応のランキング（docs/ranking.html）。"""
    nav = INDUSTRY_NAV[industry]
    comp = {c["id"]: c for c in data["companies"]}
    rs = [r for r in results.values() if r["company"] in comp and "change" in r]
    since = today - timedelta(days=120)
    recent = [r for r in rs if date.fromisoformat(r["react_date"]) >= since]

    def row(r: dict, i: int) -> str:
        c = comp[r["company"]]
        d = date.fromisoformat(r["react_date"])
        eps = EPS_TEXT.get(r.get("eps"), "—")
        return (f'<tr><td>{i}</td><td><a href="c/{esc(c["id"])}.html">{esc(c["name"])}</a>'
                f'<span class="muted small">（{MARKET_SHORT.get(c["market"], "")}）</span></td>'
                f'<td>{pct(r["change"])}</td><td>{d.year}/{d.month}/{d.day}</td><td>{eps}</td></tr>')

    def table(items: list[dict]) -> str:
        rows = "".join(row(r, i + 1) for i, r in enumerate(items))
        return (f'<div class="scroll-x"><table class="status-table rank-table"><thead><tr><th>順位</th><th>会社</th><th>発表後の株価</th>'
                f'<th>反応した日</th><th>1株利益（予想比）</th></tr></thead><tbody>{rows or "<tr><td colspan=5>まだありません</td></tr>"}</tbody></table></div>')

    ups = sorted((r for r in recent if r["change"] > 0), key=lambda r: -r["change"])[:10]
    downs = sorted((r for r in recent if r["change"] < 0), key=lambda r: r["change"])[:10]
    by_c: dict[str, list[dict]] = {}
    for r in rs:
        by_c.setdefault(r["company"], []).append(r)
    vol = sorted(((cid, sum(abs(x["change"]) for x in v) / len(v), len(v), sum(x["change"] > 0 for x in v))
                  for cid, v in by_c.items() if len(v) >= 3), key=lambda t: -t[1])[:20]
    vol_rows = "".join(
        f'<tr><td>{i + 1}</td><td><a href="c/{esc(cid)}.html">{esc(comp[cid]["name"])}</a>'
        f'<span class="muted small">（{MARKET_SHORT.get(comp[cid]["market"], "")}・{esc(comp[cid]["category"])}）</span></td>'
        f'<td>±{a * 100:.1f}%</td><td>{n}回中{u}回</td></tr>'
        for i, (cid, a, n, u) in enumerate(vol))
    top = ups[0] if ups else None
    title = f"{nav['name']}株 決算後の株価の反応ランキング｜上がった・下がった銘柄と動きやすい銘柄｜{BRAND}"
    told = [f"いちばん上がったのは{comp[ups[0]['company']]['name']}（{pct(ups[0]['change'])}）" if ups else "",
            f"いちばん下がったのは{comp[downs[0]['company']]['name']}（{pct(downs[0]['change'])}）" if downs else ""]
    answer = "直近4か月の決算のあと、" + "、".join(x for x in told if x) + "です。" if ups or downs else ""
    desc = (f"{nav['brand']}の米国株・日本株・海外株で、決算発表のあとに株価が大きく上がった・下がった銘柄のランキング（直近4か月）と、決算で値動きが大きい銘柄のランキング。"
            + (f"直近の上昇1位は{comp[top['company']]['name']}（{pct(top['change'])}）。" if top else "") + "毎晩更新。")
    page = f"""    <nav class="crumbs small"><a href="./{nav["home"]}">カレンダー</a> › 決算後の株価の反応</nav>
    <h1>{nav["name"]}株 決算後の株価の反応ランキング</h1>{f'{chr(10)}    <p class="answer">{esc(answer)}</p>' if answer else ""}
    <p class="lead">{nav["brand"]}の会社について、決算発表の直前の終値から、発表を織り込んだ最初の終値までの値動きです（{md(since)}以降の決算、{esc(generated)} 時点）。</p>
    <div class="company-main">{f"""
      <section class="panel" aria-labelledby="fact-h"><div class="panel-head"><h2 id="fact-h">{nav["name"]}株は、決算でどのくらい動く？</h2></div><p class="sec-lead">{esc(facts_text)}</p>
        <p class="note"><a href="learn/surprise.html">ほかの業種と比べる</a></p></section>""" if (facts_text := reaction_facts(nav["name"], rs)) else ""}
      <section class="panel" aria-labelledby="up-h">
        <div class="panel-head"><h2 id="up-h">決算のあと上がった銘柄</h2></div>
        {table(ups)}
      </section>
      <section class="panel" aria-labelledby="down-h">
        <div class="panel-head"><h2 id="down-h">決算のあと下がった銘柄</h2></div>
        {table(downs)}
      </section>
      <section class="panel" aria-labelledby="vol-h">
        <div class="panel-head"><h2 id="vol-h">決算で動きやすい銘柄（平均の値動きの大きさ）</h2></div>
        <div class="scroll-x"><table class="status-table rank-table"><thead><tr><th>順位</th><th>会社</th><th>平均の値動き</th><th>上がった回数</th></tr></thead>
        <tbody>{vol_rows or "<tr><td colspan=4>まだありません</td></tr>"}</tbody></table></div>
        <p class="note">過去3回以上の決算の記録がある会社だけを並べています。決算をまたいで株を持つときの値動きの目安になります。株価と市場予想は Yahoo Finance のデータから計算しています。投資の助言ではありません。</p>
      </section>
    </div>"""
    return page_shell(title, desc, SITE + section_url("ranking.html", industry), page, depth="", industry=industry)


def calendar_ics(data: dict, today: date, label: str = "AI半導体・データセンター", plans: list[dict] = (),
                 title: str | None = None, days_back: int = 30) -> str:
    """カレンダーアプリで購読できる決算予定（docs/calendar.ics）。日本時間の日付の終日予定にする。"""
    comp = {c["id"]: c for c in data["companies"]}
    stamp = datetime.now(JST).astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//hitokuchi-kessan//earnings-calendar//JA", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{title or f'ひとくち決算カレンダー（{label}）'}", "X-WR-TIMEZONE:Asia/Tokyo",
             "REFRESH-INTERVAL;VALUE=DURATION:PT12H"]
    since = today - timedelta(days=days_back)
    for e in sorted(data["events"], key=lambda e: (place(e), e["company"])):
        if e["company"] not in comp or e.get("approx") or place(e) < since:
            continue
        c = comp[e["company"]]
        d = place(e)
        t = (e.get("jst") or "")[11:16]
        state = {"confirmed": "", "estimated": "［報道による］" if e.get("press") else "［予想］", "done": "［発表済み］"}[e["status"]]
        summary = f"{c['name']}（{c['id']}）決算{(' ' + t.lstrip('0') + ('頃' if e.get('jst_guess') else '')) if t else ''}{state}"
        summary = summary.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
        lines += ["BEGIN:VEVENT", f"UID:{c['id']}-{e['date']}@hitokuchi-kessan", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{summary}", f"URL:{SITE}c/{c['id']}.html", "END:VEVENT"]
    for x in plans:   # 決算以外の予定。日付が出ているものだけ
        if not x.get("day") or date.fromisoformat(x["until"]) < since:
            continue
        who = "・".join(comp[i]["name"] for i in x["companies"] if i in comp)
        summary = f"{x['kind_name']}：{who + ' ' if who else ''}{x.get('short') or x['title']}{'［終了］' if x['state'] == 'done' else ''}"
        summary = summary.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
        lines += ["BEGIN:VEVENT", f"UID:{x['id']}@hitokuchi-kessan", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{date.fromisoformat(x['day']):%Y%m%d}", f"DTEND;VALUE=DATE:{date.fromisoformat(x['until']) + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{summary}", f"URL:{SITE}{section_url('pipeline.html', x['industry'])}#{x['id']}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def search_file(data: dict, docs: Path) -> None:
    """上の帯の検索（docs/site.js）が読む会社の一覧。会社は [コード, 社名, 英語名, 読み, 載る業種の番号]。"""
    from scraper.kana import reading, readings
    table, ids = readings(), list(INDUSTRY_NAV)
    companies = [[c["id"], c["name"], c.get("name_en") or "", reading(c, table),
                  [ids.index(i) for i in dict.fromkeys([c.get("industry", "chip"), *(c.get("also") or {})])]] for c in data["companies"]]
    out = {"industries": [{"id": i, "name": n["name"], "home": n["home"] or "./"} for i, n in INDUSTRY_NAV.items()], "companies": companies}
    (docs / "data").mkdir(exist_ok=True)
    (docs / "data" / "search.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


WEB_EVENT = ("company", "date", "time", "label", "status", "source", "jst", "approx", "jst_guess", "press")
WEB_COMPANY = ("id", "name", "name_en", "market", "role", "category", "industry", "also", "about", "ir_url")
WEB_RESULT = ("change", "base_date", "react_date", "eps", "eps_actual", "eps_estimate")


def web_files(data: dict, results: dict, docs: Path) -> None:
    """カレンダーの画面（docs/app.js）が読む、earnings.json と results.json の軽い写し。画面が使う項目だけを残す。"""
    ir = {c["id"]: c.get("ir_url") for c in data["companies"]}
    slim = lambda x, keys: {k: x[k] for k in keys if x.get(k) is not None}
    events = [slim(e, WEB_EVENT) for e in data["events"]]
    for e in events:
        if e.get("source") == ir.get(e["company"]):
            e.pop("source", None)   # 会社のIRページと同じなら、画面のほうで補う
    cal = {**{k: data[k] for k in ("generated_at", "categories", "industries") if k in data},
           "companies": [slim(c, WEB_COMPANY) for c in data["companies"]], "events": events}
    for name, d in (("cal.json", cal), ("cal_results.json", {"results": {k: slim(r, WEB_RESULT) for k, r in results.items()}})):
        (docs / "data" / name).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def my_files(data: dict, by_company: dict[str, list[dict]], today: date, docs: Path, results: dict, plans: list[dict], rights: dict[str, list[dict]] | None = None) -> None:
    """マイ銘柄のページ（docs/my.js）が読む軽いデータと、会社ごとに購読できる予定表（docs/ics/<コード>.ics）。

    サーバーがないので「選んだ会社だけの予定表」は作れない。代わりに1社1つの予定表を置き、入れたい会社の分だけ購読してもらう。
    rights: 会社ごとの権利落ち日（my_rights）。マイカレンダーに出す。
    """
    names = {i["id"]: i["name"] for i in data.get("industries") or []}
    search_file(data, docs)
    web_files(data, results, docs)
    folder = docs / "ics"
    folder.mkdir(parents=True, exist_ok=True)
    of_company: dict[str, list[dict]] = {}
    for x in plans:
        for cid in x["companies"]:
            of_company.setdefault(cid, []).append(x)
    companies = []
    for c in data["companies"]:
        events, own = by_company.get(c["id"], []), of_company.get(c["id"], [])
        # 前回の決算が必ず1つは入るよう、4か月前から載せる（予定が空の予定表は、購読できないアプリがある）
        ics = calendar_ics({"companies": [c], "events": events}, today, plans=own, title=f"{c['name']}の決算予定", days_back=120)
        path = folder / f"{c['id']}.ics"
        # 作った時刻（DTSTAMP）しか変わらないときは書き直さない。毎日全社のファイルがコミットされるのを防ぐ
        plain = lambda s: re.sub(r"DTSTAMP:\w+", "", s)
        if not path.exists() or plain(path.read_bytes().decode("utf-8")) != plain(ics):
            path.write_text(ics, encoding="utf-8", newline="")
        near = [e for e in events if (place(e) >= today if e["status"] != "done" else place(e) >= today - timedelta(days=30))]
        companies.append({
            "id": c["id"], "name": c["name"], "en": c.get("name_en") or "", "market": c["market"],
            "industry": names.get(c.get("industry", "chip"), ""), "ind": c.get("industry", "chip"), "category": c["category"], "ics": "BEGIN:VEVENT" in ics,
            "events": [{"date": e["date"], "day": place(e).isoformat(), "time": jst_time(e).split("頃")[0], "guess": bool(e.get("jst_guess")),
                        "approx": e.get("approx"), "status": e["status"], "eps": (results.get(f"{c['id']}|{e['date']}") or {}).get("eps")}
                       for e in sorted(near, key=place)],
            "plans": [{"title": x.get("short") or x["title"], "kind": x["kind_name"], "day": x.get("day"), "until": x.get("until") or x["end"], "approx": x.get("approx"),
                       "url": f"{section_url('pipeline.html', x['industry'])}#{x['id']}"} for x in own if x["state"] == "plan"],
            **({"rights": rights[c["id"]]} if (rights or {}).get(c["id"]) else {}),
        })
    for old in folder.glob("*.ics"):
        if old.stem not in {c["id"] for c in companies}:
            old.unlink()
    (docs / "data").mkdir(exist_ok=True)
    from scraper.kessan import FAMOUS   # kessan もこのファイルを使うので、ここで読み込む
    (docs / "data" / "famous.json").write_text(json.dumps(FAMOUS) + "\n", encoding="utf-8")   # カレンダーの混む日に先に出す会社
    from scraper.update import business_day_on_or_before
    soon = [today + timedelta(days=i) for i in range(1, 61)]
    shut = [d.isoformat() for d in soon if d.weekday() < 5 and business_day_on_or_before(d, "Asia/Tokyo") != d]
    (docs / "data" / "closed.json").write_text(json.dumps(shut) + "\n", encoding="utf-8")   # 東京市場が休みの平日。「翌営業日」の社数に使う
    (docs / "data" / "my.json").write_text(json.dumps({"companies": companies, "holidays": holidays_near(today)}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def holidays_near(today: date) -> list[str]:
    """マイカレンダーで赤くする日本の祝日（去年から再来年まで）。"""
    import holidays
    return [d.isoformat() for d in sorted(holidays.Japan(years=range(today.year - 1, today.year + 3)))]


def my_rights(r, own: bool, today: date) -> list[dict]:
    """マイカレンダーに出す権利落ち日。30日前からの分（過ぎたばかりの日も残す）と、これから約1年の分。"""
    from scraper.dividend_company import upcoming
    days = {d["record"]: d for since in (today - timedelta(days=30), today) for d in upcoming(r, since)}
    url = f"dividend/{r.c['id']}.html" if own else f"c/{r.c['id']}.html"
    return [{"day": d["ex"].isoformat(), "last": d["last"].isoformat(), "record": d["record"].isoformat(), "what": "・".join(d["what"]), "url": url}
            for _, d in sorted(days.items())]


def my_page(n: int) -> str:
    """マイ銘柄に登録した会社だけの一覧。中身は見る人のブラウザの中で docs/my.js が作る。"""
    body = f"""    <h1>マイ銘柄</h1>
    <p class="lead">マイ銘柄に登録した会社の決算だけを、全業種まとめてカレンダーと近い順の一覧にします。日付はすべて日本時間です。</p>
    <section class="panel my-add" aria-labelledby="my-add-h">
      <h2 id="my-add-h">会社を足す</h2>
      <input type="search" id="my-search" placeholder="会社名・コード（例：任天堂、7203、NVDA）" aria-label="足す会社を探す" autocomplete="off">
      <ul class="my-hits" id="my-hits"></ul>
      <p class="small muted" id="my-search-msg" role="status">{n:,}社から探せます。</p>
    </section>
    <div id="my-link"></div>
    <div id="my-list"><p class="loading">読み込み中…</p></div>
    <section class="panel my-cal my-home" id="home" aria-labelledby="home-h">
      <h2 id="home-h">ホーム画面に追加する</h2>
      <p>スマホのホーム画面にアイコンを置くと、アプリのように1回押すだけで開けます。無料で、登録もいりません。</p>
      <div data-home="ios">
        <h3>iPhone（Safari）</h3>
        <ol>
          <li>画面の右下の「…」を押して「共有」を選びます。共有ボタン（四角から上向きの矢印）が見えているときは、それを押します。</li>
          <li>「ホーム画面に追加」を選びます。見えないときは、「その他」か「もっと見る」を押すか、一覧を上に動かします。</li>
          <li>右上の「追加」を押します。</li>
        </ol>
        <p class="small">マイ銘柄の一覧は、アイコンから開いた画面とSafariで別々になります。先にアイコンを追加して、アイコンから開いて会社を足すのがおすすめです。</p>
      </div>
      <div data-home="android">
        <h3>Android（Chrome）</h3>
        <button type="button" class="btn" id="home-add" hidden>ホーム画面に追加</button>
        <ol>
          <li>右上の「︙」を押します。</li>
          <li>「ホーム画面に追加」を選び、画面の案内に沿って進めます。</li>
        </ol>
        <p class="small" id="home-msg" role="status"></p>
      </div>
      <p class="small muted">XやLINEの中で開いているときは、先にSafariやChromeで開き直してください。</p>
    </section>
    <noscript><p>この一覧を表示するには、JavaScriptを有効にしてください。</p></noscript>
    <script src="my.js?v={ASSET_V}" defer></script>"""
    page = page_shell(f"マイ銘柄の決算予定｜{BRAND}", "マイ銘柄に登録した会社の決算発表日だけを近い順に並べ、スマホのカレンダーに入れられるページです。",
                      f"{SITE}my.html", body, depth="", industry="")
    # 見る人ごとに中身が変わるページなので、検索結果には出さない
    return page.replace("</title>", '</title>\n  <meta name="robots" content="noindex">', 1)


def index_page(data: dict, nexts: dict[str, dict | None], generated: str, industry: str = "chip", stages: dict | None = None) -> str:
    """会社ごとのページの一覧。data はその業種の会社だけにしたもの（only）。"""
    nav = INDUSTRY_NAV[industry]
    groups = []
    for cat in data["categories"]:
        items = [c for c in data["companies"] if c["category"] == cat]
        lis = "".join(
            f'<li{" class=" + chr(34) + "with-stage" + chr(34) if stages and industry == "bio" else ""}><a href="{esc(c["id"])}.html">{esc(c["name"])}<span class="muted small">（{esc(c["id"])}）</span></a>'
            f'<span class="small">{(nexts[c["id"]].get("approx") or jp_date(place(nexts[c["id"]]))) if nexts[c["id"]] else "未定"}'
            f'{(" " + badge(nexts[c["id"]])) if nexts[c["id"]] else ""}</span>'
            + (f'<div class="co-stage"><p class="co-drug"><b>{esc(st["drug"])}</b><span class="muted small">{esc(st["what"])}</span></p>{guide_art.strip(st["stage"])}<p class="small"><b>次は：</b>{esc(st["next"])}</p></div>' if (st := (stages or {}).get(c["id"]))
               else f'<p class="co-stage muted small">{NO_STAGE}</p>' if stages and industry == "bio" else "") + "</li>"
            for c in items
        )
        groups.append(f"""
      <section class="panel" aria-labelledby="g-{esc(cat)}">
        <div class="panel-head"><h2 id="g-{esc(cat)}">{esc(cat)}</h2><span class="muted small">{"会社と次回の決算 ／ 新薬の状況" if stages and industry == "bio" else f"{len(items)}社"}</span></div>
        <ul class="peer-list">{lis}</ul>
      </section>""")
    body = f"""    <nav class="crumbs small"><a href="../{nav["home"]}">カレンダー</a> › 銘柄一覧</nav>
    <h1>{nav["name"]}株の決算発表日の一覧</h1>
    <p class="lead">{nav["brand"]}の日米と海外{len(data["companies"])}社の、次回の決算発表日の一覧です（{esc(generated)} 時点）。{esc(list_facts(data, nexts, datetime.now(JST).date()))}</p>
    <div class="index-grid">{"".join(groups)}
    </div>"""
    n = len(data["companies"])
    who = {"chem": "リンデやダウ、3Mなど米国株と、三菱ケミカルや旭化成、日東電工、ブリヂストンなど日本株、BASFやエア・リキードなど海外株",
           "chip": "エヌビディアやマイクロンなど米国株と、東京エレクトロンやアドバンテストなど日本株、アリババやサムスンなど海外株",
           "car": "テスラやウーバーなど米国株と、トヨタ自動車やデンソーなど日本株、BYDやヴァレオなど海外株",
           "robot": "テスラやインテュイティブ・サージカルなど米国株と、ファナックや安川電機など日本株、ユニツリーやABBなど海外株",
           "bio": "イーライリリーやファイザーなど米国株と、中外製薬や武田薬品など日本株、ノボ ノルディスクやロシュなど海外株",
           "ent": "ネットフリックスやディズニーなど米国株と、任天堂やソニーグループなど日本株、スポティファイやHYBEなど海外株",
           "space": "スペースXやロッキード・マーチンなど米国株と、三菱重工業やispaceなど日本株、エアバスやラインメタルなど海外株",
           "energy": "ネクステラ・エナジーやコンステレーションなど米国株と、東京電力や関西電力、三菱重工業など日本株、シーメンス・エナジーなど海外株",
           "cyber": "パロアルトネットワークスやクラウドストライクなど米国株と、トレンドマイクロやサイバートラスト、FFRIセキュリティなど日本株、チェック・ポイントなど海外株",
           "quantum": "イオンキューやMPマテリアルズなど米国株と、東洋エンジニアリングやフィックスターズなど日本株、ライナスや北方稀土など海外株",
           "bank": "JPモルガン・チェースやビザなど米国株と、三菱UFJや三井住友、東京海上、野村など日本株、HSBCやアリアンツなど海外株",
           "trade": "フェデックスやフリーポート・マクモランなど米国株と、三菱商事や伊藤忠商事、日本郵船など日本株、マースクやBHPなど海外株",
           "retail": "ウォルマートやコストコなど米国株と、ファーストリテイリングやイオン、ゼンショーなど日本株、インディテックス（ZARA）など海外株",
           "realestate": "D.R.ホートンやCBREなど米国株と、三井不動産や大和ハウス工業、鹿島など日本株、ヴァンシなど海外株",
           "food": "コカ・コーラやP&Gなど米国株と、JTやアサヒ、味の素、花王など日本株、ネスレやロレアルなど海外株",
           "rail": "デルタ航空やブッキング、ユニオン・パシフィックなど米国株と、JR東日本やJR東海、JAL、ANAなど日本株、ライアンエアーやシンガポール航空など海外株",
           "steel": "ニューコアやアルコアなど米国株と、日本製鉄やJFE、神戸製鋼所など日本株、アルセロール・ミタルやポスコなど海外株",
           "medical": "ユナイテッドヘルスやアボット、メドトロニックなど米国株と、テルモやオリンパス、シスメックス、エムスリーなど日本株、シーメンス・ヘルシニアーズやフィリップスなど海外株",
           "software": "アップルやセールスフォース、アドビなど米国株と、リクルートやオービック、キヤノンなど日本株、SAPやレノボなど海外株",
           "water": "ザイレムやアメリカン・ウォーター・ワークスなど米国株と、栗田工業やオルガノ、メタウォーターなど日本株、ヴェオリアやセバーン・トレントなど海外株",
           "machine": "ハネウェルやパーカー・ハネフィン、フェラーリなど米国株と、マキタやアマダ、スズキ、シマノ、アシックスなど日本株、アトラスコプコやサンドビックなど海外株",
           "service": "シンタスやマンパワーグループ、プラネット・フィットネスなど米国株と、ナガセやメイテック、カーブス、日本M&Aセンターなど日本株、アデコやコンパス・グループなど海外株",
           "telecom": "AT&TやベライゾンやTモバイルUS、エクイニクスなど米国株と、NTTやKDDI、ソフトバンク、テレビ局など日本株、ドイツテレコムやチャイナモバイルなど海外株",
           "auto": "GMやフォード、カーバナ、オートゾーンなど米国株と、トヨタやホンダ、マツダ、ブリヂストン、ネクステージなど日本株、BMWやフェラーリ、BYDなど海外株"}[industry]
    return page_shell(f"{nav['name']}株の決算発表日はいつ？{n}社の一覧｜日本株・米国株・海外株の決算スケジュール｜{BRAND}",
                      f"{who}、{nav['brand']}{n}社の決算発表日を会社ごとにまとめています。海外の会社も日本時間で表示。",
                      SITE + nav["list"], body, industry=industry)


def company_card(c: dict, nxt: dict | None) -> dict:
    """会社のページを共有したときの画像に入れる文字（scraper/og.py の draw）。"""
    if not nxt:
        badge_text, lines = "", ["日程はまだ未定です"]
    elif nxt.get("approx"):
        badge_text, lines = "時期のみ", [f"{place(nxt).year}年{nxt['approx']}"]
    else:
        t = jst_time(nxt)
        badge_text, lines = status_name(nxt), [jp_date(place(nxt))]
        if t:
            lines.append(f"日本時間 {t}")
        elif c["market"] != "JP":
            lines.append("現地の日付")
    return {"top": f"{c['id']} ・ {MARKET_NAME.get(c['market'], '日本株')} ・ {c['category']}", "title": c["name"],
            "label": "次回の決算発表日", "badge": badge_text, "lines": lines, "brand": BRAND}


def week_card(data: dict, today: date, industry: str = "chip") -> dict:
    """今週の決算のページを共有したときの画像に入れる文字。"""
    names = {c["id"]: c["name"] for c in data["companies"]}
    ws = week_start(today)
    we = ws + timedelta(days=6)
    evs = [e for e in data["events"] if e["company"] in names and ws <= place(e) <= we and not (e.get("approx") and e["status"] != "done")]
    evs.sort(key=lambda e: (place(e), e["company"]))
    who = [re.split("（", names[e["company"]])[0] for e in evs]
    lines = [f"{len(who)}社が発表", "・".join(who[:4]) + (" ほか" if len(who) > 4 else "")] if who else ["発表の予定はありません"]
    return {"top": INDUSTRY_NAV[industry]["brand"], "title": "今週の決算発表", "label": f"{md(ws)}〜{md(we)}", "badge": "",
            "lines": lines, "brand": BRAND}


def home_card(data: dict, industry: str) -> dict:
    """業種のカレンダーを共有したときの画像に入れる文字。"""
    n = {m: sum(c["market"] == m for c in data["companies"]) for m in MARKET_NAME}
    return {"top": BRAND, "title": f"{INDUSTRY_NAV[industry]['name']}の決算カレンダー", "label": f"{len(data['companies'])}社の決算発表日", "badge": "",
            "lines": ["日付はすべて日本時間", "・".join(f"{MARKET_NAME[m]} {k}社" for m, k in n.items() if k)], "brand": "毎晩自動で更新"}


def share_image(out: Path, name: str, spec: dict) -> str | None:
    """共有用の画像を作って URL を返す。作れなくても決算日の更新は止めず、共通の画像で代える。"""
    try:
        from scraper import og   # ニュースの更新は Pillow を入れずにこのファイルを読むので、使うときだけ読み込む
        return f"{SITE}c/og/{name}.png?v={og.write(out / 'og' / f'{name}.png', spec)}"
    except Exception as e:
        print(f"共有用の画像を作れませんでした（共通の画像を使います）: {name}: {e!r}")
        return None


# 中身が少なくても検索に出しておく会社（2026年12月に検索から開かれた・よく表示された会社）
KEEP_SEARCH = {"676A", "5574", "CRML", "ANT", "1934", "2730"}


def quiet(page: str) -> str:
    """検索結果に出さず、広告のコードも入れないページにする（中身の少ないページ。サイトの中からは見られる）。"""
    return page.replace("\n  " + ADSENSE, "", 1).replace("</title>", '</title>\n  <meta name="robots" content="noindex">', 1)


def sitemap(company_ids: list[str], lastmod: str, extra: tuple[str, ...] = ()) -> str:
    urls = [SITE, f"{SITE}c/", f"{SITE}week.html", f"{SITE}ranking.html", f"{SITE}news.html"] + [f"{SITE}{x}" for x in extra] + [f"{SITE}c/{cid}.html" for cid in company_ids]
    items = "\n".join(f"  <url>\n    <loc>{esc(u)}</loc>\n    <lastmod>{lastmod}</lastmod>\n  </url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}\n</urlset>\n'


CONTACT_URL = "https://github.com/pocky777777/earnings-calendar/issues"
# サイト用のGoogleアカウントで作った入力フォーム（2026-12-30）。末尾に会社名（コード）を付けると、最初の欄に入る
REPORT_FORM = "https://docs.google.com/forms/d/e/1FAIpQLSee21_ZZMJakWIecpdhFNKC6D8EWU0NJPmXXCcba2Y6vFDRrw/viewform?usp=pp_url&entry.1873405061="
CONTACT_MAIL = "hitokuchi.kessan@gmail.com"   # 2026-12-23 yuhoが決めたサイト・チャンネル用の窓口
POLICY_DATE = "2026年12月30日"


def about_page() -> str:
    """運営者情報。名前や連絡先などの個人の情報は、本人が決めるまで載せない。"""
    body = f"""    <nav class="crumbs small" aria-label="現在地"><a href="./">トップ</a> › 運営者情報</nav>
    <h1>運営者情報・お問い合わせ</h1>
    <section class="panel note-body">
      <h2>このサイトについて</h2>
      <table class="rank-table">
        <tr><th style="white-space:nowrap">サイト名</th><td>{BRAND}</td></tr>
        <tr><th style="white-space:nowrap">URL</th><td><a href="{SITE}">{SITE}</a></td></tr>
        <tr><th style="white-space:nowrap">運営</th><td>ひとくち決算（<a href="{YOUTUBE}" target="_blank" rel="noopener">YouTubeチャンネル</a>・<a href="{X_URL}" target="_blank" rel="noopener">X</a>）</td></tr>
        <tr><th style="white-space:nowrap">連絡先</th><td><a href="mailto:{CONTACT_MAIL}">{CONTACT_MAIL}</a></td></tr>
        <tr><th style="white-space:nowrap">内容</th><td>AI・半導体、自動運転、フィジカルAI（ロボット）、創薬、エンタメ（ゲーム・アニメ・映画・音楽）、宇宙・防衛、電力・エネルギー、サイバーセキュリティ、銀行・保険、量子・レアアース、小売・外食、商社・海運、食品・日用品、不動産・建設、鉄道・航空・旅行、IT・ソフトウェア、素材・化学、鉄鋼・金属、医療機器・医療サービス、水インフラ、機械・ものづくり、サービス・教育、通信・放送、自動車・バイクの関連企業について、決算発表日と発表後の株価の動きを日本時間でまとめた無料のカレンダーです。</td></tr>
        <tr><th style="white-space:nowrap">更新</th><td>毎晩、各社のIRページなどから日程を取り直して自動で更新しています。</td></tr>
      </table>
      <h2>作った理由</h2>
      <p>証券会社などの決算カレンダーは、業種ごとに絞り込みにくく、海外の会社の発表が日本時間で何日の何時なのかも分かりにくいと感じていました。気になる分野の決算だけを、日本時間でまとめて見られるようにしたのがこのサイトです。</p>
      <h2>載せる前に確かめていること</h2>
      <ul>
        <li><b>決算発表日</b>：各社のIR（投資家向け）ページを第一の出典にしています。「確定」は会社の発表で確かめた日付です。確かめられていないものは、Yahoo Finance の決算予定日や前年の同じ時期の発表日から出した「予想」で、何をもとにしたかを各ページに書いています。</li>
        <li><b>決算のまとめ・会社の解説</b>：会社の決算短信や説明資料の数字をもとに書き、読んだ資料へのリンクを付けています。株価が動いた理由は、会社の発表や報道にあるものと、当サイトの推測を分けて書いています。</li>
        <li><b>配当と株主優待</b>：会社の発表で確かめたものは、確かめた日か出典をページに書いています。確かめられていない配当は、去年の実績などと分かるように書いています。</li>
        <li><b>株価の反応</b>：Yahoo Finance の株価から計算しています。計算のしかたは<a href="learn/numbers.html">数字の数え方</a>にまとめています。</li>
        <li><b>株価の目安</b>：国に出された決算書類（EDINET）の数字から計算しています。過去のデータで試した結果、当たらなかった割合もそのまま載せています。</li>
      </ul>
      <h2>まちがいを直す決まり</h2>
      <p>まちがいの知らせを受けたら、会社の発表などの出典で確かめてから直します。出典で確かめられないときは、日付を「確定」にはしません。</p>
      <h2>載せないもの</h2>
      <p>特定の株を買うこと・売ることのすすめは載せません。</p>
      <h2>お問い合わせ</h2>
      <p>決算日の誤りは、<a href="{REPORT_FORM.split("?")[0]}" target="_blank" rel="noopener">日付を知らせるフォーム</a>（お名前やメールアドレスは要りません）からお知らせください。会社の発表を確かめてから直します。載せてほしい会社、そのほかのご連絡は、メール（<a href="mailto:{CONTACT_MAIL}">{CONTACT_MAIL}</a>）でお願いします。<a href="{CONTACT_URL}" target="_blank" rel="noopener">GitHubのお問い合わせ欄（Issues）</a>や<a href="{YOUTUBE}" target="_blank" rel="noopener">YouTubeチャンネル</a>のコメントでも受け付けています。</p>
      <p class="small muted"><a href="privacy.html">プライバシーポリシー・免責事項</a></p>
    </section>"""
    return page_shell(f"運営者情報・お問い合わせ｜{BRAND}", f"{BRAND}の運営者情報、データの出どころ、お問い合わせ先です。",
                      f"{SITE}about.html", body, depth="")


def privacy_page() -> str:
    body = f"""    <nav class="crumbs small" aria-label="現在地"><a href="./">トップ</a> › プライバシーポリシー</nav>
    <h1>プライバシーポリシー・免責事項</h1>
    <section class="panel note-body">
      <h2>アクセス解析について</h2>
      <p>当サイトでは、Googleによるアクセス解析ツール「Googleアナリティクス」を使っています。Googleアナリティクスは、Cookieを使って閲覧の情報を集めます。集めた情報は個人を特定するものではなく、Googleのプライバシーポリシーに基づいて管理されます。ホーム画面に追加されたことや、ホーム画面のアイコンから開かれたことも、回数として数えます。Cookieはブラウザの設定で無効にできます。詳しくは<a href="https://policies.google.com/technologies/partner-sites?hl=ja" target="_blank" rel="noopener">Googleのポリシーと規約</a>をご覧ください。</p>
      <p>この端末の閲覧を数えないようにもできます（ホーム画面のアイコンから開いているときは、アイコンの画面で押してください。Safariなどのブラウザとは設定が別です）。</p>
      <p><a class="btn" href="privacy.html?notrack=1" rel="nofollow">この端末の閲覧を数えない</a> <a class="btn" href="privacy.html?notrack=0" rel="nofollow">また数える</a></p>
      <h2>日付を知らせるフォームについて</h2>
      <p>決算日の誤りを知らせるフォームは、Googleの「Googleフォーム」を使っています。お名前やメールアドレスはお聞きしていません。送っていただいた内容は、決算日を確かめて直すためだけに使い、Googleのサービスに保存されます。</p>
      <h2>文字の書体について</h2>
      <p>当サイトの文字は、Googleの書体配信「Google Fonts」を使って表示しています。ページを開くと、書体を受け取るためにお使いのブラウザがGoogleのサーバーに接続し、IPアドレスなどが送られます。</p>
      <h2>広告について</h2>
      <p>当サイトでは、第三者配信の広告サービス（Googleアドセンスなど）を利用することがあります。Googleなどの第三者配信事業者はCookieを使い、当サイトやほかのサイトに過去にアクセスしたときの情報に基づいて広告を表示することがあります。</p>
      <p>パーソナライズ広告は<a href="https://adssettings.google.com/" target="_blank" rel="noopener">Googleの広告設定</a>で無効にできます。Google以外の第三者配信事業者のCookieは、<a href="https://www.aboutads.info/" target="_blank" rel="noopener">aboutads.info</a>で無効にできます。Googleが情報をどう使うかは、<a href="https://policies.google.com/technologies/partner-sites?hl=ja" target="_blank" rel="noopener">Googleの説明ページ</a>をご覧ください。</p>
      <h2>マイ銘柄について</h2>
      <p>マイ銘柄に登録した会社の一覧は、お使いのブラウザの中（localStorage）だけに保存され、当サイトに送られることはありません。「マイ銘柄」のページで作るリンクには会社のコードが入りますが、リンクの「#」より後ろにあるため、開いても当サイトには送られません。</p>
      <h2>免責事項</h2>
      <p>当サイトの情報は、できるだけ正確になるよう努めていますが、正確さや完全さを保証するものではありません。会社が発表日をホームページなどで公開していない場合や、公開を確かめられない場合、「予想」の日付は確実なものではなく、実際の発表日と違うことがあります。「確定」の日付も会社の都合で変わることがあるので、最終的な確認は各社の発表でお願いします。当サイトの情報は投資の助言や勧誘ではありません。投資の判断はご自身の責任でお願いします。当サイトの情報を使って生じた損害について、責任を負いかねます。</p>
      <h2>著作権・リンクについて</h2>
      <p>当サイトの文章や画像の無断転載はご遠慮ください。リンクはご自由にどうぞ。各社の名称・ロゴは各社の商標です。</p>
      <h2>改定</h2>
      <p>このポリシーは、必要に応じて見直すことがあります。（{POLICY_DATE} 制定・改定）</p>
      <p class="small muted"><a href="about.html">運営者情報・お問い合わせ</a></p>
    </section>"""
    return page_shell(f"プライバシーポリシー・免責事項｜{BRAND}", f"{BRAND}のプライバシーポリシー（アクセス解析・広告・Cookie）と免責事項です。",
                      f"{SITE}privacy.html", body, depth="")


def only(data: dict, industry: str) -> dict:
    """その業種の会社だけのデータ。also で載せる会社は、その業種での分野に置きかえる。"""
    ind = next((i for i in data.get("industries") or [] if i["id"] == industry), None)
    if not ind:
        return data
    cos = [c if c.get("industry", "chip") == industry else {**c, "category": c["also"][industry]}
           for c in data["companies"] if c.get("industry", "chip") == industry or industry in c.get("also", {})]
    ids = {c["id"] for c in cos}
    return {**data, "categories": ind["categories"], "companies": cos, "events": [e for e in data["events"] if e["company"] in ids]}


# 半導体以外の業種のトップページ。index.html の文言だけを替えて作るので、画面の直しは index.html と app.js だけでよい
INDUSTRY_PAGE = {
    "realestate": {
        "title": "不動産・建設株の決算発表日カレンダー｜三井不動産・大和ハウス・鹿島など{n}社｜ひとくち決算カレンダー",
        "desc": "三井不動産、三菱地所、大和ハウス工業、積水ハウス、鹿島、大林組、ダイキン工業、D.R.ホートンなど、不動産と建設の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。総合不動産、住宅、ゼネコン、設備工事、建材・建機の分野ごとに絞り込めます。",
        "about": "日銀の利上げで借りるお金の金利が上がる一方、オフィスの賃料の値上げと、データセンターや工場の建設が会社の利益を支えています。三井不動産、大和ハウス工業、鹿島などの日本株、D.R.ホートンやCBREなどの米国株と、欧州や香港の会社を合わせた、不動産・建設関連{n}社の決算スケジュールです。3月決算の会社が多く、1月末から2月中旬に発表が続きます。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "建物ができるまでの流れと、決算の順番",
        "map_note": "左から、材料と機械の会社、工事をする会社、家やビルを売ったり貸したりする会社です。金利が上がると右の会社ほど響きやすく、工事の会社は受注残の多さが支えになります。",
    },
    "car": {
        "title": "自動運転関連株の決算発表日カレンダー｜テスラ・トヨタ・エヌビディアなど{n}社｜ひとくち決算カレンダー",
        "desc": "テスラ、アルファベット（ウェイモ）、エヌビディア、トヨタ、デンソーなど、自動運転に関わる日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。車をつくる会社、無人タクシー、車載半導体、センサーの分野ごとに絞り込めます。",
        "about": "テスラ、アルファベット（ウェイモの親会社）、ウーバーなどの米国株と、トヨタ自動車、デンソーなどの日本株、BYDやヴァレオなど中国・韓国・欧州などの会社を合わせた、自動運転関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "自動運転の会社のつながりと、決算の順番",
    },
    "robot": {
        "title": "フィジカルAI関連株の決算発表日カレンダー｜ファナック・安川電機・テスラなど{n}社｜ひとくち決算カレンダー",
        "desc": "ファナック、安川電機、ハーモニック・ドライブ、エヌビディア、テスラ、ユニツリーなど、フィジカルAIと人型ロボットに関わる日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。ロボット、工場・物流の自動化、減速機などの部品、頭脳とセンサーの分野ごとに絞り込めます。",
        "about": "フィジカルAIは、ロボットや機械が周りを見て、自分で考えて動くためのAIです。ファナック、安川電機などの日本株、テスラ、エヌビディアなどの米国株と、ユニツリーやABBなど中国・韓国・欧州などの会社を合わせた、フィジカルAI関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "フィジカルAIの会社のつながりと、決算の順番",
    },
    "bio": {
        "title": "製薬・バイオ株の決算発表日と新薬の承認予定カレンダー｜武田・中外・イーライリリーなど{n}社｜ひとくち決算カレンダー",
        "desc": "武田薬品、中外製薬、第一三共、イーライリリー、ノボ ノルディスクなど、創薬に関わる日米と海外{n}社の決算発表日カレンダー。承認申請、審査の期限（PDUFA）、治験の結果、学会の予定も同じカレンダーに日本時間で表示します。",
        "about": "イーライリリー、ファイザーなどの米国株と、武田薬品、中外製薬などの日本株、ロシュやノボ ノルディスクなど欧州・アジアの会社を合わせた、創薬関連{n}社の決算スケジュールです。承認申請、審査の期限、承認、治験の結果、学会の予定も、会社や当局の発表をもとに載せています。日付はすべて日本時間です。",
        "map": "薬ができるまでの流れと、決算の順番",
        "map_note": "左で生まれた薬の種を、大手が買ったり提携したりして右へ育てます。",
    },
    "ent": {
        "title": "ゲーム・アニメ・エンタメ株の決算発表日カレンダー｜任天堂・ソニー・ネットフリックスなど{n}社｜ひとくち決算カレンダー",
        "desc": "任天堂、ソニーグループ、サンリオ、東宝、ネットフリックス、ディズニー、HYBEなど、ゲーム・アニメ・映画・音楽に関わる日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。ゲーム、アニメ・キャラクター、映画・テレビ・配信、音楽・ライブ・レジャーの分野ごとに絞り込めます。新作ゲームの発売日と映画の公開日も載せています。",
        "about": "任天堂、ソニーグループ、サンリオ、オリエンタルランドなどの日本株、ネットフリックス、ディズニーなどの米国株と、スポティファイやHYBEなど韓国・中国・欧州の会社を合わせた、ゲーム・アニメ・映画・音楽のエンタメ関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。新作ゲームの発売日、映画の公開日、見本市などの予定も、出典つきで同じカレンダーに載せています。",
        "map": "作品の広がりと、決算の順番",
        "map_note": "左で生まれた作品やキャラクターが、右のゲームや映像、ライブ、グッズへ広がります。",
    },
    "space": {
        "title": "宇宙・防衛関連株の決算発表日とロケット打ち上げ・国会の予定カレンダー｜スペースX・三菱重工・ispaceなど{n}社｜ひとくち決算カレンダー",
        "desc": "スペースX、ロケットラボ、ispace、アストロスケール、三菱重工業、IHI、ロッキード・マーチンなど、宇宙と防衛に関わる日米と海外{n}社の決算発表日カレンダー。ロケットの打ち上げや、防衛費の予算案・国会の予定も、同じカレンダーに日本時間で表示します。",
        "about": "スペースX、ロケットラボなどの米国株と、ispace、アストロスケール、三菱重工業などの日本株、エアバスやラインメタルなど欧州・韓国の会社を合わせた、宇宙・防衛関連{n}社の決算スケジュールです。ロケットの打ち上げや、国会・予算・政策の予定も、国やJAXA、会社の発表、報道をもとに載せています。日付はすべて日本時間です。",
        "map": "宇宙と防衛の会社のつながりと、決算の順番",
        "map_note": "右の部品と素材が、ロケットや衛星、防衛の装備になります。両方を手がける会社が多い業界です。",
    },
    "energy": {
        "title": "電力・エネルギー関連株の決算発表日と原発・制度の予定カレンダー｜東京電力・GEベルノバなど{n}社｜ひとくち決算カレンダー",
        "desc": "東京電力、関西電力、三菱重工業、GEベルノバ、コンステレーション、オクロなど、電力・原子力・核融合・再エネに関わる日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。電力会社、原子力・核融合、発電と送電の設備、蓄電池、石油・ガス、バイオ燃料の分野ごとに絞り込めます。",
        "about": "AIのデータセンターが増え、電気が足りるかどうかが世界の課題になっています。東京電力、三菱重工業などの日本株、ネクステラ・エナジー、GEベルノバなどの米国株と、シーメンス・エナジーなど欧州・アジアの会社を合わせた、電力・エネルギー関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "電気が届くまでの流れと、決算の順番",
        "map_note": "左の燃料と発電から電気が生まれ、電力会社が届けます。右の設備の会社には、電力会社とデータセンターから発注が入ります。",
    },
    "cyber": {
        "title": "サイバーセキュリティ関連株の決算発表日カレンダー｜サイバートラスト・クラウドストライクなど{n}社｜ひとくち決算カレンダー",
        "desc": "サイバートラスト、FFRIセキュリティ、トレンドマイクロ、クラウドストライク、パロアルトネットワークスなど、サイバーセキュリティに関わる日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。端末とネットワーク、認証、データ、監視と診断の分野ごとに絞り込めます。",
        "about": "AIを使った攻撃やランサムウェアの被害が増え、日本でも「能動的サイバー防御」の法律が動き出しました。サイバートラスト、FFRIセキュリティ、トレンドマイクロなどの日本株、パロアルトネットワークス、クラウドストライクなどの米国株と、イスラエルや欧州の会社を合わせた、サイバーセキュリティ関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "会社を守る流れと、決算の順番",
        "map_note": "左から、入る人を確かめ、攻撃を止め、データを守ります。右の監視の会社と大手は、海外と国内の製品を組み合わせて企業や役所に届けます。",
    },
    "quantum": {
        "title": "量子コンピュータ・レアアース関連株の決算発表日カレンダー｜イオンキュー・東洋エンジなど{n}社｜ひとくち決算カレンダー",
        "desc": "イオンキュー、リゲッティ、フィックスターズなど量子コンピュータ関連株と、東洋エンジニアリング、MPマテリアルズなどレアアース関連株、合わせて{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。中国の輸出規制の期限や南鳥島の試験の予定も載せています。",
        "about": "量子コンピュータは新しい会社の上場が続き、レアアースは中国の輸出規制と南鳥島沖の開発で注目されています。イオンキュー、MPマテリアルズなどの米国株、フィックスターズ、東洋エンジニアリングなどの日本株と、オーストラリアや中国の会社を合わせた、量子・レアアース関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "量子とレアアースの会社の役割と、決算の順番",
        "map_note": "左の3つが量子、右の2つがレアアースです。2つは別の業界ですが、どちらも国の政策で動きやすい分野です。",
    },
    "bank": {
        "title": "銀行・保険関連株の決算発表日カレンダー｜三菱UFJ・三井住友・東京海上など{n}社｜ひとくち決算カレンダー",
        "desc": "三菱UFJ、三井住友FG、みずほ、東京海上、野村、JPモルガン・チェース、ビザなど、銀行・保険・証券・カードの日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。大手銀行、地方銀行、保険、証券、カードの分野ごとに絞り込めます。",
        "about": "日銀の利上げで、銀行や保険の株は金利のニュースに大きく反応するようになりました。三菱UFJ、三井住友、みずほの3メガバンクと地方銀行、東京海上などの保険、野村などの証券に、JPモルガン・チェースやビザなどの米国株と欧州・アジアの大手を合わせた、銀行・保険関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "お金の流れと、決算の順番",
        "map_note": "左から、銀行がお金を集めて貸し、カードとローンの会社が買い物を支え、証券と保険の会社がふやす・備える役目をします。米国の大手銀行の決算が、毎回いちばん早く始まります。",
    },
    "retail": {
        "title": "小売・外食株の決算発表日カレンダー｜ユニクロ・イオン・マクドナルドなど{n}社｜ひとくち決算カレンダー",
        "desc": "ファーストリテイリング、イオン、セブン＆アイ、ニトリ、すかいらーく、ウォルマート、スターバックスなど、小売と外食の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。スーパー、ドラッグストア、衣料・家具、百貨店・ネット通販、外食の分野ごとに絞り込めます。",
        "about": "2027年4月に食料品の消費税が1%へ下がり、スーパーと外食の競争が変わろうとしています。ファーストリテイリング、イオン、ゼンショーなどの日本株、ウォルマート、コストコ、スターバックスなどの米国株と、ZARAのインディテックスなど海外の会社を合わせた、小売・外食関連{n}社の決算スケジュールです。2月決算の会社が多く、12月末から1月中旬に発表が続きます。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "買い物の場面ごとの会社と、決算の順番",
        "map_note": "左ほど毎日の買い物に近く、景気が悪くても売上が落ちにくい会社です。右へ行くほど、景気や訪日客、天気で売上が変わりやすくなります。",
    },
    "food": {
        "title": "食品・日用品株の決算発表日カレンダー｜JT・アサヒ・花王・味の素など{n}社｜ひとくち決算カレンダー",
        "desc": "JT、アサヒ、キリン、日清食品、明治、花王、資生堂、コカ・コーラ、P&G、ネスレなど、食品・飲料・たばこ・日用品の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。飲料・お酒、加工食品、お菓子、食品の原料、日用品・化粧品の分野ごとに絞り込めます。",
        "about": "2027年4月に食料品の消費税が1%へ下がるのを前に、食品の値上げが続いています。JT、アサヒ、日清食品、明治、花王、資生堂などの日本株、コカ・コーラやP&Gなどの米国株と、ネスレ、ロレアルなど海外の会社を合わせた、食品・日用品関連{n}社の決算スケジュールです。日本の会社は3月決算と12月決算が多く、2月上旬から中旬に発表が集まります。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "原料から店に届くまでの会社と、決算の順番",
        "map_note": "左は、小麦や魚などの相場で業績が動きやすい会社です。真ん中のメーカーは、値上げのあとも売れる量が減らないかが見どころです。景気が悪くても売上が落ちにくく、配当を目当てに持つ人が多い業種です。",
    },
    "trade": {
        "title": "商社・海運株の決算発表日カレンダー｜三菱商事・伊藤忠・日本郵船など{n}社｜ひとくち決算カレンダー",
        "desc": "三菱商事、伊藤忠商事、三井物産、丸紅、日本郵船、商船三井、川崎汽船、ヤマト、マースク、BHPなど、商社・海運・造船・物流・資源の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。総合商社、専門商社、海運、造船、物流、資源の分野ごとに絞り込めます。",
        "about": "総合商社は大きな自社株買いと資源の値段で、海運は中東の海の通りにくさと運賃で、株価がよく動きます。三菱商事、伊藤忠、三井物産などの商社、日本郵船、商船三井、川崎汽船の海運大手3社、造船、物流の日本株に、フェデックスなどの米国株、マースクやBHPなど海外の大手を合わせた、商社・海運関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "ものが届くまでの流れと、決算の順番",
        "map_note": "左から、資源を掘り、商社が買い手につなぎ、船と陸の物流会社が運びます。資源の値段は左の2つに、運賃は右の2つに効きます。",
    },
    "rail": {
        "title": "鉄道・航空・旅行株の決算発表日カレンダー｜JR・JAL・ANAなど{n}社｜ひとくち決算カレンダー",
        "desc": "JR東日本、JR東海、東急、阪急阪神、JAL、ANA、HIS、デルタ航空、ブッキングなど、鉄道・航空・旅行の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。JR・地下鉄、私鉄・バス、航空・空港、旅行・ホテル、車両と設備の分野ごとに絞り込めます。",
        "about": "訪日客が増える一方で、燃料の値上がりが航空会社の利益を削り、鉄道では運賃の値上げが続いています。JR各社と私鉄、JAL、ANA、HISなどの日本株、デルタ航空、ブッキング、ユニオン・パシフィックなどの米国株に、欧州とアジアの航空会社やホテルを合わせた、鉄道・航空・旅行関連{n}社の決算スケジュールです。3月決算の会社が多く、1月末から2月中旬に発表が集まります。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "移動と旅行を支える会社",
        "map_note": "左から、車両や機体をつくる会社、毎日の足になる鉄道とバス、遠くへ運ぶ航空と海外の鉄道、旅先で泊まる・予約する会社です。右へ行くほど、景気や円安、訪日客の数で売上が変わりやすくなります。",
    },
    "steel": {
        "title": "鉄鋼株の決算発表日カレンダー｜日本製鉄・JFE・神戸製鋼など{n}社｜ひとくち決算カレンダー",
        "desc": "日本製鉄、JFE、神戸製鋼所、東京製鐵、UACJ、日本発条、ニューコア、アルコア、アルセロール・ミタル、ポスコなど、鉄鋼・アルミ・金属製品の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。高炉・電炉、特殊鋼、鋼管、アルミ・銅、金属製品、原料の分野ごとに絞り込めます。",
        "about": "米国では高い関税で鋼材の値段が上がり、日本製鉄はUSスチールの利益で業績を伸ばしています。日本製鉄、JFE、神戸製鋼所の高炉3社と、電炉、特殊鋼、アルミ、ばねや缶などの金属製品の日本株に、ニューコアなどの米国株、アルセロール・ミタルやポスコなど海外の大手を合わせた、鉄鋼・金属関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "鉄が製品になるまでの流れ",
        "map_note": "左から、原料を集め、鉄やアルミをつくり、パイプや特別な鋼に仕上げ、部品や製品にします。鋼材の値上がりは左の会社には追い風で、材料を買う右の会社には負担になります。",
    },
    "medical": {
        "title": "医療機器・医療サービス株の決算発表日カレンダー｜テルモ・オリンパス・エムスリーなど{n}社｜ひとくち決算カレンダー",
        "desc": "テルモ、オリンパス、シスメックス、HOYA、エムスリー、アボット、メドトロニック、ユナイテッドヘルスなど、医療機器と医療サービスの日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。医療機器、検査、医療IT、病院・介護、薬局・医療保険の分野ごとに絞り込めます。",
        "about": "高齢化で医療の需要が伸びる一方、国が決める値段と、製品の品質の問題で株価が大きく動きます。テルモ、オリンパス、シスメックス、エムスリーなどの日本株、アボット、メドトロニック、ユナイテッドヘルスなどの米国株と、欧州やアジアの会社を合わせた、医療機器・医療サービス関連{n}社の決算スケジュールです。薬をつくる会社は「創薬」の業種に載せています。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "医療が患者に届くまでの流れと、決算の順番",
        "map_note": "左から、病気を見つける会社、治す機械をつくる会社、病院と介護の会社、薬を届けて支払いを支える会社です。病院の患者が増えると左の会社の売上も増え、右端の米国の保険会社には支払いの負担になります。",
    },
    "software": {
        "title": "IT・ソフトウェア株の決算発表日カレンダー｜アップル・セールスフォース・リクルートなど{n}社｜ひとくち決算カレンダー",
        "desc": "アップル、マイクロソフト、セールスフォース、アドビ、SAP、アクセンチュア、リクルート、オービック、TIS、キヤノンなど、IT・ソフトウェアの日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。業務ソフト、AI・データ、システム開発、ネットサービス、パソコン・IT機器の分野ごとに絞り込めます。",
        "about": "AIが人の代わりに仕事を進めるようになり、ソフトの会社は「AIで伸びる会社」と「AIに置きかえられる会社」に見方が分かれています。決算の翌日に株価が1割以上動くことも珍しくありません。アップル、セールスフォース、アドビなどの米国株、リクルート、オービック、TIS、キヤノンなどの日本株と、SAPやレノボなど海外の会社を合わせた、IT・ソフトウェア関連{n}社の決算スケジュールです。日本の会社は1月下旬から2月中旬、米国の会社は1月下旬から3月上旬に発表が集まります。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "ソフトが使われるまでの流れと、決算の順番",
        "map_note": "左の道具でソフトがつくられ、真ん中の会社が企業に届け、右の機器とサービスを人が使います。企業のIT投資が増えると左と真ん中に、消費と広告が伸びると右に追い風です。",
    },
    "chem": {
        "title": "素材・化学株の決算発表日カレンダー｜三菱ケミカル・旭化成・日東電工など{n}社｜ひとくち決算カレンダー",
        "desc": "三菱ケミカル、住友化学、旭化成、三井化学、信越化学、日東電工、ブリヂストン、リンデ、3M、BASFなど、素材・化学の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。石油化学、電子材料、塗料・香料、産業ガス・農薬、繊維・紙・包装、ガラス・セメント・タイヤの分野ごとに絞り込めます。",
        "about": "化学の会社は、原料のナフサの値段と、AI向けの半導体に使う材料の売れ行きで、利益が大きく動いています。三菱ケミカル、旭化成、三井化学などの総合化学、日東電工や日産化学などの電子材料、ブリヂストンなどのタイヤの日本株に、リンデ、ダウ、3Mなどの米国株、BASFなど海外の大手を合わせた、素材・化学関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "素材が製品になるまでの流れ",
        "map_note": "左から、石油やガスから大もとの素材をつくり、特別な働きを加え、身近な製品の形にします。原料の値上がりは左の会社に早く効き、半導体や電池の需要は真ん中の会社に効きます。",
    },
    "water": {
        "title": "水インフラ株の決算発表日カレンダー｜栗田工業・オルガノ・メタウォーターなど{n}社｜ひとくち決算カレンダー",
        "desc": "栗田工業、オルガノ、野村マイクロ、メタウォーター、クボタ、荏原、日水コン、ザイレム、ヴェオリアなど、上下水道・水処理・超純水の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。水処理、水道管、ポンプ、計測、設計・工事、運営の分野ごとに絞り込めます。",
        "about": "古くなった水道管と下水管の取り替えと、半導体の工場で使う超純水の2つが、水インフラの大きなテーマです。栗田工業、オルガノ、メタウォーターなどの日本株に、ザイレムやアメリカン・ウォーター・ワークスなどの米国株、ヴェオリアや英国の水道会社などを合わせた、水インフラ関連{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "水が家や工場に届くまでの流れ",
        "map_note": "左から、設計と工事をして、管とポンプをつくり、水をきれいにして測り、家や工場に届けます。古い管の取り替えが増えると、左の会社から順に仕事が増えます。",
    },
    "machine": {
        "title": "機械株・自動車部品株の決算発表日カレンダー｜マキタ・アマダ・スズキ・シマノなど{n}社｜ひとくち決算カレンダー",
        "desc": "マキタ、アマダ、DMG森精機、オークマ、横河電機、ヒロセ電機、スズキ、マツダ、シマノ、アシックス、ハネウェルなど、機械・電子部品・自動車・スポーツ用品の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。工作機械、計測機器、電子部品、自動車、文具の分野ごとに絞り込めます。",
        "about": "世界の工場の投資の動きが早く出る工作機械から、電子部品、自動車、スポーツ用品、文具まで、日本のものづくりの会社を集めました。マキタ、アマダ、横河電機、スズキ、シマノ、アシックスなどの日本株に、ハネウェルやパーカー・ハネフィンなどの米国株、アトラスコプコなどの欧州の会社を合わせた{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "ものができるまでの流れ",
        "map_note": "左から、工場で使う機械をつくり、測って動かし、部品をつくり、車や道具に仕上げます。工場の投資が増えると、左の会社から順に注文が増えます。",
    },
    "service": {
        "title": "学習塾株・人材株・サービス株の決算発表日カレンダー｜ナガセ・メイテック・カーブスなど{n}社｜ひとくち決算カレンダー",
        "desc": "ナガセ、早稲田アカデミー、明光義塾、メイテック、パーソル、カーブス、ルネサンス、ダスキン、セコム、日本M&Aセンター、シンタスなど、教育・人材・フィットネス・葬儀・警備・コンサルの日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。分野ごとに絞り込めます。",
        "about": "学ぶ、働く、体を動かす、結婚する、見送る。暮らしと仕事を支えるサービスの会社を集めました。ナガセ、メイテック、カーブス、ダスキン、日本M&Aセンターなどの日本株に、シンタスやマンパワーグループなどの米国株、アデコやコンパス・グループなどの欧州の会社を合わせた{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "暮らしと仕事を支えるサービス",
        "map_note": "左から、学ぶ、働く、楽しむ、人生の節目、会社を支えるサービスです。学習塾は春、人材は景気、葬儀は冬と、もうかる時期や動く理由が分野で違います。",
    },
    "telecom": {
        "title": "通信株・放送株の決算発表日カレンダー｜NTT・KDDI・ソフトバンク・AT&Tなど{n}社｜ひとくち決算カレンダー",
        "desc": "NTT、KDDI、ソフトバンク、AT&T、ベライゾン、TモバイルUS、アメリカン・タワー、エクイニクス、シエナ、フジ・メディアなど、携帯・通信・放送の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。携帯、鉄塔、通信機器、テレビ局の分野ごとに絞り込めます。",
        "about": "毎日使う携帯とネット、テレビを支える会社を集めました。NTT、KDDI、ソフトバンクとテレビ局などの日本株に、AT&T、ベライゾン、TモバイルUS、エクイニクスなどの米国株、ドイツテレコムやチャイナモバイルなどの海外の会社を合わせた{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "電波と情報が届くまでの流れ",
        "map_note": "左から、機器をつくって工事をし、鉄塔やデータセンターを貸し、携帯やネット、テレビとして届けます。通信の会社が設備への投資を増やすと、左の会社の注文が増えます。",
    },
    "auto": {
        "title": "自動車株・バイク株の決算発表日カレンダー｜トヨタ・ホンダ・マツダ・ブリヂストンなど{n}社｜ひとくち決算カレンダー",
        "desc": "トヨタ、ホンダ、日産、マツダ、SUBARU、スズキ、ヤマハ発動機、ブリヂストン、小糸製作所、ネクステージ、GM、フォード、カーバナなど、自動車・バイク・部品・タイヤ・中古車の日米と海外{n}社の決算発表日カレンダー。海外の会社も日本時間で表示し、毎晩自動更新。分野ごとに絞り込めます。",
        "about": "車とバイクをつくる会社から、部品、タイヤ、カー用品、中古車、レンタカーまでを集めました。トヨタ、ホンダ、マツダ、ヤマハ発動機、ブリヂストン、ネクステージなどの日本株に、GM、フォード、カーバナ、オートゾーンなどの米国株、BMW、フェラーリ、BYD、マルチ・スズキなどの海外の会社を合わせた{n}社の決算スケジュールです。海外の会社の決算発表日も日本時間で表示しています。",
        "map": "車が走り出すまでと、そのあと",
        "map_note": "左から、部品をつくり、車やバイクに組み立て、売ったあとの交換や中古の売買へと続きます。新車が売れない時期は、右の部品の交換や中古車の会社が強くなりやすいです。",
    },
}


def industry_about(data: dict, results: dict, nexts: dict[str, dict | None], today: date, industry: str) -> str:
    """業種のトップのカレンダーの下に出す説明。カレンダーは JavaScript で出すので、ここだけでもその業種のことが分かるようにする。"""
    nav = INDUSTRY_NAV[industry]
    name = esc(nav["name"])
    by_cat = Counter(c["category"] for c in data["companies"])
    near = sorted(((place(e), c) for c in data["companies"] if c.get("role") == "leader" and (e := nexts.get(c["id"])) and not e.get("approx") and place(e) >= today),
                  key=lambda x: (x[0], x[1]["id"]))[:6]
    cats = "".join(f"<dt>{esc(k)}（{by_cat[k]}社）</dt><dd>{esc(CAT_DESC.get(k, ''))}</dd>" for k in data["categories"] if by_cat[k])
    rows = "".join(f'<li><a href="c/{esc(c["id"])}.html">{esc(c["name"])}</a><span class="muted small">{jp_date(d)}{"（予想）" if nexts[c["id"]]["status"] == "estimated" else ""}</span></li>' for d, c in near)
    facts_text = reaction_facts(nav["name"], [r for r in results.values() if "change" in r])
    return f"""
    <section class="panel ind-about" aria-labelledby="ind-about-h">
      <div class="panel-head"><h2 id="ind-about-h">{name}株の決算の見どころ</h2></div>
      <div class="next-body">
        <p>このページに載せている{len(data["companies"])}社の{esc(list_facts(data, nexts, today))}</p>{f"<p>{esc(facts_text)}</p>" if facts_text else ""}
        <h3>分野ごとの見どころ</h3><dl class="faq">{cats}</dl>
        {f'<h3>次に決算を発表する主な会社</h3><ul class="peer-list">{rows}</ul>' if rows else ""}
        <p class="small"><a href="learn/tanshin.html">決算短信の読み方</a> ・ <a href="learn/good-but-down.html">好決算でも株価が下がる理由</a> ・ <a href="learn/numbers.html">数字の数え方</a></p>
      </div>
    </section>
    """


def put_about(page: str, html: str) -> str:
    """docs/index.html の about:start と about:end のあいだを入れ替える。印がなければそのまま。"""
    return re.sub(r"(<!-- about:start[^>]*-->).*?(<!-- about:end -->)", lambda m: m[1] + html + m[2], page, flags=re.S)


def industry_page(index: str, ind: dict, n: int, image: str | None = None) -> str:
    """index.html から、ほかの業種のトップページを作る。"""
    t = {k: v.format(n=n) for k, v in INDUSTRY_PAGE[ind["id"]].items()}
    url = f"{SITE}{ind['page']}"

    def put(pattern: str, text: str) -> None:
        nonlocal index
        index, k = re.subn(pattern, lambda m: text, index, flags=re.S)
        if k != 1:
            raise ValueError(f"index.html の形が変わりました（{k}か所）: {pattern}")

    put(r"<title>.*?</title>", f"<title>{esc(t['title'])}</title>")
    put(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{esc(t["desc"])}">')
    put(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{esc(url)}">')
    put(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{esc(t["title"])}">')
    put(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{esc(t["desc"])}">')
    put(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{esc(url)}">')
    if image:
        put(r'<meta property="og:image" content="[^"]*">', f'<meta property="og:image" content="{esc(image)}">')
    put(r"<body>", f'<body data-industry="{esc(ind["id"])}">')
    put(r'(?<=id="brand-sub">)[^<]*', esc(ind["label"]))
    put(r'(?<=<h1 class="topic">)[^<]*', f"{esc(INDUSTRY_NAV[ind['id']]['name'])}株の決算発表日カレンダー")
    put(r'(?<=<h2 id="flow-title">)[^<]*', esc(t["map"]))
    if "map_note" in t:
        put(r"左の会社ほど先にお金を出し、右へ発注が流れます。", esc(t["map_note"]))
    put(r"<li>エヌビディア、ブロードコム.*?</li>", f"<li>{esc(t['about'])}</li>")
    index = index.replace("解説しています（毎週月曜更新）。", "解説しています。")   # 曜日を決めて更新しているのは半導体だけ
    # メニューの行き先を、その業種のページに替える
    nav = INDUSTRY_NAV[ind["id"]]
    if "pipeline" in nav:   # 決算以外の予定も出す業種
        index = index.replace(f'<body data-industry="{ind["id"]}">', f'<body data-industry="{ind["id"]}" data-milestones>')
        put(r'<nav class="own-pages" hidden></nav>', f'<nav class="own-pages" aria-label="{esc(nav["name"])}だけのページ">{own_pages(ind["id"], "")}</nav>')
    if own_pages(ind["id"], ""):
        put(r'(?<=X（旧Twitter）</a>)\s*</div>\s*</nav>', own_menu(ind["id"], "") + "\n        </div>\n      </nav>")
    index = index.replace('<a href="news.html">AI半導体ニュース', f'<a href="news.html">{nav["news"]}')
    index = re.sub(r'href="(analysis|news|week|ranking)\.html"', rf'href="{nav["pre"]}\1.html"', index)
    index = index.replace('href="c/"', f'href="{nav["list"]}"')
    index = index.replace('href="calendar.ics"', f'href="{ind["id"]}.ics"')
    index = re.sub(r'(<a href="[^"]*" data-industry-link="[^"]*") aria-current="page"', r"\1", index)
    return index.replace(f'data-industry-link="{ind["id"]}"', f'data-industry-link="{ind["id"]}" aria-current="page"')


def build(data: dict, today: date, out: Path = OUT, docs: Path = DOCS, results: dict | None = None,
          analysis: dict | None = None, more: dict | None = None, plans: list[dict] = (), guides: list[dict] = (), stages: dict | None = None, company_notes: list[dict] = ()) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    gen_at = data.get("generated_at")
    if gen_at:
        g = datetime.fromisoformat(gen_at.replace("Z", "+00:00")).astimezone(JST)
        generated = f"{g.year}年{g.month}月{g.day}日 {g:%H:%M}"   # Windows でも動くよう %-m は使わない
    else:
        generated = f"{today.year}年{today.month}月{today.day}日"
    by_company: dict[str, list[dict]] = {}
    for e in data["events"]:
        by_company.setdefault(e["company"], []).append(e)
    nexts = {c["id"]: next_event(by_company.get(c["id"], []), today) for c in data["companies"]}

    from scraper import flash, matome   # flash.py もこのファイルの部品を使うので、ここで読む
    from scraper import drug_news, nedan   # 同じ理由で、ここで読む
    announced = drug_news.load()   # 創薬の会社の重要な発表
    vals = nedan.load(docs)
    summaries = matome.load(docs / "data" / "matome")
    flashes = flash.build(data, results or {}, docs, vals)
    latest_flash = {f["company"]: f for f in reversed(flashes)}
    written = [docs / "flash" / f"{flash.key(f)}.html" for f in flashes]
    from scraper import dividend_company, dividend_page   # 同じ理由で、ここで読む
    rights, price_day = dividend_page.load_rows(data, today, docs)
    own_right = [r for r in rights if dividend_company.wanted(r, docs)]   # 配当・優待のページを作る会社
    right_ids = {r.c["id"] for r in own_right}
    right_of = {r.c["id"]: dividend_page.panel(r, r.c["id"] in right_ids) for r in rights}
    ids, hidden = [], []   # hidden は検索に出さない会社
    members = {i: only(data, i) for i in INDUSTRY_NAV}   # 業種ごとの会社（両方に載る会社は両方に入る）
    everything = all_analysis(analysis, more)
    guide_of = {g["id"]: g for g in guides}
    note_of = {n["id"]: n for n in company_notes}
    recents = {c["id"]: recent_results(c["id"], by_company.get(c["id"], []), results or {}, today) for c in data["companies"]}
    from scraper import facts
    books = facts.load()   # 有価証券報告書の5期分の売上と純利益
    cats: dict[tuple, list[dict]] = {}
    for c in data["companies"]:
        cats.setdefault((c.get("industry", "chip"), c["category"]), []).append(c)
    soon: dict[date, list[str]] = {}   # 日付 → その日に発表する予定の会社
    for cid, e in nexts.items():
        if e and not e.get("approx"):
            soon.setdefault(place(e), []).append(cid)

    def facts_of(c: dict) -> tuple[str, str]:
        mates = [x for x in cats[(c.get("industry", "chip"), c["category"])] if x is not c]
        nxt = nexts[c["id"]]
        day = place(nxt) if nxt and not nxt.get("approx") else None
        others = set(soon.get(day, [])) - {c["id"]}
        n_own = sum("change" in x for x in recents[c["id"]])
        return (facts.growth_section(c["name"], c["category"], books.get(c["id"]), [books[x["id"]] for x in mates if x["id"] in books], c.get("industry") == "bank"),
                (facts.peer_section(c["name"], c["category"], n_own, [(x["name"], recents[x["id"]]) for x in mates]) if n_own < 4 else "")   # 4 は habit.MIN_TIMES
                + facts.days_section(c["name"], c["category"], [place(e) for e in past_events(by_company.get(c["id"], []), today) if not e.get("approx")],
                                   day, bool(day) and nxt["status"] == "confirmed", len(others), [x["name"] for x in mates if x["id"] in others]))

    for c in data["companies"]:
        peers = [(p, nexts[p["id"]]) for p in members[c.get("industry", "chip")]["companies"] if p["category"] == c["category"] and p["id"] != c["id"]]
        peers.sort(key=lambda pe: place(pe[1]) if pe[1] else date.max)
        path = out / f"{c['id']}.html"
        # 次の決算日も過去の決算もなく、書いた解説もない会社は、検索と広告の対象から外す。日付か記録が入れば自動で戻る
        summary, news = matome.section(c, summaries), drug_news.company_panel(announced, c["id"], today)
        thin = not (nexts[c["id"]] or past_events(by_company.get(c["id"], []), today) or note_of.get(c["id"]) or guide_of.get(c["id"])
                    or latest_flash.get(c["id"]) or summary or news or c["id"] in KEEP_SEARCH)
        page = company_page(c, by_company.get(c["id"], []), peers, today, generated, results, everything,
                                     share_image(out, c["id"], company_card(c, nexts[c["id"]])), latest_flash.get(c["id"]), plans, guide_of.get(c["id"]), (stages or {}).get(c["id"]), summary,
                                     [recents[p["id"]] for p, _ in peers], right_of.get(c["id"], ""), note_of.get(c["id"]), nedan.section(c, vals.get(c["id"])), news, facts_of(c))
        path.write_text(quiet(page) if thin else page, encoding="utf-8")
        hidden += [c["id"]] if thin else []
        written.append(path)
        ids.append(c["id"])
    (out / "index.html").write_text(index_page(members["chip"], nexts, generated), encoding="utf-8")
    written.append(out / "index.html")
    # 掲載をやめた会社の古いページを消す
    for old in out.glob("*.html"):
        if old.stem not in ids + ["index"] + [i["id"] for i in data.get("industries") or []]:
            old.unlink()
    for old in (out / "og").glob("*.png"):
        if old.stem not in ids and not old.stem.endswith(("week", "home", "month", "today", "tomorrow")):
            old.unlink()
    # トップ直下のページは半導体・AI。ほかの業種は名前の前に car- などを付けたページに分ける
    my_files(data, by_company, today, docs, results or {}, list(plans), {r.c["id"]: my_rights(r, r.c["id"] in right_ids, today) for r in rights})
    (docs / "my.html").write_text(my_page(len(data["companies"])), encoding="utf-8")
    written.append(docs / "my.html")
    chip = members["chip"]
    chip_results = {k: r for k, r in (results or {}).items() if r["company"] in {c["id"] for c in chip["companies"]}}
    (docs / "calendar.ics").write_text(calendar_ics(chip, today), encoding="utf-8", newline="")
    pages = []
    if data.get("industries") and (docs / "index.html").exists():
        top = (docs / "index.html").read_text(encoding="utf-8")
        (docs / "index.html").write_text(put_about(top, industry_about(chip, chip_results, nexts, today, "chip")), encoding="utf-8")

    def own_analysis(i: str) -> str:
        """その業種の決算の解説のページ。"""
        d = members[i]
        names = {c["id"]: c["name"] for c in d["companies"]}
        page = section_url("analysis.html", i)
        shared = [x for x in everything["items"] if x["page"] != page and x["done"] and x["kind"] == "earnings" and set(x["companies"]) & set(names)]
        ahead = sorted(((c, nexts[c["id"]]) for c in d["companies"] if nexts.get(c["id"])), key=lambda x: place(x[1]))[:12]
        return analysis_page((more or {}).get(i) or analysis, [f for f in flashes if f["company"] in names], names, i, shared, () if i == "chip" else ahead)

    for ind in data.get("industries") or []:
        if ind["id"] in INDUSTRY_PAGE and (docs / "index.html").exists():
            d = only(data, ind["id"])
            res = {k: r for k, r in (results or {}).items() if r["company"] in {c["id"] for c in d["companies"]}}
            top = industry_page((docs / "index.html").read_text(encoding="utf-8"), ind, len(d["companies"]), share_image(out, f"{ind['id']}-home", home_card(d, ind["id"])))
            (docs / ind["page"]).write_text(put_about(top, industry_about(d, res, nexts, today, ind["id"])), encoding="utf-8")
            own = [x for x in plans if x["industry"] == ind["id"]]
            (docs / f"{ind['id']}.ics").write_text(calendar_ics(d, today, ind["name"], own), encoding="utf-8", newline="")
            pages.append(ind["page"])
            written.append(docs / ind["page"])
            i = ind["id"]
            pre = INDUSTRY_NAV[i]["pre"]
            mine = {
                INDUSTRY_NAV[i]["list"]: index_page(d, nexts, generated, i, stages),
                f"{pre}week.html": week_page(d, res, today, generated, share_image(out, f"{pre}week", week_card(d, today, i)), i, own),
                f"{pre}ranking.html": ranking_page(d, res, today, generated, i),
            }
            if "pipeline" in INDUSTRY_NAV[i]:
                mine[f"{pre}pipeline.html"] = pipeline_page(d, own, today, generated, i)
            if (more or {}).get(i):
                mine[f"{pre}analysis.html"] = own_analysis(i)
            for path, page in mine.items():
                target = out / path.removeprefix("c/") if path.startswith("c/") else docs / path
                target.write_text(page, encoding="utf-8")
                pages.append(path)
                written.append(target)
            if (docs / f"{pre}news.html").exists():   # ニュースは scraper/news.py が作る
                pages.append(f"{pre}news.html")
    (docs / "week.html").write_text(week_page(chip, chip_results, today, generated,
                                               share_image(out, "week", week_card(chip, today))), encoding="utf-8")
    (docs / "ranking.html").write_text(ranking_page(chip, chip_results, today, generated), encoding="utf-8")
    written += [docs / "week.html", docs / "ranking.html"]
    if analysis:
        (docs / "analysis.html").write_text(own_analysis("chip"), encoding="utf-8")
        written.append(docs / "analysis.html")
    for name, make in (("about.html", about_page), ("privacy.html", privacy_page)):
        (docs / name).write_text(make(), encoding="utf-8")
        written.append(docs / name)
        pages.append(name)
    from scraper import kessan   # kessan.py もこのファイルの部品を使うので、ここで読む
    whole = kessan.build(data, results or {}, today, generated, out, docs, plans)
    pages += whole
    written += [docs / (x if x.endswith(".html") else x + "index.html") for x in whole]
    from scraper import picks   # picks.py もこのファイルの部品を使うので、ここで読む
    if picks.build(data, today, out, docs, list(plans)):
        pages.append("picks.html")
        written.append(docs / "picks.html")
    if nedan.build(data, vals, docs, nexts):   # 株価の目安で銘柄を探す
        pages.append(nedan.FILE)
        written.append(docs / nedan.FILE)
    from scraper import learn   # 同じ理由で、ここで読む
    made = learn.build(data, results or {}, today, docs)   # 決算と権利落ち日の読み物
    pages += made
    written += [docs / (x + "index.html" if x.endswith("/") else x) for x in made]
    from scraper import highlights, ipo   # 同じ理由で、ここで読む
    if data.get("industries"):
        pages.append(highlights.build(data, list(plans), today, docs))   # 注目の予定
        written.append(docs / highlights.FILE)
        made = ipo.build(data, today, docs)   # 上場予定
        pages += made
        written += [docs / x for x in made]
    days = Counter(r.last.isoformat() for r in rights if r.last >= today)
    (docs / "data" / "next.json").write_text(json.dumps(next_days(data, sorted(days.items()), today)) + "\n", encoding="utf-8")
    if dividend_page.build(rights, price_day, docs, right_ids):   # 権利落ち日カレンダー
        pages.append(dividend_page.FILE)
        written.append(docs / dividend_page.FILE)
        made = dividend_company.build(own_right, nexts, today, docs)   # 会社ごとの配当・優待のページ
        pages += made
        written += [docs / x for x in made]
    if guides:
        from scraper import guides as gd   # guides.py もこのファイルの部品を使うので、ここで読む
        made = gd.build(guides, {c["id"]: c["name"] for c in data["companies"]}, nexts, docs)
        pages += made
        written += [docs / p for p in made]
    (docs / "sitemap.xml").write_text(sitemap([i for i in ids if i not in hidden], today.isoformat(), tuple(pages) + (("analysis.html",) if analysis else ()) + tuple(f"flash/{f['company']}-{f['date']}.html" for f in flashes)), encoding="utf-8")
    return written


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    today = datetime.now(JST).date()
    results = json.loads(RESULTS.read_text(encoding="utf-8")).get("results", {}) if RESULTS.exists() else {}
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8")) if ANALYSIS.exists() else None
    plans = ms.prepare(ms.load(), today)
    (DOCS / "data" / "milestones.json").write_text(json.dumps({"items": plans}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    from scraper import guides
    items = guides.load()
    stages = guides.stage_data(items, guides.load_others())
    (DOCS / "data" / "drug_stages.json").write_text(json.dumps({**guide_art.pictures(), "items": stages}, ensure_ascii=False) + "\n", encoding="utf-8")
    written = build(data, today, results=results, analysis=analysis, plans=plans, guides=items, stages=stages, company_notes=notes.load(),
                    more=json.loads(MORE.read_text(encoding="utf-8")) if MORE.exists() else None)
    print(f"会社ごとのページを書き出しました: {len(written)} ファイル")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
