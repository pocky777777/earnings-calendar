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

  if (/^G-[A-Z0-9]+$/.test(GA_ID)) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", GA_ID);
    load("https://www.googletagmanager.com/gtag/js?id=" + GA_ID);
  }

  if (/^[a-z0-9-]+$/.test(GOATCOUNTER)) {
    load("https://gc.zgo.at/count.js", {
      "data-goatcounter": "https://" + GOATCOUNTER + ".goatcounter.com/count"
    });
  }
})();
