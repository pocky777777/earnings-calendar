/* AI半導体ニュース（news.html）の絞り込み。JavaScript が動かなくても一覧はそのまま読める。 */
(function () {
  "use strict";
  const box = document.getElementById("news-filters");
  if (!box) return;
  const cond = { topic: "", lang: "", imp: "0" };
  const days = [...document.querySelectorAll(".news-day")];

  function apply() {
    let total = 0;
    for (const day of days) {
      let n = 0;
      for (const li of day.querySelectorAll(".news-list > li")) {
        const show = (!cond.topic || li.dataset.topic === cond.topic) && (!cond.lang || li.dataset.lang === cond.lang)
          && Number(li.dataset.imp) >= Number(cond.imp);
        li.hidden = !show;
        if (show) n++;
      }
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
})();
