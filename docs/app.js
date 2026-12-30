// 決算カレンダーの画面。data/cal.json（earnings.json の軽い写し）を読んで描画する（ライブラリなし）。
// 表示は「週間」「月間」「業界マップ」の3つ。URLの # で切り替える。
(() => {
  "use strict";

  const DOW = ["日", "月", "火", "水", "木", "金", "土"];
  // 業種（body の data-industry）。半導体・AI は index.html、ほかの業種は scraper/pages.py が index.html から作る
  const INDUSTRY = document.body.dataset.industry || "chip";
  const STORE_KEY = "earnings-calendar-filters-v2" + (INDUSTRY === "chip" ? "" : "-" + INDUSTRY);
  const OPEN_KEY = "earnings-calendar-filters-open";   // 絞り込みを開いたままにするか
  // 日付を知らせるフォーム。末尾に会社名（コード）を付けると最初の欄に入る（scraper/pages.py の REPORT_FORM と同じ）
  const REPORT_FORM = "https://docs.google.com/forms/d/e/1FAIpQLSee21_ZZMJakWIecpdhFNKC6D8EWU0NJPmXXCcba2Y6vFDRrw/viewform?usp=pp_url&entry.1873405061=";
  const REPORT_ASK = "会社がまだ発表していない場合や、各種サービスの利用規約により、正確な日付を載せられない会社があります。正しい日付をご存じでしたら、お知らせください。";
  const VIEWS = ["week", "month", "map"];
  const FIXED_HOLIDAYS = ["01-01", "02-11", "02-23", "04-29", "05-03", "05-04", "05-05", "08-11", "11-03", "11-23"];
  const CAL_WEEKS = 8;      // 月間に並べる週の数
  const CELL_MAX = 5;       // 月間の1日に出す名前の数（これを超えたら1つ減らして「ほかN社」）
  const DAY_MAX = 7;        // 週間の1日に最初から出す会社の数
  const LIST_DAYS = 12;     // 週間に最初から出す日の数

  // 業界マップ: サプライチェーンの段階と、各分野の説明・イラスト
  const CAR_STAGES = [
    { step: "① 乗せる", cats: ["自動運転サービス"], grow: 1 },
    { step: "② つくる", cats: ["車をつくる"], grow: 1 },
    { step: "③ 頭脳と目", cats: ["車の頭脳（半導体）", "センサー・部品"], grow: 2 },
  ];
  const ROBOT_STAGES = [
    { step: "① 使う", cats: ["工場・物流の自動化"], grow: 1 },
    { step: "② つくる", cats: ["ロボットをつくる"], grow: 1 },
    { step: "③ 頭脳と体", cats: ["ロボットの頭脳と目", "関節・部品"], grow: 2 },
  ];
  const BIO_STAGES = [
    { step: "① 見つける", cats: ["バイオベンチャー"], grow: 1 },
    { step: "② 育てて売る", cats: ["国内の製薬大手", "海外の製薬大手"], grow: 2 },
    { step: "③ つくる・支える", cats: ["製造の受託・装置"], grow: 1 },
  ];
  const ENT_STAGES = [
    { step: "① 生み出す", cats: ["アニメ・キャラクター"], grow: 1 },
    { step: "② 遊ぶ・見る", cats: ["ゲーム会社", "映画・テレビ・配信"], grow: 2 },
    { step: "③ 出かけて楽しむ", cats: ["音楽・ライブ・レジャー"], grow: 1 },
  ];
  const SPACE_STAGES = [
    { step: "① 宇宙へ運ぶ", cats: ["ロケット・月探査"], grow: 1 },
    { step: "② 宇宙で働く", cats: ["衛星・宇宙データ"], grow: 1 },
    { step: "③ 国を守る", cats: ["防衛の大手", "無人機・防衛テック"], grow: 2 },
    { step: "④ 支える", cats: ["エンジン・部品・素材"], grow: 1 },
  ];
  const ENERGY_STAGES = [
    { step: "① 燃料をつくる", cats: ["石油・天然ガス・燃料", "バイオ燃料"], grow: 2 },
    { step: "② 発電する", cats: ["再エネ・蓄電池", "原子力・核融合"], grow: 2 },
    { step: "③ 届ける", cats: ["電力・ガス会社"], grow: 1 },
    { step: "④ 設備をつくる", cats: ["発電・送電の設備"], grow: 1 },
  ];
  const CYBER_STAGES = [
    { step: "① 入る人を確かめる", cats: ["認証・電子証明書"], grow: 1 },
    { step: "② 攻撃を止める", cats: ["端末・ネットワークを守る"], grow: 1 },
    { step: "③ 中身を守る", cats: ["データ・メールを守る"], grow: 1 },
    { step: "④ 見張る・まとめて引き受ける", cats: ["監視・診断・運用", "大手IT・警備"], grow: 2 },
  ];
  const QUANTUM_STAGES = [
    { step: "量子 ① 部品をそろえる", cats: ["量子を支える装置・部品"], grow: 1 },
    { step: "量子 ② 機械をつくる", cats: ["量子コンピュータをつくる"], grow: 1 },
    { step: "量子 ③ 使えるようにする", cats: ["量子のソフト・通信・暗号"], grow: 1 },
    { step: "レアアース ① 掘る・分ける", cats: ["レアアースを掘る・精製する"], grow: 1 },
    { step: "レアアース ② 磁石にする・運ぶ", cats: ["磁石・調達・リサイクル"], grow: 1 },
  ];
  const BANK_STAGES = [
    { step: "① 集めて貸す", cats: ["大手銀行", "地方銀行・ネット銀行"], grow: 2 },
    { step: "② 支払う・借りる", cats: ["カード・決済・ローン"], grow: 1 },
    { step: "③ ふやす", cats: ["証券・資産運用"], grow: 1 },
    { step: "④ 備える", cats: ["保険"], grow: 1 },
  ];
  const RETAIL_STAGES = [
    { step: "① 毎日の買い物", cats: ["スーパー・コンビニ", "ドラッグストア"], grow: 2 },
    { step: "② 暮らしの買い物", cats: ["衣料・家具・専門店"], grow: 1 },
    { step: "③ 特別な買い物・ネット", cats: ["百貨店・ネット通販"], grow: 1 },
    { step: "④ 外で食べる", cats: ["外食チェーン"], grow: 1 },
  ];
  const FOOD_STAGES = [
    { step: "① 原料をつくる", cats: ["肉・魚・食品の原料"], grow: 1 },
    { step: "② 食べ物にする", cats: ["調味料・加工食品", "お菓子・パン・乳製品"], grow: 2 },
    { step: "③ 飲む・楽しむ", cats: ["飲料・お酒・たばこ"], grow: 1 },
    { step: "④ 暮らしを整える", cats: ["日用品・化粧品"], grow: 1 },
    { step: "⑤ 店に届ける", cats: ["食品・日用品の卸"], grow: 1 },
  ];
  const REALESTATE_STAGES = [
    { step: "① 材料と機械", cats: ["建材・住宅設備・建機"], grow: 1 },
    { step: "② 建てる", cats: ["ゼネコン・土木", "設備工事・プラント"], grow: 2 },
    { step: "③ 売る・貸す", cats: ["住宅・マンション", "総合不動産・ビル"], grow: 2 },
  ];
  const TRADE_STAGES = [
    { step: "① 掘る", cats: ["資源・鉱山"], grow: 1 },
    { step: "② 買い手につなぐ", cats: ["総合商社", "専門商社"], grow: 2 },
    { step: "③ 船で運ぶ", cats: ["海運", "造船・船のエンジン"], grow: 2 },
    { step: "④ 陸で運ぶ・預ける", cats: ["物流・倉庫"], grow: 1 },
  ];
  const RAIL_STAGES = [
    { step: "① つくる・整える", cats: ["車両・機体・設備"], grow: 1 },
    { step: "② 毎日の足", cats: ["JR・地下鉄", "私鉄・バス"], grow: 2 },
    { step: "③ 遠くへ運ぶ", cats: ["航空・空港", "海外の鉄道"], grow: 2 },
    { step: "④ 泊まる・予約する", cats: ["旅行・ホテル"], grow: 1 },
  ];
  const STEEL_STAGES = [
    { step: "① 原料を集める", cats: ["原料・耐火物・鉄の流通"], grow: 1 },
    { step: "② 金属をつくる", cats: ["高炉・電炉", "アルミ・銅・チタン"], grow: 2 },
    { step: "③ 仕上げる", cats: ["特殊鋼・ステンレス", "鋼管・線材・鋳物"], grow: 2 },
    { step: "④ 製品にする", cats: ["ばね・ボルト・金属製品"], grow: 1 },
  ];
  const MEDICAL_STAGES = [
    { step: "① 調べる", cats: ["検査・診断・研究"], grow: 1 },
    { step: "② 治す機械をつくる", cats: ["国内の医療機器", "海外の医療機器"], grow: 2 },
    { step: "③ 治す・支える", cats: ["病院・介護", "医療IT・人材"], grow: 2 },
    { step: "④ 薬を届ける・支払う", cats: ["薬局・卸・医療保険"], grow: 1 },
  ];
  const SOFTWARE_STAGES = [
    { step: "① つくる道具", cats: ["AI・データ・開発の道具"], grow: 1 },
    { step: "② 仕事のソフトにする", cats: ["業務ソフト・クラウド", "設計・業界向けソフト"], grow: 2 },
    { step: "③ 会社に入れて動かす", cats: ["システム開発・コンサル"], grow: 1 },
    { step: "④ 人が使う", cats: ["パソコン・IT機器", "ネットサービス・広告・人材"], grow: 2 },
  ];
  const CHEM_STAGES = [
    { step: "① もとをつくる", cats: ["総合化学・石油化学", "産業ガス・農薬・肥料"], grow: 2 },
    { step: "② 働きを加える", cats: ["電子材料・機能材料", "塗料・香料・添加剤"], grow: 2 },
    { step: "③ 身近な形にする", cats: ["繊維・紙・包装", "ガラス・セメント・タイヤ"], grow: 2 },
  ];
  const WATER_STAGES = [
    { step: "① 設計して工事する", cats: ["設計・工事・点検"], grow: 1 },
    { step: "② 管とポンプをつくる", cats: ["水道管・継手・バルブ", "ポンプ・水の機械"], grow: 2 },
    { step: "③ きれいにして測る", cats: ["水処理・超純水", "計測・水の薬品"], grow: 2 },
    { step: "④ 届ける", cats: ["上下水道の運営"], grow: 1 },
  ];
  const MACHINE_STAGES = [
    { step: "① 工場の機械をつくる", cats: ["工作機械・産業機械"], grow: 1 },
    { step: "② 測る・部品をつくる", cats: ["電機・計測機器", "電子部品・電気の商社"], grow: 2 },
    { step: "③ 製品に仕上げる", cats: ["自動車メーカー・部品", "スポーツ・文具・楽器", "印刷・家具・その他の製品"], grow: 3 },
  ];
  const SERVICE_STAGES = [
    { step: "① 学ぶ・働く", cats: ["学習塾・教育", "人材・派遣"], grow: 2 },
    { step: "② 暮らしを楽しむ・節目", cats: ["フィットネス・美容・レジャー施設", "ブライダル・葬儀・保育"], grow: 2 },
    { step: "③ 会社と施設を支える", cats: ["警備・清掃・施設管理", "コンサル・M&A・調査"], grow: 2 },
  ];
  const TELECOM_STAGES = [
    { step: "① つくる・工事する", cats: ["通信機器・工事"], grow: 1 },
    { step: "② 設備を貸す・空からつなぐ", cats: ["鉄塔・データセンター・衛星"], grow: 1 },
    { step: "③ 携帯・ネット・番組を届ける", cats: ["国内の携帯・通信", "米国の携帯・ケーブルテレビ", "世界の携帯・通信", "テレビ・ラジオ局"], grow: 4 },
  ];
  const AUTO_STAGES = [
    { step: "① 部品をつくる", cats: ["エンジン・足まわりの部品", "内装・ランプ・電装の部品"], grow: 2 },
    { step: "② 車とバイクをつくる", cats: ["自動車メーカー", "トラック・バイク・特装車"], grow: 2 },
    { step: "③ 売る・直す・乗り換える", cats: ["タイヤ・カー用品", "中古車・販売店・レンタカー"], grow: 2 },
  ];
  const STAGES = { telecom: TELECOM_STAGES, auto: AUTO_STAGES, machine: MACHINE_STAGES, service: SERVICE_STAGES, water: WATER_STAGES, chem: CHEM_STAGES, software: SOFTWARE_STAGES, medical: MEDICAL_STAGES, steel: STEEL_STAGES, trade: TRADE_STAGES, realestate: REALESTATE_STAGES, food: FOOD_STAGES, car: CAR_STAGES, robot: ROBOT_STAGES, bio: BIO_STAGES, ent: ENT_STAGES, space: SPACE_STAGES, energy: ENERGY_STAGES, cyber: CYBER_STAGES, quantum: QUANTUM_STAGES, bank: BANK_STAGES, retail: RETAIL_STAGES, rail: RAIL_STAGES }[INDUSTRY] || [
    { step: "① 買う", cats: ["AIの買い手"], grow: 1 },
    { step: "② つなぐ・動かす", cats: ["AIサーバー・ネットワーク", "光・電線", "電力・冷却"], grow: 3 },
    { step: "③ 頭脳と記憶", cats: ["AI半導体", "メモリ・素材"], grow: 2 },
    { step: "④ つくる", cats: ["製造装置", "基板・電子部品"], grow: 2 },
  ];
  // icon は docs/img/map/ の絵の名前（拡張子なし）
  const CAT_INFO = {
    "国内の携帯・通信": {
      short: "国内の携帯・通信", sub: "ドコモ・au・ソフトバンク",
      desc: "ドコモを持つNTT、KDDI、ソフトバンクと、回線を借りて安く売る会社、マンションのネットの会社。料金の値上げと契約の数が業績を左右します。",
      icon: "cell",
    },
    "米国の携帯・ケーブルテレビ": {
      short: "米国の携帯・ケーブル", sub: "携帯の3強と光回線",
      desc: "米国の携帯の3強と、ケーブルテレビ、光回線の会社。毎月払う契約の人が何人増えたかで、決算の日に株価が動きます。",
      icon: "router",
    },
    "世界の携帯・通信": {
      short: "世界の携帯・通信", sub: "欧州・アジア・中南米",
      desc: "欧州、アジア、中南米などの通信の会社。毎月の料金が入る安定した仕事で、配当の高い会社が多い分野です。",
      icon: "globe",
    },
    "鉄塔・データセンター・衛星": {
      short: "鉄塔・データセンター・衛星", sub: "設備を貸す・空からつなぐ",
      desc: "電波の鉄塔やデータセンターを貸す会社と、衛星で通信をつなぐ会社。長い契約の家賃が入る一方、金利の動きに株価が反応します。",
      icon: "mast",
    },
    "通信機器・工事": {
      short: "通信機器・工事", sub: "基地局・光の部品・工事",
      desc: "基地局、光の部品、ルーターをつくる会社と、通信の工事の会社。AIのデータセンターをつなぐ光の機器の注文が増えています。",
      icon: "dish",
    },
    "テレビ・ラジオ局": {
      short: "テレビ・ラジオ局", sub: "番組と広告",
      desc: "テレビとラジオの局、番組をつくる機器の会社。広告が売上の柱で、選挙や大きなスポーツの大会の年に増えます。",
      icon: "tvset",
    },
    "自動車メーカー": {
      short: "自動車メーカー", sub: "乗用車",
      desc: "乗用車をつくる会社。円安と円高、米国の関税、中国での販売、電気自動車への投資が利益に響きます。",
      icon: "coupe",
    },
    "トラック・バイク・特装車": {
      short: "トラック・バイク", sub: "トラック・二輪・特装車",
      desc: "トラック、バイク、キャンピングカー、消防車などの会社。トラックは荷物の量、バイクはインドと東南アジアの販売で動きます。",
      icon: "moto",
    },
    "エンジン・足まわりの部品": {
      short: "エンジン・足まわり", sub: "走る・止まるの部品",
      desc: "エンジン、変速機、ブレーキ、サスペンションの部品の会社。取引先の自動車メーカーの生産の台数が、そのまま売上に響きます。",
      icon: "brake",
    },
    "内装・ランプ・電装の部品": {
      short: "内装・ランプ・電装", sub: "ハンドル・ランプ・シート",
      desc: "シート、ランプ、ハンドル、エアバッグ、配線など、車の内と外の部品の会社。新しい車種に採用されると、数年続けて売上になります。",
      icon: "swheel",
    },
    "タイヤ・カー用品": {
      short: "タイヤ・カー用品", sub: "交換の部品と用品の店",
      desc: "タイヤと、交換の部品やカー用品の店の会社。長く乗る人が増えると、修理と交換の部品がよく売れます。",
      icon: "tyre",
    },
    "中古車・販売店・レンタカー": {
      short: "中古車・販売店", sub: "売る・貸す・競りにかける",
      desc: "新車と中古車を売る店、オークション、レンタカー、駐車場の会社。中古車の値段と、車を買うローンの金利で動きます。",
      icon: "saletag",
    },
    "工作機械・産業機械": {
      short: "工作機械・産業機械", sub: "工場で使う機械",
      desc: "工場で使う機械の会社。金属を削る工作機械、包装や食品の機械、農業の機械、電動工具など。企業の設備の投資が増えると受注が伸びます。",
      icon: "mtool",
    },
    "電機・計測機器": {
      short: "電機・計測機器", sub: "測る・動かす",
      desc: "工場を動かす制御の機器と、ものを測る装置、カメラや音響の機器の会社。自動化と品質の検査の需要で動きます。",
      icon: "gauge",
    },
    "電子部品・電気の商社": {
      short: "電子部品・商社", sub: "コネクター・コンデンサー",
      desc: "コネクターやコンデンサーなどの電子部品をつくる会社と、部品を仕入れて売る商社。車とスマホの生産の量が業績を左右します。",
      icon: "pcb",
    },
    "自動車メーカー・部品": {
      short: "自動車・部品", sub: "車とバイクと部品",
      desc: "車とバイクをつくる会社と、シートやランプ、エンジンの部品をつくる会社。円安と、米国やインドの販売が利益に響きます。",
      icon: "piston",
    },
    "スポーツ・文具・楽器": {
      short: "スポーツ・文具・楽器", sub: "靴・ペン・ピアノ",
      desc: "靴やゴルフ、釣りの道具、ペンやノート、楽器の会社。海外で人気のブランドを持つ会社が多い分野です。",
      icon: "racket",
    },
    "印刷・家具・その他の製品": {
      short: "印刷・家具・その他", sub: "オフィスと暮らしの道具",
      desc: "印刷、オフィスの家具、時計、家電など、暮らしと仕事の道具をつくる会社です。",
      icon: "chair",
    },
    "学習塾・教育": {
      short: "学習塾・教育", sub: "学ぶ",
      desc: "学習塾と、大人の学び直し、英会話の会社。子どもの数は減る一方で、1人あたりの教育費は増えています。",
      icon: "gcap",
    },
    "人材・派遣": {
      short: "人材・派遣", sub: "働く",
      desc: "働く人を企業に紹介したり、派遣したりする会社。人手不足と景気の動きが業績を左右します。",
      icon: "people",
    },
    "フィットネス・美容・レジャー施設": {
      short: "フィットネス・美容", sub: "体を動かす・整える・遊ぶ",
      desc: "スポーツクラブ、美容室、温浴施設、スキー場、遊園地の会社。会員の数と天気が業績に響きます。",
      icon: "dumbbell",
    },
    "ブライダル・葬儀・保育": {
      short: "ブライダル・葬儀・保育", sub: "人生の節目と子育て",
      desc: "結婚式、葬儀、保育所、写真館など、人生の節目と子育てを支える会社。高齢化で葬儀の件数は増えています。",
      icon: "ring",
    },
    "警備・清掃・施設管理": {
      short: "警備・清掃・施設管理", sub: "守る・きれいにする",
      desc: "警備、ビルの清掃、害虫の駆除、給食など、会社と施設を裏側から支える会社。景気に左右されにくい仕事です。",
      icon: "broom",
    },
    "コンサル・M&A・調査": {
      short: "コンサル・M&A・調査", sub: "会社の相談相手",
      desc: "経営の相談、会社の売買の仲介、イベント、情報の調査の会社。後継ぎのいない会社が増え、M&Aの需要が続いています。",
      icon: "brief",
    },
    "水処理・超純水": {
      short: "水処理・超純水", sub: "浄水場・下水・半導体の水",
      desc: "水をきれいにする設備と薬品の会社。浄水場や下水処理場のほか、半導体の工場で使う、不純物をほとんど含まない超純水の装置もつくります。",
      icon: "wplant",
    },
    "水道管・継手・バルブ": {
      short: "水道管・バルブ", sub: "水を運ぶ管と部品",
      desc: "水を運ぶ管と、つなぐ継手、流れを止めるバルブの会社。古い水道管と下水管の取り替えが需要になります。",
      icon: "wpipe",
    },
    "ポンプ・水の機械": {
      short: "ポンプ・水の機械", sub: "くみ上げ・排水・淡水化",
      desc: "水をくみ上げて送るポンプや、熱や圧力を扱う機械の会社。雨水の排水、下水、海水を真水にする施設で使われます。",
      icon: "wpump",
    },
    "計測・水の薬品": {
      short: "計測・水の薬品", sub: "メーター・水質・消毒",
      desc: "水道メーターや水質を測る装置と、消毒などに使う薬品の会社。自動で検針するスマートメーターが広がっています。",
      icon: "wmeter",
    },
    "設計・工事・点検": {
      short: "設計・工事・点検", sub: "上下水道をつくる・直す",
      desc: "上下水道の設計と工事、古い管の点検をする会社。国や自治体の予算と、点検の決まりの変更で仕事の量が変わります。",
      icon: "crane",
    },
    "上下水道の運営": {
      short: "上下水道の運営", sub: "水を届ける会社",
      desc: "水道と下水道を動かし、料金を受け取る会社。海外では株式を上場した会社が多く、料金の改定と設備への投資が見どころです。",
      icon: "faucet",
    },
    "総合化学・石油化学": {
      short: "総合化学・石油化学", sub: "プラスチックやゴムのもと",
      desc: "石油からできるナフサなどを原料に、プラスチックやゴムのもとをつくる会社。原料の値段と、製品との値段の差で利益が大きく動きます。",
      icon: "flask",
    },
    "電子材料・機能材料": {
      short: "電子材料・機能材料", sub: "半導体・電池・画面向け",
      desc: "半導体や電子基板、ディスプレー、電池に使う特別な薬品とフィルムの会社。AI向けの半導体が増えると売上が伸びやすい分野です。",
      icon: "froll",
    },
    "塗料・香料・添加剤": {
      short: "塗料・香料・添加剤", sub: "インキや接着剤も",
      desc: "塗料、インキ、香料、洗剤や樹脂に混ぜる薬品をつくる会社。値上げが通るかと、住宅や自動車の動きが見どころです。",
      icon: "paint",
    },
    "産業ガス・農薬・肥料": {
      short: "産業ガス・農薬・肥料", sub: "酸素・窒素・水素も",
      desc: "工場や病院に酸素や窒素を届ける会社と、農薬・肥料の会社。ガスは安定した利益、農薬と肥料は穀物の値段と季節が見どころです。",
      icon: "gascyl",
    },
    "繊維・紙・包装": {
      short: "繊維・紙・包装", sub: "段ボール・缶・フィルム",
      desc: "服や車に使う繊維、紙、段ボール、缶やフィルムの包装をつくる会社。段ボールの量は景気の目安にもなります。",
      icon: "carton",
    },
    "ガラス・セメント・タイヤ": {
      short: "ガラス・セメント・タイヤ", sub: "セラミック・炭素も",
      desc: "ガラス、セメント、セラミック、炭素製品、タイヤやゴム製品の会社。建設と自動車の動き、燃料の値段で利益が変わります。",
      icon: "tire",
    },
    "国内の医療機器": {
      short: "国内の医療機器", sub: "内視鏡・カテーテルなど",
      desc: "内視鏡のオリンパス、カテーテルのテルモなど、世界で売れる医療機器をつくる日本の会社。海外の売上が多く、円相場と品質の問題が材料になります。",
      icon: "syringe",
    },
    "海外の医療機器": {
      short: "海外の医療機器", sub: "心臓・関節・画像の機器",
      desc: "心臓の機器、人工関節、手術ロボット、画像の機器の大手。新しい製品の承認と、手術の件数が見どころです。",
      icon: "scanner",
    },
    "検査・診断・研究": {
      short: "検査・診断・研究", sub: "血液・遺伝子の検査",
      desc: "血液や遺伝子を調べる会社と、研究所の機器の会社。感染症の流行と、がんの検査の広がりで利益が動きます。",
      icon: "microscope",
    },
    "医療IT・人材": {
      short: "医療IT・人材", sub: "医師向けサイト・電子カルテ",
      desc: "医師向けの情報サイト、電子カルテ、遠隔の診療、看護師の紹介などの会社。国の医療のデジタル化が追い風です。",
      icon: "medpc",
    },
    "病院・介護": {
      short: "病院・介護", sub: "老人ホーム・透析の施設も",
      desc: "病院や老人ホーム、透析の施設などを運営する会社。国が決める診療報酬・介護報酬と、人手の確保が利益を左右します。",
      icon: "hospital",
    },
    "薬局・卸・医療保険": {
      short: "薬局・卸・医療保険", sub: "米国の保険の大手も",
      desc: "薬と医療用品を届ける会社、調剤薬局、米国の医療保険の大手。薬の値段の見直しと、米国の公的な保険の支払いが材料です。",
      icon: "med",
    },
    "高炉・電炉": {
      short: "高炉・電炉", sub: "鉄をつくる会社",
      desc: "鉄鉱石と石炭から鉄をつくる高炉の会社と、鉄スクラップを電気で溶かす電炉の会社。鋼材の値段と原料の値段の差が利益になります。",
      icon: "factory",
    },
    "特殊鋼・ステンレス": {
      short: "特殊鋼・ステンレス", sub: "さびにくい・強い鋼",
      desc: "ニッケルやクロムなどを混ぜて、さびにくさや強さを高めた鋼の会社。自動車、航空機、半導体の工場で使われます。",
      icon: "coil",
    },
    "鋼管・線材・鋳物": {
      short: "鋼管・線材・鋳物", sub: "パイプ・ロープ・鋳物",
      desc: "鉄をパイプや線にしたり、型に流して部品にしたりする会社。水道、橋、石油の井戸、自動車などに使われます。",
      icon: "pipes",
    },
    "アルミ・銅・チタン": {
      short: "アルミ・銅・チタン", sub: "鉄以外の金属",
      desc: "鉄以外の金属をつくり、加工する会社。飲み物の缶、航空機、電線などに使われ、アルミや銅の値段で利益が動きます。",
      icon: "ingot",
    },
    "ばね・ボルト・金属製品": {
      short: "金属製品", sub: "ばね・ねじ・缶・車体",
      desc: "金属を加工して、ばね、ねじ、車体の骨組み、缶、工具などをつくる会社。自動車と建設の需要、材料の値上がりが見どころです。",
      icon: "screw",
    },
    "原料・耐火物・鉄の流通": {
      short: "原料・耐火物・流通", sub: "石炭・スクラップ・商社",
      desc: "製鉄用の石炭やコークス、炉の内側の耐火物、鉄スクラップ、鋼材の商社。製鉄所がどれだけ動くかで売上が変わります。",
      icon: "ore",
    },
    "車両・機体・設備": {
      short: "車両・機体・設備", sub: "",
      desc: "鉄道の車両や飛行機、信号などの設備をつくる会社。受注の残りと、納める時期で売上が動きます。",
      icon: "tram",
    },
    "JR・地下鉄": {
      short: "JR・地下鉄", sub: "",
      desc: "新幹線や在来線、地下鉄を走らせる会社。乗る人の数と、駅ビル・不動産の利益が見どころです。",
      icon: "train",
    },
    "私鉄・バス": {
      short: "私鉄・バス", sub: "",
      desc: "私鉄とバスの会社。運賃のほか、沿線の不動産や百貨店・ホテルの利益も大きい会社が多くあります。",
      icon: "bus",
    },
    "航空・空港": {
      short: "航空・空港", sub: "",
      desc: "航空会社と空港の会社。席の埋まり具合と、燃料の値段・為替で利益が動きます。",
      icon: "plane",
    },
    "海外の鉄道": {
      short: "海外の鉄道", sub: "",
      desc: "海外の鉄道会社。運ぶ荷物の量や乗る人の数と、運賃の値上げが見どころです。",
      icon: "loco",
    },
    "旅行・ホテル": {
      short: "旅行・ホテル", sub: "",
      desc: "旅行の予約サイト、ホテル、クルーズ船の会社。予約の数と、1泊あたりの値段が見どころです。",
      icon: "suitcase",
    },
    "総合商社": {
      short: "総合商社", sub: "5大商社など",
      desc: "資源から食品、発電、コンビニまで何でも手がける大きな商社。銅や鉄鉱石の値段と円相場で利益が動き、自社株買いも注目されます。",
      icon: "globe",
    },
    "専門商社": {
      short: "専門商社", sub: "鉄・化学・電子部品・薬",
      desc: "鉄、化学品、機械、電子部品、薬など、決まった分野の品物を仕入れて売る会社。配当が高めの会社が多くあります。",
      icon: "boxes",
    },
    "海運": {
      short: "海運", sub: "コンテナ・タンカー",
      desc: "コンテナや鉄鉱石、原油、自動車を船で運ぶ会社。運賃の上げ下げと、スエズ運河などの通りやすさで利益が大きく変わります。",
      icon: "ship",
    },
    "造船・船のエンジン": {
      short: "造船・船のエンジン", sub: "舶用の機器も",
      desc: "船と、船のエンジンや機器をつくる会社。注文は数年先まで埋まり、国の支援と鉄の値段が見どころです。",
      icon: "anchor",
    },
    "物流・倉庫": {
      short: "物流・倉庫", sub: "宅配・港の荷役も",
      desc: "荷物の配達、倉庫、港の荷役、輸出入の手配をする会社。運賃の値上げと人件費、企業どうしの買収が材料です。",
      icon: "truck",
    },
    "資源・鉱山": {
      short: "資源・鉱山", sub: "鉄鉱石・銅・金・石炭",
      desc: "鉄鉱石、銅、金、石炭を掘る会社。日本の商社も同じ鉱山に出資していて、資源の値段で一緒に動きやすくなります。",
      icon: "ore",
    },
    "総合不動産・ビル": {
      short: "総合不動産・ビル", sub: "駐車場・モールも",
      desc: "オフィスビルや商業施設を持って貸し、街の再開発を手がける会社。借金が多いので、金利と賃料の値上げで株価が動きます。",
      icon: "blds",
    },
    "住宅・マンション": {
      short: "住宅・マンション", sub: "賃貸・中古も",
      desc: "家やマンションを建てて売る会社と、賃貸を管理する会社。住宅ローンの金利と、材料や土地の値段が利益に響きます。",
      icon: "house",
    },
    "ゼネコン・土木": {
      short: "ゼネコン・土木", sub: "設計も",
      desc: "ビル、工場、道路、トンネルなどの工事をまとめて請け負う会社。工事の利益率と、受注した工事の残りの量が見どころです。",
      icon: "crane",
    },
    "設備工事・プラント": {
      short: "設備工事・プラント", sub: "空調・電気・通信",
      desc: "空調、電気、通信の工事と、工場を建てる会社。データセンターと半導体の工場の建設で、仕事が増えています。",
      icon: "factory",
    },
    "建材・住宅設備・建機": {
      short: "建材・設備・建機", sub: "セメント・塗料も",
      desc: "窓、トイレ、エアコン、セメント、塗料、建設機械の会社。新築の家の数と、米国の住宅市場が売上を左右します。",
      icon: "hammer",
    },
    "スーパー・コンビニ": {
      short: "スーパー・コンビニ", sub: "ディスカウント含む",
      desc: "毎日の食品と日用品を売る会社。値上げ、お米や電気の値段、食品の消費税の引き下げが利益に響きます。",
      icon: "shop",
    },
    "ドラッグストア": {
      short: "ドラッグストア", sub: "調剤薬局も",
      desc: "薬と化粧品に加えて、食品でも客を集める会社。合併と、国が決める薬の値段の見直しが大きな材料です。",
      icon: "med",
    },
    "衣料・家具・専門店": {
      short: "衣料・家具・専門店", sub: "家電・中古品も",
      desc: "服、家具、家電、ホームセンター、中古品などの店。毎月の売上の発表と円相場で、株価がよく動きます。",
      icon: "shirt",
    },
    "百貨店・ネット通販": {
      short: "百貨店・ネット通販", sub: "フリマアプリも",
      desc: "百貨店は訪日客と高額品、ネット通販は取扱高の伸びが見どころ。株高のときに高額品が売れやすくなります。",
      icon: "bag",
    },
    "外食チェーン": {
      short: "外食チェーン", sub: "",
      desc: "回転ずし、牛丼、ファミレス、カフェなどの会社。客の数、食材と人件費、海外の出店が利益を左右します。",
      icon: "bowl",
    },
    "量子コンピュータをつくる": {
      short: "量子コンピュータ", sub: "",
      desc: "量子コンピュータの機械を作る会社。専業の会社は売上がまだ小さく、国の支援や技術の発表で株価が大きく動きます。",
      icon: "quant",
    },
    "量子のソフト・通信・暗号": {
      short: "ソフト・通信・暗号", sub: "量子向け",
      desc: "量子コンピュータを使うためのソフトと、量子の時代に備える通信と暗号の会社。日本では、ほかの事業が本業の会社が多い分野です。",
      icon: "atom",
    },
    "量子を支える装置・部品": {
      short: "装置・部品", sub: "量子向け",
      desc: "レーザー、冷凍機、計測器など、量子コンピュータを組み立てるのに欠かせない道具の会社。どの方式が勝っても仕事が入りやすい分野です。",
      icon: "gear",
    },
    "レアアースを掘る・精製する": {
      short: "掘る・精製する", sub: "レアアース",
      desc: "鉱山や深い海からレアアースを掘り、使える形に分ける会社。中国の輸出規制と、南鳥島の開発のニュースで動きます。",
      icon: "ore",
    },
    "磁石・調達・リサイクル": {
      short: "磁石・調達・再利用", sub: "レアアース",
      desc: "レアアースで強い磁石を作る会社、海外から運ぶ商社、使い終わった製品から取り出す会社です。",
      icon: "magnet",
    },
    "大手銀行": {
      short: "大手銀行", sub: "",
      desc: "国の金利の影響をいちばん受けやすい、規模の大きな銀行グループ。金利が上がると貸し出しの利息が増えます。",
      icon: "bank",
    },
    "地方銀行・ネット銀行": {
      short: "地銀・ネット銀行", sub: "",
      desc: "地域の会社や家庭にお金を貸す銀行と、店舗を持たないネットの銀行。県をまたぐ統合が続いています。",
      icon: "coins",
    },
    "保険": {
      short: "保険", sub: "損害保険と生命保険",
      desc: "事故や災害に備える損害保険と、生命保険の会社。集めた保険料の運用と、大きな災害の支払いで利益が動きます。",
      icon: "umbrella",
    },
    "証券・資産運用": {
      short: "証券・運用", sub: "取引所も",
      desc: "株の売買の仲介や会社の上場の手伝い、お金の運用を行う会社と取引所。株の売買が増えると手数料が増えます。",
      icon: "chart",
    },
    "カード・決済・ローン": {
      short: "カード・ローン", sub: "リースも",
      desc: "買い物の支払い、分割払い、ローン、リースの会社。使われた金額と、返せない人の割合が業績を左右します。",
      icon: "card",
    },
    "端末・ネットワークを守る": {
      short: "端末・ネットワーク", sub: "",
      desc: "パソコンやサーバー、会社の通信を攻撃から守る会社。大きな事件や国の警告が出ると、まとめて動きやすい分野です。",
      icon: "laptop",
    },
    "認証・電子証明書": {
      short: "認証・電子証明書", sub: "",
      desc: "ログインする人や端末、サイトが本物かを確かめる会社。量子コンピュータに備える新しい暗号への切り替えも関わります。",
      icon: "key",
    },
    "データ・メールを守る": {
      short: "データ・メール", sub: "",
      desc: "データの控えと復旧、情報の持ち出し対策、メールの守りの会社。ランサムウェアの被害が増えると注目されます。",
      icon: "mail",
    },
    "監視・診断・運用": {
      short: "監視・診断・運用", sub: "弱点の検査など",
      desc: "システムの弱点を探し、24時間見張り、事故の対応を手伝う会社。国の仕事を受ける会社も多い分野です。",
      icon: "loupe",
    },
    "大手IT・警備": {
      short: "大手IT・警備", sub: "",
      desc: "通信、IT、警備の大手で、セキュリティの大きな事業や子会社を持つ会社。決算はほかの事業の影響が大きくなります。",
      icon: "shield",
    },
    "電力・ガス会社": {
      short: "電力・ガス会社", sub: "",
      desc: "電気とガスを届ける会社。燃料の値段、原発の稼働、データセンターの新設で利益が動きます。",
      icon: "bulb",
    },
    "原子力・核融合": {
      short: "原子力・核融合", sub: "小型炉・ウランなど",
      desc: "原発の部品と保守、小型原子炉、ウラン、核融合の会社。許認可や再稼働の進み具合で株価が動きます。",
      icon: "nuclear",
    },
    "発電・送電の設備": {
      short: "発電・送電の設備", sub: "タービン・変圧器など",
      desc: "ガスタービン、変圧器、配電盤、電気工事の会社。電力会社とデータセンターの投資が、受注と売上になります。",
      icon: "pylon",
    },
    "再エネ・蓄電池": {
      short: "再エネ・蓄電池", sub: "",
      desc: "太陽光、風力、地熱と、電気をためる電池の会社。国の補助と金利の影響を受けやすい分野です。",
      icon: "wind",
    },
    "石油・天然ガス・燃料": {
      short: "石油・天然ガス・燃料", sub: "",
      desc: "原油、天然ガス、LNG、水素などの燃料の会社。原油とガスの値段がそのまま利益に響きます。",
      icon: "drop",
    },
    "バイオ燃料": {
      short: "バイオ燃料", sub: "エタノール・SAFなど",
      desc: "トウモロコシ、植物油、廃油、ごみや牛のふんのガスなどから燃料をつくる会社。国の混合の義務と税の優遇、原料の値段が業績を左右します。",
      icon: "biofuel",
    },
    "ゲーム会社": {
      short: "ゲーム会社", sub: "家庭用・スマホなど",
      desc: "家庭用ゲームとスマホゲームの会社。新作の発売日と最初の売れ行きで、株価が大きく動きます。",
      icon: "pad",
    },
    "アニメ・キャラクター": {
      short: "アニメ・キャラクター", sub: "漫画・グッズなど",
      desc: "作品とキャラクターを生み出す会社。人気が出ると、グッズ、ゲーム、海外への使用権で長く稼げます。",
      icon: "bear",
    },
    "映画・テレビ・配信": {
      short: "映画・テレビ・配信", sub: "",
      desc: "映画会社、テレビ局、動画配信の会社。ヒット作の有無、会員の数、広告の売上が決算を左右します。",
      icon: "film",
    },
    "音楽・ライブ・レジャー": {
      short: "音楽・ライブ・レジャー", sub: "テーマパークも",
      desc: "音楽、ライブ、カラオケ、テーマパークの会社。入場者の数と、1人が使う金額が見どころです。",
      icon: "note",
    },
    "ロケット・月探査": {
      short: "ロケット・月探査", sub: "打ち上げ・月着陸",
      desc: "ロケットを打ち上げる会社と、月着陸船や宇宙ごみの除去など宇宙で新しい仕事をつくる会社です。打ち上げの成否で株価が大きく動きます。",
      icon: "rocket",
    },
    "衛星・宇宙データ": {
      short: "衛星・宇宙データ", sub: "通信・地球の観測",
      desc: "通信や地球の観測をする衛星をつくり、動かす会社。衛星の数と、国や企業との契約が業績を決めます。",
      icon: "satellite",
    },
    "防衛の大手": {
      short: "防衛の大手", sub: "戦闘機・軍艦など",
      desc: "戦闘機、軍艦、ミサイルなどをつくる大きな会社。国の防衛費と受注残が業績の目安です。宇宙の仕事も持つ会社が多い分野です。",
      icon: "shield",
    },
    "無人機・防衛テック": {
      short: "無人機・防衛テック", sub: "ドローン・AI",
      desc: "無人機（ドローン）や、防衛に使うAIと電子機器の会社。小型株が多く、受注のニュースで大きく動きます。",
      icon: "drone",
    },
    "エンジン・部品・素材": {
      short: "エンジン・部品・素材", sub: "チタン・固体燃料など",
      desc: "ロケットや航空機のエンジン、チタンや炭素繊維、固体燃料などを作る会社。日本企業が強い分野です。",
      icon: "turbine",
    },
    "国内の製薬大手": {
      short: "国内の製薬大手", sub: "",
      desc: "日本の製薬会社。いまの主力薬の売れ行きと、次の薬の承認や治験の結果で株価が動きます。",
      icon: "capsule",
    },
    "海外の製薬大手": {
      short: "海外の製薬大手", sub: "",
      desc: "米国や欧州の製薬会社。肥満症やがんの薬の売れ行きと、有望な薬の買収が注目されます。",
      icon: "capsules",
    },
    "バイオベンチャー": {
      short: "バイオベンチャー", sub: "新しい薬の種",
      desc: "新しい薬の種を見つけて育てる会社。赤字の会社が多く、決算よりも治験の結果や承認で大きく動きます。",
      icon: "lab",
    },
    "製造の受託・装置": {
      short: "製造の受託・装置", sub: "",
      desc: "薬の製造や治験を請け負う会社と、その装置・材料の会社です。",
      icon: "vials",
    },
    "AIの買い手": {
      short: "AIの買い手", sub: "クラウド・AI企業",
      desc: "データセンターに投資する側。設備投資の見通しが、右側すべての需要の目安になります。",
      icon: "cloud",
    },
    "AIサーバー・ネットワーク": {
      short: "サーバー・ネットワーク", sub: "",
      desc: "サーバーを組み立て、つなぐ会社。買い手の投資が最初に売上になる層です。",
      icon: "racks",
    },
    "光・電線": {
      short: "光・電線", sub: "",
      desc: "サーバー同士や建物をつなぐ光ファイバーと電線。",
      icon: "fiber",
    },
    "電力・冷却": {
      short: "電力・冷却", sub: "",
      desc: "データセンターの電源と冷却設備。",
      icon: "bolt",
    },
    "AI半導体": {
      short: "AI半導体", sub: "",
      desc: "GPUや専用チップを設計・製造する会社。",
      icon: "chip",
    },
    "メモリ・素材": {
      short: "メモリ・素材", sub: "",
      desc: "HBMなどのメモリと、ウエハーや化学材料。",
      icon: "memory",
    },
    "製造装置": {
      short: "製造装置", sub: "",
      desc: "チップを作る・検査する装置。日本企業が強い分野で、チップメーカーの設備投資が売上になります。",
      icon: "fab",
    },
    "基板・電子部品": {
      short: "基板・電子部品", sub: "",
      desc: "チップを載せる基板と、その材料・部品。",
      icon: "pcb",
    },
    "自動運転サービス": {
      short: "自動運転サービス", sub: "無人タクシーなど",
      desc: "無人タクシーや運転ソフトを手がける会社。サービスの広がりが、右側の需要の目安になります。",
      icon: "robotaxi",
    },
    "車をつくる": {
      short: "車をつくる", sub: "",
      desc: "自動運転や運転支援の機能を車に載せて売る会社。",
      icon: "cars",
    },
    "車の頭脳（半導体）": {
      short: "車の頭脳（半導体）", sub: "",
      desc: "周りを見て判断し、車を動かすための半導体の会社。",
      icon: "chip",
    },
    "センサー・部品": {
      short: "センサー・部品", sub: "",
      desc: "カメラ、ライト、地図など、車の目になる部品やデータの会社。",
      icon: "lens",
    },
    "ロボットをつくる": {
      short: "ロボットをつくる", sub: "人型・産業用など",
      desc: "人型ロボットや産業用ロボット、手術支援ロボットを作る会社。受注の伸びが、右側の部品の需要の目安になります。",
      icon: "robot",
    },
    "工場・物流の自動化": {
      short: "工場・物流の自動化", sub: "",
      desc: "工場や倉庫の機械とロボットをまとめて動かす会社。企業の設備投資がそのまま売上になります。",
      icon: "arm",
    },
    "関節・部品": {
      short: "関節・部品", sub: "減速機・モーターなど",
      desc: "減速機、モーター、ベアリングなど、ロボットの関節を動かす部品の会社。日本企業が強い分野です。",
      icon: "gear",
    },
    "ロボットの頭脳と目": {
      short: "ロボットの頭脳と目", sub: "AI・センサーなど",
      desc: "周りを見て、考えて動くための半導体、AI、センサーの会社。",
      icon: "lens",
    },
    "飲料・お酒・たばこ": {
      short: "飲料・お酒・たばこ", sub: "コーヒー・水も",
      desc: "お茶、ビール、たばこなどの会社。値上げのあとに売れる量が減らないかと、天気、税金の変更が利益を動かします。",
      icon: "bottle",
    },
    "調味料・加工食品": {
      short: "調味料・加工食品", sub: "即席めん・冷凍食品",
      desc: "しょうゆ、即席めん、冷凍食品などの会社。原料の値段と円安を、値上げで取り戻せるかが見どころです。",
      icon: "bowl",
    },
    "お菓子・パン・乳製品": {
      short: "お菓子・パン・乳製品", sub: "チョコ・アイスも",
      desc: "チョコレート、スナック、パン、牛乳、ヨーグルトの会社。カカオ、小麦、お米の値段が利益を左右します。",
      icon: "donut",
    },
    "肉・魚・食品の原料": {
      short: "肉・魚・食品の原料", sub: "小麦粉・油・砂糖も",
      desc: "肉、魚、小麦粉、油、砂糖、種などの会社。穀物や魚の相場と、国が決める小麦の値段に業績が左右されます。",
      icon: "fish",
    },
    "日用品・化粧品": {
      short: "日用品・化粧品", sub: "洗剤・おむつも",
      desc: "洗剤、おむつ、化粧品の会社。値上げと、中国や訪日客への売れ行きが株価を動かします。",
      icon: "pump",
    },
    "食品・日用品の卸": {
      short: "食品・日用品の卸", sub: "店へ届ける会社",
      desc: "メーカーと店の間で、食品や日用品を集めて届ける会社。利益の幅がうすく、値上げと配送の費用が業績を左右します。",
      icon: "truck",
    },
    "業務ソフト・クラウド": {
      short: "業務ソフト・クラウド", sub: "会計・営業・人事など",
      desc: "会計や営業、人事の仕事を、ネット上で使えるようにするソフトの会社。毎月の利用料が積み上がるため、解約の少なさと、AIに仕事を取られないかが見どころです。",
      icon: "cloud",
    },
    "設計・業界向けソフト": {
      short: "設計・業界向けソフト", sub: "半導体の設計・建設・医療など",
      desc: "半導体や建物の設計、銀行、病院、役所など、決まった仕事に欠かせないソフトの会社。他社に乗りかえにくく、業績が安定しやすい分野です。",
      icon: "gear",
    },
    "AI・データ・開発の道具": {
      short: "AI・データ・開発の道具", sub: "データの管理・AIの応対も",
      desc: "会社のデータを集めて分析したり、アプリを開発したりする道具の会社。AIの利用が増えるほど、使われる量が伸びます。",
      icon: "chart",
    },
    "システム開発・コンサル": {
      short: "システム開発・コンサル", sub: "SIer・事務の代行も",
      desc: "会社や役所のシステムをつくり、動かし続ける会社。受注の残りと、技術者の人数と給料が利益を左右します。",
      icon: "racks",
    },
    "ネットサービス・広告・人材": {
      short: "ネットサービス・広告・人材", sub: "アプリ・求人サイトも",
      desc: "アプリやSNS、ネット広告、求人サイトの会社。景気と広告費、利用者の数で業績が動きます。",
      icon: "globe",
    },
    "パソコン・IT機器": {
      short: "パソコン・IT機器", sub: "スマホ・複合機・通信機器も",
      desc: "iPhoneやパソコン、プリンター、データの保管装置の会社。メモリーの値段と関税、円相場が利益を動かします。",
      icon: "laptop",
    },
  };

  const state = {
    data: null,
    companies: {},
    view: "month",
    market: "all",            // all / JP / US / INTL（米日以外の海外）
    categories: new Set(),    // 空なら全分野
    calStart: null,           // 月間の最初の日（日曜日）
    listStart: null,          // 週間の最初の日
    listDays: LIST_DAYS,      // 週間に出す日の数（「この先の予定」で増える）
    selDay: null,             // 月間で開いている日（YYYY-MM-DD）
    mapCat: "製造装置",        // null ならすべてのカテゴリ
    favs: new Set(),          // マイ銘柄に入れた会社
    closed: [],               // 東京市場が休みの平日（docs/data/closed.json）
    famous: [],               // 混む日に先に出す会社の順（docs/data/famous.json）
    favOnly: false,           // マイ銘柄だけ表示
    stages: null,             // 中心の薬の今の段階（docs/data/drug_stages.json。創薬だけ）
    milestones: [],           // 決算以外の予定（docs/data/milestones.json。創薬だけ）
    show: "all",              // all / earnings / milestones（決算以外の予定がある業種だけで使う）
  };

  // ---------- 小さな道具 ----------
  const $ = (id) => document.getElementById(id);
  const $$ = (sel) => [...document.querySelectorAll(sel)];
  const pad = (n) => String(n).padStart(2, "0");
  const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
  const todayJST = () => {
    // 見る人がどの国にいても「日本の今日」を基準にする
    const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tokyo" }).format(new Date());
    return new Date(parts + "T00:00:00");
  };
  const parse = (s) => new Date(s.slice(0, 10) + "T00:00:00");
  const md = (d) => `${d.getMonth() + 1}/${d.getDate()}`;
  const mdw = (d) => `${md(d)}（${DOW[d.getDay()]}）`;
  const fmtDate = (s) => mdw(parse(s));
  const mondayOf = (d) => addDays(d, -((d.getDay() + 6) % 7));
  const sundayOf = (d) => addDays(d, -d.getDay());
  const daysBetween = (a, b) => Math.round((b - a) / 86400000);
  const el = (tag, attrs = {}, ...children) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k === "html") n.innerHTML = v; // 固定のイラスト（SVG）だけに使う
      else if (k === "style") n.style.cssText = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v);
    }
    for (const c of children.flat()) if (c != null && c !== false) n.append(c);
    return n;
  };

  // 日本の祝日（カレンダーの数字を赤くするため）。決まった日・第N月曜・春分と秋分・振替休日
  const nthMonday = (d, m, n) => d.getMonth() + 1 === m && d.getDay() === 1 && Math.ceil(d.getDate() / 7) === n;
  const equinox = (y, base) => Math.floor(base + 0.242194 * (y - 1980) - Math.floor((y - 1980) / 4));
  const namedHoliday = (d) => FIXED_HOLIDAYS.includes(ymd(d).slice(5))
    || nthMonday(d, 1, 2) || nthMonday(d, 7, 3) || nthMonday(d, 9, 3) || nthMonday(d, 10, 2)
    || (d.getMonth() === 2 && d.getDate() === equinox(d.getFullYear(), 20.8431))
    || (d.getMonth() === 8 && d.getDate() === equinox(d.getFullYear(), 23.2488));
  const isHoliday = (d) => {
    if (namedHoliday(d)) return true;
    for (let p = addDays(d, -1); namedHoliday(p); p = addDays(p, -1)) if (p.getDay() === 0) return true;
    return false;
  };

  // ---------- 予定の扱い ----------
  // カレンダーに置く日付と時刻は、すべて日本時間。
  // 海外の会社で時刻が出ていない予定は、いつもの発表時刻から日本時間に直してある（jst_guess。米国の引け後なら日本の翌朝）
  const placeDate = (ev) => (ev.jst ? ev.jst.slice(0, 10) : ev.date);
  const timeOf = (ev) => (ev.jst ? ev.jst.slice(11, 16).replace(/^0/, "") : null);
  const timeLabel = (ev) => { const t = timeOf(ev); return t && ev.jst_guess ? `${t}頃（例年）` : t; };
  const shortTime = (ev) => { const t = timeOf(ev); return t && ev.jst_guess ? `${t}頃` : t; };
  const approxShort = (ev) => ev.approx.replace(/^\d+月/, "");
  // 発表済みの決算の結果（docs/data/results.json）。1株利益が市場予想を上回れば「好決算」。
  // 予想が取れない決算は判定せず「発表済み」とだけ出す（株価の動きでは決めない）
  const resultOf = (ev) => (ev.status === "done" ? state.results?.[`${ev.company}|${ev.date}`] : null);
  // 決算の解説（docs/data/analysis.json と analysis_more.json）。会社が同じで、日付がいちばん近い決算に結び付ける。
  // 解説の日付は「日本株が反応する日」なので数日ずれる。予定はまだ動くので広めに見る
  const analysisOf = (ev) => {
    const gap = (a) => Math.abs(daysBetween(parse(a.date), parse(placeDate(ev))));
    const done = ev.status === "done";
    return (state.analysis?.items || [])
      .filter((a) => a.kind === "earnings" && a.date && a.done === done && a.companies.includes(ev.company) && gap(a) <= (done ? 4 : 14))
      .sort((a, b) => gap(a) - gap(b))[0] || null;
  };
  // 発表の朝に出した決算速報のページ（docs/data/flash.json）。あれば「決算解説を見る」はそのページを開く
  const flashOf = (ev) => state.flash?.[`${ev.company}|${ev.date}`] || null;
  const analysisLabel = (a) => (a.done ? "決算解説を見る" : "決算の見どころを見る");
  const VERDICT = { beat: ["好決算", "b-up"], miss: ["予想未達", "b-down"], inline: ["予想どおり", "b-flat"] };
  const EPS_TEXT = { beat: "市場予想を上回りました（好決算）", miss: "市場予想を下回りました", inline: "市場予想どおりでした" };
  const epsMark = (r) => (r?.eps === "beat" ? el("span", { class: "mv good" }, "好") : r?.eps === "miss" ? el("span", { class: "mv bad" }, "未") : null);
  const pctText = (x) => `${x > 0 ? "+" : ""}${(x * 100).toFixed(1)}%`;
  const badgeOf = (ev) => {
    const r = resultOf(ev);
    if (r?.eps) return VERDICT[r.eps];
    return ev.status === "done" ? ["発表済み", "b-done"]
      : ev.approx ? [approxShort(ev), "b-approx"]
      : ev.status === "confirmed" ? ["確定", "b-conf"]
      : [ev.press ? "報道" : "予想", "b-est"];
  };
  const badge = (ev) => { const [t, c] = badgeOf(ev); return el("span", { class: `badge ${c}` }, t); };
  const statusText = (ev) => {
    if (ev.status === "confirmed" && ev.approx) return `${ev.approx}（会社発表・日付は未定）`;
    if (ev.status === "estimated" && ev.press) return `報道による（${ev.press}。会社の発表は未確認）`;
    return { confirmed: "確定（会社発表）", estimated: "予想（会社の発表は未確認）", done: "発表済み" }[ev.status];
  };
  const whenText = (ev) => {
    if (ev.approx) return ev.approx;
    const t = timeLabel(ev);
    return `${fmtDate(placeDate(ev))}${t ? " " + t : ""}`;
  };

  // 市場の表示名。INTL は米国・日本以外（中国・台湾・韓国・欧州など）の会社
  const MARKET_LABEL = { JP: "日本", US: "米国", INTL: "海外" };
  const marketLabel = (c) => MARKET_LABEL[c.market] || c.market;
  const codeClass = (c) => `code ${c.market === "JP" ? "" : "us"}`;

  const companyVisible = (c, marketOnly = false) =>
    !!c && (!state.favOnly || state.favs.has(c.id)) && (state.market === "all" || state.market === c.market) &&
    (marketOnly || !state.categories.size || state.categories.has(c.category));
  const visible = (ev) => companyVisible(state.companies[ev.company]);

  const eventsByDay = () => {
    const by = {};
    for (const ev of state.data.events) if (showEarnings() && visible(ev)) (by[placeDate(ev)] ||= []).push(ev);
    for (const k in by) by[k].sort((a, b) => ((a.jst || "").slice(11) || "99").localeCompare((b.jst || "").slice(11) || "99"));
    return by;
  };
  // 決算以外の予定（申請・審査の期限・承認・治験の結果・学会）。日付が出ているものは day、時期だけのものは start〜end を持つ
  const showEarnings = () => state.show !== "milestones";
  const milestoneVisible = (m) => state.show !== "earnings" && (m.companies.length
    ? m.companies.some((id) => companyVisible(state.companies[id]))
    : (state.market === "all" || state.market === m.market) && !state.categories.size && !state.favOnly);
  const milestonesByDay = () => {
    const by = {};
    for (const m of state.milestones) {
      if (!m.day || !milestoneVisible(m)) continue;
      // 学会は続いている間、どの日にも出す
      for (let d = parse(m.day); ymd(d) <= m.until; d = addDays(d, 1)) (by[ymd(d)] ||= []).push(m);
    }
    return by;
  };
  const milestoneWhen = (m) => (m.day ? (m.day === m.until ? fmtDate(m.day) : `${fmtDate(m.day)}〜${fmtDate(m.until)}`) : m.approx);
  const milestoneWho = (m) => m.companies.map((id) => state.companies[id]?.name).filter(Boolean).join("・");
  const nextEventOf = (cid, today) => state.data.events
    .filter((e) => e.company === cid && e.status !== "done" && parse(placeDate(e)) >= today)
    .sort((a, b) => placeDate(a).localeCompare(placeDate(b)))[0];

  // ---------- 絞り込みの保存 ----------
  function saveFilters() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({ m: state.market, c: [...state.categories] }));
    } catch { /* 保存できない環境では何もしない */ }
  }
  function loadFilters() {
    try {
      state.filtersOpen = localStorage.getItem(OPEN_KEY) === "1";
      const s = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
      if (["all", "JP", "US", "INTL"].includes(s?.m)) state.market = s.m;
      if (Array.isArray(s?.c)) state.categories = new Set(s.c.filter((c) => state.data.categories.includes(c)));
    } catch { /* 読めなければ初期値のまま */ }
  }

  // ---------- マイ銘柄（保存・印・知らせは fav.js） ----------
  const loadFavs = () => { state.favs = new Set(Favs.load()); };
  function favButton(c) {
    return Favs.button({ id: c.id, name: c.name, ind: c.industry || "chip" }, () => {
      loadFavs();
      // 印の動きが途切れないよう、一覧は作り直さずに印だけ合わせる。「マイ銘柄だけ」で絞っているときは並びが変わる
      if (state.favOnly) { if (!state.favs.size) state.favOnly = false; renderView(); return; }
      for (const n of $$(".cal-name[data-co]")) n.classList.toggle("mine", state.favs.has(n.dataset.co));
      renderFilters();
    });
  }

  // ---------- カレンダーアプリへの書き出し ----------
  const icsDate = (s) => s.replace(/-/g, "");
  const nextDay = (s) => ymd(addDays(parse(s), 1));
  function eventTitle(ev) {
    const c = state.companies[ev.company];
    const t = timeOf(ev);
    return `${c.name}（${c.id}）決算${t ? " " + t + (ev.jst_guess ? "頃" : "") : ""}${ev.status === "estimated" ? (ev.press ? "［報道による］" : "［予想］") : ""}`;
  }
  function googleCalendarUrl(ev) {
    const d = placeDate(ev);
    const q = new URLSearchParams({
      action: "TEMPLATE", text: eventTitle(ev), dates: `${icsDate(d)}/${icsDate(nextDay(d))}`,
      details: `ひとくち決算カレンダー ${location.origin}${location.pathname.replace(/[^/]*$/, "")}c/${encodeURIComponent(ev.company)}.html（日付は日本時間）`,
    });
    return `https://calendar.google.com/calendar/render?${q}`;
  }
  function downloadIcs(evs, filename) {
    const esc = (t) => t.replace(/[\\;,]/g, (m) => "\\" + m);
    const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");
    const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//hitokuchi-kessan//earnings-calendar//JA", "CALSCALE:GREGORIAN"];
    for (const ev of evs) {
      const d = placeDate(ev);
      lines.push("BEGIN:VEVENT", `UID:${ev.company}-${ev.date}@hitokuchi-kessan`, `DTSTAMP:${stamp}`,
        `DTSTART;VALUE=DATE:${icsDate(d)}`, `DTEND;VALUE=DATE:${icsDate(nextDay(d))}`,
        `SUMMARY:${esc(eventTitle(ev))}`, "END:VEVENT");
    }
    lines.push("END:VCALENDAR");
    const a = el("a", { href: URL.createObjectURL(new Blob([lines.join("\r\n")], { type: "text/calendar" })), download: filename });
    document.body.append(a); a.click(); a.remove();
  }

  // ---------- 共通の部品 ----------
  function pillButton(label, pressed, onclick) {
    return el("button", { type: "button", "aria-pressed": String(pressed), onclick }, label);
  }

  const MARKETS = [["all", "すべて"], ["JP", "日本株"], ["US", "米国株"], ["INTL", "海外株"]];
  // 決算以外の予定の呼び方（業種ごと。scraper/milestones.py の WORDS と合わせる）
  const MS_WORDS = {
    telecom: { only: "電波・見本市だけ", badge: "電波・催し", legend: "電波のオークションと免許、見本市、買収の裁判など、決算以外の予定", group: "電波・見本市・買収など", month: "電波・見本市などの予定", count: "電波・見本市など" },
    auto: { only: "自動車ショー・統計だけ", badge: "ショー・統計", legend: "自動車ショー、新車の販売の統計、税金と環境の決まりなど、決算以外の予定", group: "自動車ショー・統計・規制など", month: "自動車ショー・統計などの予定", count: "自動車ショー・統計など" },
    machine: { only: "統計・関税だけ", badge: "統計・関税", legend: "機械受注の統計、工作機械の受注、米国の関税、見本市など、決算以外の予定", group: "統計・関税・見本市など", month: "統計・関税などの予定", count: "統計・関税など" },
    service: { only: "雇用統計・法律だけ", badge: "統計・法律", legend: "雇用の統計、新しい法律と制度、入試、裁判など、決算以外の予定", group: "雇用の統計・法律など", month: "雇用の統計・法律などの予定", count: "統計・法律など" },
    water: { only: "法律・合併だけ", badge: "法律・合併", legend: "上下水道の法律と国の補助、水道会社の合併、水質の規制、国際会議など、決算以外の予定", group: "法律・合併・会議など", month: "法律・合併などの予定", count: "法律・合併など" },
    chem: { only: "再編・統計だけ", badge: "再編・統計", legend: "エチレン設備の停止、大きな買収と合併、貿易統計、素材の展示会など、決算以外の予定", group: "設備の集約・買収・統計など", month: "再編・統計などの予定", count: "再編・統計など" },
    software: { only: "発表会・買収だけ", badge: "発表会・買収", legend: "CESやWWDCなどの発表会、IT企業の買収、裁判、AIの規制など、決算以外の予定", group: "発表会・買収・規制など", month: "発表会・買収などの予定", count: "発表会・買収など" },
    medical: { only: "介護報酬・買収だけ", badge: "介護報酬・買収", legend: "介護報酬の改定、米国の公的な医療保険の発表、大きな買収など、決算以外の予定", group: "介護報酬・米国の医療保険・買収など", month: "介護報酬・買収などの予定", count: "介護報酬・買収など" },
    steel: { only: "関税・値上げだけ", badge: "関税・値上げ", legend: "鉄鋼の関税と輸入の枠、鋼材の値上げ、生産量の統計、会社の統合など、決算以外の予定", group: "関税・値上げ・生産量など", month: "関税・値上げなどの予定", count: "関税・値上げなど" },
    rail: { only: "運賃・訪日客だけ", badge: "運賃・訪日客", legend: "運賃の改定、訪日客の統計、ダイヤ改正、鉄道の合併の審査など、決算以外の予定", group: "運賃・訪日客・ダイヤ改正など", month: "運賃・訪日客などの予定", count: "運賃・訪日客など" },
    trade: { only: "運河・関税だけ", badge: "運河・関税", legend: "スエズ運河の再開、米国の関税、船の環境の国際会議、買収など、決算以外の予定", group: "運河・関税・国際会議など", month: "運河・関税などの予定", count: "運河・関税など" },
    realestate: { only: "税制・統計だけ", badge: "税制・統計", legend: "不動産の税制、住宅着工や公示地価の統計、買収など、決算以外の予定", group: "税制・住宅の統計・買収など", month: "税制・統計などの予定", count: "税制・統計など" },
    food: { only: "税金・値上げだけ", badge: "税金・値上げ", legend: "たばこ税と消費税の変更、小麦の値段の見直し、物価の統計、見本市など、決算以外の予定", group: "税金・小麦の値段・統計など", month: "税金・値上げなどの予定", count: "税金・値上げなど" },
    retail: { only: "消費税・統計だけ", badge: "消費税・統計", legend: "食品の消費税の引き下げ、毎月の売上の統計、買収など、決算以外の予定", group: "消費税・売上の統計・買収など", month: "消費税・統計などの予定", count: "消費税・統計など" },
    quantum: { only: "輸出規制・試験だけ", badge: "規制・試験", legend: "レアアースの輸出規制の期限、南鳥島の採鉱試験、量子の会議など、決算以外の予定", group: "輸出規制・試験・会議など", month: "輸出規制・試験などの予定", count: "規制・試験など" },
    bank: { only: "金利・統計だけ", badge: "金利・統計", legend: "日銀とFRBの会合、米国の統計、銀行の統合など、決算以外の予定", group: "日銀・統計・統合など", month: "日銀・統計などの予定", count: "日銀・統計など" },
    cyber: { only: "法律・催しだけ", badge: "法律・催し", legend: "サイバー防衛の法律や制度、大きな展示会など、決算以外の予定", group: "法律・制度・催しなど", month: "法律・催しなどの予定", count: "法律・催しなど" },
    energy: { only: "原発・制度だけ", badge: "原発・制度", legend: "原発の再稼働や審査、電力の入札、産油国の会合など、決算以外の予定", group: "原発・規制・産油国の会合など", month: "原発・制度などの予定", count: "原発・制度など" },
    space: { only: "打ち上げ・国会だけ", badge: "打ち上げ・国会", legend: "ロケットの打ち上げや、国会・予算・政策など、決算以外の予定", group: "打ち上げ・国会など", month: "打ち上げ・国会などの予定", count: "打ち上げ・国会など" },
    ent: { only: "発売・公開だけ", badge: "発売・公開", legend: "ゲームの発売、映画の公開、催し、裁判など、決算以外の予定", group: "発売・公開など", month: "発売・公開などの予定", count: "発売・公開など" },
  }[INDUSTRY] || { only: "申請・承認・治験だけ", badge: "申請・承認", legend: "決算以外の予定（審査の期限、治験の結果、学会など）", group: "申請・承認・治験など", month: "申請・承認・治験の予定", count: "申請・承認など" };
  const SHOWS = [["all", "すべて"], ["earnings", "決算だけ"], ["milestones", MS_WORDS.only]];

  // 今かけている絞り込み [[表示, 外す処理], …]。たたんでいても何で絞っているかが分かるように、バーに並べる
  function activeFilters(marketOnly) {
    const on = [];
    if (state.market !== "all") on.push([MARKETS.find(([k]) => k === state.market)[1], () => { state.market = "all"; }]);
    if (state.favOnly) on.push(["マイ銘柄だけ", () => { state.favOnly = false; }]);
    if (!marketOnly) {
      if (state.milestones.length && state.show !== "all") on.push([SHOWS.find(([k]) => k === state.show)[1], () => { state.show = "all"; }]);
      for (const cat of state.categories) on.push([cat, () => { state.categories.delete(cat); }]);
    }
    return on;
  }

  // かけている絞り込みを並べる。1つもなければ何も出さない
  function filterBar(marketOnly) {
    const on = activeFilters(marketOnly);
    if (!on.length) return null;
    const redo = (undo) => { undo(); saveFilters(); renderView(); };
    return el("div", { class: "filter-chips" },
      ...on.map(([label, undo]) => el("button", { type: "button", class: "chip", "aria-label": `${label}の絞り込みを外す`, onclick: () => redo(undo) }, `${label} ×`)),
      on.length > 1 ? el("button", { type: "button", class: "ghost", onclick: () => redo(() => on.forEach(([, undo]) => undo())) }, "すべて外す") : null);
  }

  function toggleFilters() {
    state.filtersOpen = !state.filtersOpen;
    try { localStorage.setItem(OPEN_KEY, state.filtersOpen ? "1" : ""); } catch { /* 保存できない環境では何もしない */ }
    renderFilters();
  }

  function renderFilters() {
    for (const b of $$("[data-filter-toggle]")) b.setAttribute("aria-expanded", String(!!state.filtersOpen));
    for (const box of $$("[data-filters]")) {
      const marketOnly = box.hasAttribute("data-market-only");
      const bar = filterBar(marketOnly);
      box.hidden = !bar && !state.filtersOpen;
      if (!state.filtersOpen) {
        box.replaceChildren(...(bar ? [bar] : []));
        continue;
      }
      const markets = el("div", { class: "filter-group", role: "group", "aria-label": "市場" },
        el("span", { class: "filter-label" }, "市場"),
        ...MARKETS.map(([k, label]) =>
          pillButton(label, state.market === k, () => { state.market = k; saveFilters(); renderView(); })));
      const parts = [bar, markets].filter(Boolean);
      const mine = state.data.companies.filter((c) => state.favs.has(c.id)).length;   // マイ銘柄は全業種で共通なので、この業種の分だけ数える
      if (state.favs.size) {
        parts.push(el("div", { class: "filter-group", role: "group", "aria-label": "マイ銘柄" },
          el("span", { class: "filter-label" }, "マイ銘柄"),
          mine > 0 && pillButton(`マイ銘柄だけ表示（${mine}社）`, state.favOnly, () => { state.favOnly = !state.favOnly; renderView(); }),
          el("a", { class: "ghost", href: "my.html" }, "一覧・カレンダーに入れる")));
      }
      if (state.milestones.length && !marketOnly) {
        parts.push(el("div", { class: "filter-group", role: "group", "aria-label": "予定の種類" },
          el("span", { class: "filter-label" }, "予定"),
          ...SHOWS.map(([k, label]) =>
            pillButton(label, state.show === k, () => { state.show = k; renderView(); }))));
      }
      if (!marketOnly) {
        parts.push(el("div", { class: "filter-group", role: "group", "aria-label": "カテゴリ" },
          el("span", { class: "filter-label" }, "カテゴリ"),
          pillButton("すべて", !state.categories.size, () => { state.categories.clear(); saveFilters(); renderView(); }),
          ...state.data.categories.map((cat) => pillButton(cat, state.categories.has(cat), () => {
            state.categories.has(cat) ? state.categories.delete(cat) : state.categories.add(cat);
            saveFilters();
            renderView();
          }))));
      }
      box.replaceChildren(...parts);
    }
  }

  function renderLegends() {
    for (const box of $$("[data-legend]")) {
      const open = box.querySelector("details")?.open;
      box.replaceChildren(el("details", open ? { open: "" } : {},
        el("summary", {}, "印と日付の見方"),
        el("div", { class: "legend-items" },
          el("span", {}, el("span", { class: "badge b-conf" }, "確定"), "会社が発表した日付"),
          el("span", {}, el("span", { class: "badge b-est" }, "予想"), "会社の発表を確かめられていない目安の日付。実際の発表日と違うことがあります"),
          el("span", {}, el("span", { class: "badge b-est" }, "報道"), "報道の記事で確かめた日付（会社の発表は未確認）"),
          el("span", {}, el("span", { class: "badge b-approx" }, "下旬"), "時期のみ発表。日付は目安の位置に置いています"),
          el("span", {}, el("b", {}, "6:00頃"), "会社は時刻を出していないため、例年の発表時刻から"),
          el("span", {}, el("span", { class: "badge b-up" }, "好決算"), el("span", { class: "badge b-down" }, "予想未達"), "1株利益が市場予想を上回った／下回った（月間では社名の前に「好」「未」）"),
          el("span", {}, el("span", { class: "badge b-done" }, "発表済み"), "市場予想のデータがなく、判定していない"),
          state.milestones.length ? el("span", {}, el("span", { class: "badge b-ms" }, MS_WORDS.badge), MS_WORDS.legend) : "",
        )));
    }
  }

  // 中心の薬が、発売までのどの段階にいるか（絵は scraper/guide_art.py が作る）
  const stageOf = (c) => state.stages?.items[c.id];
  const stageCell = (c) => stageOf(c) ? el("span", { class: "stage-cell" }, el("span", { class: "stage-pic", html: state.stages.icons[stageOf(c).stage] }),
    el("span", { class: "stage-text" }, el("b", {}, stageOf(c).stage), el("span", {}, stageOf(c).drug))) : null;
  const NO_STAGE = "ほかの会社の薬づくりを手伝う会社のため、段階の表示はありません。";   // scraper/pages.py の NO_STAGE と同じ
  function stageBlock(c, { long = false } = {}) {
    const s = stageOf(c);
    if (!s) return null;
    return el("div", { class: "co-stage" },
      el("p", { class: "co-drug" }, el("b", {}, s.drug), el("span", { class: "muted small" }, s.what)),
      el("div", { html: state.stages.strips[s.stage] }),
      long ? el("details", { class: "road-help" }, el("summary", {}, "各段階の意味を見る"), el("div", { html: state.stages.road })) : null,
      el("p", { class: "small" }, el("b", {}, "次は："), s.next),
      long ? el("p", { class: "small" }, s.note, s.sold ? "ほかに発売中の薬があります。" : "", " ",
        s.page ? el("a", { href: s.page }, "くわしい解説") : el("a", { href: s.source, target: "_blank", rel: "noopener" }, `出典（${s.source_name}）`)) : null);
  }

  // 予定1行（週間の一覧と、月間で開いた日で共通）: 時刻｜会社｜分野｜確定・予想
  function eventLine(ev) {
    const c = state.companies[ev.company];
    const a = analysisOf(ev);
    const flash = flashOf(ev);
    const time = shortTime(ev);
    const link = flash ? el("a", { class: "ev-link", href: flash, "aria-label": `${c.name}の決算解説を見る` }, "決算解説を見る")
      : a ? el("button", { type: "button", class: "ev-link", "aria-label": `${c.name}の${analysisLabel(a)}`, onclick: () => openAnalysis(ev, a) }, analysisLabel(a)) : null;
    return el("li", { class: "ev has-fav" },
      el("button", { type: "button", class: "ev-row", onclick: () => openDetail(ev) },
        el("span", { class: `ev-time ${time ? "" : "none"}` }, time || (ev.status === "done" ? "" : ev.approx ? "日は未定" : "未定")),
        el("span", { class: "ev-name" }, c.name, el("span", { class: "ev-code" }, c.id)),
        el("span", { class: "ev-cat" }, c.category),
        ev.status === "done" || ev.approx ? badge(ev) : el("span", { class: `ev-state ${ev.status === "confirmed" ? "firm" : ""}` }, badgeOf(ev)[0])),
      favButton(c),
      stageOf(c) || link ? el("div", { class: "ev-more" }, stageCell(c), link) : null);
  }

  // 決算以外の予定1行
  function milestoneLine(m, { withDay = false } = {}) {
    const note = [milestoneWho(m), m.day ? null : m.approx, m.state === "done" && m.result ? m.result : m.state === "check" ? "結果を確認中" : null].filter(Boolean).join(" ・ ");
    return el("li", { class: "ev" }, el("button", { type: "button", class: "ev-row ev-ms", onclick: () => openMilestone(m) },
      el("span", { class: "ev-time" }, withDay ? el("b", {}, md(parse(m.day)), " ") : null, el("span", { class: `badge ${m.state === "plan" ? "b-ms" : "b-done"}` }, m.kind_name)),
      el("span", { class: "ev-name" }, m.title, note ? el("span", { class: "ev-note" }, note) : null)));
  }

  // 混む日に、どの会社から出すか。マイ銘柄に入れた会社 → よく検索される主な会社（docs/data/famous.json の順）→ けん引役 → ほか
  const rankOf = (ev) => {
    if (state.favs.has(ev.company)) return -1;
    const i = state.famous.indexOf(ev.company);
    return i >= 0 ? i : state.companies[ev.company].role === "leader" ? 1000 : 2000;
  };
  // 先に出す n 社。並びは時刻順のまま
  const pickMain = (evs, n) => {
    const top = new Set([...evs].sort((a, b) => rankOf(a) - rankOf(b)).slice(0, n));
    return evs.filter((e) => top.has(e));
  };

  // 件数の言い方。「9社」「決算以外1件」「9社、ほか1件」
  const countText = (evs, ms) => (ms.length ? (evs.length ? `${evs.length}社、ほか${ms.length}件` : `${ms.length}件`) : `${evs.length}社`);

  // これから最初に決算がある日と、その日の会社（時期だけの発表は、日が決まっていないので数えない）
  function nextEarnings(by) {
    const today = ymd(todayJST());
    const upcoming = (k) => by[k].filter((e) => e.status !== "done" && !e.approx);
    const key = Object.keys(by).filter((k) => k >= today && upcoming(k).length).sort()[0];
    return key ? { key, evs: upcoming(key), left: daysBetween(todayJST(), parse(key)) } : null;
  }
  const leftText = (n) => (n === 0 ? "今日" : `あと${n}日`);

  function renderNext(next) {
    const box = $("next");
    box.hidden = !next;
    if (!next) return;
    const [ev] = pickMain(next.evs, 1);
    const t = shortTime(ev);
    box.replaceChildren(el("button", { type: "button", class: "next-card", "data-pic": INDUSTRY, onclick: () => openDetail(ev) },
      el("span", {}, next.left === 0 ? "次の決算は今日" : `次の決算まで あと${next.left}日`),
      el("b", {}, state.companies[ev.company].name),
      el("span", {}, `${mdw(parse(next.key))}${t ? t : ""}・${badgeOf(ev)[0]}`),
      next.evs.length > 1 ? el("span", {}, `この日はほかに${next.evs.length - 1}社`) : null));
  }

  // 発表が終わった会社の結果と、そのあとの株価（左右に伸びる棒）
  function renderResults() {
    const all = state.data.events.filter((e) => visible(e) && resultOf(e)?.change != null)
      .sort((a, b) => placeDate(b).localeCompare(placeDate(a)));
    const month = all[0] && placeDate(all[0]).slice(0, 7);
    const list = all.filter((e) => placeDate(e).startsWith(month));
    const shown = list.slice(0, 6);
    const scale = Math.max(0.1, ...shown.map((e) => Math.abs(resultOf(e).change)));
    const judged = list.filter((e) => resultOf(e).eps);
    const beat = judged.filter((e) => resultOf(e).eps === "beat").length;
    const note = [
      judged.length < 3 ? null
        : beat === judged.length && beat === list.length && beat > 1 ? `${beat}社とも1株利益は市場予想を上回りました。`
        : `1株利益が市場予想を上回ったのは、${judged.length}社のうち${beat}社です。`,
      list.length > shown.length ? `新しい順に${shown.length}社を出しています。` : null].filter(Boolean).join("");
    for (const box of $$("[data-results]")) {
      box.hidden = !shown.length;
      if (!shown.length) continue;
      box.querySelector("h2").textContent = `${+month.slice(5)}月の結果と、発表後の株価`;
      box.querySelector(".results-note").textContent = note;
      box.querySelector("ul").replaceChildren(...shown.map((ev) => {
        const v = resultOf(ev).change;
        const dir = v < 0 ? "down" : "up";
        return el("li", {}, el("button", { type: "button", class: "react", onclick: () => openDetail(ev) },
          el("span", { class: "react-day" }, md(parse(placeDate(ev)))),
          el("b", { class: "react-name" }, state.companies[ev.company].name),
          el("span", { class: "react-bar", "aria-hidden": "true" }, el("i", { class: dir, style: `width: ${(Math.abs(v) / scale) * 50}%` })),
          el("b", { class: `react-pct ${dir}` }, pctText(v).replace("-", "−"))));
      }));
    }
  }

  // ---------- 週間 ----------
  const listEnd = () => new Date(state.listStart.getFullYear(), state.listStart.getMonth() + 3, 0);   // 2か月先の月末まで

  // 社数の見出し。3週間に半分以上が集まるときは、それを言う
  function chartTitle(by, end) {
    const today = ymd(state.listStart) === ymd(todayJST());
    const ids = (from, to) => {
      const s = new Set();
      for (let d = from; d <= to; d = addDays(d, 1)) for (const e of by[ymd(d)] || []) s.add(e.company);
      return s.size;
    };
    const all = ids(state.listStart, end);
    const range = `${today ? "" : `${md(state.listStart)}から`}${end.getMonth() + 1}月末まで`;
    let best = [0, null];
    for (let m = mondayOf(state.listStart); m <= end; m = addDays(m, 7)) {
      const n = ids(m < state.listStart ? state.listStart : m, addDays(m, 18) > end ? end : addDays(m, 18));
      if (n > best[0]) best = [n, m];
    }
    if (!all) return `${range}、決算の予定はありません`;
    return all >= 10 && best[0] >= all / 2 && best[1] >= state.listStart
      ? `${range}の${all}社のうち、${best[0]}社が${md(best[1])}からの3週間に集中` : `${range}に、${all}社の決算`;
  }

  function renderChart(by, next) {
    const end = listEnd();
    const days = [];
    for (let d = state.listStart; d <= end; d = addDays(d, 1)) {
      const n = (by[ymd(d)] || []).length;
      if (d.getDay() % 6 || n) days.push([ymd(d), n]);   // 土日は、決算がある日だけ
    }
    const max = Math.max(0, ...days.map(([, n]) => n));
    const peak = days.findIndex(([, n]) => n === max);
    $("chart-title").textContent = chartTitle(by, end);
    $("chart-box").hidden = !max;
    if (!max) return;
    $("chart").setAttribute("aria-label", `営業日ごとの決算の社数。いちばん多いのは${fmtDate(days[peak][0])}の${max}社`);
    $("chart").replaceChildren(...days.map(([k, n], i) => el("div", { class: `bar ${n ? "" : "zero"} ${k === next?.key ? "next" : ""} ${i === peak ? "peak" : ""}`, "data-day": n ? k : null },
      el("i", { style: n ? `height: ${(n / max) * 100}%` : null }, n ? el("span", {}, n) : null))));
    // 目盛りは、始まり・終わり・次の決算・いちばん多い日。近すぎるものは出さない
    const nextAt = days.findIndex(([k]) => k === next?.key);
    const start = days[0][0] === ymd(todayJST()) ? "今日" : md(parse(days[0][0]));
    const ticks = [[0, start], [days.length - 1, md(parse(days[days.length - 1][0]))]];
    for (const i of [nextAt, peak]) {
      if (i > 0 && ticks.every(([j]) => Math.abs(i - j) / days.length > 0.13)) ticks.push([i, md(parse(days[i][0])), i === nextAt ? state.companies[pickMain(next.evs, 1)[0].company].name : null]);
    }
    $("chart-ticks").replaceChildren(...ticks.map(([i, label, name]) => el("span", {
      class: i === 0 ? "first" : i === days.length - 1 ? "last" : "", style: `left: ${((i + 0.5) / days.length) * 100}%`,
    }, label, name ? el("span", { class: "tick-name" }, ` ${name}`) : null)));
  }

  // 棒は細いので、押した場所にいちばん近い決算の日へ進む
  function jumpFromChart(e) {
    const mid = (b) => { const r = b.getBoundingClientRect(); return Math.abs((r.left + r.right) / 2 - e.clientX); };
    const bar = [...$("chart").querySelectorAll("[data-day]")].sort((a, b) => mid(a) - mid(b))[0];
    if (!bar) return;
    if (!document.getElementById(`d-${bar.dataset.day}`)) { state.listDays = Infinity; renderWeek(); }
    const row = $(`d-${bar.dataset.day}`);
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    row.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
    row.focus({ preventScroll: true });
  }

  function dayBlock(key, evs, ms, next) {
    const d = parse(key);
    const isNext = key === next?.key;
    const all = evs.map(eventLine);
    const ul = el("ul", { class: "ev-list" }, ms.map((m) => milestoneLine(m)), all);
    if (evs.length > DAY_MAX + 1) {
      const main = new Set(pickMain(evs, DAY_MAX));
      const rest = all.filter((_, i) => !main.has(evs[i]));
      for (const li of rest) li.hidden = true;
      const more = el("li", {}, el("button", { type: "button", class: "text-btn", onclick: () => {
        more.remove();
        for (const li of rest) li.hidden = false;
        rest[0].querySelector("button").focus();
      } }, `ほか${rest.length}社を見る`));
      ul.append(more);
    }
    return el("section", { class: `day ${isNext ? "is-next" : ""}`, id: `d-${key}`, tabindex: "-1", "aria-label": `${mdw(d)} ${countText(evs, ms)}` },
      el("div", { class: "day-head" }, el("h3", { class: isHoliday(d) || d.getDay() === 0 ? "sun" : "" }, md(d)),
        el("p", {}, el("span", {}, `${DOW[d.getDay()]}曜`), " ", isNext ? el("span", {}, leftText(next.left)) : null, " ", el("span", {}, countText(evs, ms)))),
      ul);
  }

  function renderWeek() {
    const by = eventsByDay();
    const byMs = milestonesByDay();
    const next = nextEarnings(by);
    const base = ymd(state.listStart) === ymd(todayJST());
    const from = ymd(state.listStart), to = ymd(listEnd());
    // 何日も続く催しは、始まりの日（もう始まっていれば最初の日）にだけ出す
    const msOf = (k) => (byMs[k] || []).filter((m) => m.day === k || k === from);
    const keys = [...new Set([...Object.keys(by), ...Object.keys(byMs)])].filter((k) => k >= from && k <= to && (by[k] || msOf(k).length)).sort();
    $("week-title").textContent = base ? "今日からの決算" : `${md(state.listStart)}からの決算`;
    renderChart(by, next);
    const none = state.milestones.length && state.show !== "earnings" ? "予定はありません" : "決算はありません";
    const out = [];
    let prev = addDays(state.listStart, -1);
    for (const k of keys.slice(0, state.listDays)) {
      const gap = daysBetween(prev, parse(k)) - 1;
      const a = addDays(prev, 1);
      if (gap >= 4) out.push(el("p", { class: "day-gap" }, `${ymd(a) === ymd(todayJST()) ? "今日" : md(a)}から${md(addDays(parse(k), -1))}まで、${none}`));
      out.push(dayBlock(k, by[k] || [], msOf(k), next));
      prev = parse(k);
    }
    if (!keys.length) out.push(el("p", { class: "day-gap" }, "条件に合う予定がありません。絞り込みを外すか、→ で先へ進んでください。"));
    const rest = keys.slice(state.listDays);
    if (rest.length) {
      out.push(el("button", { type: "button", class: "btn btn-wide", onclick: () => { state.listDays = Infinity; renderWeek(); $(`d-${rest[0]}`).focus({ preventScroll: true }); } },
        `${md(parse(rest[0]))}から先の予定も見る（${rest.length}日分）`));
    }
    $("day-rows").replaceChildren(...out);
    renderResults();
  }

  // ---------- 月間（8週間のカレンダー） ----------
  function calendarCell(d, evs, ms, first) {
    const key = ymd(d);
    const n = evs.length + ms.length;
    const open = state.selDay === key;
    const toggle = () => {
      state.selDay = open ? null : key;
      renderMonth();
      document.querySelector(`[data-date="${key}"]`)?.focus({ preventScroll: true });
      $("cal-open")?.scrollIntoView({ block: "nearest" });
    };
    // 入りきらない日は、決算以外の予定を2件までにして、残りを主な会社にあてる
    const room = n > CELL_MAX ? CELL_MAX - 1 : n;
    const showMs = n > CELL_MAX && evs.length ? ms.slice(0, 2) : ms.slice(0, room);
    const showEvs = pickMain(evs, room - showMs.length);
    const rest = n - showMs.length - showEvs.length;
    const chips = [
      ...showMs.map((m) => el("button", { type: "button", class: `cal-name ${m.state === "plan" ? "ms" : "done"}`, title: m.title, onclick: () => openMilestone(m) }, m.short || m.title)),
      ...showEvs.map((ev) => el("button", {
        type: "button", class: `cal-name ${ev.status === "done" ? "done" : ev.approx ? "approx" : ev.status === "confirmed" ? "firm" : ""} ${state.favs.has(ev.company) ? "mine" : ""}`, "data-co": ev.company,
        title: `${state.companies[ev.company].name}（${badgeOf(ev)[0]}）`, onclick: () => openDetail(ev),
      }, epsMark(resultOf(ev)), state.companies[ev.company].name))];
    const t = Math.min(evs.length / 10, 1);
    const cls = ["cal-cell", d.getDay() === 0 || isHoliday(d) ? "sun" : d.getDay() === 6 ? "sat" : "", key === ymd(todayJST()) && "today", n && "has", open && "open"].filter(Boolean).join(" ");
    const num = el("span", { class: "cal-num" }, first || d.getDate() === 1 ? md(d) : d.getDate());
    return el("div", { class: cls },
      n ? el("button", { type: "button", class: "cal-date", "data-date": key, "aria-expanded": String(open), "aria-label": `${mdw(d)} ${countText(evs, ms)}`, onclick: toggle }, num,
        el("span", { class: "cal-counts" },
          evs.length ? el("span", { class: `cal-count ${t >= 0.7 ? "dense" : ""}`, style: `--t: ${t >= 0.7 ? 0.85 : 0.1 + 0.6 * t}` }, evs.length) : null,
          ms.length ? el("span", { class: "cal-count ms" }, ms.length) : null))
        : el("div", { class: "cal-date" }, num),
      n ? el("div", { class: "cal-names" }, chips,
        rest ? el("button", { type: "button", class: "cal-rest", onclick: toggle }, `ほか${rest}${ms.length > showMs.length ? "件" : "社"}`) : null) : null);
  }

  function renderMonth() {
    const by = eventsByDay();
    const byMs = milestonesByDay();
    const today = todayJST();
    const start = state.calStart;
    const end = addDays(start, CAL_WEEKS * 7 - 1);
    $("month-title").textContent = ymd(start) === ymd(sundayOf(today)) ? `これから${CAL_WEEKS}週間` : `${md(start)}から${md(end)}まで`;
    const rows = [el("div", { class: "cal-head", "aria-hidden": "true" }, DOW.map((d, i) => el("div", { class: i === 0 ? "sun" : i === 6 ? "sat" : "" }, d)))];
    for (let w = 0; w < CAL_WEEKS; w++) {
      const week = [...Array(7)].map((_, k) => addDays(start, w * 7 + k));
      const busy = week.some((d) => by[ymd(d)] || byMs[ymd(d)]);
      rows.push(el("div", { class: `cal-week ${busy ? "" : "quiet"}` }, week.map((d, k) => calendarCell(d, by[ymd(d)] || [], byMs[ymd(d)] || [], k === 0))));
      const sel = week.map(ymd).find((k) => k === state.selDay && (by[k] || byMs[k]));
      if (sel) {
        const evs = by[sel] || [], ms = byMs[sel] || [];
        rows.push(el("section", { class: "cal-open", id: "cal-open", "aria-label": `${fmtDate(sel)}の予定` },
          el("div", { class: "cal-open-head" }, el("h3", {}, `${fmtDate(sel)} ${countText(evs, ms)}`),
            el("button", { type: "button", class: "text-btn", onclick: () => { state.selDay = null; renderMonth(); document.querySelector(`[data-date="${sel}"]`)?.focus(); } }, "閉じる")),
          el("ul", { class: "ev-list" }, ms.map((m) => milestoneLine(m)), evs.map(eventLine))));
      }
    }
    $("calendar").replaceChildren(...rows);
    $("key-ms").hidden = !state.milestones.length;
    renderNext(nextEarnings(by));
    renderResults();
    renderIpoLine();
    renderMonthMilestones(start, end);
  }

  // 日程が決まっていない、上場が注目される会社。カレンダーのすぐ下に1行だけ（当てはまる会社がある業種だけ）
  function renderIpoLine() {
    if (!state.ipo.length || $("ipo-line")) return;
    document.querySelector("#view-month .cal-key").after(el("p", { id: "ipo-line" }, "注目の上場：",
      state.ipo.flatMap((c, i) => [i ? "、" : "", el("a", { href: c.href }, c.name)]), " ", el("a", { href: "ipo.html", class: "ipo-all" }, "ほかの予定")));
  }

  // 出ている8週間にかかる申請・承認・治験などの予定（日付が決まっていないものも）
  function renderMonthMilestones(start, end) {
    if (!state.milestones.length) return;
    let box = $("month-milestones");
    if (!box) {
      box = el("section", { id: "month-milestones", "aria-labelledby": "ms-title" });
      document.querySelector("#view-month .cal-layout").after(box);
    }
    const a = ymd(start), b = ymd(end);
    const list = state.milestones.filter((m) => m.start <= b && m.end >= a && milestoneVisible(m));
    const dated = list.filter((m) => m.day);
    const rough = list.filter((m) => !m.day);
    box.hidden = state.show === "earnings";
    box.replaceChildren(
      el("div", { class: "section-head" },
        el("h2", { id: "ms-title" }, `この${CAL_WEEKS}週間の${MS_WORDS.month}`),
        document.body.hasAttribute("data-milestones") ? el("a", { href: `${INDUSTRY}-pipeline.html` }, "すべての予定を見る") : ""),
      ...(list.length ? [
        dated.length ? [el("h3", {}, "日付が出ているもの"), el("ul", { class: "ev-list" }, dated.map((m) => milestoneLine(m, { withDay: true })))] : [],
        rough.length ? [el("h3", {}, "時期だけ出ているもの（カレンダーの日付には入りません）"), el("ul", { class: "ev-list" }, rough.map((m) => milestoneLine(m)))] : [],
      ].flat() : [el("p", { class: "muted" }, "この期間の予定はありません")]));
  }

  // ← 今日 →。月間は4週間ずつ、週間は1週間ずつ動く
  // 先へ進むと右から、前へ戻ると左から入る。動き出しは速く、終わりはゆっくり
  function slide(box, step) {
    if (!step || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    for (const n of box.children) {
      if (n.classList.contains("cal-head")) continue;   // 曜日は動かさない
      n.animate([{ transform: `translateX(${step * 56}px)`, opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 320, easing: "cubic-bezier(.2, .8, .2, 1)" });
    }
  }
  function go(step) {
    const today = todayJST();
    if (state.view === "month") {
      state.calStart = step ? addDays(state.calStart, step * 28) : sundayOf(today);
      state.selDay = null;
      renderMonth();
      slide($("calendar"), step);
      return;
    }
    const mon = mondayOf(state.listStart);
    state.listStart = !step ? today : step < 0 && ymd(mon) !== ymd(state.listStart) ? mon : addDays(mon, step * 7);
    state.listDays = LIST_DAYS;
    renderWeek();
    for (const id of ["chart", "day-rows"]) slide($(id), step);
  }

  // ---------- 業界マップ ----------
  function renderMap() {
    const today = todayJST();
    const cats = state.data.categories;
    const flow = [];
    STAGES.forEach((st, i) => {
      const present = st.cats.filter((c) => cats.includes(c));
      if (!present.length) return;
      if (flow.length) flow.push(el("div", { class: "arrow", "aria-hidden": "true" }, "→"));
      flow.push(el("div", { class: "stage", style: `flex: ${st.grow} 1 ${st.grow * 125}px` },
        el("div", { class: "stage-label" }, st.step),
        el("div", { class: "stage-cards", style: `grid-template-columns: repeat(${present.length}, minmax(0, 1fr))` },
          present.map((cat) => {
            const info = CAT_INFO[cat] || { short: cat, sub: "", icon: "" };
            const members = state.data.companies.filter((c) => c.category === cat && companyVisible(c, true));
            const soonest = members.map((c) => [c, nextEventOf(c.id, today)]).filter(([, e]) => e)
              .sort((a, b) => placeDate(a[1]).localeCompare(placeDate(b[1])))[0];
            return el("button", {
              type: "button", class: "cat-card", "aria-pressed": String(state.mapCat === cat),
              // 選択中のカードをもう一度押すと選択を外し、全銘柄を表示する
              onclick: () => { state.mapCat = state.mapCat === cat ? null : cat; renderMap(); },
            },
              el("img", { src: `img/map/${info.icon || "chart"}.webp`, alt: "", width: "64", height: "64", loading: "lazy" }),
              el("b", {}, info.short),
              el("span", {}, `${info.sub ? info.sub + " " : ""}${members.length}社`),
              soonest ? el("span", { class: "next" }, `次は ${soonest[1].approx || md(parse(placeDate(soonest[1])))} ${soonest[0].name}`) : null);
          }))));
    });
    $("flow").replaceChildren(...flow);

    // 選んだ分野の一覧とタイムライン
    const cat = state.mapCat;
    const info = cat ? CAT_INFO[cat] || { desc: "" } : { desc: "カテゴリのカードを押すと、そのカテゴリだけに絞り込めます。" };
    const stage = STAGES.find((s) => s.cats.includes(cat));
    const end = new Date(today.getFullYear(), today.getMonth() + 4, 0); // 3か月先の月末まで
    const span = daysBetween(today, end) + 1;
    const pct = (d) => Math.max(0, Math.min(100, (daysBetween(today, d) / span) * 100));

    const months = [];
    for (let m = new Date(today); m <= end; m = new Date(m.getFullYear(), m.getMonth() + 1, 1)) {
      const mEnd = new Date(m.getFullYear(), m.getMonth() + 1, 0);
      const len = daysBetween(m, mEnd < end ? mEnd : end) + 1;
      months.push([m.getMonth() === 0 || !months.length ? `${m.getFullYear()}年${m.getMonth() + 1}月` : `${m.getMonth() + 1}月`, len]);
    }

    const rows = state.data.companies.filter((c) => (!cat || c.category === cat) && companyVisible(c, true))
      .map((c) => [c, nextEventOf(c.id, today)])
      .sort((a, b) => (a[1] ? placeDate(a[1]) : "9999").localeCompare(b[1] ? placeDate(b[1]) : "9999"));

    $("cat-step").textContent = stage ? stage.step : "";
    $("cat-title").replaceChildren(cat || "すべての銘柄", el("span", { class: "count" }, `${rows.length}社`));
    $("cat-desc").textContent = info.desc;

    const bio = !!state.stages;   // 創薬は「新薬の状況」の欄を足し、市場は銘柄の下に書く
    $("timeline").classList.toggle("with-stage", bio);
    const head = el("div", { class: "tl-row tl-head" },
      el("div", {}, "発表日"), el("div", {}, "銘柄"), bio ? el("div", {}, "新薬の状況") : el("div", {}, "市場"), el("div", {}, "状態"),
      el("div", { class: "tl-months", style: `grid-template-columns: ${months.map(([, n]) => n + "fr").join(" ")}` },
        months.map(([label]) => el("span", {}, label))));

    const body = rows.map(([c, ev]) => {
      const track = el("div", { class: "tl-track" }, el("div", { class: "tl-today", title: "今日" }));
      if (ev) {
        if (ev.approx) {
          const d = parse(ev.date);
          const range = /上旬/.test(ev.approx) ? [1, 10] : /中旬/.test(ev.approx) ? [11, 20] : /下旬/.test(ev.approx) ? [21, 31] : [1, 31];
          const last = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
          const a = pct(new Date(d.getFullYear(), d.getMonth(), range[0]));
          const b = pct(new Date(d.getFullYear(), d.getMonth(), Math.min(range[1], last)));
          track.append(el("div", { class: "tl-span", style: `left: ${a}%; width: ${Math.max(1.5, b - a)}%` }));
        } else {
          track.append(el("div", { class: `tl-mark ${ev.status === "confirmed" ? "conf" : "est"}`, style: `left: ${pct(parse(placeDate(ev)))}%` }));
        }
      }
      const attrs = ev ? { type: "button", class: "tl-row", onclick: () => openDetail(ev) } : { class: "tl-row" };
      return el(ev ? "button" : "div", attrs,
        el("div", { class: "tl-date" }, ev ? (ev.approx || md(parse(placeDate(ev)))) : "未定"),
        el("div", { class: "row-main" },
          el("div", { class: "row-title" }, el("span", { class: codeClass(c) }, c.id), el("span", { class: "name" }, c.name)),
          cat && !bio ? null : el("div", { class: "row-sub" }, [cat ? null : c.category, bio ? marketLabel(c) : null].filter(Boolean).join(" ・ "))),
        bio ? el("div", {}, stageCell(c) || el("span", { class: "muted" }, "—")) : el("div", { class: "small" }, marketLabel(c)),
        el("div", {}, ev ? badge(ev) : "—"),
        el("div", { class: "tl-track-wrap" }, track));
    });
    $("timeline").replaceChildren(head, ...body);
  }

  // ---------- 全業種の今日・明日のページへのリンクに、社数を添える ----------
  function renderSoon() {
    const n = (d) => state.wholeEvents.filter((e) => !e.approx && placeDate(e) === ymd(d)).length;
    // 明日が土日や祝日で発表もなければ、東京市場が次に開く日を「翌営業日」として出す（決まりは scraper/kessan.py の upcoming と同じ）
    const weekend = (d) => d.getDay() % 6 === 0;
    const tomorrow = addDays(todayJST(), 1);
    let next = tomorrow;
    if (!n(tomorrow)) while (weekend(next) || state.closed.includes(ymd(next))) next = addDays(next, 1);
    $("soon-n").textContent = `今日${n(todayJST())}・${ymd(next) === ymd(tomorrow) ? "明日" : "翌営業日"}${n(next)}社`;
  }

  // ---------- 詳細（スマホでは下から出る板、パソコンでは中央の枠） ----------
  const APPLE = /iPhone|iPad|iPod|Macintosh/.test(navigator.userAgent);   // iPadのSafariはMacと名乗る
  function showDetail(kind, ...parts) {
    const box = $("detail");
    box.className = kind;
    $("detail-body").replaceChildren(...parts.filter(Boolean));
    if (!box.open) box.showModal();
    $("detail-title")?.focus({ preventScroll: true });   // 開いた直後に「閉じる」が枠で囲まれないように
    box.scrollTop = 0;
  }
  // 外側を押すか、上のつまみを下へ引くと閉じる
  function setupSheet() {
    const box = $("detail"), grab = box.querySelector(".grab");
    box.addEventListener("click", (e) => {
      if (e.target !== box) return;
      const r = box.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) box.close();
    });
    let from = null, move = 0;
    grab.addEventListener("pointerdown", (e) => { from = e.clientY; move = 0; grab.setPointerCapture(e.pointerId); });
    grab.addEventListener("pointermove", (e) => {
      if (from === null) return;
      move = Math.max(0, e.clientY - from);
      box.style.transform = move ? `translateY(${move}px)` : "";
    });
    const end = () => {
      if (from === null) return;
      from = null;
      box.style.transform = "";
      if (move > 70) box.close();
    };
    grab.addEventListener("pointerup", end);
    grab.addEventListener("pointercancel", end);
  }

  function openDetail(ev) {
    const c = state.companies[ev.company];
    const t = timeOf(ev), done = ev.status === "done", r = resultOf(ev);
    const rows = [["状態", statusText(ev)], ["決算", ev.label || "—"]];
    if (!ev.approx) {
      if (ev.jst_guess) rows.push(["時刻", "会社は時刻を未発表です。例年の発表時刻から出しています"]);
      if (c.market !== "JP") rows.push(["現地の日付", `${fmtDate(ev.date)}${ev.time ? " " + ev.time : ""}（現地時間）`]);
    }
    if (ev.basis) rows.push(["推定の根拠", ev.basis]);
    rows.push(["カテゴリ", `${c.category}・${c.role === "leader" ? "けん引役" : "関連株"}`]);
    rows.push(["出典", el("a", { href: ev.source || c.ir_url, target: "_blank", rel: "noopener" },
      ev.status === "estimated" ? (ev.press ? "報道の記事を見る" : "IRページで確認する") : "出典を開く")]);
    const google = { href: googleCalendarUrl(ev), target: "_blank", rel: "noopener" };
    const ics = () => downloadIcs([ev], `earnings-${ev.company}-${placeDate(ev)}.ics`);
    const plan = !done && !ev.approx;
    if (plan) rows.push(["予定に入れる", el("span", { class: "cal-links" }, el("a", google, "Googleカレンダー"),
      el("button", { type: "button", class: "linklike", onclick: ics }, "iPhone・Outlook（.ics）"))]);
    const list = (xs) => el("dl", {}, xs.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
    // 発表が終わった決算は、結果を先に見せる
    const result = [];
    if (done) {
      result.push(["市場予想との比較", r?.eps ? `1株利益が${EPS_TEXT[r.eps]}` : "市場予想のデータがないため、判定していません"]);
      if (r?.eps_actual != null) result.push(["1株利益", `実績 ${r.eps_actual} ／ 市場予想 ${r.eps_estimate}（現地通貨）`]);
    }
    if (r?.change != null) {
      const day = (s) => `${+s.slice(5, 7)}/${+s.slice(8, 10)}`;
      result.push(["発表後の株価", `${pctText(r.change)}（${day(r.base_date)}→${day(r.react_date)}の終値、現地）`]);
    }
    const a = analysisOf(ev);
    showDetail("dt",
      el("div", { class: "dt-head" }, el("p", {}, `${c.id} ・ ${marketLabel(c)}`), el("h3", { id: "detail-title", tabindex: "-1" }, c.name),
        el("img", { src: `img/3d/ind/${c.industry || "chip"}.webp`, alt: "" })),
      el("div", { class: "dt-when" },
        el("p", {}, el("b", {}, ev.approx || `${mdw(parse(placeDate(ev)))}${t ? ` ${t}${ev.jst_guess ? "頃" : ""}` : ""}`),
          el("span", {}, ev.approx ? "日付はまだ発表されていません" : done ? "発表済み（日本時間）" : `${ev.status === "confirmed" ? "会社が発表した日" : ev.press ? "報道による（会社の発表は未確認）" : "予想（会社の発表は未確認）"}・日本時間`)),
        favButton(c)),
      ev.status === "estimated" ? el("p", { class: "dt-est" }, `会社の発表を確かめられていないため、この日付は確実ではありません。正確な日付は、証券会社のアプリや、${c.market === "JP" ? "東京証券取引所の「決算発表予定日」の一覧" : "会社の発表"}で確かめてください。`) : null,
      done ? null : el("div", { class: "dt-report" }, ev.status === "confirmed" && !ev.approx ? null : el("p", {}, REPORT_ASK),
        el("a", { href: REPORT_FORM + encodeURIComponent(`${c.name}（${c.id}）`), target: "_blank", rel: "noopener" }, ev.status === "confirmed" && !ev.approx ? "日付の間違いを知らせる" : "正しい日付を知らせる")),
      result.length ? list(result) : null,
      stageBlock(c, { long: true }),
      el("div", { class: "dt-acts" },
        flashOf(ev) ? el("a", { class: "btn-analysis", href: flashOf(ev) }, "決算解説を見る")
          : a ? el("button", { type: "button", class: "btn-analysis", onclick: () => openAnalysis(ev, a) }, analysisLabel(a)) : null,
        !plan ? null : APPLE ? el("button", { type: "button", class: "btn dt-main", onclick: ics }, "カレンダーに追加") : el("a", { class: "btn dt-main", ...google }, "カレンダーに追加"),
        el("a", { class: "btn", href: `c/${encodeURIComponent(c.id)}.html` }, "過去の決算を見る")),
      el("details", { class: "dt-more" }, el("summary", {}, "日付の根拠と出典"), list(rows)));
  }

  // 決算以外の予定の詳細
  function openMilestone(m) {
    const cs = m.companies.map((id) => state.companies[id]).filter(Boolean);
    const rows = [["種類", m.kind_name], [m.day ? "日本の日付" : "時期", milestoneWhen(m)]];
    if (m.day && m.day !== m.date) rows.push(["現地の日付", fmtDate(m.date)]);
    if (m.result) rows.push(["結果", m.result]);
    else if (m.state === "check") rows.push(["結果", "日付が過ぎたため、結果を確認しています"]);
    rows.push(["内容", m.note]);
    if (m.kind === "review" && m.state === "plan") rows.push(["見方", "審査の期限は、当局が承認するかどうかを決める目標の日です。早まることも延びることもあります"]);
    if (cs.length) rows.push(["会社", el("span", {}, cs.flatMap((c, i) => [i ? "・" : "", el("a", { href: `c/${encodeURIComponent(c.id)}.html` }, c.name)]))]);
    rows.push(...(m.rows || []));
    rows.push(["出典", el("a", { href: m.source, target: "_blank", rel: "noopener" }, m.source_name)]);
    rows.push(["確認した日", fmtDate(m.checked)]);
    showDetail("",
      el("p", { class: "eyebrow" }, cs.map((c) => `${c.id} ・ ${c.name}`).join(" ／ ") || m.kind_name),
      el("h3", { id: "detail-title", tabindex: "-1" }, m.title, " ", el("span", { class: `badge ${m.state === "plan" ? "b-ms" : "b-done"}` }, m.kind_name)),
      el("dl", {}, rows.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
      m.kind === "ipo" ? el("div", { class: "an-actions" },
        m.href ? el("a", { class: "btn", href: m.href }, "この上場をくわしく見る") : "",
        el("a", { class: "btn", href: "ipo.html" }, "ほかの上場予定を見る")) : null);
  }

  // 決算の解説を、同じダイアログの中に出す
  function openAnalysis(ev, a) {
    const c = state.companies[ev.company];
    const box = (title, g) => el("div", { class: `an-box ${g.grade}` }, el("span", { class: "an-cap" }, title), el("b", {}, g.label), el("p", {}, g.text));
    const [y, m, d] = a.updated.split("-").map(Number);
    showDetail("wide",
      el("p", { class: "eyebrow" }, `${c.id} ・ ${whenText(ev)}（日本時間）`),
      el("h3", { id: "detail-title", tabindex: "-1" }, `${a.name}${a.done ? "の決算解説" : "の決算の見どころ"}`),
      el("div", { class: "analysis" },
        a.verdict ? el("div", { class: "an-boxes" }, box("決算の中身", a.verdict), box("株価の反応", a.reaction)) : null,
        a.result ? [el("h4", {}, "結果のくわしい数字"), el("p", {}, a.result)] : null,
        el("h4", {}, a.done ? "見られていた点" : "注目する点"),
        el("ul", {}, a.watch.map((w) => el("li", {}, w))),
        el("h4", {}, "関係の深い会社"),
        el("dl", { class: "an-impact" }, a.impact.flatMap((x) => [
          el("dt", {}, x.names.flatMap((n, i) => [i ? "・" : null, n.id ? el("a", { href: `c/${encodeURIComponent(n.id)}.html` }, n.name) : n.name])),
          el("dd", {}, x.reason)])),
        el("p", { class: "muted small" }, `${y}年${m}月${d}日時点の解説です。関係の深い会社は、取引のつながりなどから挙げたもので、必ずそう動くという意味ではありません。投資の助言ではありません。`)),
      el("div", { class: "an-actions" },
        el("button", { type: "button", class: "btn", onclick: () => openDetail(ev) }, "← 発表日・1株利益"),
        el("a", { class: "btn", href: `${a.page}#${a.id}` }, "ほかの解説と出典"),
        el("button", { type: "button", class: "btn", onclick: () => $("detail").close() }, "閉じる")));
  }

  // ---------- 画面の切り替え ----------
  function renderView() {
    for (const v of VIEWS) $(`view-${v}`).hidden = v !== state.view;
    for (const a of $$(".tabs a, .pillars a")) {
      if (a.dataset.view?.split(" ").includes(state.view)) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    }
    renderFilters();
    ({ week: renderWeek, month: renderMonth, map: renderMap })[state.view]();
    renderSoon();
  }

  function route() {
    const v = location.hash.replace("#", "");
    if (v === "list") {   // 前にあった「銘柄一覧」の表示。今は別のページ
      location.replace(document.querySelector(".more-list a[href^='c/']").href);
      return;
    }
    state.view = VIEWS.includes(v) ? v : "month";
    renderView();
  }

  // ---------- 読み込み中の絵。届いた量に合わせて、カレンダーの日付がチェックで埋まる ----------
  // [全体に占める重さ, 圧縮をほどくと何倍になるか]。大きいファイルだけを数える（倍率は2026-12-28に測った目安）
  const FILES = { "data/cal.json": [58, 7.4], "data/cal_results.json": [26, 8.2], "data/analysis_more.json": [14, 5.8], "data/analysis.json": [2, 5.3] };
  // カレンダーの絵（docs/img/mark/load-*.webp）の、日付の四角12個の四隅（%）
  const CELLS = [[13.2, 30.8, 33.9, 32.1, 33.5, 49, 12.6, 47.9], [33.9, 32.1, 54, 33.3, 53.9, 50, 33.5, 49], [54, 33.3, 73.5, 34.5, 73.6, 51, 53.9, 50], [73.5, 34.5, 92.5, 35.6, 92.8, 51.9, 73.6, 51],
    [12.6, 47.9, 33.5, 49, 33.1, 66.5, 11.9, 65.7], [33.5, 49, 53.9, 50, 53.8, 67.1, 33.1, 66.5], [53.9, 50, 73.6, 51, 73.8, 67.8, 53.8, 67.1], [73.6, 51, 92.8, 51.9, 93.1, 68.6, 73.8, 67.8],
    [11.9, 65.7, 33.1, 66.5, 32.8, 84.2, 11.3, 83.7], [33.1, 66.5, 53.8, 67.1, 53.6, 84.7, 32.8, 84.2], [53.8, 67.1, 73.8, 67.8, 73.9, 85.2, 53.6, 84.7], [73.8, 67.8, 93.1, 68.6, 93.5, 85.7, 73.9, 85.2]];
  const LOAD_WAIT = 250;   // これより早く届いたら絵は出さない（ミリ秒）
  const loading = { got: {}, timer: 0 };
  function startLoading() {
    const pic = (name) => el("img", { src: `img/mark/load-${name}.webp`, alt: "" });
    const cells = CELLS.map((q) => {
      const f = pic("full");
      f.style.clipPath = `polygon(${[0, 2, 4, 6].map((i) => `${q[i]}% ${q[i + 1]}%`).join(", ")})`;
      f.style.transformOrigin = `${(q[0] + q[4]) / 2}% ${(q[1] + q[5]) / 2}%`;
      return f;
    });
    loading.cells = cells;
    loading.text = el("p", {});
    $("loading").replaceChildren(el("div", { class: "load-cal" }, pic("empty"), cells), loading.text);
    showLoading();
    loading.timer = setTimeout(() => $("loading").classList.add("show"), LOAD_WAIT);
    // 月間は、日付だけのカレンダーをぼかして先に出す
    const v = location.hash.replace("#", "");
    if (v !== "month" && VIEWS.includes(v)) return;
    const start = sundayOf(todayJST());
    $("month-title").textContent = `これから${CAL_WEEKS}週間`;
    $("calendar").classList.add("wait");
    $("calendar").replaceChildren(
      el("div", { class: "cal-head" }, DOW.map((d) => el("div", {}, d))),
      ...[...Array(CAL_WEEKS)].map((_, w) => el("div", { class: `cal-week ${w ? "" : "quiet"}` }, [...Array(7)].map((_, k) => {
        const d = addDays(start, w * 7 + k);
        return el("div", { class: "cal-cell" }, el("div", { class: "cal-date" }, el("span", { class: "cal-num" }, k ? d.getDate() : md(d)), w && k % 6 ? el("i", { class: "cal-blank" }) : null));
      }))));
    $("next").replaceChildren(el("div", { class: "next-card wait", "data-pic": INDUSTRY }, el("span", {}, "次の決算"), el("b", {}, "　"), el("span", {}, "　")));
    $("next").hidden = false;
    $("view-month").hidden = false;
  }
  function showLoading() {
    const x = Object.entries(FILES).reduce((sum, [f, [weight]]) => sum + weight * (loading.got[f] || 0), 0);
    if (!loading.cells) return;
    loading.text.textContent = `読み込み中 ${Math.floor(x)}%`;
    loading.cells.forEach((c, i) => c.classList.toggle("on", x >= ((i + 1) / 12) * 100 - 0.01));
  }
  // カレンダーはすぐ出し、絵はその上で薄くなって消える（絵のために待たせない）
  function endLoading() {
    clearTimeout(loading.timer);
    $("calendar").classList.remove("wait");
    const box = $("loading");
    if (!box.classList.contains("show")) { box.remove(); return; }
    box.classList.add("end");
    setTimeout(() => box.remove(), 600);
  }
  // JSONを読みながら、どこまで届いたかを数える
  async function readJson(path) {
    const res = await fetch(path, { cache: "no-cache" });
    if (!res.ok) throw new Error(`データを読み込めませんでした（${res.status}）`);
    const size = Number(res.headers.get("content-length")) * (res.headers.get("content-encoding") ? FILES[path][1] : 1);
    let data;
    if (size && res.body?.getReader) {
      const reader = res.body.getReader(), dec = new TextDecoder();
      let text = "", n = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        n += value.length;
        text += dec.decode(value, { stream: true });
        loading.got[path] = Math.min(0.97, n / size);
        showLoading();
      }
      data = JSON.parse(text + dec.decode());
    } else data = await res.json();
    loading.got[path] = 1;
    showLoading();
    return data;
  }

  async function load() {
    if (window.__EARNINGS_DATA__) return window.__EARNINGS_DATA__;
    return readJson("data/cal.json");
  }

  // 株価の反応は読めなくてもカレンダーは出す
  async function loadResults() {
    if (window.__RESULTS_DATA__) return window.__RESULTS_DATA__.results || {};
    try {
      return (await readJson("data/cal_results.json")).results || {};
    } catch { return {}; }
  }

  // 解説も、読めなければボタンを出さないだけにする
  // analysis.json は半導体・AI、analysis_more.json はほかの業種の分 {業種: {updated, items}}。1つの一覧にまとめて使う
  async function loadAnalysis() {
    const read = async (path) => {
      try { return await readJson(path); } catch { return null; }
    };
    const [chip, more] = window.__ANALYSIS_DATA__ ? [window.__ANALYSIS_DATA__, window.__ANALYSIS_MORE__] : await Promise.all([read("data/analysis.json"), read("data/analysis_more.json")]);
    const items = Object.entries({ chip, ...more }).flatMap(([id, a]) =>
      (a?.items || []).map((i) => ({ ...i, updated: a.updated, page: `${id === "chip" ? "" : id + "-"}analysis.html` })));
    return { items };
  }

  // 決算以外の予定。読めなくてもカレンダーは出す
  async function loadMilestones() {
    if (!document.body.hasAttribute("data-milestones")) return [];
    try {
      const res = await fetch("data/milestones.json", { cache: "no-cache" });
      return res.ok ? (await res.json()).items.filter((m) => m.industry === INDUSTRY) : [];
    } catch { return []; }
  }

  // 上場予定（scraper/ipo.py が作る）。日程が決まった会社は決算以外の予定に混ぜ、決まっていない会社は1行で出す
  async function loadIpo() {
    try {
      const res = await fetch("data/ipo_cal.json", { cache: "no-cache" });
      return (res.ok && (await res.json())[INDUSTRY]) || {};
    } catch { return {}; }
  }

  async function loadFlash() {
    if (window.__FLASH_DATA__) return window.__FLASH_DATA__;
    try {
      const res = await fetch("data/flash.json", { cache: "no-cache" });
      return res.ok ? await res.json() : {};
    } catch { return {}; }
  }

  async function loadFamous() {
    try {
      const res = await fetch("data/famous.json", { cache: "no-cache" });
      return res.ok ? await res.json() : [];
    } catch { return []; }
  }

  async function loadClosed() {
    try {
      const res = await fetch("data/closed.json", { cache: "no-cache" });
      return res.ok ? await res.json() : [];
    } catch { return []; }
  }

  async function loadStages() {
    if (INDUSTRY !== "bio") return null;
    try {
      const res = await fetch("data/drug_stages.json", { cache: "no-cache" });
      return res.ok ? await res.json() : null;
    } catch { return null; }
  }

  // この業種の会社だけに絞る。ほかの業種が主な会社（also で載せる会社）は、この業種での分野に置きかえる
  function pickIndustry() {
    // スマホでは業種の並びが画面に収まらないので、今の業種が見えるところまで動かす
    const strip = document.querySelector(".industries .wrap");
    const cur = strip?.querySelector("[aria-current]");
    if (cur) strip.scrollLeft = cur.offsetLeft - strip.offsetLeft - (strip.clientWidth - cur.offsetWidth) / 2;
    const d = state.data;
    const ind = (d.industries || []).find((i) => i.id === INDUSTRY);
    if (!ind) return;
    d.companies = d.companies.flatMap((c) => {
      if ((c.industry || "chip") === INDUSTRY) return [c];
      return c.also?.[INDUSTRY] ? [{ ...c, category: c.also[INDUSTRY] }] : [];
    });
    const ids = new Set(d.companies.map((c) => c.id));
    d.events = d.events.filter((e) => ids.has(e.company));
    d.categories = ind.categories;
    state.label = ind.label;
  }

  async function main() {
    startLoading();
    try {
      [state.data, state.results, state.analysis, state.flash, state.milestones, state.stages, state.famous, state.closed, state.ipo] = await Promise.all([load(), loadResults(), loadAnalysis(), loadFlash(), loadMilestones(), loadStages(), loadFamous(), loadClosed(), loadIpo()]);
      state.milestones = [...state.milestones, ...(state.ipo.items || [])].sort((a, b) => a.start.localeCompare(b.start));
      state.ipo = state.ipo.watch || [];
    } catch (e) {
      clearTimeout(loading.timer);
      $("view-month").hidden = true;
      $("loading").className = "loading";
      $("loading").textContent = e.message;
      return;
    }
    state.wholeEvents = state.data.events;   // 業種で絞る前の全社の予定
    pickIndustry();
    state.data.categories ||= [...new Set(state.data.companies.map((c) => c.category))];
    state.companies = Object.fromEntries(state.data.companies.map((c) => [c.id, c]));
    if (state.mapCat && !state.data.categories.includes(state.mapCat)) state.mapCat = state.data.categories[0];
    $("brand-sub").textContent = `${state.label || "AI半導体・データセンター関連"} ${state.data.companies.length}社`;
    loadFilters();
    loadFavs();
    renderLegends();

    state.calStart = sundayOf(todayJST());
    state.listStart = todayJST();
    for (const b of $$("[data-filter-toggle]")) b.addEventListener("click", toggleFilters);
    for (const b of $$("[data-go]")) b.addEventListener("click", () => go(Number(b.dataset.go)));
    $("chart").addEventListener("click", jumpFromChart);

    window.addEventListener("hashchange", route);
    setupSheet();
    route();
    endLoading();
  }

  main();
})();
