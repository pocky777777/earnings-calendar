#!/usr/bin/env bash
# 取り直したデータをページにして main に送る（update.yml と backfill.yml から呼ぶ）。
# 動いているあいだに main が進んでいても、作り直せるファイルどうしがぶつからないように、
# 最新の main の上に取り直したデータだけを置き、ページはそこで作り直す。
# 使い方: bash scripts/push_data.sh "コミットの説明"
set -euo pipefail
main() {   # 途中でこのファイル自身も最新に入れ替わるので、先に全部読ませる
data="docs/data/earnings.json docs/data/results.json"
keep=$(mktemp -d)
movers="docs/data/movers.json"
valuation="docs/data/valuation.json"   # 株価の目安
attention="attention.json"   # 会社ごとの注目度
dividends="docs/data/dividend_stats.json docs/data/dividends_auto.json"   # 利回り・権利落ち日前後の値動きと、短信から読んだ配当
cp $dividends "$keep/"
cp $data $movers $attention $valuation docs/data/valuation_px.json "$keep/"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
for i in 1 2 3 4 5; do
  git fetch -q origin main
  git reset -q --hard origin/main
  python scripts/merge_data.py "$keep"   # 途中で足された会社の過去の決算日と値動きは main のものを残す
  cp "$keep/movers.json" $movers
  cp "$keep/attention.json" $attention
  cp "$keep/valuation.json" $valuation
  cp "$keep/valuation_px.json" docs/data/valuation_px.json
  cp "$keep/dividend_stats.json" docs/data/dividend_stats.json
  python - "$keep/dividends_auto.json" <<'PY'   # 動いているあいだに main へ足された分も残し、会社ごとに新しい短信のほうを使う
import json, sys
path = "docs/data/dividends_auto.json"
main, mine = json.load(open(path, encoding="utf-8")), json.load(open(sys.argv[1], encoding="utf-8"))
for k, v in mine.items():
    if v["day"] >= main.get(k, {}).get("day", ""):
        main[k] = v
open(path, "w", encoding="utf-8").write("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(main.items())) + "\n}\n")
PY
  python -m scraper.picks_log || true   # 注目銘柄のその後。最新の原稿で調べる。株価が取れなければ次の回に残す
  python -m scraper.update --offline > /dev/null   # 途中で足された会社と手入力の日付を反映する
  python -m scraper.pages
  # 業種を足しても直さなくてよいよう、まとめて指定する
  git add $data $movers $attention $dividends $valuation docs/data/valuation_px.json docs/data/nedan.json docs/data/picks_log.json docs/data/flash.json docs/data/milestones.json docs/data/ipo_cal.json docs/data/drug_stages.json docs/data/my.json docs/data/search.json docs/data/cal.json docs/data/cal_results.json docs/data/famous.json docs/data/closed.json docs/c docs/ics docs/kessan docs/ipo docs/dividend docs/drug docs/flash docs/*.html docs/*.ics docs/sitemap.xml
  if git diff --cached --quiet; then echo "変わったところはありません"; exit 0; fi
  git commit -q -m "$1"
  if git push origin HEAD:main; then exit 0; fi
  sleep 5
done
exit 1
}
main "$@"
