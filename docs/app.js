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
    { step: "① 燃料と発電", cats: ["石油・天然ガス・燃料", "再エネ・蓄電池", "原子力・核融合"], grow: 3 },
    { step: "② 届ける", cats: ["電力・ガス会社"], grow: 1 },
    { step: "③ 設備をつくる", cats: ["発電・送電の設備"], grow: 1 },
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
  const STAGES = { trade: TRADE_STAGES, realestate: REALESTATE_STAGES, food: FOOD_STAGES, car: CAR_STAGES, robot: ROBOT_STAGES, bio: BIO_STAGES, ent: ENT_STAGES, space: SPACE_STAGES, energy: ENERGY_STAGES, cyber: CYBER_STAGES, quantum: QUANTUM_STAGES, bank: BANK_STAGES, retail: RETAIL_STAGES, rail: RAIL_STAGES }[INDUSTRY] || [
    { step: "① 買う", cats: ["AIの買い手"], grow: 1 },
    { step: "② つなぐ・動かす", cats: ["AIサーバー・ネットワーク", "光・電線", "電力・冷却"], grow: 3 },
    { step: "③ 頭脳と記憶", cats: ["AI半導体", "メモリ・素材"], grow: 2 },
    { step: "④ つくる", cats: ["製造装置", "基板・電子部品"], grow: 2 },
  ];
  const SVG_HEAD = '<svg width="56" height="56" viewBox="0 0 64 64" fill="none" stroke="#12306e" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">';
  const CAT_INFO = {
    "総合商社": {
      short: "総合商社", sub: "5大商社など",
      desc: "資源から食品、発電、コンビニまで何でも手がける大きな商社。銅や鉄鉱石の値段と円相場で利益が動き、自社株買いも注目されます。",
      icon: '<rect x="10" y="26" width="20" height="30" fill="#eaf0ff"/><rect x="34" y="10" width="20" height="46"/><path d="M4 56h56M16 34h8M16 42h8M40 18h8M40 26h8M40 34h8"/><rect x="40" y="44" width="8" height="12" fill="#e8711a" stroke="none"/>',
    },
    "専門商社": {
      short: "専門商社", sub: "鉄・化学・電子部品・薬",
      desc: "鉄、化学品、機械、電子部品、薬など、決まった分野の品物を仕入れて売る会社。配当が高めの会社が多くあります。",
      icon: '<path d="M32 8l22 11v25L32 56 10 44V19z" fill="#eaf0ff"/><path d="M10 19l22 12 22-12M32 31v25"/><path d="M21 13l22 12v9" stroke="#e8711a" stroke-width="4"/>',
    },
    "海運": {
      short: "海運", sub: "コンテナ・タンカー",
      desc: "コンテナや鉄鉱石、原油、自動車を船で運ぶ会社。運賃の上げ下げと、スエズ運河などの通りやすさで利益が大きく変わります。",
      icon: '<path d="M6 40h52l-7 14H14z" fill="#eaf0ff"/><rect x="14" y="26" width="12" height="14"/><rect x="26" y="26" width="12" height="14" fill="#e8711a" stroke="none"/><rect x="26" y="12" width="12" height="14"/><path d="M44 40V20h8v20"/>',
    },
    "造船・船のエンジン": {
      short: "造船・船のエンジン", sub: "舶用の機器も",
      desc: "船と、船のエンジンや機器をつくる会社。注文は数年先まで埋まり、国の支援と鉄の値段が見どころです。",
      icon: '<path d="M32 10v44M20 22h24"/><circle cx="32" cy="9" r="4" fill="#e8711a" stroke="none"/><path d="M10 36c2 12 10 18 22 18s20-6 22-18M10 36l-4 8M10 36l8 5M54 36l4 8M54 36l-8 5"/>',
    },
    "物流・倉庫": {
      short: "物流・倉庫", sub: "宅配・港の荷役も",
      desc: "荷物の配達、倉庫、港の荷役、輸出入の手配をする会社。運賃の値上げと人件費、企業どうしの買収が材料です。",
      icon: '<rect x="4" y="18" width="34" height="28" fill="#eaf0ff"/><path d="M38 28h12l10 10v8H38z"/><circle cx="17" cy="49" r="5" fill="#e8711a" stroke="none"/><circle cx="48" cy="49" r="5" fill="#e8711a" stroke="none"/>',
    },
    "資源・鉱山": {
      short: "資源・鉱山", sub: "鉄鉱石・銅・金・石炭",
      desc: "鉄鉱石、銅、金、石炭を掘る会社。日本の商社も同じ鉱山に出資していて、資源の値段で一緒に動きやすくなります。",
      icon: '<path d="M4 54l18-32 10 16 8-12 20 28z" fill="#eaf0ff"/><path d="M36 8c10 0 16 4 20 12M50 8L30 28" stroke="#e8711a" stroke-width="4"/>',
    },
    "総合不動産・ビル": {
      short: "総合不動産・ビル", sub: "駐車場・モールも",
      desc: "オフィスビルや商業施設を持って貸し、街の再開発を手がける会社。借金が多いので、金利と賃料の値上げで株価が動きます。",
      icon: '<path d="M12 56V20h18v36M30 56V8h22v48" fill="#eaf0ff"/><path d="M6 56h52M18 28h6M18 38h6M37 18h8M37 28h8"/><rect x="37" y="42" width="9" height="14" fill="#e8711a" stroke="none"/>',
    },
    "住宅・マンション": {
      short: "住宅・マンション", sub: "賃貸・中古も",
      desc: "家やマンションを建てて売る会社と、賃貸を管理する会社。住宅ローンの金利と、材料や土地の値段が利益に響きます。",
      icon: '<path d="M8 30L32 10l24 20"/><path d="M14 27v29h36V27L32 12z" fill="#eaf0ff"/><rect x="26" y="38" width="12" height="18" fill="#e8711a" stroke="none"/>',
    },
    "ゼネコン・土木": {
      short: "ゼネコン・土木", sub: "設計も",
      desc: "ビル、工場、道路、トンネルなどの工事をまとめて請け負う会社。工事の利益率と、受注した工事の残りの量が見どころです。",
      icon: '<path d="M20 58V12M14 58h12M8 16h48M20 8l28 8M20 8l-10 8"/><path d="M46 16v14"/><rect x="38" y="30" width="16" height="12" fill="#e8711a" stroke="none"/><path d="M34 58h22V48H34z" fill="#eaf0ff"/>',
    },
    "設備工事・プラント": {
      short: "設備工事・プラント", sub: "空調・電気・通信",
      desc: "空調、電気、通信の工事と、工場を建てる会社。データセンターと半導体の工場の建設で、仕事が増えています。",
      icon: '<circle cx="32" cy="32" r="22" fill="#eaf0ff"/><path d="M32 32c-2-9 1-15 8-15 3 6-1 12-8 15zM32 32c9 2 13 8 10 14-7 0-11-6-10-14zM32 32c-7 6-14 6-18 0 4-6 11-5 18 0z"/><circle cx="32" cy="32" r="4.5" fill="#e8711a" stroke="none"/>',
    },
    "建材・住宅設備・建機": {
      short: "建材・設備・建機", sub: "セメント・塗料も",
      desc: "窓、トイレ、エアコン、セメント、塗料、建設機械の会社。新築の家の数と、米国の住宅市場が売上を左右します。",
      icon: '<path d="M10 24h24v18H10z" fill="#eaf0ff"/><path d="M34 30h10l8-16M52 14l6 12-10 4M8 50h30"/><circle cx="14" cy="50" r="6" fill="#e8711a" stroke="none"/><circle cx="32" cy="50" r="6" fill="#e8711a" stroke="none"/>',
    },
    "スーパー・コンビニ": {
      short: "スーパー・コンビニ", sub: "ディスカウント含む",
      desc: "毎日の食品と日用品を売る会社。値上げ、お米や電気の値段、食品の消費税の引き下げが利益に響きます。",
      icon: '<path d="M8 14h8l7 28h26l6-20H19"/><path d="M19 22h36l-6 20H23z" fill="#eaf0ff"/><circle cx="27" cy="51" r="4" fill="#e8711a" stroke="none"/><circle cx="45" cy="51" r="4" fill="#e8711a" stroke="none"/>',
    },
    "ドラッグストア": {
      short: "ドラッグストア", sub: "調剤薬局も",
      desc: "薬と化粧品に加えて、食品でも客を集める会社。合併と、国が決める薬の値段の見直しが大きな材料です。",
      icon: '<rect x="8" y="22" width="48" height="34" rx="3" fill="#eaf0ff"/><path d="M4 22l6-12h44l6 12zM40 56V40h10v16"/><path d="M22 32v14M15 39h14" stroke="#e8711a" stroke-width="5"/>',
    },
    "衣料・家具・専門店": {
      short: "衣料・家具・専門店", sub: "家電・中古品も",
      desc: "服、家具、家電、ホームセンター、中古品などの店。毎月の売上の発表と円相場で、株価がよく動きます。",
      icon: '<path d="M22 12l-14 9 6 11 6-3v25h24V29l6 3 6-11-14-9c-2 5-5 7-10 7s-8-2-10-7z" fill="#eaf0ff"/><circle cx="32" cy="36" r="5" fill="#e8711a" stroke="none"/>',
    },
    "百貨店・ネット通販": {
      short: "百貨店・ネット通販", sub: "フリマアプリも",
      desc: "百貨店は訪日客と高額品、ネット通販は取扱高の伸びが見どころ。株高のときに高額品が売れやすくなります。",
      icon: '<path d="M14 22h36l4 34H10z" fill="#eaf0ff"/><path d="M23 28v-8a9 9 0 0 1 18 0v8"/><circle cx="32" cy="42" r="5" fill="#e8711a" stroke="none"/>',
    },
    "外食チェーン": {
      short: "外食チェーン", sub: "",
      desc: "回転ずし、牛丼、ファミレス、カフェなどの会社。客の数、食材と人件費、海外の出店が利益を左右します。",
      icon: '<path d="M8 32h48c0 13-9 22-24 22S8 45 8 32z" fill="#eaf0ff"/><path d="M22 58h20M36 32l14-22M43 32l13-18"/><circle cx="24" cy="26" r="6" fill="#e8711a" stroke="none"/>',
    },
    "量子コンピュータをつくる": {
      short: "量子コンピュータ", sub: "",
      desc: "量子コンピュータの機械を作る会社。専業の会社は売上がまだ小さく、国の支援や技術の発表で株価が大きく動きます。",
      icon: '<path d="M14 8h36M18 8v10h28V8M22 18v10h20V18M26 28v10h12V28" fill="#eaf0ff"/><path d="M32 38v8"/><rect x="24" y="46" width="16" height="12" rx="2" fill="#e8711a" stroke="none"/>',
    },
    "量子のソフト・通信・暗号": {
      short: "ソフト・通信・暗号", sub: "量子向け",
      desc: "量子コンピュータを使うためのソフトと、量子の時代に備える通信と暗号の会社。日本では、ほかの事業が本業の会社が多い分野です。",
      icon: '<rect x="8" y="12" width="48" height="34" rx="3" fill="#eaf0ff"/><path d="M4 54h56M20 24l-7 6 7 6M44 24l7 6-7 6"/><circle cx="32" cy="30" r="5" fill="#e8711a" stroke="none"/>',
    },
    "量子を支える装置・部品": {
      short: "装置・部品", sub: "量子向け",
      desc: "レーザー、冷凍機、計測器など、量子コンピュータを組み立てるのに欠かせない道具の会社。どの方式が勝っても仕事が入りやすい分野です。",
      icon: '<rect x="6" y="24" width="24" height="16" rx="2" fill="#eaf0ff"/><path d="M30 32h12M54 14L42 50M10 52h44"/><circle cx="48" cy="32" r="5" fill="#e8711a" stroke="none"/>',
    },
    "レアアースを掘る・精製する": {
      short: "掘る・精製する", sub: "レアアース",
      desc: "鉱山や深い海からレアアースを掘り、使える形に分ける会社。中国の輸出規制と、南鳥島の開発のニュースで動きます。",
      icon: '<path d="M4 54h56L42 18l-10 14-8-8z" fill="#eaf0ff"/><path d="M12 10l14 14M8 16c4-6 10-9 17-8"/><circle cx="38" cy="45" r="5" fill="#e8711a" stroke="none"/>',
    },
    "磁石・調達・リサイクル": {
      short: "磁石・調達・再利用", sub: "レアアース",
      desc: "レアアースで強い磁石を作る会社、海外から運ぶ商社、使い終わった製品から取り出す会社です。",
      icon: '<path d="M14 10h12v24a6 6 0 0 0 12 0V10h12v24a18 18 0 0 1-36 0z" fill="#eaf0ff"/><rect x="14" y="10" width="12" height="9" fill="#e8711a" stroke="none"/><rect x="38" y="10" width="12" height="9" fill="#e8711a" stroke="none"/>',
    },
    "大手銀行": {
      short: "大手銀行", sub: "",
      desc: "国の金利の影響をいちばん受けやすい、規模の大きな銀行グループ。金利が上がると貸し出しの利息が増えます。",
      icon: '<path d="M6 24L32 9l26 15z" fill="#eaf0ff"/><path d="M12 24v24M24 24v24M40 24v24M52 24v24M6 54h52M10 48h44"/><circle cx="32" cy="18" r="3.5" fill="#e8711a" stroke="none"/>',
    },
    "地方銀行・ネット銀行": {
      short: "地銀・ネット銀行", sub: "",
      desc: "地域の会社や家庭にお金を貸す銀行と、店舗を持たないネットの銀行。県をまたぐ統合が続いています。",
      icon: '<rect x="14" y="26" width="36" height="28" fill="#eaf0ff"/><path d="M10 26l4-12h36l4 12zM6 54h52"/><rect x="27" y="38" width="10" height="16" fill="#e8711a" stroke="none"/><path d="M19 34h4M41 34h4"/>',
    },
    "保険": {
      short: "保険", sub: "損害保険と生命保険",
      desc: "事故や災害に備える損害保険と、生命保険の会社。集めた保険料の運用と、大きな災害の支払いで利益が動きます。",
      icon: '<path d="M8 34a24 24 0 0 1 48 0q-6-6-12 0-6-6-12 0-6-6-12 0-6-6-12 0z" fill="#eaf0ff"/><path d="M32 10V6M32 34v16a5 5 0 0 0 10 0"/><circle cx="42" cy="50" r="3.5" fill="#e8711a" stroke="none"/>',
    },
    "証券・資産運用": {
      short: "証券・運用", sub: "取引所も",
      desc: "株の売買の仲介や会社の上場の手伝い、お金の運用を行う会社と取引所。株の売買が増えると手数料が増えます。",
      icon: '<rect x="8" y="10" width="48" height="36" rx="3" fill="#eaf0ff"/><path d="M15 38l10-10 8 6 15-16M40 18h8v8M22 56h20"/><circle cx="33" cy="34" r="3.5" fill="#e8711a" stroke="none"/>',
    },
    "カード・決済・ローン": {
      short: "カード・ローン", sub: "リースも",
      desc: "買い物の支払い、分割払い、ローン、リースの会社。使われた金額と、返せない人の割合が業績を左右します。",
      icon: '<rect x="6" y="15" width="52" height="35" rx="4" fill="#eaf0ff"/><path d="M6 25h52M14 41h12"/><rect x="42" y="36" width="9" height="7" rx="1" fill="#e8711a" stroke="none"/>',
    },
    "端末・ネットワークを守る": {
      short: "端末・ネットワーク", sub: "",
      desc: "パソコンやサーバー、会社の通信を攻撃から守る会社。大きな事件や国の警告が出ると、まとめて動きやすい分野です。",
      icon: '<rect x="8" y="14" width="48" height="30" rx="3" fill="#eaf0ff"/><path d="M4 52h56M26 44v8M38 44v8"/><path d="M32 19l9 3v7c0 5-4 8-9 11-5-3-9-6-9-11v-7z" fill="#e8711a" stroke="none"/>',
    },
    "認証・電子証明書": {
      short: "認証・電子証明書", sub: "",
      desc: "ログインする人や端末、サイトが本物かを確かめる会社。量子コンピュータに備える新しい暗号への切り替えも関わります。",
      icon: '<circle cx="22" cy="32" r="13" fill="#eaf0ff"/><path d="M35 32h23v9M49 32v7"/><circle cx="22" cy="32" r="5" fill="#e8711a" stroke="none"/>',
    },
    "データ・メールを守る": {
      short: "データ・メール", sub: "",
      desc: "データの控えと復旧、情報の持ち出し対策、メールの守りの会社。ランサムウェアの被害が増えると注目されます。",
      icon: '<rect x="8" y="16" width="48" height="34" rx="3" fill="#eaf0ff"/><path d="M8 20l24 17 24-17"/><circle cx="50" cy="48" r="8" fill="#e8711a" stroke="none"/>',
    },
    "監視・診断・運用": {
      short: "監視・診断・運用", sub: "弱点の検査など",
      desc: "システムの弱点を探し、24時間見張り、事故の対応を手伝う会社。国の仕事を受ける会社も多い分野です。",
      icon: '<circle cx="28" cy="28" r="18" fill="#eaf0ff"/><path d="M41 41l15 15M16 28h6l4-8 5 16 4-8h5"/><circle cx="28" cy="28" r="3.5" fill="#e8711a" stroke="none"/>',
    },
    "大手IT・警備": {
      short: "大手IT・警備", sub: "",
      desc: "通信、IT、警備の大手で、セキュリティの大きな事業や子会社を持つ会社。決算はほかの事業の影響が大きくなります。",
      icon: '<path d="M12 56V14h24v42M36 28h16v28" fill="#eaf0ff"/><path d="M6 56h52M19 22h10M19 30h10M19 38h10M42 36h4M42 44h4"/><rect x="20" y="46" width="8" height="10" fill="#e8711a" stroke="none"/>',
    },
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
    "飲料・お酒・たばこ": {
      short: "飲料・お酒・たばこ", sub: "コーヒー・水も",
      desc: "お茶、ビール、たばこなどの会社。値上げのあとに売れる量が減らないかと、天気、税金の変更が利益を動かします。",
      icon: '<path d="M12 18h30l-4 40H16z" fill="#eaf0ff"/><path d="M42 26h8a5 5 0 0 1 5 5v8a8 8 0 0 1-8 8h-7"/><circle cx="21" cy="14" r="6" fill="#e8711a" stroke="none"/><circle cx="33" cy="13" r="7" fill="#e8711a" stroke="none"/>',
    },
    "調味料・加工食品": {
      short: "調味料・加工食品", sub: "即席めん・冷凍食品",
      desc: "しょうゆ、即席めん、冷凍食品などの会社。原料の値段と円安を、値上げで取り戻せるかが見どころです。",
      icon: '<path d="M24 6h16v12l8 10v30H16V28l8-10z" fill="#eaf0ff"/><rect x="16" y="34" width="32" height="14" fill="#e8711a" stroke="none"/><path d="M24 12h16"/>',
    },
    "お菓子・パン・乳製品": {
      short: "お菓子・パン・乳製品", sub: "チョコ・アイスも",
      desc: "チョコレート、スナック、パン、牛乳、ヨーグルトの会社。カカオ、小麦、お米の値段が利益を左右します。",
      icon: '<path d="M8 28c0-10 8-16 24-16s24 6 24 16c0 4-3 6-6 6v18H14V34c-3 0-6-2-6-6z" fill="#eaf0ff"/><path d="M24 22l-4 8M34 22l-4 8M44 22l-4 8" stroke="#e8711a" stroke-width="4"/>',
    },
    "肉・魚・食品の原料": {
      short: "肉・魚・食品の原料", sub: "小麦粉・油・砂糖も",
      desc: "肉、魚、小麦粉、油、砂糖、種などの会社。穀物や魚の相場と、国が決める小麦の値段に業績が左右されます。",
      icon: '<path d="M6 32c10-16 28-18 40-6l12-10v32L46 38C34 50 16 48 6 32z" fill="#eaf0ff"/><circle cx="18" cy="30" r="4" fill="#e8711a" stroke="none"/><path d="M28 24c4 5 4 11 0 16"/>',
    },
    "日用品・化粧品": {
      short: "日用品・化粧品", sub: "洗剤・おむつも",
      desc: "洗剤、おむつ、化粧品の会社。値上げと、中国や訪日客への売れ行きが株価を動かします。",
      icon: '<path d="M20 24h24l4 34H16z" fill="#eaf0ff"/><path d="M26 24v-8h12v8M32 16V8h12"/><circle cx="32" cy="42" r="7" fill="#e8711a" stroke="none"/>',
    },
    "食品・日用品の卸": {
      short: "食品・日用品の卸", sub: "店へ届ける会社",
      desc: "メーカーと店の間で、食品や日用品を集めて届ける会社。利益の幅がうすく、値上げと配送の費用が業績を左右します。",
      icon: '<path d="M4 18h34v28H4z" fill="#eaf0ff"/><path d="M38 26h12l10 10v10H38"/><circle cx="16" cy="48" r="6" fill="#e8711a" stroke="none"/><circle cx="48" cy="48" r="6" fill="#e8711a" stroke="none"/>',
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
    favs: new Set(),          // お気に入り（★）の会社
    famous: [],               // 混む日に先に出す会社の順（docs/data/famous.json）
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
      : ["予想", "b-est"];
  };
  const badge = (ev) => { const [t, c] = badgeOf(ev); return el("span", { class: `badge ${c}` }, t); };
  const statusText = (ev) => {
    if (ev.status === "confirmed" && ev.approx) return `${ev.approx}（会社発表・日付は未定）`;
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
      title: on ? "お気に入りから外す" : "お気に入りに入れる（「★マイ銘柄」のページにまとまります）",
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

  // ---------- 共通の部品 ----------
  function pillButton(label, pressed, onclick) {
    return el("button", { type: "button", "aria-pressed": String(pressed), onclick }, label);
  }

  const MARKETS = [["all", "すべて"], ["JP", "日本株"], ["US", "米国株"], ["INTL", "海外株"]];
  // 決算以外の予定の呼び方（業種ごと。scraper/milestones.py の WORDS と合わせる）
  const MS_WORDS = {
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
    if (state.favOnly) on.push(["★だけ", () => { state.favOnly = false; }]);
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
      const mine = state.data.companies.filter((c) => state.favs.has(c.id)).length;   // ★は全業種で共通なので、この業種の分だけ数える
      if (state.favs.size) {
        parts.push(el("div", { class: "filter-group", role: "group", "aria-label": "お気に入り" },
          el("span", { class: "filter-label" }, "お気に入り"),
          mine > 0 && pillButton(`★だけ表示（${mine}社）`, state.favOnly, () => { state.favOnly = !state.favOnly; renderView(); }),
          el("a", { class: "ghost", href: "my.html" }, "★マイ銘柄の一覧・カレンダーに入れる")));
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
          el("span", {}, el("span", { class: "badge b-est" }, "予想"), "前年同期や Yahoo Finance の予定日から（会社の発表で自動置換）"),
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
    return el("li", { class: "ev" },
      el("button", { type: "button", class: "ev-row", onclick: () => openDetail(ev) },
        el("span", { class: `ev-time ${time ? "" : "none"}` }, time || (ev.status === "done" ? "" : ev.approx ? "日は未定" : "未定")),
        el("span", { class: "ev-name" }, state.favs.has(c.id) ? "★ " : "", c.name, el("span", { class: "ev-code" }, c.id)),
        el("span", { class: "ev-cat" }, c.category),
        ev.status === "done" || ev.approx ? badge(ev) : el("span", { class: `ev-state ${ev.status === "confirmed" ? "firm" : ""}` }, badgeOf(ev)[0])),
      stageOf(c) || link ? el("div", { class: "ev-more" }, stageCell(c), link) : null);
  }

  // 決算以外の予定1行
  function milestoneLine(m, { withDay = false } = {}) {
    const note = [milestoneWho(m), m.day ? null : m.approx, m.state === "done" && m.result ? m.result : m.state === "check" ? "結果を確認中" : null].filter(Boolean).join(" ・ ");
    return el("li", { class: "ev" }, el("button", { type: "button", class: "ev-row ev-ms", onclick: () => openMilestone(m) },
      el("span", { class: "ev-time" }, withDay ? el("b", {}, md(parse(m.day)), " ") : null, el("span", { class: `badge ${m.state === "plan" ? "b-ms" : "b-done"}` }, m.kind_name)),
      el("span", { class: "ev-name" }, m.title, note ? el("span", { class: "ev-note" }, note) : null)));
  }

  // 混む日に、どの会社から出すか。★を付けた会社 → よく検索される主な会社（docs/data/famous.json の順）→ けん引役 → ほか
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
    box.replaceChildren(el("button", { type: "button", class: "next-card", onclick: () => openDetail(ev) },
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

  // ---------- 週間（近日の決算予定） ----------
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
    $("week-title").textContent = base ? "近日の決算予定" : `${md(state.listStart)}からの決算`;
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
        type: "button", class: `cal-name ${ev.status === "done" ? "done" : ev.approx ? "approx" : ev.status === "confirmed" ? "firm" : ""}`,
        title: `${state.companies[ev.company].name}（${badgeOf(ev)[0]}）`, onclick: () => openDetail(ev),
      }, epsMark(resultOf(ev)), state.favs.has(ev.company) ? "★" : "", state.companies[ev.company].name))];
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
    renderMonthMilestones(start, end);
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
        el("a", { href: `${INDUSTRY}-pipeline.html` }, "すべての予定を見る")),
      ...(list.length ? [
        dated.length ? [el("h3", {}, "日付が出ているもの"), el("ul", { class: "ev-list" }, dated.map((m) => milestoneLine(m, { withDay: true })))] : [],
        rough.length ? [el("h3", {}, "時期だけ出ているもの（カレンダーの日付には入りません）"), el("ul", { class: "ev-list" }, rough.map((m) => milestoneLine(m)))] : [],
      ].flat() : [el("p", { class: "muted" }, "この期間の予定はありません")]));
  }

  // ← 今日 →。月間は4週間ずつ、週間は1週間ずつ動く
  function go(step) {
    const today = todayJST();
    if (state.view === "month") {
      state.calStart = step ? addDays(state.calStart, step * 28) : sundayOf(today);
      state.selDay = null;
      renderMonth();
      return;
    }
    const mon = mondayOf(state.listStart);
    state.listStart = !step ? today : step < 0 && ymd(mon) !== ymd(state.listStart) ? mon : addDays(mon, step * 7);
    state.listDays = LIST_DAYS;
    renderWeek();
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
      if (a.dataset.view?.split(" ").includes(state.view)) a.setAttribute("aria-current", "page");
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

  async function loadFamous() {
    try {
      const res = await fetch("data/famous.json", { cache: "no-cache" });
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
    try {
      [state.data, state.results, state.analysis, state.flash, state.milestones, state.stages, state.famous] = await Promise.all([load(), loadResults(), loadAnalysis(), loadFlash(), loadMilestones(), loadStages(), loadFamous()]);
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
    renderLegends();

    state.calStart = sundayOf(todayJST());
    state.listStart = todayJST();
    for (const b of $$("[data-filter-toggle]")) b.addEventListener("click", toggleFilters);
    for (const b of $$("[data-go]")) b.addEventListener("click", () => go(Number(b.dataset.go)));
    $("chart").addEventListener("click", jumpFromChart);

    window.addEventListener("hashchange", route);
    route();
  }

  main();
})();
