// お気に入り（★）。会社ごとのページのボタンと、マイ銘柄（my.js）が使う。
// 保存先はブラウザの中だけ。カレンダー本体（app.js）も同じ名前で読み書きする。
(() => {
  "use strict";
  const KEY = "earnings-calendar-favorites";
  const Favs = {
    load() {
      try {
        const v = JSON.parse(localStorage.getItem(KEY) || "[]");
        return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
      } catch { return []; }
    },
    // 保存できたら true（プライベートブラウズなど、保存できない環境では false）
    save(ids) {
      try { localStorage.setItem(KEY, JSON.stringify([...new Set(ids)])); return true; } catch { return false; }
    },
    toggle(id) {
      const ids = Favs.load();
      return Favs.save(ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);
    },
  };
  window.Favs = Favs;

  const box = document.querySelector("[data-fav]");
  if (!box) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn fav-btn";
  const link = document.createElement("a");
  link.href = "../my.html";
  link.textContent = "マイ銘柄の一覧・カレンダーに入れる";
  const show = () => {
    const on = Favs.load().includes(box.dataset.fav);
    button.textContent = on ? "★ マイ銘柄に入っています" : "☆ マイ銘柄に入れる";
    button.setAttribute("aria-pressed", String(on));
    link.hidden = !on;
  };
  button.addEventListener("click", () => {
    if (Favs.toggle(box.dataset.fav)) show();
    else button.textContent = "このブラウザでは保存できません";
  });
  box.append(button, link);
  box.hidden = false;
  show();
  window.addEventListener("pageshow", show);   // 「戻る」で開き直したときも、今の★に合わせる
})();
