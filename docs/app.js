// 決算カレンダーの画面。data/earnings.json を読んで描画する（ライブラリなし）。
// 表示は「週間」「月間」「業界マップ」「銘柄一覧」の4つ。URLの # で切り替える。
(() => {
  "use strict";

  const DOW = ["日", "月", "火", "水", "木", "金", "土"];
  // 業種（body の data-industry）。半導体・AI は index.html、ほかの業種は scraper/pages.py が index.html から作る
  const INDUSTRY = document.body.dataset.industry || "chip";
  const STORE_KEY = "earnings-calendar-filters-v2" + (INDUSTRY === "chip" ? "" : "-" + INDUSTRY);
  const OPEN_KEY = "earnings-calendar-filters-open";   // 絞り込みを開いたままにするか
  const FAV_KEY = "earnings-calendar-favorites";
  const VIEWS = ["week", "month", "map", "list"];
  // 毎年同じ日の祝日（月間カレンダーで赤くするだけの用途）
  const FIXED_HOLIDAYS = ["01-01", "02-11", "02-23", "04-29", "05-03", "05-04", "05-05", "08-11", "11-03", "11-23"];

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
    { step: "① 燃料と発電", cats: ["石油・天然ガス・燃料", "再エネ・蓄電池", "原子力・核融合"], grow: 3 },
    { step: "② 届ける", cats: ["電力・ガス会社"], grow: 1 },
    { step: "③ 設備をつくる", cats: ["発電・送電の設備"], grow: 1 },
  ];
  const STAGES = { car: CAR_STAGES, robot: ROBOT_STAGES, bio: BIO_STAGES, ent: ENT_STAGES, space: SPACE_STAGES, energy: ENERGY_STAGES }[INDUSTRY] || [
    { step: "① 買う", cats: ["AIの買い手"], grow: 1 },
    { step: "② つなぐ・動かす", cats: ["AIサーバー・ネットワーク", "光・電線", "電力・冷却"], grow: 3 },
    { step: "③ 頭脳と記憶", cats: ["AI半導体", "メモリ・素材"], grow: 2 },
    { step: "④ つくる", cats: ["製造装置", "基板・電子部品"], grow: 2 },
  ];
  const SVG_HEAD = '<svg width="56" height="56" viewBox="0 0 64 64" fill="none" stroke="#12306e" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">';
  const CAT_INFO = {
    "電力・ガス会社": {
      short: "電力・ガス会社", sub: "",
      desc: "電気とガスを届ける会社。燃料の値段、原発の稼働、データセンターの新設で利益が動きます。",
      icon: '<path d="M32 6 20 56M32 6l12 50M24 38h16M21 50h22M26 26h12" /><path d="M12 20h40M16 30h32"/><circle cx="12" cy="24" r="3" fill="#e8711a" stroke="none"/><circle cx="52" cy="24" r="3" fill="#e8711a" stroke="none"/>',
    },
    "原子力・核融合": {
      short: "原子力・核融合", sub: "小型炉・ウランなど",
      desc: "原発の部品と保守、小型原子炉、ウラン、核融合の会社。許認可や再稼働の進み具合で株価が動きます。",
      icon: '<ellipse cx="32" cy="32" rx="24" ry="9" fill="#eaf0ff"/><ellipse cx="32" cy="32" rx="24" ry="9" transform="rotate(60 32 32)"/><ellipse cx="32" cy="32" rx="24" ry="9" transform="rotate(120 32 32)"/><circle cx="32" cy="32" r="5" fill="#e8711a" stroke="none"/>',
    },
    "発電・送電の設備": {
      short: "発電・送電の設備", sub: "タービン・変圧器など",
      desc: "ガスタービン、変圧器、配電盤、電気工事の会社。電力会社とデータセンターの投資が、受注と売上になります。",
      icon: '<rect x="12" y="24" width="40" height="28" rx="3" fill="#eaf0ff"/><path d="M20 24V12M32 24V12M44 24V12M16 12h8M28 12h8M40 12h8M8 52h48"/><path d="M34 28l-8 11h6l-2 9 8-11h-6z" fill="#e8711a" stroke="none"/>',
    },
    "再エネ・蓄電池": {
      short: "再エネ・蓄電池", sub: "",
      desc: "太陽光、風力、地熱と、電気をためる電池の会社。国の補助と金利の影響を受けやすい分野です。",
      icon: '<circle cx="46" cy="16" r="7" fill="#e8711a" stroke="none"/><path d="M8 50l8-22h30l8 22z" fill="#eaf0ff"/><path d="M12 39h38M26 28l-3 22M37 28l3 22"/>',
    },
    "石油・天然ガス・燃料": {
      short: "石油・天然ガス・燃料", sub: "",
      desc: "原油、天然ガス、LNG、水素などの燃料の会社。原油とガスの値段がそのまま利益に響きます。",
      icon: '<path d="M14 18h36v36H14z" fill="#eaf0ff"/><ellipse cx="32" cy="18" rx="18" ry="6" fill="#eaf0ff"/><path d="M14 54c0 3 8 6 18 6s18-3 18-6"/><path d="M32 28c5 7 7 10 7 13a7 7 0 0 1-14 0c0-3 2-6 7-13z" fill="#e8711a" stroke="none"/>',
    },
    "ゲーム会社": {
      short: "ゲーム会社", sub: "家庭用・スマホなど",
      desc: "家庭用ゲームとスマホゲームの会社。新作の発売日と最初の売れ行きで、株価が大きく動きます。",
      icon: '<path d="M20 20h24a14 14 0 0 1 13 19l-2 6a6 6 0 0 1-11 1l-3-6H23l-3 6a6 6 0 0 1-11-1l-2-6a14 14 0 0 1 13-19z" fill="#eaf0ff"/><path d="M21 26v8M17 30h8"/><circle cx="41" cy="33" r="2.4" fill="#e8711a" stroke="none"/><circle cx="46" cy="28" r="2.4" fill="#e8711a" stroke="none"/>',
    },
    "アニメ・キャラクター": {
      short: "アニメ・キャラクター", sub: "漫画・グッズなど",
      desc: "作品とキャラクターを生み出す会社。人気が出ると、グッズ、ゲーム、海外への使用権で長く稼げます。",
      icon: '<path d="M14 26L16 8l12 8h8l12-8 2 18" fill="#eaf0ff"/><circle cx="32" cy="34" r="20" fill="#eaf0ff"/><circle cx="25" cy="33" r="2.2" fill="#12306e" stroke="none"/><circle cx="39" cy="33" r="2.2" fill="#12306e" stroke="none"/><ellipse cx="32" cy="40" rx="3" ry="2.2" fill="#e8711a" stroke="none"/><path d="M6 36h8M50 36h8"/>',
    },
    "映画・テレビ・配信": {
      short: "映画・テレビ・配信", sub: "",
      desc: "映画会社、テレビ局、動画配信の会社。ヒット作の有無、会員の数、広告の売上が決算を左右します。",
      icon: '<rect x="8" y="24" width="48" height="30" rx="3" fill="#eaf0ff"/><path d="M8 24l46-12 2 8L10 32M20 21l5 8M32 18l5 8M44 15l5 8"/><path d="M27 34l12 6-12 7z" fill="#e8711a" stroke="none"/>',
    },
    "音楽・ライブ・レジャー": {
      short: "音楽・ライブ・レジャー", sub: "テーマパークも",
      desc: "音楽、ライブ、カラオケ、テーマパークの会社。入場者の数と、1人が使う金額が見どころです。",
      icon: '<path d="M24 46V14l28-6v32" fill="#eaf0ff"/><path d="M24 22l28-6"/><ellipse cx="18" cy="46" rx="7" ry="5.5" fill="#e8711a" stroke="none"/><ellipse cx="46" cy="40" rx="7" ry="5.5" fill="#e8711a" stroke="none"/>',
    },
    "ロケット・月探査": {
      short: "ロケット・月探査", sub: "打ち上げ・月着陸",
      desc: "ロケットを打ち上げる会社と、月着陸船や宇宙ごみの除去など宇宙で新しい仕事をつくる会社です。打ち上げの成否で株価が大きく動きます。",
      icon: '<path d="M32 6c7 6 10 14 10 22v12H22V28c0-8 3-16 10-22z" fill="#eaf0ff"/><circle cx="32" cy="24" r="4.5"/><path d="M22 32l-8 10v6l8-4M42 32l8 10v6l-8-4"/><path d="M27 44c0 6 2 10 5 14 3-4 5-8 5-14z" fill="#e8711a" stroke="none"/>',
    },
    "衛星・宇宙データ": {
      short: "衛星・宇宙データ", sub: "通信・地球の観測",
      desc: "通信や地球の観測をする衛星をつくり、動かす会社。衛星の数と、国や企業との契約が業績を決めます。",
      icon: '<rect x="25" y="23" width="14" height="18" rx="2" fill="#eaf0ff"/><rect x="5" y="26" width="16" height="12" fill="#eaf0ff"/><rect x="43" y="26" width="16" height="12" fill="#eaf0ff"/><path d="M13 26v12M51 26v12M21 32h4M39 32h4M32 41v5"/><path d="M25 50c4-5 10-5 14 0" stroke="#e8711a"/><circle cx="32" cy="16" r="3" fill="#e8711a" stroke="none"/>',
    },
    "防衛の大手": {
      short: "防衛の大手", sub: "戦闘機・軍艦など",
      desc: "戦闘機、軍艦、ミサイルなどをつくる大きな会社。国の防衛費と受注残が業績の目安です。宇宙の仕事も持つ会社が多い分野です。",
      icon: '<path d="M32 7l20 7v15c0 13-9 22-20 28C21 51 12 42 12 29V14z" fill="#eaf0ff"/><path d="M32 18l3.5 10 11 7v3l-11-3-1 7 4 4H25.5l4-4-1-7-11 3v-3l11-7z" fill="#e8711a" stroke="none"/>',
    },
    "無人機・防衛テック": {
      short: "無人機・防衛テック", sub: "ドローン・AI",
      desc: "無人機（ドローン）や、防衛に使うAIと電子機器の会社。小型株が多く、受注のニュースで大きく動きます。",
      icon: '<rect x="24" y="27" width="16" height="11" rx="4" fill="#eaf0ff"/><path d="M25 29l-9-9M39 29l9-9M25 36l-9 9M39 36l9 9"/><ellipse cx="15" cy="19" rx="9" ry="3"/><ellipse cx="49" cy="19" rx="9" ry="3"/><ellipse cx="15" cy="46" rx="9" ry="3"/><ellipse cx="49" cy="46" rx="9" ry="3"/><circle cx="32" cy="33" r="3" fill="#e8711a" stroke="none"/>',
    },
    "エンジン・部品・素材": {
      short: "エンジン・部品・素材", sub: "チタン・固体燃料など",
      desc: "ロケットや航空機のエンジン、チタンや炭素繊維、固体燃料などを作る会社。日本企業が強い分野です。",
      icon: '<circle cx="32" cy="32" r="23" fill="#eaf0ff"/><path d="M32 27c-3-7-2-12 0-17 5 4 5 11 3 17M37 32c7-3 12-2 17 0-4 5-11 5-17 3M32 37c3 7 2 12 0 17-5-4-5-11-3-17M27 32c-7 3-12 2-17 0 4-5 11-5 17-3"/><circle cx="32" cy="32" r="5" fill="#e8711a" stroke="none"/>',
    },
    "国内の製薬大手": {
      short: "国内の製薬大手", sub: "",
      desc: "日本の製薬会社。いまの主力薬の売れ行きと、次の薬の承認や治験の結果で株価が動きます。",
      icon: '<rect x="10" y="22" width="44" height="20" rx="10" fill="#eaf0ff"/><path d="M32 22h12a10 10 0 0 1 0 20H32z" fill="#e8711a" stroke="none"/><rect x="10" y="22" width="44" height="20" rx="10"/>',
    },
    "海外の製薬大手": {
      short: "海外の製薬大手", sub: "",
      desc: "米国や欧州の製薬会社。肥満症やがんの薬の売れ行きと、有望な薬の買収が注目されます。",
      icon: '<circle cx="32" cy="32" r="20" fill="#eaf0ff"/><path d="M12 32h40M32 12c-12 12-12 28 0 40M32 12c12 12 12 28 0 40"/><circle cx="32" cy="32" r="4" fill="#e8711a" stroke="none"/>',
    },
    "バイオベンチャー": {
      short: "バイオベンチャー", sub: "新しい薬の種",
      desc: "新しい薬の種を見つけて育てる会社。赤字の会社が多く、決算よりも治験の結果や承認で大きく動きます。",
      icon: '<path d="M26 10v16L14 50a4 4 0 0 0 4 6h28a4 4 0 0 0 4-6L38 26V10z" fill="#eaf0ff"/><path d="M22 10h20"/><circle cx="32" cy="44" r="5" fill="#e8711a" stroke="none"/>',
    },
    "製造の受託・装置": {
      short: "製造の受託・装置", sub: "",
      desc: "薬の製造や治験を請け負う会社と、その装置・材料の会社です。",
      icon: '<path d="M8 54V28l14 8v-8l14 8V14h14v40z" fill="#eaf0ff"/><rect x="16" y="42" width="8" height="6" fill="#e8711a" stroke="none"/>',
    },
    "AIの買い手": {
      short: "AIの買い手", sub: "クラウド・AI企業",
      desc: "データセンターに投資する側。設備投資の見通しが、右側すべての需要の目安になります。",
      icon: '<path d="M18 40h30a9 9 0 0 0 0-18 13 13 0 0 0-25-3 10 10 0 0 0-5 21z" fill="#eaf0ff"/><path d="M26 46v8M38 46v8M22 54h20"/><circle cx="32" cy="30" r="4" fill="#e8711a" stroke="none"/>',
    },
    "AIサーバー・ネットワーク": {
      short: "サーバー・ネットワーク", sub: "",
      desc: "サーバーを組み立て、つなぐ会社。買い手の投資が最初に売上になる層です。",
      icon: '<rect x="16" y="8" width="32" height="48" rx="3" fill="#eaf0ff"/><path d="M16 22h32M16 36h32M30 15h12M30 29h12M30 43h12"/><circle cx="22" cy="15" r="1.6" fill="#e8711a" stroke="none"/><circle cx="22" cy="29" r="1.6" fill="#e8711a" stroke="none"/><circle cx="22" cy="43" r="1.6" fill="#e8711a" stroke="none"/>',
    },
    "光・電線": {
      short: "光・電線", sub: "",
      desc: "サーバー同士や建物をつなぐ光ファイバーと電線。",
      icon: '<path d="M6 16c12 0 12 16 26 16s14-16 26-16"/><path d="M6 24c12 0 12 16 26 16s14-16 26-16"/><path d="M6 32c12 0 12 16 26 16s14-16 26-16"/><circle cx="32" cy="32" r="5" fill="#e8711a" stroke="none"/>',
    },
    "電力・冷却": {
      short: "電力・冷却", sub: "",
      desc: "データセンターの電源と冷却設備。",
      icon: '<circle cx="40" cy="36" r="16" fill="#eaf0ff"/><path d="M40 36V24M40 36l10 6M40 36l-10 6"/><path d="M18 8l-8 16h8l-4 14 12-18h-8l6-12z" fill="#e8711a" stroke="#e8711a"/>',
    },
    "AI半導体": {
      short: "AI半導体", sub: "",
      desc: "GPUや専用チップを設計・製造する会社。",
      icon: '<rect x="16" y="16" width="32" height="32" rx="3" fill="#eaf0ff"/><rect x="25" y="25" width="14" height="14" rx="1" fill="#e8711a" stroke="none"/><path d="M24 8v8M32 8v8M40 8v8M24 48v8M32 48v8M40 48v8M8 24h8M8 32h8M8 40h8M48 24h8M48 32h8M48 40h8"/>',
    },
    "メモリ・素材": {
      short: "メモリ・素材", sub: "",
      desc: "HBMなどのメモリと、ウエハーや化学材料。",
      icon: '<path d="M12 42l20 10 20-10-20-10z" fill="#eaf0ff"/><path d="M12 34l20 10 20-10-20-10z" fill="#eaf0ff"/><path d="M12 26l20 10 20-10-20-10z" fill="#ffe6d2"/><path d="M32 16v-6"/>',
    },
    "製造装置": {
      short: "製造装置", sub: "",
      desc: "チップを作る・検査する装置。日本企業が強い分野で、チップメーカーの設備投資が売上になります。",
      icon: '<rect x="8" y="44" width="48" height="10" rx="2" fill="#eaf0ff"/><path d="M20 44V14h22v10"/><path d="M42 24l-6 8h12z" fill="#e8711a" stroke="#e8711a"/><ellipse cx="42" cy="40" rx="10" ry="3" fill="#ffe6d2"/>',
    },
    "基板・電子部品": {
      short: "基板・電子部品", sub: "",
      desc: "チップを載せる基板と、その材料・部品。",
      icon: '<rect x="8" y="12" width="48" height="40" rx="3" fill="#eaf0ff"/><rect x="24" y="24" width="16" height="16" rx="1" fill="#e8711a" stroke="none"/><path d="M14 20h10v4M14 46h10v-6M50 20H40v4M50 46H40v-6"/>',
    },
    "自動運転サービス": {
      short: "自動運転サービス", sub: "無人タクシーなど",
      desc: "無人タクシーや運転ソフトを手がける会社。サービスの広がりが、右側の需要の目安になります。",
      icon: '<path d="M32 54s16-16 16-28a16 16 0 0 0-32 0c0 12 16 28 16 28z" fill="#eaf0ff"/><circle cx="32" cy="26" r="6" fill="#e8711a" stroke="none"/>',
    },
    "車をつくる": {
      short: "車をつくる", sub: "",
      desc: "自動運転や運転支援の機能を車に載せて売る会社。",
      icon: '<path d="M8 38l6-14h32l8 14v10H8z" fill="#eaf0ff"/><circle cx="18" cy="48" r="5" fill="#e8711a" stroke="none"/><circle cx="46" cy="48" r="5" fill="#e8711a" stroke="none"/><path d="M16 36h32"/>',
    },
    "車の頭脳（半導体）": {
      short: "車の頭脳（半導体）", sub: "",
      desc: "周りを見て判断し、車を動かすための半導体の会社。",
      icon: '<rect x="16" y="16" width="32" height="32" rx="3" fill="#eaf0ff"/><rect x="25" y="25" width="14" height="14" rx="1" fill="#e8711a" stroke="none"/><path d="M24 8v8M32 8v8M40 8v8M24 48v8M32 48v8M40 48v8M8 24h8M8 32h8M8 40h8M48 24h8M48 32h8M48 40h8"/>',
    },
    "センサー・部品": {
      short: "センサー・部品", sub: "",
      desc: "カメラ、ライト、地図など、車の目になる部品やデータの会社。",
      icon: '<circle cx="24" cy="32" r="12" fill="#eaf0ff"/><circle cx="24" cy="32" r="5" fill="#e8711a" stroke="none"/><path d="M42 20c6 7 6 17 0 24M50 14c9 11 9 25 0 36"/>',
    },
    "ロボットをつくる": {
      short: "ロボットをつくる", sub: "人型・産業用など",
      desc: "人型ロボットや産業用ロボット、手術支援ロボットを作る会社。受注の伸びが、右側の部品の需要の目安になります。",
      icon: '<rect x="18" y="10" width="28" height="20" rx="5" fill="#eaf0ff"/><circle cx="26" cy="20" r="2.6" fill="#e8711a" stroke="none"/><circle cx="38" cy="20" r="2.6" fill="#e8711a" stroke="none"/><path d="M32 10V5M22 34h20v16H22zM22 38l-9 8M42 38l9 8M27 50v8M37 50v8"/>',
    },
    "工場・物流の自動化": {
      short: "工場・物流の自動化", sub: "",
      desc: "工場や倉庫の機械とロボットをまとめて動かす会社。企業の設備投資がそのまま売上になります。",
      icon: '<path d="M8 54V28l14 8v-8l14 8V14h18v40z" fill="#eaf0ff"/><path d="M4 54h56"/><rect x="16" y="42" width="8" height="7" fill="#e8711a" stroke="none"/><rect x="30" y="42" width="8" height="7" fill="#e8711a" stroke="none"/><path d="M42 22h6M42 30h6"/>',
    },
    "関節・部品": {
      short: "関節・部品", sub: "減速機・モーターなど",
      desc: "減速機、モーター、ベアリングなど、ロボットの関節を動かす部品の会社。日本企業が強い分野です。",
      icon: '<circle cx="32" cy="32" r="16" fill="#eaf0ff"/><circle cx="32" cy="32" r="6" fill="#e8711a" stroke="none"/><path d="M32 8v8M32 48v8M8 32h8M48 32h8M15 15l6 6M43 43l6 6M49 15l-6 6M21 43l-6 6"/>',
    },
    "ロボットの頭脳と目": {
      short: "ロボットの頭脳と目", sub: "AI・センサーなど",
      desc: "周りを見て、考えて動くための半導体、AI、センサーの会社。",
      icon: '<path d="M6 32s10-16 26-16 26 16 26 16-10 16-26 16S6 32 6 32z" fill="#eaf0ff"/><rect x="24" y="24" width="16" height="16" rx="2" fill="#e8711a" stroke="none"/><path d="M28 18v6M36 18v6M28 40v6M36 40v6"/>',
    },
  };

  const state = {
    data: null,
    companies: {},
    view: "month",
    market: "all",            // all / JP / US / INTL（米日以外の海外）
    categories: new Set(),    // 空なら全分野
    weekStart: null,          // 表示中の週の月曜日
    month: null,              // 表示中の月の1日
    selDay: null,             // 月間で選んだ日（YYYY-MM-DD）
    mapCat: "製造装置",        // null ならすべてのカテゴリ
    favs: new Set(),          // お気に入り（★）の会社
    favOnly: false,           // お気に入りだけ表示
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
  // 「今週」: 土日に見たときは、これから来る次の週を今週として扱う
  const currentWeekStart = () => { const t = todayJST(); return t.getDay() % 6 === 0 ? mondayOf(addDays(t, 2)) : mondayOf(t); };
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

  // ---------- 予定の扱い ----------
  // カレンダーに置く日付と時刻は、すべて日本時間。
  // 海外の会社で時刻が出ていない予定は、いつもの発表時刻から日本時間に直してある（jst_guess。米国の引け後なら日本の翌朝）
  const placeDate = (ev) => (ev.jst ? ev.jst.slice(0, 10) : ev.date);
  const timeOf = (ev) => (ev.jst ? ev.jst.slice(11, 16).replace(/^0/, "") : null);
  const timeLabel = (ev) => { const t = timeOf(ev); return t && ev.jst_guess ? `${t}頃（例年）` : t; };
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
  const VERDICT = { beat: ["好決算 ▲", "b-up"], miss: ["予想未達 ▼", "b-down"], inline: ["予想どおり", "b-flat"] };
  const EPS_TEXT = { beat: "市場予想を上回りました（好決算）", miss: "市場予想を下回りました", inline: "市場予想どおりでした" };
  const epsMark = (r) => (r?.eps === "beat" ? el("span", { class: "mv good" }, "▲") : r?.eps === "miss" ? el("span", { class: "mv bad" }, "▼") : null);
  const pctText = (x) => `${x > 0 ? "+" : ""}${(x * 100).toFixed(1)}%`;
  const badgeOf = (ev) => {
    const r = resultOf(ev);
    if (r?.eps) return VERDICT[r.eps];
    return ev.status === "done" ? ["発表済み", "b-done"]
      : ev.approx ? [approxShort(ev), "b-approx"]
      : ev.status === "confirmed" ? ["確定", "b-conf"]
      : ["予想", "b-est"];
  };
  const badge = (ev) => { const [t, c] = badgeOf(ev); return el("span", { class: `badge ${c}` }, t); };
  const statusText = (ev) => {
    if (ev.status === "confirmed" && ev.approx) return `${ev.approx}（会社発表・日付は未定）`;
    if (ev.status === "confirmed" && ev.via === "yahoo") return "確定（Yahoo Finance の決算予定日）";
    return { confirmed: "確定（会社発表）", estimated: "予想（前年同期などから推定）", done: "発表済み" }[ev.status];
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
    const rank = (e) => (e.status === "done" ? 2 : e.status === "estimated" ? 1 : 0);
    for (const k in by) by[k].sort((a, b) => rank(a) - rank(b) || ((a.jst || "").slice(11) || "99").localeCompare((b.jst || "").slice(11) || "99"));
    return by;
  };
  // 決算以外の予定（申請・審査の期限・承認・治験の結果・学会）。日付が出ているものは day、時期だけのものは start〜end を持つ
  const showEarnings = () => state.show !== "milestones";
  const milestoneVisible = (m) => state.show !== "earnings" && (m.companies.length
    ? m.companies.some((id) => companyVisible(state.companies[id]))
    : state.market === "all" && !state.categories.size && !state.favOnly);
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

  // ---------- お気に入り（★） ----------
  function loadFavs() {
    try { state.favs = new Set(JSON.parse(localStorage.getItem(FAV_KEY) || "[]")); } catch { state.favs = new Set(); }
  }
  function toggleFav(id) {
    state.favs.has(id) ? state.favs.delete(id) : state.favs.add(id);
    if (!state.favs.size) state.favOnly = false;
    try { localStorage.setItem(FAV_KEY, JSON.stringify([...state.favs])); } catch { /* 保存できない環境では何もしない */ }
  }
  function favButton(c, after) {
    const on = state.favs.has(c.id);
    return el("button", {
      type: "button", class: `fav ${on ? "on" : ""}`, "aria-pressed": String(on),
      "aria-label": on ? `${c.name}をお気に入りから外す` : `${c.name}をお気に入りに入れる`,
      title: on ? "お気に入りから外す" : "お気に入りに入れる（★だけの表示や、カレンダーへの書き出しに使えます）",
      onclick: (e) => { e.stopPropagation(); toggleFav(c.id); after?.(); },
    }, on ? "★" : "☆");
  }

  // ---------- カレンダーアプリへの書き出し ----------
  const icsDate = (s) => s.replace(/-/g, "");
  const nextDay = (s) => ymd(addDays(parse(s), 1));
  function eventTitle(ev) {
    const c = state.companies[ev.company];
    const t = timeOf(ev);
    return `${c.name}（${c.id}）決算${t ? " " + t + (ev.jst_guess ? "頃" : "") : ""}${ev.status === "estimated" ? "［予想］" : ""}`;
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
  const upcoming = (filter) => state.data.events
    .filter((e) => e.status !== "done" && !e.approx && parse(placeDate(e)) >= todayJST() && filter(e))
    .sort((a, b) => placeDate(a).localeCompare(placeDate(b)));

  // ---------- 会社の検索 ----------
  function renderSearch() {
    const box = $("search");
    if (!box || box.dataset.ready) return;
    box.dataset.ready = "1";
    const list = el("datalist", { id: "company-names" },
      state.data.companies.map((c) => el("option", { value: `${c.name}（${c.id}）` })));
    const input = el("input", { type: "search", id: "search-input", placeholder: `会社名・コードで探す（例：${{ car: "トヨタ、TSLA", robot: "ファナック、TSLA", bio: "中外製薬、LLY", ent: "任天堂、NFLX", space: "三菱重工、SPCX", energy: "関西電力、CEG" }[INDUSTRY] || "フジクラ、NVDA"}）`, list: "company-names", "aria-label": "会社を探す", autocomplete: "off" });
    const find = () => {
      const q = input.value.trim().toLowerCase().replace(/[（）()\s]/g, "");
      if (!q) return;
      const hit = state.data.companies.find((c) => `${c.name}${c.id}`.toLowerCase().replace(/[（）()\s]/g, "") === q)
        || state.data.companies.find((c) => [c.name, c.id, c.name_en || ""].some((x) => x.toLowerCase().replace(/\s/g, "").includes(q)));
      if (hit) location.href = `c/${encodeURIComponent(hit.id)}.html`;
      else $("search-msg").textContent = "見つかりませんでした。会社一覧から探してください。";
    };
    input.addEventListener("change", find);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") find(); });
    box.replaceChildren(input, list, el("button", { type: "button", class: "btn", onclick: find }, "探す"),
      el("span", { id: "search-msg", class: "muted small", role: "status" }));
  }

  // ---------- 共通の部品 ----------
  function pillButton(label, pressed, onclick) {
    return el("button", { type: "button", "aria-pressed": String(pressed), onclick }, label);
  }

  const MARKETS = [["all", "すべて"], ["JP", "日本株"], ["US", "米国株"], ["INTL", "海外株"]];
  // 決算以外の予定の呼び方（業種ごと。scraper/milestones.py の WORDS と合わせる）
  const MS_WORDS = {
    energy: { only: "原発・制度だけ", badge: "原発・制度", legend: "原発の再稼働や審査、電力の入札、産油国の会合など、決算以外の予定", group: "原発・規制・産油国の会合など", month: "原発・制度などの予定", count: "原発・制度など" },
    space: { only: "打ち上げ・国会だけ", badge: "打ち上げ・国会", legend: "ロケットの打ち上げや、国会・予算・政策など、決算以外の予定", group: "打ち上げ・国会など", month: "打ち上げ・国会などの予定", count: "打ち上げ・国会など" },
    ent: { only: "発売・公開だけ", badge: "発売・公開", legend: "ゲームの発売、映画の公開、催し、裁判など、決算以外の予定", group: "発売・公開など", month: "発売・公開などの予定", count: "発売・公開など" },
  }[INDUSTRY] || { only: "申請・承認・治験だけ", badge: "申請・承認", legend: "決算以外の予定（審査の期限、治験の結果、学会など）", group: "申請・承認・治験など", month: "申請・承認・治験の予定", count: "申請・承認など" };
  const SHOWS = [["all", "すべて"], ["earnings", "決算だけ"], ["milestones", MS_WORDS.only]];

  // 今かけている絞り込み [[表示, 外す処理], …]。たたんでいても何で絞っているかが分かるように、バーに並べる
  function activeFilters(marketOnly) {
    const on = [];
    if (state.market !== "all") on.push([MARKETS.find(([k]) => k === state.market)[1], () => { state.market = "all"; }]);
    if (state.favOnly) on.push(["★だけ", () => { state.favOnly = false; }]);
    if (!marketOnly) {
      if (state.milestones.length && state.show !== "all") on.push([SHOWS.find(([k]) => k === state.show)[1], () => { state.show = "all"; }]);
      for (const cat of state.categories) on.push([cat, () => { state.categories.delete(cat); }]);
    }
    return on;
  }

  function filterBar(box, marketOnly) {
    const on = activeFilters(marketOnly);
    const redo = (undo) => { undo(); saveFilters(); renderView(); };
    return el("div", { class: "filter-bar" },
      el("button", {
        type: "button", class: "filter-toggle", "aria-expanded": String(state.filtersOpen),
        onclick: (e) => {
          state.filtersOpen = !state.filtersOpen;
          try { localStorage.setItem(OPEN_KEY, state.filtersOpen ? "1" : ""); } catch { /* 保存できない環境では何もしない */ }
          renderFilters();
          box.querySelector(".filter-toggle").focus();
        },
      }, "絞り込み"),
      on.length
        ? el("div", { class: "filter-chips" },
          ...on.map(([label, undo]) => el("button", { type: "button", class: "chip", "aria-label": `${label}の絞り込みを外す`, onclick: () => redo(undo) }, `${label} ×`)),
          on.length > 1 ? el("button", { type: "button", class: "ghost", onclick: () => redo(() => on.forEach(([, undo]) => undo())) }, "すべて外す") : "")
        : el("span", { class: "muted small" }, "すべて表示中"));
  }

  function renderFilters() {
    for (const box of $$("[data-filters]")) {
      const marketOnly = box.hasAttribute("data-market-only");
      if (!state.filtersOpen) {
        box.replaceChildren(filterBar(box, marketOnly));
        continue;
      }
      const markets = el("div", { class: "filter-group", role: "group", "aria-label": "市場" },
        el("span", { class: "filter-label" }, "市場"),
        ...MARKETS.map(([k, label]) =>
          pillButton(label, state.market === k, () => { state.market = k; saveFilters(); renderView(); })));
      const parts = [filterBar(box, marketOnly), markets];
      if (state.favs.size) {
        parts.push(el("div", { class: "filter-group", role: "group", "aria-label": "お気に入り" },
          el("span", { class: "filter-label" }, "お気に入り"),
          pillButton(`★だけ表示（${state.favs.size}社）`, state.favOnly, () => { state.favOnly = !state.favOnly; renderView(); }),
          el("button", { type: "button", class: "ghost", onclick: () => downloadIcs(upcoming((e) => state.favs.has(e.company)), "earnings-favorites.ics") }, "★の予定をカレンダーアプリへ")));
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
        el("summary", {}, "印と色の見方"),
        el("div", { class: "legend-items" },
          el("span", {}, el("span", { class: "badge b-conf" }, "確定"), "決まった日付（会社の発表か、Yahoo Finance の確定日）"),
          el("span", {}, el("span", { class: "badge b-est" }, "予想"), "前年同期から推定（会社発表で自動置換）"),
          el("span", {}, el("span", { class: "badge b-approx" }, "下旬"), "時期のみ発表"),
          el("span", {}, el("span", { class: "badge b-up" }, "好決算 ▲"), el("span", { class: "badge b-down" }, "予想未達 ▼"), "1株利益が市場予想を上回った／下回った"),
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
      el("p", { class: "small" }, el("b", {}, "次は："), s.next),
      long ? el("p", { class: "small" }, s.note, s.sold ? "ほかに発売中の薬があります。" : "", " ",
        s.page ? el("a", { href: s.page }, "くわしい解説") : el("a", { href: s.source, target: "_blank", rel: "noopener" }, `出典（${s.source_name}）`)) : null);
  }

  // 銘柄1行（週間・月間の右の一覧）
  function eventRow(ev, { withCategory = true } = {}) {
    const c = state.companies[ev.company];
    const t = timeLabel(ev);
    const a = analysisOf(ev);
    const flash = flashOf(ev);
    const sub = [withCategory ? c.category : null, t].filter(Boolean).join(" ・ ");
    return el("li", {}, el("button", { type: "button", class: "row", onclick: () => openDetail(ev) },
      el("div", { class: "row-main" },
        el("div", { class: "row-title" },
          el("span", { class: codeClass(c) }, c.id),
          el("span", { class: "name" }, state.favs.has(c.id) ? "★ " : "", c.name)),
        sub ? el("div", { class: "row-sub" }, sub) : null),
      badge(ev), stageCell(c)),
      flash ? el("a", { class: "row-analysis", href: flash, "aria-label": `${c.name}の決算解説を見る` }, "決算解説を見る ›")
        : a ? el("button", {
        type: "button", class: "row-analysis", "aria-label": `${c.name}の${analysisLabel(a)}`,
        onclick: () => openAnalysis(ev, a),
      }, `${analysisLabel(a)} ›`) : null);
  }

  // 決算以外の予定1行
  function milestoneRow(m) {
    const who = milestoneWho(m);
    return el("li", {}, el("button", { type: "button", class: "row", onclick: () => openMilestone(m) },
      el("div", { class: "row-main" },
        el("div", { class: "row-title" }, el("span", { class: "name wrap-name" }, m.title)),
        el("div", { class: "row-sub" }, [who, m.day ? null : m.approx, m.state === "done" && m.result ? m.result : m.state === "check" ? "結果を確認中" : null].filter(Boolean).join(" ・ "))),
      el("span", { class: `badge ${m.state === "plan" ? "b-ms" : "b-done"}` }, m.kind_name)));
  }

  function groupedRows(evs, ms = []) {
    const out = [];
    if (ms.length) out.push(el("div", { class: "group-label" }, MS_WORDS.group), el("ul", { class: "row-list" }, ms.map(milestoneRow)));
    for (const [m, label] of [["JP", "日本株"], ["US", "米国株"], ["INTL", "海外株"]]) {
      const list = evs.filter((e) => state.companies[e.company].market === m);
      if (list.length) out.push(el("div", { class: "group-label" }, label), el("ul", { class: "row-list" }, list.map((e) => eventRow(e))));
    }
    return out;
  }

  // ---------- 週間 ----------
  function renderNext() {
    const today = todayJST();
    const list = state.data.events
      .filter((e) => e.status === "confirmed" && !e.approx && visible(e) && parse(placeDate(e)) >= today)
      .sort((a, b) => (a.jst || a.date).localeCompare(b.jst || b.date))
      .slice(0, 4);
    const ol = $("next");
    if (!list.length) {
      ol.replaceChildren(el("li", { class: "empty" }, "条件に合う確定済みの予定がありません"));
      return;
    }
    ol.replaceChildren(...list.map((ev) => {
      const c = state.companies[ev.company];
      const days = daysBetween(today, parse(placeDate(ev)));
      return el("li", {}, el("button", { type: "button", class: "next-card", onclick: () => openDetail(ev) },
        el("div", { class: "next-top" },
          el("span", { class: "mono small muted" }, c.id),
          el("span", { class: "next-days" }, days === 0 ? "今日" : `あと${days}日`)),
        el("div", { class: "next-name" }, c.name),
        el("div", { class: "next-when" }, whenText(ev), el("span", { class: "badge b-conf" }, "確定"))));
    }));
  }

  function renderWeekTabs(by, byMs) {
    const base = currentWeekStart();
    const tabs = [];
    for (let i = 0; i < 12; i++) {
      const mon = addDays(base, i * 7);
      let n = 0;
      for (let k = 0; k < 7; k++) n += (by[ymd(addDays(mon, k))] || []).length + (byMs[ymd(addDays(mon, k))] || []).length;
      tabs.push(el("button", {
        type: "button",
        "aria-pressed": String(ymd(mon) === ymd(state.weekStart)),
        onclick: () => { state.weekStart = mon; renderWeek(); },
      }, el("b", {}, i === 0 ? `今週 ${md(mon)}〜` : `${md(mon)}〜`), el("span", {}, `${n}件`)));
    }
    $("week-tabs").replaceChildren(...tabs);
  }

  function renderWeek() {
    const by = eventsByDay();
    const byMs = milestonesByDay();
    renderNext();
    renderWeekTabs(by, byMs);
    const mon = state.weekStart;
    const today = ymd(todayJST());
    const days = [];
    for (let k = 0; k < 7; k++) {
      const d = addDays(mon, k);
      const evs = by[ymd(d)] || [];
      const ms = byMs[ymd(d)] || [];
      if (k >= 5 && !evs.length && !ms.length) continue; // 土日は予定があるときだけ出す
      days.push([d, evs, ms]);
    }
    const last = days[days.length - 1][0];
    $("week-title").textContent =
      `${mon.getFullYear()}年${mon.getMonth() + 1}月${mon.getDate()}日（月）〜 ${last.getMonth() !== mon.getMonth() ? last.getMonth() + 1 + "月" : ""}${last.getDate()}日（${DOW[last.getDay()]}）`;
    $("week-board").replaceChildren(...days.map(([d, evs, ms]) => el("div", {
      class: `week-day ${ymd(d) === today ? "is-today" : ""} ${d.getDay() % 6 === 0 ? "weekend" : ""}`,
    },
      el("div", { class: "week-day-head" }, el("span", {}, mdw(d)), evs.length + ms.length ? el("span", { class: "count" }, evs.length + ms.length) : null),
      el("div", { class: "week-day-body" }, evs.length + ms.length ? groupedRows(evs, ms) : el("div", { class: "empty small" }, "予定なし")))));
  }

  // ---------- 月間 ----------
  function renderMonthTabs(by, byMs) {
    const t = todayJST();
    const tabs = [];
    for (let i = 0; i < 4; i++) {
      const m = new Date(t.getFullYear(), t.getMonth() + i, 1);
      const key = ymd(m).slice(0, 7);
      const n = [by, byMs].flatMap(Object.entries).filter(([k]) => k.startsWith(key)).reduce((s, [, v]) => s + v.length, 0);
      const label = i === 0 || m.getMonth() === 0 ? `${m.getFullYear()}年${m.getMonth() + 1}月` : `${m.getMonth() + 1}月`;
      tabs.push(el("button", {
        type: "button",
        "aria-pressed": String(key === ymd(state.month).slice(0, 7)),
        onclick: () => setMonth(m),
      }, el("b", {}, label), el("span", {}, `${n}件`)));
    }
    $("month-tabs").replaceChildren(...tabs);
  }

  function setMonth(m) {
    state.month = new Date(m.getFullYear(), m.getMonth(), 1);
    const key = ymd(state.month).slice(0, 7);
    const today = ymd(todayJST());
    if (today.startsWith(key)) state.selDay = today;
    else {
      const by = { ...eventsByDay(), ...milestonesByDay() };
      state.selDay = Object.keys(by).filter((k) => k.startsWith(key)).sort()[0] || `${key}-01`;
    }
    renderMonth();
  }

  function renderMonth() {
    const by = eventsByDay();
    const byMs = milestonesByDay();
    renderMonthTabs(by, byMs);
    const first = state.month;
    $("month-title").textContent = `${first.getFullYear()}年${first.getMonth() + 1}月`;
    const today = ymd(todayJST());
    const cells = DOW.map((d, i) => el("div", { class: `dow ${i === 0 ? "sun" : i === 6 ? "sat" : ""}`, role: "columnheader" }, d));
    const start = addDays(first, -first.getDay());
    for (let i = 0; i < 42; i++) {
      const d = addDays(start, i);
      if (i === 35 && d.getMonth() !== first.getMonth()) break; // 5週で収まる月は6週目を描かない
      const key = ymd(d);
      const evs = by[key] || [];
      const ms = byMs[key] || [];
      const n = evs.length + ms.length;
      const other = d.getMonth() !== first.getMonth();
      const cls = ["cell", other && "other", key === today && "is-today", key === state.selDay && "selected",
        d.getDay() === 0 && "sun", d.getDay() === 6 && "sat", FIXED_HOLIDAYS.includes(key.slice(5)) && "holiday"].filter(Boolean).join(" ");
      cells.push(el("button", {
        type: "button", class: cls, role: "gridcell",
        "aria-label": `${mdw(d)} ${evs.length}社${ms.length ? `、${MS_WORDS.count}${ms.length}件` : ""}`,
        onclick: () => {
          state.selDay = key; if (other) state.month = new Date(d.getFullYear(), d.getMonth(), 1); renderMonth();
          if (window.innerWidth <= 640 && n) $("day-title").scrollIntoView({ behavior: "smooth", block: "start" });
        },
      },
        el("div", { class: "cell-top" }, el("span", { class: "cell-num" }, d.getDate()), n ? el("span", { class: `count ${ms.length ? "has-ms" : ""}` }, n) : null,
          evs.some((e) => epsMark(resultOf(e))) ? el("span", { class: "cell-marks" }, evs.map((e) => epsMark(resultOf(e))).filter(Boolean).slice(0, 3)) : null),
        ...ms.slice(0, 2).map((m) => el("div", { class: `cell-name ${m.state === "plan" ? "ms" : "done"}`, title: m.title }, m.short || m.title)),
        ...evs.slice(0, 3 - Math.min(ms.length, 2)).map((ev) => {
          const kind = ev.status === "done" ? "done" : ev.approx ? "approx" : ev.status === "confirmed" ? "conf" : "";
          return el("div", { class: `cell-name ${kind}` }, epsMark(resultOf(ev)), state.companies[ev.company].name);
        }),
        n > 3 || ms.length > 2 ? el("div", { class: "cell-more" }, ms.length ? `ほか${n - Math.min(ms.length, 2) - Math.min(evs.length, 3 - Math.min(ms.length, 2))}件` : `ほか${n - 3}社`) : null));
    }
    $("month-grid").replaceChildren(...cells);

    const sel = state.selDay ? parse(state.selDay) : first;
    const list = by[ymd(sel)] || [];
    const msList = byMs[ymd(sel)] || [];
    $("day-title").replaceChildren(...[mdw(sel), list.length || msList.length ? el("span", { class: "count" }, msList.length ? `${list.length + msList.length}件` : `${list.length}社`) : null].filter(Boolean));
    $("day-list").replaceChildren(...(list.length || msList.length ? groupedRows(list, msList) : [el("li", { class: "empty" }, state.milestones.length ? "この日の予定はありません" : "この日の決算予定はありません")]));
    renderMonthMilestones(first);
  }

  // その月にかかる申請・承認・治験の予定（日付が決まっていないものも）
  function renderMonthMilestones(first) {
    if (!state.milestones.length) return;
    let box = $("month-milestones");
    if (!box) {
      box = el("section", { class: "panel", id: "month-milestones", "aria-labelledby": "ms-title" });
      document.querySelector(".month-layout").after(box);
    }
    const a = ymd(first), b = ymd(new Date(first.getFullYear(), first.getMonth() + 1, 0));
    const list = state.milestones.filter((m) => m.start <= b && m.end >= a && milestoneVisible(m));
    const dated = list.filter((m) => m.day);
    const rough = list.filter((m) => !m.day);
    box.hidden = state.show === "earnings";
    box.replaceChildren(
      el("div", { class: "panel-head" },
        el("h2", { id: "ms-title" }, `${first.getMonth() + 1}月の${MS_WORDS.month}`),
        el("a", { class: "small", href: `${INDUSTRY}-pipeline.html` }, "すべての予定を見る")),
      ...(list.length ? [
        dated.length ? [el("div", { class: "group-label" }, "日付が出ているもの"), el("ul", { class: "row-list" }, dated.map((m) => {
          const li = milestoneRow(m);
          li.querySelector(".row-title").prepend(el("span", { class: "ms-day" }, md(parse(m.day))));
          return li;
        }))] : [],
        rough.length ? [el("div", { class: "group-label" }, "時期だけ出ているもの（カレンダーの日付には入りません）"), el("ul", { class: "row-list" }, rough.map(milestoneRow))] : [],
      ].flat() : [el("p", { class: "empty" }, "この月の予定はありません")]));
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
              el("span", { html: SVG_HEAD + info.icon + "</svg>" }),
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

  // ---------- 銘柄一覧 ----------
  function renderList() {
    const t = state.data.generated_at;
    $("updated").textContent = t
      ? `最終更新 ${new Date(t).toLocaleString("ja-JP", { timeZone: "Asia/Tokyo" })}（日本時間）`
      : "";
    const today = todayJST();
    const bio = !!state.stages;   // 創薬は、社名の右に「新薬の状況」の欄を作る（コードと市場は社名の下にまとめる）
    const head = el("tr", {}, (bio ? ["銘柄", "新薬の状況", "次回の決算", "自動取得", "最終成功"] : ["コード", "銘柄", "市場", "カテゴリ", "次回の決算", "自動取得", "最終成功"]).map((h) => el("th", {}, h)));
    const body = state.data.companies.filter((c) => companyVisible(c)).map((c) => {
      const st = state.data.status?.[c.id] || {};
      const next = nextEventOf(c.id, today);
      const okCell = st.ok === true ? el("span", { class: "ok", title: st.message || "" }, st.source ? "成功" : "成功（Yahoo）")
        : st.ok === false && st.yahoo ? el("span", { class: "ok", title: `会社のページから読めなかったため、Yahoo Finance で確認しました。${st.message || ""}` }, "成功（Yahoo）")
        : st.ok === false ? el("span", { class: "ng", title: st.message || "" }, "失敗（前回の値を表示中）")
        : el("span", { class: "na", title: st.message || "" }, st.checked_at ? "週2回確認" : "未実行");
      const name = [favButton(c, renderList), " ", el("a", { href: `c/${encodeURIComponent(c.id)}.html` }, c.name)];
      const category = `${c.category}${c.role === "leader" ? "（けん引役）" : ""}`;
      return el("tr", {},
        ...(bio ? [
          el("td", { class: "st-name" }, name, el("p", { class: "muted small" }, `${c.id} ・ ${marketLabel(c)}`), el("p", { class: "muted small" }, category)),
          el("td", { class: "st-stage" }, stageBlock(c) || el("p", { class: "muted small" }, NO_STAGE)),
        ] : [el("td", { class: "mono" }, c.id), el("td", {}, name), el("td", {}, marketLabel(c)), el("td", {}, category)]),
        el("td", { class: "st-next" }, next ? [whenText(next), " ", badge(next)] : "—"),
        el("td", {}, okCell),
        el("td", {}, st.last_success ? new Date(st.last_success).toLocaleDateString("ja-JP") : "—"));
    });
    if (state.stages && !$("stage-guide")) {
      $("status").closest(".scroll-x").before(el("details", { class: "more wide", id: "stage-guide" },
        el("summary", {}, "薬の絵の見方（オレンジの枠が今の段階）"),
        el("div", { class: "next-body" }, el("div", { html: state.stages.road }),
          el("p", { class: "small" }, "会社ごとに、注目される新薬を1つ選んで、今の段階を示しています。ほかの薬は別の段階にいることがあります。"))));
    }
    $("status").classList.toggle("with-stage", bio);
    $("status").replaceChildren(el("thead", {}, head), el("tbody", {}, body));
  }

  // ---------- 詳細 ----------
  function openDetail(ev) {
    const c = state.companies[ev.company];
    const rows = [["状態", statusText(ev)], ["決算", ev.label || "—"]];
    if (ev.approx) {
      rows.push(["時期", `${ev.approx}（日付はまだ発表されていません）`]);
    } else {
      const t = timeOf(ev);
      rows.push(["日本時間", `${fmtDate(placeDate(ev))}${t ? ` ${t}頃` : ""}${ev.jst_guess ? "（会社は時刻を未発表。例年の発表時刻から）" : ""}`]);
      if (c.market !== "JP") rows.push(["現地の日付", `${fmtDate(ev.date)}${ev.time ? " " + ev.time : ""}（現地時間）`]);
    }
    if (ev.basis) rows.push(["推定の根拠", ev.basis]);
    const r = resultOf(ev);
    if (ev.status === "done") {
      rows.push(["市場予想との比較", r?.eps ? `1株利益が${EPS_TEXT[r.eps]}` : "市場予想のデータがないため、判定していません"]);
      if (r?.eps_actual != null) rows.push(["1株利益", `実績 ${r.eps_actual} ／ 市場予想 ${r.eps_estimate}（現地通貨）`]);
    }
    if (r?.change != null) {
      const md = (s) => `${+s.slice(5, 7)}/${+s.slice(8, 10)}`;
      rows.push(["発表後の株価", `${pctText(r.change)}（${md(r.base_date)}→${md(r.react_date)}の終値、現地）`]);
    }
    rows.push(["カテゴリ", `${c.category}・${c.role === "leader" ? "けん引役" : "関連株"}`]);
    rows.push(["出典", el("a", { href: ev.source || c.ir_url, target: "_blank", rel: "noopener" },
      ev.status === "estimated" ? "IRページで確認する" : "出典を開く")]);
    rows.push(["くわしく", el("a", { href: `c/${encodeURIComponent(c.id)}.html` }, `${c.name}の決算発表日と過去の決算`)]);
    if (ev.status !== "done" && !ev.approx) {
      rows.push(["予定に入れる", el("span", { class: "cal-links" },
        el("a", { href: googleCalendarUrl(ev), target: "_blank", rel: "noopener" }, "Googleカレンダー"),
        el("button", { type: "button", class: "linklike", onclick: () => downloadIcs([ev], `earnings-${ev.company}-${placeDate(ev)}.ics`) }, "iPhone・Outlook（.ics）"))]);
    }
    const a = analysisOf(ev);
    $("detail").classList.remove("wide");
    $("detail-body").replaceChildren(
      el("p", { class: "eyebrow" }, `${c.id} ・ ${c.name_en} ・ ${marketLabel(c)}`),
      el("h3", { id: "detail-title" }, favButton(c, () => { openDetail(ev); renderView(); }), " ", c.name, " ", badge(ev)),
      flashOf(ev) ? el("a", { class: "btn-analysis", href: flashOf(ev) }, "決算解説を見る")
        : a ? el("button", { type: "button", class: "btn-analysis", onclick: () => openAnalysis(ev, a) }, analysisLabel(a)) : "",
      stageBlock(c, { long: true }) || "",
      el("dl", {}, rows.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])));
    if (!$("detail").open) $("detail").showModal();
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
    rows.push(["出典", el("a", { href: m.source, target: "_blank", rel: "noopener" }, m.source_name)]);
    rows.push(["確認した日", fmtDate(m.checked)]);
    $("detail").classList.remove("wide");
    $("detail-body").replaceChildren(
      el("p", { class: "eyebrow" }, cs.map((c) => `${c.id} ・ ${c.name}`).join(" ／ ") || m.kind_name),
      el("h3", { id: "detail-title" }, m.title, " ", el("span", { class: `badge ${m.state === "plan" ? "b-ms" : "b-done"}` }, m.kind_name)),
      el("dl", {}, rows.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])));
    if (!$("detail").open) $("detail").showModal();
  }

  // 決算の解説を、同じダイアログの中に出す
  function openAnalysis(ev, a) {
    const c = state.companies[ev.company];
    const box = (title, g) => el("div", { class: `an-box ${g.grade}` }, el("span", { class: "an-cap" }, title), el("b", {}, g.label), el("p", {}, g.text));
    const [y, m, d] = a.updated.split("-").map(Number);
    $("detail").classList.add("wide");
    $("detail-body").replaceChildren(
      el("p", { class: "eyebrow" }, `${c.id} ・ ${whenText(ev)}（日本時間）`),
      el("h3", { id: "detail-title" }, `${a.name}${a.done ? "の決算解説" : "の決算の見どころ"}`),
      el("div", { class: "analysis" },
        a.verdict ? el("div", { class: "an-boxes" }, box("決算の中身", a.verdict), box("株価の反応", a.reaction)) : null,
        a.result ? [el("h4", {}, "結果のくわしい数字"), el("p", {}, a.result)] : null,
        el("h4", {}, a.done ? "見られていた点" : "注目する点"),
        el("ul", {}, a.watch.map((w) => el("li", {}, w))),
        el("h4", {}, "主に影響しやすい日本株"),
        el("dl", { class: "an-impact" }, a.impact.flatMap((x) => [
          el("dt", {}, x.names.flatMap((n, i) => [i ? "・" : null, n.id ? el("a", { href: `c/${encodeURIComponent(n.id)}.html` }, n.name) : n.name])),
          el("dd", {}, x.reason)])),
        el("p", { class: "muted small" }, `${y}年${m}月${d}日時点の解説です。影響しやすい日本株は、取引のつながりなどから挙げたもので、必ずそう動くという意味ではありません。投資の助言ではありません。`)),
      el("div", { class: "an-actions" },
        el("button", { type: "button", class: "btn", onclick: () => openDetail(ev) }, "← 発表日・1株利益"),
        el("a", { class: "btn", href: `${a.page}#${a.id}` }, "ほかの解説と出典"),
        el("button", { type: "button", class: "btn", onclick: () => $("detail").close() }, "閉じる")));
    if (!$("detail").open) $("detail").showModal();
    $("detail").scrollTop = 0;
  }

  // ---------- 画面の切り替え ----------
  function renderView() {
    for (const v of VIEWS) $(`view-${v}`).hidden = v !== state.view;
    for (const a of $$(".tabs a")) {
      if (a.dataset.view === state.view) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    }
    renderFilters();
    ({ week: renderWeek, month: renderMonth, map: renderMap, list: renderList })[state.view]();
  }

  function route() {
    const v = location.hash.replace("#", "");
    state.view = VIEWS.includes(v) ? v : "month";
    renderView();
  }

  async function load() {
    if (window.__EARNINGS_DATA__) return window.__EARNINGS_DATA__;
    const res = await fetch("data/earnings.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(`データを読み込めませんでした（${res.status}）`);
    return res.json();
  }

  // 株価の反応は読めなくてもカレンダーは出す
  async function loadResults() {
    if (window.__RESULTS_DATA__) return window.__RESULTS_DATA__.results || {};
    try {
      const res = await fetch("data/results.json", { cache: "no-cache" });
      return res.ok ? (await res.json()).results || {} : {};
    } catch { return {}; }
  }

  // 解説も、読めなければボタンを出さないだけにする
  // analysis.json は半導体・AI、analysis_more.json はほかの業種の分 {業種: {updated, items}}。1つの一覧にまとめて使う
  async function loadAnalysis() {
    const read = async (path) => {
      try {
        const res = await fetch(path, { cache: "no-cache" });
        return res.ok ? await res.json() : null;
      } catch { return null; }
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

  async function loadFlash() {
    if (window.__FLASH_DATA__) return window.__FLASH_DATA__;
    try {
      const res = await fetch("data/flash.json", { cache: "no-cache" });
      return res.ok ? await res.json() : {};
    } catch { return {}; }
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
    try {
      [state.data, state.results, state.analysis, state.flash, state.milestones, state.stages] = await Promise.all([load(), loadResults(), loadAnalysis(), loadFlash(), loadMilestones(), loadStages()]);
    } catch (e) {
      $("loading").textContent = e.message;
      return;
    }
    $("loading").remove();
    pickIndustry();
    state.data.categories ||= [...new Set(state.data.companies.map((c) => c.category))];
    state.companies = Object.fromEntries(state.data.companies.map((c) => [c.id, c]));
    if (state.mapCat && !state.data.categories.includes(state.mapCat)) state.mapCat = state.data.categories[0];
    $("brand-sub").textContent = `${state.label || "AI半導体・データセンター関連"} ${state.data.companies.length}社`;
    loadFilters();
    loadFavs();
    renderSearch();
    renderLegends();

    const t = todayJST();
    state.weekStart = currentWeekStart();
    state.month = new Date(t.getFullYear(), t.getMonth(), 1);
    state.selDay = ymd(t);
    // 今月の決算が1つもなければ、次の決算がある月と日を開く
    const thisMonth = ymd(t).slice(0, 7);
    const days = [...state.data.events.map(placeDate), ...state.milestones.map((m) => m.day).filter(Boolean)].sort();
    const next = days.find((d) => d > ymd(t));
    if (next && !days.some((d) => d.startsWith(thisMonth))) {
      state.month = parse(next.slice(0, 7) + "-01");
      state.selDay = next;
    }

    $("week-prev").addEventListener("click", () => { state.weekStart = addDays(state.weekStart, -7); renderWeek(); });
    $("week-next").addEventListener("click", () => { state.weekStart = addDays(state.weekStart, 7); renderWeek(); });
    $("week-today").addEventListener("click", () => { state.weekStart = currentWeekStart(); renderWeek(); });
    $("month-prev").addEventListener("click", () => setMonth(new Date(state.month.getFullYear(), state.month.getMonth() - 1, 1)));
    $("month-next").addEventListener("click", () => setMonth(new Date(state.month.getFullYear(), state.month.getMonth() + 1, 1)));
    $("month-today").addEventListener("click", () => setMonth(todayJST()));

    window.addEventListener("hashchange", route);
    route();
  }

  main();
})();
