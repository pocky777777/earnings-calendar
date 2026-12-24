// 業種の切り替え。「全業種」を押すと一覧が開き、「固定」した業種はどのページでも並びの先頭に出る。
// 並び替えが目に見えないよう、上の帯のすぐ後ろで読む。固定はこのブラウザの中（localStorage）だけに保存する。
(() => {
  "use strict";
  const KEY = "earnings-calendar-industries";
  const nav = document.querySelector(".industries");
  const strip = nav?.querySelector(".ind-strip");
  if (!strip) return;
  const button = nav.querySelector(".ind-all");
  const panel = document.getElementById("ind-panel");
  const links = [...strip.querySelectorAll("a")];   // 元の並び
  const current = links.find((a) => a.hasAttribute("aria-current"));
  const id = (a) => a.dataset.industryLink;

  const load = () => {
    try {
      const v = JSON.parse(localStorage.getItem(KEY) || "[]");
      return Array.isArray(v) ? v.filter((x) => links.some((a) => id(a) === x)) : [];
    } catch { return []; }
  };
  const save = (ids) => { try { localStorage.setItem(KEY, JSON.stringify(ids)); return true; } catch { return false; } };

  // 固定した業種 → 今の業種 → 残り。固定がなければ元の並びのまま
  const arrange = () => {
    const pinned = load().map((x) => links.find((a) => id(a) === x));
    strip.append(...new Set([...pinned, ...(pinned.length && current ? [current] : []), ...links]));
    // 固定があるときは先頭を見せる。ないときは今の業種を真ん中に置く
    strip.scrollLeft = pinned.length || !current ? 0 : current.offsetLeft - (strip.clientWidth - current.offsetWidth) / 2;
  };

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  // 一覧は元の並びのまま。固定を押しても行が動かないので、続けて押せる
  const fill = () => {
    const how = el("p", "ind-how", "「固定」した業種は、いつも並びの先頭に出ます。");
    how.setAttribute("role", "status");
    const list = el("ul", "ind-list");
    for (const a of links) {
      const name = a.textContent.replace(a.querySelector(".mv-mark")?.textContent || "", "");
      const pin = el("button", "ind-pin");
      const label = el("span");
      pin.type = "button";
      pin.append(label);
      pin.setAttribute("aria-label", `${name}を先頭に固定`);
      const show = () => {
        const on = load().includes(id(a));
        pin.setAttribute("aria-pressed", String(on));
        label.textContent = on ? "固定中" : "固定";
      };
      pin.addEventListener("click", () => {
        const ids = load();
        if (!save(ids.includes(id(a)) ? ids.filter((x) => x !== id(a)) : [...ids, id(a)])) {
          how.textContent = "このブラウザでは固定を保存できません。";
          return;
        }
        show();
        arrange();
      });
      show();
      const li = el("li");
      li.append(a.cloneNode(true), pin);
      list.append(li);
    }
    panel.replaceChildren(how, list);
  };
  const open = (on) => {
    if (on) fill();
    panel.hidden = !on;
    button.setAttribute("aria-expanded", String(on));
  };
  button.addEventListener("click", () => open(panel.hidden));
  document.addEventListener("click", (e) => { if (!panel.hidden && !nav.contains(e.target)) open(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || panel.hidden) return;
    open(false);
    button.focus();
  });

  // movers.js が印を付けたあとに呼ぶ
  const refresh = () => {
    arrange();
    if (!panel.hidden) fill();
  };
  window.IndustryNav = { refresh };
  arrange();
  window.addEventListener("pageshow", (e) => { if (e.persisted) refresh(); });   // 「戻る」で開き直したときも、今の固定に合わせる
})();
