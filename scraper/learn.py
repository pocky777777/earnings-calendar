"""決算と権利落ち日の読み物（docs/learn/）。用語の説明だけでなく、当サイトの記録から計算した数字を入れる。

数字はページを作るたびに docs/data/results.json・earnings.json・dividend_stats.json から計算し直す。
文の中で大小を言い切る所は、計算し直しても変わらない書き方にする。売り買いを勧める言葉は使わない。
制度の数字（日数・時刻・割合）は出典で確かめ、CHECKED を書きかえる。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from statistics import median

from scraper import pages as p
from scraper.nedan import HELP, SOURCE, TESTED

FOLDER = "learn"
CHECKED = "2027年1月1日"
MIN_INDUSTRY = 100   # 業種ごとの比較に出す、記録の最低の回数

JPX_SUMMARY = ("日本取引所グループ「決算短信・四半期決算短信作成要領等」", "https://www.jpx.co.jp/equities/listed-co/format/summary/")
JPX_RULE = ("日本取引所グループ「決算短信・四半期決算短信作成要領等（2026年4月版）」（PDF）",
            "https://faq.jpx.co.jp/disclo/tse/web/knowledge/8550/1/%E6%B1%BA%E7%AE%97%E7%9F%AD%E4%BF%A1%E3%83%BB%E5%9B%9B%E5%8D%8A%E6%9C%9F%E6%B1%BA%E7%AE%97%E7%9F%AD%E4%BF%A1%E4%BD%9C%E6%88%90%E8%A6%81%E9%A0%98%E7%AD%89%EF%BC%882026%E5%B9%B44%E6%9C%88%E7%89%88%EF%BC%89.pdf")


def pct(x: float, digits: int = 0) -> str:
    return f"{x * 100:.{digits}f}%"


def signed(x: float, digits: int = 1) -> str:
    return f"{x * 100:+.{digits}f}%".replace("-", "−")


def share(v: list, test) -> float:
    return sum(map(test, v)) / len(v) if v else 0.0


def table(head: list[str], rows: list[list[str]], words: bool = False) -> str:
    """words は、右の列が文章の表（折り返す）。"""
    th = "".join(f"<th>{x}</th>" for x in head)
    return (f'<div class="scroll-x"><table class="rank-table{" words" if words else ""}"><thead><tr>{th}</tr></thead><tbody>'
            + "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in rows) + "</tbody></table></div>")


def ul(*items: str) -> str:
    return "<ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>"


def para(*texts: str) -> str:
    return "".join(f"<p>{x}</p>" for x in texts)


def numbers(data: dict, results: dict, dividends: dict, today: date) -> dict:
    """読み物に入れる数字。記録が足りないとき（テストの小さいデータなど）は空の dict。"""
    cos = {c["id"]: c for c in data["companies"]}
    moves = [(cos[r["company"]], r["change"], r.get("eps")) for r in results.values() if "change" in r and r["company"] in cos]
    jp = [m for m in moves if m[0]["market"] == "JP"]
    us = [m for m in moves if m[0]["market"] == "US"]
    drops = [e for c in dividends.values() for e in c.get("events", []) if e[1] is not None]
    done = [e for e in data["events"] if e["company"] in cos and cos[e["company"]]["market"] == "JP" and e["status"] == "done" and not e.get("approx")]
    if min(len(jp), len(us), len(drops), len(done)) < 1000:
        return {}
    names = {i["id"]: i["name"] for i in data["industries"]}
    groups: dict[str, list[float]] = defaultdict(list)
    for c, x, _ in jp:
        groups[c.get("industry", "chip")].append(abs(x))
    year = today.year - 1
    months = Counter(int(e["date"][5:7]) for e in done if e["date"][:4] == str(year))
    days = Counter(e["date"] for e in done if e["date"][:4] == str(year))
    times = [e["time"] for e in done if e.get("time") and e["date"] >= "2024-11-05"]
    ahead = Counter(p.place(e).isoformat() for e in data["events"]
                    if e["company"] in cos and cos[e["company"]]["market"] == "JP" and e["status"] != "done" and not e.get("approx") and p.place(e) >= today)
    known = [e[3] for e in drops if e[3] != "wait"]   # 元の株価に戻るまでの営業日の数。None は60日で戻らず
    return {
        "since": min(r["date"] for r in results.values()), "jp": jp, "us": us, "drops": drops, "known": known, "year": year,
        "industries": sorted(((names.get(k, k), v) for k, v in groups.items() if len(v) >= MIN_INDUSTRY), key=lambda x: -median(x[1])),
        "months": months, "days": days, "times": times, "ahead": ahead, "payers": sum(bool(c.get("events")) for c in dividends.values()),
    }


def ymd(d: str) -> str:
    return p.jp_date(date.fromisoformat(d))


def move_rows(groups: list[tuple[str, list[float]]]) -> list[list[str]]:
    return [[name, f"{len(v):,}回", pct(median(v), 1), pct(share(v, lambda x: x >= .05)), pct(share(v, lambda x: x >= .1))] for name, v in groups]


def articles(n: dict) -> list[dict]:
    """1本ずつの {id, title（題名）, short（一覧の名前）, answer（最初の答え）, body: [(見出し, 中身)], sources, links}。"""
    jp, us = n["jp"], n["us"]
    since = f"{n['since'][:4]}年{int(n['since'][5:7])}月"
    pick = lambda v, eps: [x for _, x, e in v if e == eps]
    jb, jm, ub, um = pick(jp, "beat"), pick(jp, "miss"), pick(us, "beat"), pick(us, "miss")
    down, up = (lambda x: x < 0), (lambda x: x > 0)
    ja, ua = [abs(x) for _, x, _ in jp], [abs(x) for _, x, _ in us]
    how = (f"<p class=\"small muted\">当サイトに載せている会社の、{since}以降の決算の記録から計算しました。値動きは、発表の直前の終値から、発表を織り込んだ最初の終値までの変化です。"
           "「予想」は Yahoo Finance に載っている1株利益の市場予想で、予想のデータがない決算は、予想と比べる計算に入れていません。過去の値動きは、これからの値動きを約束するものではありません。</p>")
    top_days = n["days"].most_common(10)
    total = sum(n["days"].values())
    drop = [e[1] for e in n["drops"]]
    known = n["known"]
    back = lambda d: pct(share(known, lambda x: x is not None and x <= d))
    times = n["times"]
    inside = [t for t in times if "09:00" <= t < "15:30"]
    exact = [t for t in times if t == "15:30"]
    late = [t for t in times if t > "15:30"]

    return [
        {"id": "kessan-date", "short": "決算発表日の調べ方",
         "title": "決算発表日の調べ方｜「確定」と「予想」の違いと、日付が変わるとき",
         "answer": "会社のホームページのIRカレンダーがいちばん確かです。まだ出ていないときは、前の年の同じ時期の発表日が目安になります。",
         "body": [
             ("まず会社のホームページを見る", para(
                 "決算の発表日は、会社が自分で決めます。多くの会社は、ホームページの「IR情報」「株主・投資家の皆さまへ」の中に「IRカレンダー」を置き、次の発表日を書いています。見つからないときは、会社名と「IRカレンダー」で検索すると早く着きます。",
                 "東京証券取引所も、会社から届いた予定を「決算発表予定日」の一覧にしています。証券会社のアプリに出る日付も確認に使えます。")),
             ("「確定」と「予想」は重みが違う", para(
                 "当サイトでは、会社の発表で確かめた日付だけを「確定」とし、それ以外は「予想」と書いています。予想は、前の年の同じ四半期の発表日や、Yahoo Finance の予定日から出した目安です。会社ごとのページには、何をもとに推定したかも載せています。",
                 "多くの会社は毎年ほとんど同じ時期に発表するので、前の年の日付は役に立ちます。ただし、曜日の並びや会社の都合で前後します。予想の日付だけを見て売り買いの予定を立てると、発表を見逃すことがあります。")),
             ("日付が変わりやすいのはこんなとき", ul(
                 "決算期を変えた、ほかの会社と合併した、上場したばかりなど、前の年と条件が違うとき",
                 "会計の確認に時間がかかっていると会社が発表したとき（延期のお知らせが出ます）",
                 "海外の会社で、現地の日付と日本の日付がずれるとき。米国の夕方の発表は、日本では翌朝になります")),
             ("当サイトで調べる手順", para(
                 'まず<a href="../kessan/">今週の決算</a>で近い予定を見て、気になる会社は上の検索から会社のページを開きます。会社ページには、次の発表日、過去の発表日、発表のあとの株価の動きが並んでいます。',
                 '会社をいくつか決めている人は、<a href="../my.html">マイ銘柄</a>に入れておくと、その会社の予定だけを近い順に見られます。')),
         ], "sources": [JPX_SUMMARY], "links": ["busy-days", "tanshin", "us-time"]},

        {"id": "busy-days", "short": "決算発表が集中する日",
         "title": f"決算発表が集中する日はいつ？{n['year']}年の記録で見る、発表の多い月と日",
         "answer": f"日本の会社の決算は、{n['year']}年は{ymd(top_days[0][0]).split('年')[1]}がいちばん多く、当サイトの記録で{top_days[0][1]}社が発表しました。多い月は2月・5月・8月・11月です。",
         "body": [
             ("発表の多い月", para(
                 "日本の上場会社には3月が決算期の会社が多く、3か月ごとの決算も同じ時期に並びます。東証は、年度の決算短信を期末から45日以内、できれば30日以内に出すよう求めています。第1・第3四半期の決算短信も原則45日以内です。締め切りが近い2月・5月・8月・11月の中ごろに、発表が重なります。")
              + table(["月", f"{n['year']}年の発表", "割合"], [[f"{m}月", f"{n['months'][m]:,}社", pct(n["months"][m] / total)] for m in range(1, 13)])),
             (f"{n['year']}年に発表が多かった日", table(["日付", "発表した会社"], [[ymd(d), f"{k}社"] for d, k in top_days])
              + para(f"上の10日だけで、1年の発表の{pct(sum(k for _, k in top_days) / total)}を占めています。")),
             ("これから多くなりそうな日", table(["日付", "予定の会社"], [[ymd(d), f"{k}社"] for d, k in sorted(n["ahead"].most_common(5))])
              + para("まだ会社の発表で確かめていない「予想」の日付も入っているので、近づくと入れ替わります。")),
             ("集中する日に気をつけたいこと", ul(
                 "同じ日に何百社も発表するので、中小型の会社の良い決算や悪い決算は、気づかれるのが遅れることがあります",
                 "同じ業種の大きな会社の決算で、まだ発表していない会社の株価が先に動くことがあります",
                 "持っている会社の発表が重なる日は、先に見る順番を決めておくと落ち着いて読めます")),
         ], "sources": [JPX_RULE], "links": ["kessan-date", "surprise", "announce-time"],
         "note": '<p class="small muted">当サイトに載せている日本の会社の、発表日の記録から数えました。日本の上場会社の全部ではありません。</p>'},

        {"id": "tanshin", "short": "決算短信の読み方",
         "title": "決算短信の読み方｜最初の1ページで見る5つの数字",
         "answer": "1ページ目の「売上高・営業利益の前の年との比較」と「会社の予想に変更があるか」を先に見ると、決算のおおよその形がつかめます。",
         "body": [
             ("決算短信とは", para(
                 "決算短信は、上場会社が決算の内容をいち早く伝えるために出す書類です。最初の1〜2ページ（サマリー情報）は形がほぼ決まっていて、業績、財政状態、配当、会社の予想が表で並びます。くわしい説明はそのあとに続きます。",
                 "どの会社も同じ並びなので、1社で読み方を覚えると、ほかの会社でも使えます。")),
             ("1ページ目で見る順番", "<ol>" + "".join(f"<li>{x}</li>" for x in (
                 "<b>対象の期間</b>。「第2四半期」は3か月分ではなく、期の初めからの合計（6か月分）です。",
                 "<b>売上高</b>と前の年の同じ期間からの増減。商売の大きさが伸びているかを見ます。",
                 "<b>営業利益</b>と増減。本業のもうけです。売上が増えて営業利益が減っていれば、費用が増えています。",
                 "<b>純利益</b>。土地や株を売った一時的なもうけや損が入るので、営業利益と動きが違うときは理由を読みます。",
                 "<b>会社の予想</b>。今期の予想の数字と、「直近に公表されている業績予想からの修正の有無」を見ます。")) + "</ol>"),
             ("進み具合（進捗率）の計算", para(
                 "会社の1年の予想に対して、いまどこまで来たかを見る方法です。たとえば1年の営業利益の予想が100億円で、半年の実績が60億円なら、60 ÷ 100 で60%です。",
                 "ただし、半年で50%を超えていれば良いとは限りません。冬に売れる商品の会社や、3月に売上が集まる会社もあります。前の年の同じ時期の割合と比べるのが確かです。")),
             ("3か月だけの数字を出す", para(
                 "決算短信の数字は期の初めからの合計なので、直近の勢いは隠れます。直近3か月の数字は、引き算で出せます。たとえば4〜12月の営業利益が90億円、4〜9月が70億円なら、10〜12月は20億円です。前の年の10〜12月も同じように計算して比べます。")),
             ("数字のあとに読むところ", ul(
                 "「経営成績に関する説明」：増えた理由、減った理由が文章で書いてあります",
                 "「セグメント情報」：どの事業がもうけを出しているかが分かります",
                 "注記：会計の方法を変えたときは、前の年と単純に比べられません")),
         ], "sources": [JPX_SUMMARY], "links": ["forecast", "good-but-down", "per"]},

        {"id": "good-but-down", "short": "好決算でも株価が下がる理由",
         "title": f"好決算なのに株価が下がるのはなぜ？{len(jb) + len(ub):,}回の決算で調べた割合と理由",
         "answer": f"珍しいことではありません。1株利益が市場予想を上回った決算でも、日本株は{pct(share(jb, down))}、米国株は{pct(share(ub, down))}で、発表のあと株価が下がっていました。",
         "body": [
             ("予想を上回った決算と、下回った決算のあと", table(
                 ["", "回数", "上がった", "下がった", "値動きの平均"],
                 [[name, f"{len(v):,}回", pct(share(v, up)), pct(share(v, down)), signed(sum(v) / len(v))] for name, v in
                  (("日本株・予想を上回った", jb), ("日本株・予想を下回った", jm), ("米国株・予想を上回った", ub), ("米国株・予想を下回った", um))])
              + para(f"予想を上回ると上がりやすい傾向はありますが、逆に動いた決算もたくさんあります。予想を下回ったのに上がった決算も、日本株で{pct(share(jm, up))}ありました。") + how),
             ("下がる理由1：期待が先に株価に入っていた", para(
                 "株価は、発表の前から動いています。良い決算になりそうだと多くの人が考えて買っていれば、発表の時点で良い結果はもう株価に入っています。発表が予想を少し上回っただけでは、先に買っていた人が利益を確定する売りのほうが多くなることがあります。")),
             ("下がる理由2：これからの予想が弱かった", para(
                 "決算の数字は終わった期間の結果です。投資をする人が知りたいのは次の期間なので、会社が出す予想が市場の予想に届かないと、終わった期間がよくても売られます。発表のときは、結果と予想を分けて読む必要があります。")),
             ("下がる理由3：もうけの中身が一時的だった", para(
                 "土地や株を売ったもうけ、円安による為替の差益、税金の戻りなどで利益が増えた場合は、次の期も続くとは限りません。純利益だけが大きく増えて営業利益が伸びていないときは、ここを確かめます。")),
             ("下がる理由4：市場全体が下げていた", para(
                 "同じ日に大きな経済の発表があったり、同じ業種の大手が悪い決算を出したりすると、会社の中身と関係なく下がることがあります。1社だけの動きかどうかは、同じ業種の会社と見比べると分かります。")),
         ], "sources": [], "links": ["surprise", "forecast", "tanshin"]},

        {"id": "surprise", "short": "決算またぎと値動きの大きさ",
         "title": "決算またぎとは？決算で株価はどのくらい動くかを業種ごとに調べた",
         "answer": f"決算またぎは、決算の発表をはさんで株を持ち続けることです。発表のあとの値動きは、日本株の真ん中の値で{pct(median(ja), 1)}、米国株で{pct(median(ua), 1)}でした。",
         "body": [
             ("日本株と米国株の違い", table(["", "回数", "真ん中の値", "5%以上動いた", "10%以上動いた"], move_rows([("日本株", ja), ("米国株", ua)]))
              + para("上げ下げの向きを除いた、値動きの大きさです。真ん中の値は、小さい順に並べたときの中央の決算の値動きです。平均だと、数少ない大きな値動きに引っぱられるので使っていません。") + how),
             ("日本株の業種ごとの値動き", table(["業種", "回数", "真ん中の値", "5%以上動いた", "10%以上動いた"], move_rows(n["industries"]))
              + para("上にある業種ほど、決算のたびに大きく動いてきました。これからの成長への期待で買われている会社が多い業種では、期待と結果の差が株価に出やすいと考えられます。")),
             ("またぐ前に確かめたいこと", ul(
                 "その会社が過去の決算でどれくらい動いたか（会社ごとのページの「過去の決算と株価の反応」に載せています）",
                 "発表が取引時間の中か、終わったあとか。終わったあとの発表では、翌朝の最初の値段が大きく離れて始まることがあります",
                 "大きく下がったときに、いくらの損になるか。100万円分を持っていて10%下がれば10万円です")),
             ("注文で損を止められないことがある", para(
                 "「ここまで下がったら売る」という逆指値の注文を入れていても、決算の翌朝に指定した値段より下で始まると、始まった値段に近いところで売れます。決算またぎでは、決めた金額より大きな損になることがあると知っておく必要があります。")),
         ], "sources": [], "links": ["good-but-down", "announce-time", "busy-days"]},

        {"id": "forecast", "short": "上方修正・下方修正",
         "title": "上方修正・下方修正とは？発表される基準と、株価を見るときの注意",
         "answer": "会社が前に出した業績の予想を、上げるのが上方修正、下げるのが下方修正です。売上高で10%以上、利益で30%以上変わる見込みになると、会社はすぐに発表する決まりです。",
         "body": [
             ("発表が必要になる基準", para(
                 "東証のルールでは、新しく計算した予想が前の予想と比べて、売上高で10%以上、または経常利益や純利益で30%以上変わると、会社は修正を発表します。これより小さい変化でも、自分から発表する会社があります。",
                 "そのため修正の発表は、決算の日とは限りません。決算の数週間前に出て、決算の日には株価があまり動かないこともあります。")),
             ("上方修正でも中身を分けて読む", ul(
                 "売上も営業利益も上がった：商品が多く売れた、値上げが通ったなど、本業がよくなっています",
                 "営業利益は同じで純利益だけ上がった：資産を売ったなど、一時的な理由が多くあります",
                 "為替の前提を変えただけ：円安で増えた分は、円高になると消えます")),
             ("「据え置き」にも意味がある", para(
                 "途中まで順調なのに予想を変えない会社もあります。慎重な会社は、年度の後半まで修正しない傾向があります。反対に、毎年はじめに高い予想を出して、あとで下げる会社もあります。過去数年の、最初の予想と結果を並べてみると、その会社のくせが分かります。")),
             ("市場の予想との違い", para(
                 "会社の予想とは別に、証券会社のアナリストの予想を平均した「市場予想」があります。上方修正をしても、市場予想がもっと高ければ、株価が下がることがあります。修正の発表を見たら、前の会社予想と、市場予想の両方と比べます。")),
             ("予想を出さない会社もある", para(
                 "業績予想を出すかどうかは会社の判断です。証券会社のように、市場の動きで業績が大きく変わる会社には、予想を出していない会社があります。その場合は、前の年の同じ期間との比較が中心になります。")),
         ], "sources": [JPX_RULE], "links": ["tanshin", "good-but-down", "per"]},

        {"id": "rights-day", "short": "権利落ち日と権利付き最終日",
         "title": "権利落ち日・権利付き最終日とは？いつまでに買えば配当と優待をもらえるか",
         "answer": "配当や優待をもらうには、基準の日の2営業日前の「権利付き最終日」の取引が終わるまでに株を買います。その次の営業日が「権利落ち日」です。",
         "body": [
             ("3つの日の関係", table(["日", "意味"], [
                 ["権利付き最終日", "この日の取引が終わるまでに買って持ち越した人に、権利が付きます"],
                 ["権利落ち日", "この日に買っても、今回の配当や優待はもらえません。権利付き最終日に持っていれば、この日に売っても権利は残ります"],
                 ["基準の日（権利確定日）", "会社が株主の名簿を確かめる日。3月末や9月末の会社が多くあります"]], words=True)
              + para("株を買ってから名簿に載るまでに2営業日かかるので、基準の日の当日に買っても間に合いません。")),
             ("数え方の例", para(
                 "2027年3月31日（水）が基準の日なら、2営業日前の3月29日（月）が権利付き最終日、3月30日（火）が権利落ち日です。土日と祝日は数えません。基準の日が休みの日なら、その前の営業日から数えます。")),
             ("配当が届くのはあと", para(
                 "権利を取っても、すぐに配当が入るわけではありません。3月末が基準の会社なら、6月ごろの株主総会のあとに支払う会社が多くあります。配当には税金がかかり、ふつうの口座では約20%が引かれます（NISAの口座で受け取り方を選んでいれば、国内の税金はかかりません）。")),
             ("優待で見落としやすい条件", ul(
                 "100株では足りず、200株や500株が必要な会社がある",
                 "半年や1年以上続けて持つことが条件の会社がある。初めて買った回はもらえません",
                 "優待をやめたり、内容を変えたりすることがある。買う前に会社のページで確かめます")),
             ("当サイトでの探し方", para('<a href="../dividend.html">権利落ち日カレンダー</a>で、月ごとの権利付き最終日と、会社ごとの配当・優待の内容を見られます。')),
         ], "sources": [("日本取引所グループ「用語集」", "https://www.jpx.co.jp/glossary/all/"), ("マネックス証券「権利付最終売買日について」", "https://info.monex.co.jp/news/2025/20250918_01.html")],
         "links": ["rights-drop", "kessan-date", "forecast"]},

        {"id": "rights-drop", "short": "権利落ち日の値下がり",
         "title": f"権利落ち日に株価はどのくらい下がる？{len(drop):,}回の記録で調べた",
         "answer": f"権利落ち日に株価が前の日より下がったのは{pct(share(drop, down))}で、値動きの真ん中の値は{signed(median(drop))}でした。元の株価に60営業日以内に戻ったのは{pct(share(known, lambda x: x is not None))}です。",
         "body": [
             ("なぜ下がるのか", para(
                 "権利落ち日に買っても、今回の配当はもらえません。その分だけ株の値打ちが下がるので、ほかに何も起きなければ、配当の額に近い分だけ安く始まると考えられています。1株1,000円で配当が20円なら、計算の上では980円です。",
                 "実際の株価は、その日の市場全体の動きや会社のニュースでも変わるので、配当の額とぴったり同じにはなりません。")),
             ("記録で見る、権利落ち日の値動き", table(["前の日と比べて", "割合"], [
                 ["上がった・変わらなかった", pct(share(drop, lambda x: x >= 0))],
                 ["下がった（2%より小さい）", pct(share(drop, lambda x: -.02 < x < 0))],
                 ["2%以上4%未満下がった", pct(share(drop, lambda x: -.04 < x <= -.02))],
                 ["4%以上下がった", pct(share(drop, lambda x: x <= -.04))]])
              + f"<p class=\"small muted\">当サイトに載せている日本の会社のうち{n['payers']:,}社の、会社ごとに直近8回までの権利落ち日から計算しました。株価は Yahoo Finance のデータによります。過去の値動きは、これからの値動きを約束するものではありません。</p>"),
             ("元の株価に戻るまで", table(["権利落ち日から", "元の株価に戻った割合"], [
                 ["当日", back(0)], ["5営業日以内", back(5)], ["20営業日以内", back(20)], ["60営業日以内", back(60)]])
              + para("「元の株価」は、権利付き最終日の終値です。まだ60営業日たっていない回は、計算に入れていません。")),
             ("数字の使い方", ul(
                 "配当だけを目当てに権利付き最終日に買うと、値下がりと税金のほうが大きくなることがあります",
                 "利回りが高い会社ほど、権利落ち日に下がる額も大きくなりやすいと考えられます",
                 "会社ごとの過去の値動きは、配当・優待のページの「権利落ち日に株価はどう動いた？」で見られます")),
         ], "sources": [], "links": ["rights-day", "surprise", "per"]},

        {"id": "us-time", "short": "米国企業の決算は日本時間で何時？",
         "title": "米国企業の決算は日本時間で何時？夏と冬の時差と、発表の2つの時間帯",
         "answer": "多くは、米国の取引が始まる前（日本の夜）か、終わったあと（日本の早朝）です。取引終了後の発表は、日本時間では夏は朝5時すぎ、冬は朝6時すぎになります。",
         "body": [
             ("発表の2つの時間帯", table(["米国の時間帯", "現地", "日本時間（夏）", "日本時間（冬）"], [
                 ["取引が始まる前", "6:00〜9:30ごろ", "19:00〜22:30ごろ", "20:00〜23:30ごろ"],
                 ["取引が終わったあと", "16:00〜17:00ごろ", "翌日 5:00〜6:00ごろ", "翌日 6:00〜7:00ごろ"]])
              + para("現地は、ニューヨークの時間です。取引が終わったあとの発表は、日本では次の日の朝になります。「2月24日発表」と書かれた記事を見て日本の2月24日の朝に探しても、まだ出ていません。当サイトは、海外の会社の日付も日本時間にそろえて載せています。")),
             ("夏時間と冬時間の切り替え", para(
                 "米国は3月の第2日曜日から11月の第1日曜日まで夏時間で、日本との時差が13時間になります。それ以外は14時間です。2027年は3月14日に夏時間が始まり、11月7日に終わります。1〜2月と11月中旬以降の決算は冬時間、4〜5月と7〜8月の決算は夏時間です。")),
             ("何が先に出るか", "<ol><li>決算のお知らせ（プレスリリース）。売上、利益、次の期の見通しが書いてあります。</li><li>株価の時間外の取引。発表の直後から動きます。</li><li>電話会議（カンファレンスコール）。発表から30分〜1時間ほどあとに始まる会社が多く、経営者の説明や質問への答えで、株価の向きが変わることがあります。</li><li>くわしい報告書（10-Qや10-K）。3か月ごとの報告書10-Qの期限は、会社の大きさなどによって四半期の終わりから40日か45日です。</li></ol>"),
             ("日本株への影響を見る順番", para(
                 "早朝に米国の大手の決算が出ると、その日の9時に始まる日本の関連する会社の株価に影響することがあります。たとえば半導体の会社の決算では、投資の計画の数字が、製造装置や素材の会社の株価の材料になります。",
                 '過去の決算と日本株の動きは、<a href="../analysis.html">決算の解説</a>にまとめています。')),
             ("3か月ごとの決算は変わるかもしれない", para("米国の証券取引委員会は2026年5月に、会社が希望すれば、3か月ごとの報告を半年ごとに変えられるようにする案を出しました。決まれば、決算の回数を減らす会社が出てくる可能性があります。")),
         ], "sources": [("Harvard Law School Forum「SEC Proposes Semiannual Reporting Framework」（2026年5月）", "https://corpgov.law.harvard.edu/2026/05/18/sec-proposes-semiannual-reporting-framework/")],
         "links": ["announce-time", "kessan-date", "surprise"]},

        {"id": "announce-time", "short": "決算の発表時刻と夜間の取引（PTS）",
         "title": "日本の決算発表は何時？取引時間中の発表と、夜間の取引（PTS）の見方",
         "answer": "東証の取引が終わる15時30分か、そのあとに発表する会社が多くあります。取引時間中に発表する会社もあり、その場合は株価がすぐに動きます。",
         "body": [
             ("発表の時刻の内訳", para("東証は2024年11月5日から、取引の終わりを15時から15時30分に延ばしました。そのあとの決算のうち、当サイトで発表の時刻が分かっている分を数えました。")
              + table(["発表の時刻", "回数", "割合"], [[name, f"{len(v)}回", pct(len(v) / len(times))] for name, v in
                      (("取引時間中（9:00〜15:30の前）", inside), ("15時30分ちょうど", exact), ("15時30分よりあと", late))])
              + para("時刻を前もって知らせている会社に限った数なので、全体の割合とは違うことがあります。")),
             ("取引時間中に発表されると", para(
                 "発表と同時に株価が動き始めます。数字だけを読んだ売り買いが先に出て、説明まで読まれると向きが変わることもあります。発表の直後は、買う値段と売る値段の差が広がりやすいので、値段を決めない成行の注文では、思ったより高く買ったり安く売ったりすることがあります。")),
             ("取引が終わったあとの発表とPTS", para(
                 "PTSは、証券会社などが運営する、取引所を通さない売り買いの場です。東証が閉まったあとの夜も取引できるので、夕方の決算への最初の反応がここに出ます。",
                 "取引できる時間は証券会社によって違います。たとえば松井証券では、昼が8時20分から15時30分、夜が17時から翌日の2時までです。")),
             ("PTSの値段を見るときの注意", ul(
                 "夜は売り買いする人が少なく、小さな注文でも値段が大きく動きます",
                 "PTSで上がっても、翌朝の東証で同じだけ上がるとは限りません",
                 "値段と一緒に、売り買いされた株数を見ます。数百株だけなら、参考の程度にとどめます")),
         ], "sources": [("三菱UFJ eスマート証券「11月5日から東証の取引終了時刻は15時30分になります」", "https://kabu.com/company/pressrelease/20241002_1.html"), ("松井証券「PTS取引（夜間取引）」", "https://www.matsui.co.jp/stock/pts/")],
         "links": ["surprise", "us-time", "busy-days"]},

        {"id": "per", "short": "PERと株価の目安",
         "title": "PERとは？株価の目安の計算のしかたと、どのくらい当たらないか",
         "answer": "PERは、株価が1株利益の何年分にあたるかを表す数字です。過去や同じ業種の会社と比べるのに使えますが、これだけで1年後の株価を当てる力はほとんどありません。",
         "body": [
             ("計算のしかた", para(
                 "PER ＝ 株価 ÷ 1株利益 です。株価が3,000円で、1年の1株利益が200円なら、PERは15倍です。いまの利益が続くとしたら、15年分の利益で株価と同じになるという意味です。",
                 "1株利益には、終わった1年の実績を使う方法と、今期の予想を使う方法があります。サイトによって違うので、数字を比べるときは同じ方法かどうかを確かめます。")),
             ("高い・低いは何と比べるか", ul(
                 "その会社の過去のPER：ふだんより高く買われているかが分かります",
                 "同じ業種の会社のPER：成長が早い業種は高く、成熟した業種は低くなりやすいので、違う業種とは比べません",
                 "利益の伸び：これから利益が大きく増えると思われている会社は、PERが高くなります")),
             ("PERが使えないとき", ul(
                 "赤字の会社：1株利益がマイナスなので計算できません",
                 "資産を売るなど、一時的な利益があった年：PERが実際より低く見えます",
                 "景気で利益が大きく変わる会社：利益がいちばん多い年にPERが低く見え、そこから利益が減ることがあります")),
             ("当サイトの「株価の目安」を試した結果", para(
                 "当サイトでは、過去5年度のPERを今の1株利益に当てはめて、弱気・普通・強気の3つの株価を出しています。この方法がどれくらい当たるかを、過去のデータで確かめました。", TESTED,
                 "つまり、目安は「いまの株価が過去と比べて高いか低いか」を見る数字で、これからの株価の予想には使えません。当たらなかった結果も載せているのは、数字だけを見て判断してほしくないからです。")),
             ("次に見るもの", para('会社ごとの目安は<a href="../nedan.html">株価の目安のページ</a>で探せます。PERが低い会社を見つけたら、利益が減る見込みではないかを、決算短信の会社の予想で確かめます。')),
         ], "sources": [("金融庁「EDINET」（1株利益とPERのもとの書類）", "https://disclosure2.edinet-fsa.go.jp/")], "links": ["tanshin", "forecast", "good-but-down"]},
    ]


GROUPS = (("決算の日程を知る", ("kessan-date", "busy-days", "announce-time", "us-time")),
          ("決算の中身を読む", ("tanshin", "forecast", "per")),
          ("株価の動きを知る", ("good-but-down", "surprise")),
          ("配当と優待", ("rights-day", "rights-drop")))


def url(a: dict) -> str:
    return f"{FOLDER}/{a['id']}.html"


def article_page(a: dict, by_id: dict[str, dict], today: date) -> str:
    toc = "".join(f'<li><a href="#s{i}">{h}</a></li>' for i, (h, _) in enumerate(a["body"], 1))
    body = "".join(f'<section class="panel" aria-labelledby="s{i}"><div class="panel-head"><h2 id="s{i}">{h}</h2></div><div class="next-body learn">{html}</div></section>'
                   for i, (h, html) in enumerate(a["body"], 1))
    src = "".join(f'<li><a href="{p.esc(u)}" target="_blank" rel="noopener">{p.esc(name)}</a></li>' for name, u in a["sources"])
    src = f'<section class="panel"><div class="panel-head"><h2>参考にした資料</h2></div><div class="next-body learn"><ul>{src}</ul><p class="small muted">制度の内容は{CHECKED}に確かめました。</p></div></section>' if src else ""
    links = "".join(f'<li><a href="{x}.html">{by_id[x]["short"]}</a></li>' for x in a["links"])
    html = f"""    <nav class="crumbs small" aria-label="現在地"><a href="../">トップ</a> › <a href="./">決算の読み方</a> › {a["short"]}</nav>
    <h1>{a["title"].split("｜")[0]}</h1>
    <p class="answer">{a["answer"]}</p>
    <div class="company-grid flat">
      <div class="company-main">{body}{a.get("note", "")}{src}
        <p class="small muted">このページは情報をまとめたもので、売り買いをすすめるものではありません。投資の判断はご自身でお願いします。</p>
      </div>
      <aside class="company-side">
        <section class="panel"><div class="panel-head"><h2>目次</h2></div><ul class="peer-list">{toc}</ul></section>
        <section class="panel"><div class="panel-head"><h2>あわせて読む</h2></div><ul class="peer-list">{links}<li><a href="./">読み物の一覧</a></li></ul></section>
      </aside>
    </div>"""
    ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": i, "name": name, "item": p.SITE + u} for i, (name, u) in enumerate(
                  [("トップ", ""), ("決算の読み方", f"{FOLDER}/"), (a["short"], url(a))], 1)]},
          {"@context": "https://schema.org", "@type": "Article", "headline": a["title"], "description": a["answer"], "mainEntityOfPage": p.SITE + url(a),
           "datePublished": "2027-01-01", "dateModified": today.isoformat(), "author": {"@type": "Organization", "name": "ひとくち決算", "url": p.SITE + "about.html"}}]
    return p.page_shell(f"{a['title']}｜{p.BRAND}", a["answer"], p.SITE + url(a), html, jsonld=ld, industry="")


def index_page(by_id: dict[str, dict]) -> str:
    groups = "".join(f"""
      <section class="panel"><div class="panel-head"><h2>{name}</h2></div><ul class="learn-list">{"".join(
          f'<li><a href="{i}.html">{by_id[i]["short"]}</a><p>{by_id[i]["answer"]}</p></li>' for i in ids)}</ul></section>""" for name, ids in GROUPS)
    html = f"""    <nav class="crumbs small" aria-label="現在地"><a href="../">トップ</a> › 決算の読み方</nav>
    <h1>決算の読み方と、権利落ち日のしくみ</h1>
    <p class="lead">決算や配当の言葉の意味と、当サイトの記録から計算した「実際はどうだったか」を、{len(by_id)}本にまとめています。</p>
    <div class="company-main flat">{groups}
      <p class="small"><a href="numbers.html">当サイトの数字の数え方</a></p>
    </div>"""
    return p.page_shell(f"決算の読み方と権利落ち日のしくみ｜記録で調べた{len(by_id)}本の読み物｜{p.BRAND}",
                        "決算短信の読み方、好決算でも株価が下がる割合、決算またぎの値動き、権利落ち日の値下がりなどを、当サイトの記録から計算した数字つきで説明しています。",
                        f"{p.SITE}{FOLDER}/", html, industry="")


NUMBERS = (
    ("reaction", "好決算・予想未達と、発表後の株価", (
        "「好決算」は、1株利益の実績が市場予想を上回った決算、「予想未達」は下回った決算です。予想のデータがない決算は判定していません。1株利益は現地の通貨で、一時的な損益を含むことがあります。",
        "発表後の株価は、発表の直前の終値から、発表を織り込んだ最初の終値までの値動きです。たとえば15時30分より後に発表した会社は、その日の終値と次の営業日の終値を比べます。株価と市場予想は Yahoo Finance のデータによります。")),
    ("habit", "決算後の値動きのくせ", (
        "会社ごとに、直近8回までの決算から計算しています。値動きの大きさは、上げと下げの向きを除いて平均したものです。記録が4回に満たない会社は、比べる相手に入れていません。",
        "過去の値動きの記録で、次の決算での動きを示すものではありません。")),
    ("days", "決算はいつも何日ごろ", (
        "過去の発表日を、1年のうちの同じ時期ごとに並べています。海外の会社は日本時間の日付です。「ずれ」は、同じ時期の発表日が年によって何日違ったかです。",
        "同じ日に発表する会社の数には、まだ会社の発表で確かめていない「予想」の日付も入っています。")),
    ("growth", "売上と利益の5期分", (
        "各社が国に出した有価証券報告書にある、最大5期分の売上高と純利益です。上場したばかりの会社などは、書類にある2〜4期分だけを出しています。「純利益の割合」は、純利益を売上高で割った数字です。会社によっては、売上高の代わりに営業収益や経常収益を使っています。",
        "同じ分野の会社との比較は、日本の会社だけで計算しています。売上の伸びは、同じ数の期がそろう会社どうしで比べます。相手が5社に満たないときは比べません。")),
    ("nedan", "株価の目安（弱気・普通・強気）", (HELP, TESTED, SOURCE)),
    ("rights", "権利落ち日の株価の動き", (
        "権利落ち日の終値を、前の営業日（権利付き最終日）の終値と比べています。配当のほか、その日の市場全体の動きも入っています。「元の株価に戻るまで」は、権利付き最終日の終値に終値で届くまでの営業日の数で、60営業日まで追っています。",
        "過去の値動きは、これからの値動きを約束するものではありません。")),
)


def numbers_page() -> str:
    """各ページの数字の数え方をまとめたページ。会社のページにはここへのリンクだけを置く。"""
    body = "".join(f'<section class="panel" id="{i}"><div class="panel-head"><h2>{h}</h2></div><div class="next-body learn">{para(*v)}</div></section>' for i, h, v in NUMBERS)
    html = f"""    <nav class="crumbs small" aria-label="現在地"><a href="../">トップ</a> › <a href="./">決算の読み方</a> › 数字の数え方</nav>
    <h1>当サイトの数字の数え方</h1>
    <p class="answer">会社のページや配当のページに載せている数字を、何から、どう計算しているかをまとめています。</p>
    <div class="company-main flat">{body}
      <p class="small"><a href="../about.html">日付や内容の確かめ方（運営者情報）</a></p>
    </div>"""
    return p.page_shell(f"当サイトの数字の数え方｜値動き・株価の目安・売上と利益・権利落ち日｜{p.BRAND}", "好決算の判定、決算後の値動き、株価の目安、5期分の売上と利益、権利落ち日の株価の数え方と、もとのデータの説明です。",
                        f"{p.SITE}{FOLDER}/numbers.html", html, industry="")


def build(data: dict, results: dict, today: date, docs: Path) -> list[str]:
    """ページを書き出して、トップからの場所を返す。記録が足りないときは、数え方のページだけを作る。"""
    path = docs / "data" / "dividend_stats.json"
    dividends = json.loads(path.read_text(encoding="utf-8"))["companies"] if path.exists() else {}
    n = numbers(data, results, dividends, today)
    (docs / FOLDER).mkdir(exist_ok=True)
    (docs / FOLDER / "numbers.html").write_text(numbers_page(), encoding="utf-8")   # どのページからもリンクするので、いつも作る
    if not n:
        return [f"{FOLDER}/numbers.html"]
    by_id = {a["id"]: a for a in articles(n)}
    out = {url(a): article_page(a, by_id, today) for a in by_id.values()} | {f"{FOLDER}/": index_page(by_id)}
    for name, html in out.items():
        (docs / (name + "index.html" if name.endswith("/") else name)).write_text(html, encoding="utf-8")
    return list(out) + [f"{FOLDER}/numbers.html"]
