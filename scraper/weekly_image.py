"""毎週日曜にXとYouTubeへ載せる「来週の注目決算」の画像（正方形1枚）と投稿文を作る。

    python -m scraper.weekly_image --list                 候補の会社を日付順に出す
    python -m scraper.weekly_image 原稿.json 出力フォルダ    画像と投稿文を書き出す
    （--publish を付けると、サイトの「来週の決算」のページに出す画像とデータも docs/ に書く）

原稿は載せる会社とひとことだけを書く。日付・確定/予想・前回の結果・値動きの大きさは earnings.json と results.json から入る。
    {"title": "年末年始の注目決算"（省略可）, "picks": [{"id": "3382", "point": "22字までのひとこと", "source": "確かめた記事のURL"}]}
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import gettempdir
from zoneinfo import ZoneInfo

from PIL import Image

from scraper import kessan as k
from scraper import pages as p

SIZE, SCALE = 1080, 2        # YouTubeの投稿の一覧は正方形で表示されるので、Xと同じ1枚で済むように正方形にする
MIN_EVENTS = 6               # 来週の発表がこれより少なければ、その次の週も合わせて2週間分にする
PICKS = (3, 7)
POINT_MAX = 22
X_LIMIT = 280                # 全角は2、URLは23と数える
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/zenkakugothicnew/ZenKakuGothicNew-{}.ttf"
CHROME = Path("/opt/pw-browsers/chromium")


def load(today: date) -> k.Book:
    data = json.loads((p.DOCS / "data" / "earnings.json").read_text(encoding="utf-8"))
    results = json.loads((p.DOCS / "data" / "results.json").read_text(encoding="utf-8"))["results"]
    return k.Book(data, results, today, "", [])


def period(b: k.Book) -> tuple[date, date, list[dict]]:
    """来週の月曜から金曜（土日に発表があればその日まで）。少ない週は2週間にのばす。"""
    start = p.week_start(b.today) + timedelta(days=7)
    for days in (6, 13):
        evs = [e for e in b.events if start <= p.place(e) <= start + timedelta(days=days) and not k.undated(e) and e["status"] != "done"]
        if len(evs) >= MIN_EVENTS:
            break
    return start, max([start + timedelta(days=days - 2)] + [p.place(e) for e in evs]), evs


def when(d: date) -> str:
    return f"{d.month}/{d.day}（{p.DOW[d.weekday()]}）"


def mark(e: dict) -> str:
    return "確定" if e["status"] == "confirmed" else "予想"


def short(b: k.Book, e: dict) -> str:
    """画像と投稿文は場所がせまいので、「ホールディングス」を略す。"""
    return b.name(e).replace("・ホールディングス", "").replace("ホールディングス", "HD")


def last(b: k.Book, e: dict) -> str:
    prev = next((r for r in reversed(b.by_c.get(e["company"], [])) if r["date"] < e["date"]), None)
    return p.VERDICT[prev["eps"]][0] if prev and prev.get("eps") else ""


def choose(b: k.Book, evs: list[dict], note: dict) -> list[tuple[dict, str]]:
    """原稿を点検して、（予定, ひとこと）を日付順に返す。"""
    by = {e["company"]: e for e in reversed(evs)}
    bad, picks = [], note["picks"]
    if not PICKS[0] <= len(picks) <= PICKS[1]:
        bad.append(f"会社は{PICKS[0]}〜{PICKS[1]}社にする（いま{len(picks)}社）")
    if len({x["id"] for x in picks}) != len(picks):
        bad.append("同じ会社が2回ある")
    for x in picks:
        if x["id"] not in by:
            bad.append(f"{x['id']}: この期間に発表の予定がない")
        if not 0 < len(x.get("point", "")) <= POINT_MAX:
            bad.append(f"{x['id']}: ひとことは1〜{POINT_MAX}字（いま{len(x.get('point', ''))}字）")
        if not x.get("source", "").startswith("https://"):
            bad.append(f"{x['id']}: 確かめた記事のURL（source）がない")
    if bad:
        raise ValueError("\n".join(bad))
    order = {e["company"]: i for i, e in enumerate(evs)}
    return [(by[x["id"]], x["point"]) for x in sorted(picks, key=lambda x: order[x["id"]])]


def fonts() -> str:
    """サイトと同じ書体。取れないときは共有画像と同じ書体で代える。"""
    import requests
    css = [f"@font-face{{font-family:Z;src:url(data:font/ttf;base64,{base64.b64encode((Path(__file__).parent / 'fonts' / 'NotoSansJP-Bold.subset.ttf').read_bytes()).decode()})}}"]
    try:
        faces = []
        for name, weight in (("Medium", 500), ("Bold", 700), ("Black", 900)):
            path = Path(gettempdir()) / f"ZenKakuGothicNew-{name}.ttf"
            if not path.exists():
                r = requests.get(FONT_URL.format(name), timeout=60)
                r.raise_for_status()
                path.write_bytes(r.content)
            faces.append(f"@font-face{{font-family:Z;font-weight:{weight};src:url(data:font/ttf;base64,{base64.b64encode(path.read_bytes()).decode()})}}")
        return "".join(faces)
    except (requests.RequestException, OSError) as e:
        print(f"サイトの書体を取れなかったので、共有画像の書体で作ります: {e!r}", file=sys.stderr)
        return css[0]


CSS = """
*{box-sizing:border-box;margin:0}
body{width:1080px;height:1080px;display:flex;flex-direction:column;background:#fff;color:#14203a;font-family:Z;font-weight:500;font-feature-settings:"palt"}
header{background:#12306e;color:#fff;padding:44px 60px 34px;display:flex;justify-content:space-between;align-items:flex-end}
h1{font-size:68px;font-weight:900;line-height:1.15}
.span{font-size:36px;font-weight:700;margin-top:8px}
.count{text-align:right;font-size:24px;line-height:1.3;white-space:nowrap}.count b{display:block;font-size:60px;font-weight:900;line-height:1.1}
main{flex:1;min-height:0;padding:10px 60px 0;display:flex;flex-direction:column}
.day{display:flex;border-bottom:2px solid #d5dae4}.day:last-child{border:0}
.date{width:142px;flex:none;color:#12306e;font-weight:900;font-size:50px;line-height:1;padding-top:var(--top)}
.date small{display:block;font-size:26px;font-weight:700;margin-top:8px}
.list{flex:1;min-width:0;display:flex;flex-direction:column}
.co{flex:1;display:flex;align-items:center;gap:20px;min-width:0}.co+.co{border-top:1px solid #e6e9f0}
.co img{width:58px;height:58px;border-radius:10px;flex:none}
.what{flex:1;min-width:0}.name{display:flex;align-items:center;gap:12px;font-weight:900;white-space:nowrap;line-height:1.25}
.tag{font-size:20px;font-weight:700;border:2px solid #1f56b8;background:#1f56b8;color:#fff;border-radius:6px;padding:0 9px;line-height:28px}
.tag.est{border-color:#8a94a3;background:#fff;color:#33405c}
.point{font-size:25px;color:#33405c;line-height:1.4;white-space:nowrap}
.move{width:150px;flex:none;text-align:right;font-weight:900;font-size:34px;line-height:1.1}.move small{display:block;font-size:20px;font-weight:500;color:#54607a;margin-bottom:3px}
footer{padding:16px 60px 34px;background:#f3f5f9;display:flex;justify-content:space-between;align-items:center;gap:24px}
.fine{font-size:20px;line-height:1.5;color:#54607a}.url{color:#12306e;font-weight:900;font-size:30px;text-align:right;white-space:nowrap}.url small{display:block;font-size:21px;font-weight:700}
"""


def html(b: k.Book, title: str, start: date, end: date, total: int, picks: list[tuple[dict, str]]) -> str:
    days: dict[date, list[str]] = {}
    for e, point in picks:
        c, a, name = b.comp[e["company"]], b.avg(e["company"], 4), short(b, e)
        icon = base64.b64encode((p.DOCS / "img" / "icon" / f"{c.get('industry', 'chip')}.webp").read_bytes()).decode()
        size = 36 if len(name) <= 11 else 30 if len(name) <= 14 else 25
        move = f'<div class="move"><small>決算後の動き</small>±{a * 100:.1f}%</div>' if a else '<div class="move"></div>'
        days.setdefault(p.place(e), []).append(
            f'<div class="co"><img src="data:image/webp;base64,{icon}"><div class="what"><div class="name" style="font-size:{size}px">{p.esc(name)}'
            f'<span class="tag{"" if mark(e) == "確定" else " est"}">{mark(e)}</span></div><div class="point">{p.esc(point)}</div></div>{move}</div>')
    row = 760 / len(picks)
    body = "".join(f'<section class="day" style="flex:{len(v)};--top:{max(14, min(row, 190) / 2 - 42):.0f}px"><div class="date">{d.month}/{d.day}<small>{p.DOW[d.weekday()]}曜日</small></div>'
                   f'<div class="list">{"".join(v)}</div></section>' for d, v in days.items())
    return (f'<!doctype html><meta charset="utf-8"><style>{fonts()}{CSS}</style><header><div><h1>{p.esc(title)}</h1><div class="span">{when(start)}〜{when(end)}</div></div>'
            f'<div class="count">決算発表の予定<b>{total}社</b></div></header><main>{body}</main>'
            '<footer><div class="fine">日付は日本時間。「予想」は会社の発表前の目安です。<br>動きは、過去の決算での株価の上げ下げの大きさの平均。</div>'
            f'<div class="url"><small>全社の日程は</small>{p.SITE.split("//")[1].strip("/")}</div></footer>')


def share_html(b: k.Book, title: str, start: date, end: date, picks: list[tuple[dict, str]]) -> str:
    """リンクを貼ったときの横長の画像。LINE などは真ん中を正方形に切るので、文字を中央に寄せる。"""
    days: dict[date, list[str]] = {}
    for e, _ in picks:
        days.setdefault(p.place(e), []).append(p.esc(short(b, e)) + ("※" if mark(e) == "予想" else ""))
    rows = "".join(f'<p class="r" style="font-size:{min(38, 560 / (len(d_) + 6)):.0f}px"><b>{d.month}/{d.day}</b>{d_}</p>' for d, v in days.items() for d_ in ["・".join(v)])
    est = "※は予想日　" if any(mark(e) == "予想" for e, _ in picks) else ""
    css = """body{width:1200px;height:630px;text-align:center}header{display:block;padding:30px 0 24px}h1{font-size:60px}.span{font-size:32px;margin-top:4px}
main{justify-content:center;gap:12px;padding:0}.r{font-weight:700;line-height:1.35;white-space:nowrap}.r b{color:#12306e;font-weight:900;margin-right:.6em}
footer{display:block;padding:14px 0 20px}.url{text-align:center;font-size:28px}.fine{display:inline}"""
    return (f'<!doctype html><meta charset="utf-8"><style>{fonts()}{CSS}{css}</style><header><h1>{p.esc(title)}</h1><div class="span">{when(start)}〜{when(end)}</div></header>'
            f'<main>{rows}</main><footer><div class="url"><span class="fine">{est}</span>{p.SITE.split("//")[1].strip("/")}</div></footer>')


def publish(square: Path, share: str, title: str, start: date, end: date, picks: list[tuple[dict, str]], docs: Path = p.DOCS) -> None:
    """サイトに出す画像（色数を絞って軽くする）と、scraper/kessan.py が読むデータを書く。"""
    folder = docs / "img" / "pickup"
    folder.mkdir(parents=True, exist_ok=True)
    wide = square.with_name("リンク用.png")
    shoot(share, wide, (1200, 630))
    for src, name, size in ((square, "square.png", (SIZE, SIZE)), (wide, "share.png", (1200, 630))):
        with Image.open(src) as im:
            im.convert("RGB").resize(size, Image.Resampling.LANCZOS).quantize(128, dither=Image.Dither.NONE).save(folder / name, optimize=True)
    v = hashlib.sha256((folder / "square.png").read_bytes() + (folder / "share.png").read_bytes()).hexdigest()[:10]
    data = {"title": title, "start": start.isoformat(), "end": end.isoformat(), "v": v, "picks": [[e["company"], p.place(e).isoformat()] for e, _ in picks]}
    (docs / "data" / "pickup.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def shoot(text: str, path: Path, size: tuple[int, int] = (SIZE, SIZE)) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=str(CHROME) if CHROME.exists() else None)
        page = br.new_page(viewport={"width": size[0], "height": size[1]}, device_scale_factor=SCALE)
        page.set_content(text)
        page.evaluate("document.fonts.ready")
        over = page.evaluate("[...document.querySelectorAll('h1,.name,.point,.r,main,.co')].filter(x=>x.scrollWidth>x.clientWidth+1||(x.matches('main,.co')&&x.scrollHeight>x.clientHeight+3)).map(x=>x.innerText.slice(0,40))")
        page.screenshot(path=str(path))
        br.close()
    if over:
        raise ValueError("文字が枠からはみ出しています。短くしてください: " + " / ".join(over))


def weight(text: str) -> int:
    """Xの文字数の数え方。URLは23、全角は2、半角は1。"""
    bare = re.sub(r"https://[!-~]+", "", text)
    return 23 * len(re.findall(r"https://[!-~]+", text)) + sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in bare)


def posts(b: k.Book, title: str, start: date, end: date, total: int, picks: list[tuple[dict, str]]) -> tuple[str, str, str]:
    """Xの本文、Xのリプ、YouTubeの投稿文。Xは本文にURLを入れず、紹介文と一緒にリプへ載せる。"""
    # 「来週」のページは月曜に中身が入れ替わるので、あとから見ても合うように月のページへつなぐ
    ms = [(p.place(e).year, p.place(e).month) for e, _ in picks]
    url = f"{p.SITE}kessan/{k.file_of(max(sorted(set(ms)), key=ms.count))}"
    days: dict[date, list[tuple[dict, str]]] = {}
    for e, point in picks:
        days.setdefault(p.place(e), []).append((e, point))
    head = f"【{title}】{when(start)}〜{when(end)}"

    def x_text(per_day: int) -> str:
        rows = [when(d) + "・".join(short(b, e) + ("※" if mark(e) == "予想" else "") for e, _ in v[:per_day]) + ("ほか" if len(v) > per_day else "") for d, v in days.items()]
        star = ["※は予想日"] if any("※" in r for r in rows) else []
        return "\n".join([head, "", *rows, *star, "", "ほかの会社の日程はリプ欄のカレンダーから👇"])

    x = next((t for t in map(x_text, (7, 3, 2, 1)) if weight(t) <= X_LIMIT), None)
    if x is None:
        raise ValueError("Xの投稿文が280（全角140字）を超えます。会社を減らしてください")
    reply = "\n".join(["「あの会社の決算、いつ？」がすぐわかる", f"📅{p.BRAND}", "", f"・日本と米国など{len(b.comp) // 500 * 500:,}社以上の決算日",
                       "・配当の権利落ち日や株主優待も", "・無料、登録なし", "", f"{p.SITE}x"])   # /x はX用の入口（docs/x.html）。トップのURLだと古い画像が出る
    yt = [head, f"この期間の決算発表は{total}社の予定。注目の{len(picks)}社をまとめました。", ""]
    for d, v in days.items():
        yt += [f"■ {when(d)}"] + [f"・{short(b, e)}（{mark(e)}）{point}" for e, point in v]
    yt += ["", "「予想」は、会社の発表前の目安の日付です。日付は日本時間。", f"全社の日程：{url}", "", "気になる会社はどれですか？ コメントで教えてください。", "※投資の助言ではありません。"]
    return x, reply, "\n".join(yt)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("note", nargs="?", type=Path)
    ap.add_argument("out", nargs="?", type=Path)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--today", type=date.fromisoformat, default=datetime.now(ZoneInfo("Asia/Tokyo")).date())
    a = ap.parse_args()
    b = load(a.today)
    start, end, evs = period(b)
    if a.list:
        print(f"{when(start)}〜{when(end)} {len(evs)}社")
        # 多い週は、よく検索される会社と値動きの大きい会社だけに絞って出す
        key = sorted(evs, key=lambda e: (b.rank.get(e["company"], 999), -(b.avg(e["company"], 4) or 0)))[:40]
        for e in (e for e in evs if e in key):
            m = b.avg(e["company"], 4)
            print(when(p.place(e)), e["company"], b.name(e), mark(e), b.comp[e["company"]].get("industry", "chip"), "主" if e["company"] in b.rank else "",
                  f"前回{last(b, e)}" if last(b, e) else "", f"±{m * 100:.1f}%" if m else "")
        return
    if not (a.note and a.out):
        ap.error("原稿と出力フォルダを指定してください")
    note = json.loads(a.note.read_text(encoding="utf-8"))
    try:
        picks = choose(b, evs, note)
        title = note.get("title") or ("来週の注目決算" if (end - start).days < 7 else "2週間の注目決算")
        x, reply, yt = posts(b, title, start, end, len(evs), picks)
        a.out.mkdir(parents=True, exist_ok=True)
        shoot(html(b, title, start, end, len(evs), picks), a.out / "来週の注目決算.png")
        if a.publish:
            publish(a.out / "来週の注目決算.png", share_html(b, title, start, end, picks), title, start, end, picks)
    except ValueError as e:
        sys.exit(str(e))
    (a.out / "投稿文.txt").write_text(f"――― X用（本文） ―――\n{x}\n\n――― X用（リプ） ―――\n{reply}\n\n――― YouTube用 ―――\n{yt}\n", encoding="utf-8")
    print(x, f"\n（Xの文字数 {weight(x)}/{X_LIMIT}）\n\n{reply}\n（リプの文字数 {weight(reply)}/{X_LIMIT}）\n\n{yt}")


if __name__ == "__main__":
    main()
