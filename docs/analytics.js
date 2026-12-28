/*
 * アクセス解析（閲覧数を数える）
 *
 * 全ページ（トップ・会社ごとのページ・会社一覧）がこのファイルを読み込む。
 * 計測IDはここ1か所に書けば、全ページで数えられる。空のあいだは何も送らない。
 *
 *   GA_ID          … Google アナリティクス4 の測定ID（「G-」で始まる文字列）
 *   GOATCOUNTER    … GoatCounter を使う場合のコード名（https://<コード名>.goatcounter.com の <コード名>）
 *
 * どちらか片方だけ書けばよい（両方書くと両方に送る）。
 */
(function () {
  var GA_ID = "G-L8KWGCDQ6C";
  var GOATCOUNTER = "";

  // 手元のPCで開いたとき（file:// や localhost）は数えない
  var h = location.hostname;
  if (!h || h === "localhost" || h === "127.0.0.1") return;

  // 運営者の端末は数えない: 一度 ?notrack=1 を付けて開くと、その端末のブラウザでは以後計測しない。
  // 戻すときは ?notrack=0 を付けて開く。印は localStorage（このサイトの中だけ）に残す。
  try {
    var m = location.search.match(/[?&]notrack=([01])/);
    if (m) {
      if (m[1] === "1") localStorage.setItem("noTrack", "1");
      else localStorage.removeItem("noTrack");
      var note = function () {
        var d = document.createElement("div");
        d.textContent = m[1] === "1" ? "この端末の閲覧は、これから数えません" : "この端末の閲覧を、また数えるようにしました";
        d.style.cssText = "position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:9999;background:#1d2b4f;color:#fff;padding:10px 16px;border-radius:8px;font-size:14px";
        document.body.appendChild(d);
        setTimeout(function () { d.remove(); }, 4000);
      };
      if (document.body) note(); else document.addEventListener("DOMContentLoaded", note);
    }
    if (localStorage.getItem("noTrack") === "1") return;
  } catch (e) {}

  // マイ銘柄のリンク（my.html#c=7203,NVDA）には会社のコードが入るので、そのURLは計測に送らない
  window.stopAnalytics = function () { window["ga-disable-" + GA_ID] = true; };
  if (location.hash.indexOf("#c=") === 0) return;

  function load(src, attrs) {
    var s = document.createElement("script");
    s.async = true;
    s.src = src;
    for (var k in attrs || {}) s.setAttribute(k, attrs[k]);
    document.head.appendChild(s);
  }

  // ホーム画面のアイコンから開いた回数（home_screen_open）と、追加した瞬間（home_screen_install。Android の Chrome など。iPhone では取れない）
  function countHomeScreen() {
    var KEY = "homeOpen", GAP = 30 * 60 * 1000;   // GA4 の1回の訪問と同じく、30分空いたら次の1回と数える
    window.addEventListener("appinstalled", function () { window.gtag("event", "home_screen_install"); });
    var app = navigator.standalone === true || (window.matchMedia && matchMedia("(display-mode: standalone)").matches);
    // from=home は manifest.webmanifest の start_url の印。アイコンからふつうのブラウザで開く設定の人も数える
    if (!app && !/[?&]from=home(&|$)/.test(location.search)) return;
    function seen() {
      var now = Date.now(), last = 0;
      try { last = +sessionStorage.getItem(KEY) || 0; sessionStorage.setItem(KEY, now); } catch (e) { if (seen.done) return; }
      if (now - last > GAP) window.gtag("event", "home_screen_open");
      seen.done = true;
    }
    function leave() { try { sessionStorage.setItem(KEY, Date.now()); } catch (e) {} }
    seen();
    document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") seen(); else leave(); });
  }

  if (/^G-[A-Z0-9]+$/.test(GA_ID)) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", GA_ID);
    load("https://www.googletagmanager.com/gtag/js?id=" + GA_ID);
    countHomeScreen();
  }

  if (/^[a-z0-9-]+$/.test(GOATCOUNTER)) {
    load("https://gc.zgo.at/count.js", {
      "data-goatcounter": "https://" + GOATCOUNTER + ".goatcounter.com/count"
    });
  }
})();
