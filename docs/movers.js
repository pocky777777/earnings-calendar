// いま動いている業種。data/movers.json（scraper/movers.py が作る）を読み、
// 業種の切り替えに印（▲▼と数字、横ばいは横線）を付け、カレンダーのページでは下に最大3つを並べる。読めないとき・古いときは何も出さない。
(async () => {
  "use strict";
  const base = new URL(".", document.currentScript.src);
  const MAX_AGE_DAYS = 4;   // 自動更新が止まっていたら、古い動きを「いま」として見せない
  const FLAT = 0.01;   // 市場平均との差がこれより小さければ横ばい（scraper/movers.py の MIN_DIFF と同じ値）
  const box = document.getElementById("movers");
  let data = null;
  try {
    const res = await fetch(new URL("data/movers.json", base), { cache: "no-cache" });
    if (res.ok) data = await res.json();
  } catch { /* 下で隠す */ }
  if (!data || Date.now() - Date.parse(data.generated_at) > MAX_AGE_DAYS * 864e5) {
    if (box) box.hidden = true;
    return;
  }

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const pct = (x) => `${x < 0 ? "−" : "+"}${Math.abs(x * 100).toFixed(1)}%`;
  const day = (s) => { const [, m, d] = s.split("-"); return `${+m}/${+d}`; };
  const top = data.top.map((id) => data.industries.find((r) => r.id === id)).filter(Boolean);

  // 業種の切り替えの印。一定以上動いた業種はすべて ▲▼ と数字、それより小さい業種は横ばいの横線（線は style.css で引く。数字がまだない業種は何も付けない）
  for (const r of data.industries) {
    const a = document.querySelector(`[data-industry-link="${r.id}"]`);
    if (!a) continue;
    const flat = Math.abs(r.diff) < FLAT;
    const up = r.diff > 0;
    const mark = el("small", `mv-mark ${flat ? "flat" : up ? "up" : "down"}`, flat ? "" : `${up ? "▲" : "▼"}${pct(r.diff)}`);
    mark.title = `${flat ? `横ばい（${pct(r.diff)}）。` : ""}直近5営業日の、市場平均との差`;
    if (flat) {
      mark.setAttribute("role", "img");
      mark.setAttribute("aria-label", "横ばい");
    }
    a.append(mark);
  }
  // 数字の分だけ並びが長くなるので、今の業種が見えるところまで動かし直す（スマホ）
  const cur = document.querySelector(".industries [aria-current]");
  if (cur) {
    const strip = cur.parentElement;
    strip.scrollLeft = cur.offsetLeft - strip.offsetLeft - (strip.clientWidth - cur.offsetWidth) / 2;
  }
  if (!box) return;

  const head = el("div", "movers-head");
  const h = el("h2", "", "いま動いている業種");
  h.id = "movers-title";
  head.append(h, el("span", "muted small", "直近5営業日・市場平均との差"));
  box.replaceChildren(head);
  if (!top.length) {
    box.append(el("p", "movers-none muted small", "市場平均と大きく違う動きの業種は、いまはありません。"));
  } else {
    const list = el("ol", "movers-list");
    for (const r of top) {
      const up = r.diff > 0;
      const a = el("a", `mover ${up ? "up" : "down"}`);
      a.href = document.querySelector(`[data-industry-link="${r.id}"]`)?.getAttribute("href") || "./";
      a.append(el("span", "mover-name", r.name), el("b", "mover-diff", `${up ? "▲" : "▼"}${pct(r.diff)}`),
        el("span", "mover-sub", `値動き ${pct(r.ret)}`),
        el("span", r.money ? "mover-sub money" : "mover-sub", `売買代金 ${r.turnover.toFixed(2)}倍`));
      const li = el("li");
      li.append(a);
      list.append(li);
    }
    box.append(list);
  }
  const how = el("details", "movers-how small muted");
  const last = [["jp", "日本株"], ["us", "米国株"]].filter(([k]) => data.last_day[k]).map(([k, n]) => `${n}は${day(data.last_day[k])}`).join("、");
  how.append(el("summary", "", "数字の見方"),
    el("p", "", `業種ごとに、載せている会社の真ん中の値（中央値）を出しています。大きい数字は、その国の株価指数と比べた5営業日の値動きの差です。赤は市場平均より上、青は下。業種の並びの灰色の横線は横ばい（差が1%未満）です。「値動き」は差を取る前の、5営業日の動きそのものです。売買代金は、その前の20営業日のふだんの日と比べて何倍かで、1.2倍以上を太字にしています。${last}の終値までで計算し、朝と夕方に更新します。株価データは Yahoo Finance。過去の値動きの集計で、これからの値上がりや売買のタイミングを示すものではありません。`));
  box.append(how);
})();
