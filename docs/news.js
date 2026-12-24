/* AI半導体ニュース（news.html）の絞り込み。JavaScript が動かなくても一覧はそのまま読める。 */
(function () {
  "use strict";
  const box = document.getElementById("news-filters");
  if (!box) return;
  const cond = { topic: "", lang: "", imp: "0" };
  const days = [...document.querySelectorAll(".news-day")];
  // スマホでは、1日あたり重要度の高い順に FIRST 本だけを先に出す（幅の判定は style.css）
  const FIRST = 5;
  const rank = (li) => Number(li.dataset.imp) || 2;   // 新着（0）は、埋もれないように中と同じ扱い
  const opened = new Set();
  const more = new Map(days.map((day) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "fold-btn";
    b.addEventListener("click", () => { opened.add(day); apply(); });
    day.append(b);
    return [day, b];
  }));

  // スマホの絞り込みは、ボタンを押すまで話題と言語をたたむ
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "fold-btn";
  toggle.textContent = "話題と言語で絞り込む";
  toggle.setAttribute("aria-expanded", "false");
  toggle.addEventListener("click", () => toggle.setAttribute("aria-expanded", String(box.classList.toggle("open"))));
  box.children[0].after(toggle);

  function apply() {
    let total = 0;
    for (const day of days) {
      const shown = [];
      for (const li of day.querySelectorAll(".news-list > li")) {
        const show = (!cond.topic || li.dataset.topic === cond.topic) && (!cond.lang || li.dataset.lang === cond.lang)
          && Number(li.dataset.imp) >= Number(cond.imp);
        li.hidden = !show;
        if (show) shown.push(li);
      }
      const n = shown.length;
      const first = new Set([...shown].sort((a, b) => rank(b) - rank(a)).slice(0, FIRST));
      const folded = !opened.has(day) && n > FIRST + 1;
      for (const li of shown) li.classList.toggle("folded", folded && !first.has(li));
      more.get(day).hidden = !folded;
      more.get(day).textContent = `残りの${n - FIRST}本も見る`;
      day.hidden = n === 0;
      day.querySelector(".news-count").textContent = n;
      total += n;
    }
    document.getElementById("news-empty").hidden = total > 0;
  }

  box.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const key = ["topic", "lang", "imp"].find((k) => k in b.dataset);
    cond[key] = b.dataset[key];
    for (const x of b.parentElement.querySelectorAll("button")) x.setAttribute("aria-pressed", String(x === b));
    apply();
  });
  box.hidden = false;
  apply();
})();
