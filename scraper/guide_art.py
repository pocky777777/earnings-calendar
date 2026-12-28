"""薬の解説ページのイラスト。どれもほかのページと同じ立体の絵で、段階の絵は docs/img/stage.webp、働き方の絵は docs/img/drug/。

drug_guides.json の art に [絵の名前, 説明] を3つ書くと、「作る → 入れる → 働く」の流れの図になる。
stage には今の段階（STAGES の名前）を書く。chart は治験の数字の横棒グラフ。
"""
from __future__ import annotations

from html import escape

# 薬の働き方の絵の名前（docs/img/drug/<名前>.webp。紺の地にのせる背景なしの立体の絵）
ICONS = ("ball", "blood", "brain", "brain_cell", "cancer", "cancer_break", "dna", "drip", "heart_in", "heart_sheet", "ips", "leg", "lung", "marrow",
         "pill", "protein", "ray", "ring", "rna", "sheet", "skin", "syringe", "tcell", "three", "vessel", "virus", "voice", "walk")

# 新しい薬が売られるまで（申請・承認の予定のページの図）
ROAD = (("dna", "研究", "薬の候補を見つけ、動物などで調べる"), ("person", "第1相", "少ない人数で、安全かと量を調べる"),
        ("people", "第2相", "対象の患者で、効きそうかを調べる"), ("crowd", "第3相", "大人数で、本当に効くかを確かめる"),
        ("paper", "申請・審査", "国が、売ってよいかを調べる"), ("bottle", "承認・発売", "値段が決まり、病院で使われる"))

STAGES = ("研究", "第1相", "第2相", "第3相", "申請", "承認", "発売")


def icon(name: str, depth: str = "") -> str:
    return f'<img src="{depth}img/drug/{name}.webp" alt="" width="120" height="120" loading="lazy">'


def flow(art: list[list[str]], depth: str = "../") -> str:
    """薬の働き方の3コマの図。"""
    return '<ol class="art-flow">' + "".join(
        f'<li><span class="art-pic">{icon(n, depth)}</span><span class="art-cap"><b>{k}</b>{escape(t)}</span></li>' for k, (n, t) in enumerate(art, 1)) + "</ol>"


def stage_icon(name: str) -> str:
    """段階の立体の絵。1枚に6つ並べた docs/img/stage.webp から、style.css の .st-<名前> が切り出す。大きさも style.css で決める。"""
    return f'<i class="st st-{name}" aria-hidden="true"></i>'


def road() -> str:
    return '<ol class="art-road">' + "".join(f'<li><span class="art-pic">{stage_icon(n)}</span><b>{t}</b><span>{x}</span></li>' for n, t, x in ROAD) + "</ol>"


def position(stage: str) -> int:
    """ROAD（発売までの6つの絵）の何番目か。承認と発売は同じ絵。"""
    return min(STAGES.index(stage), len(ROAD) - 1)


def strip(stage: str, big: bool = False) -> str:
    """発売までの流れの6つの絵を並べ、今の段階だけを目立たせる。会社の横（小）と解説のページ（大）で使う。"""
    now = position(stage)
    names = ["研究", "第1相", "第2相", "第3相", "申請", stage if stage in ("承認", "発売") else "発売"]
    lis = "".join(
        f'<li class="{"past" if k < now else "now" if k == now else "next"}"{" aria-current=" + chr(34) + "step" + chr(34) if k == now else ""}>'
        f'<span class="road-pic">{stage_icon(ROAD[k][0])}</span><span>{n}</span></li>' for k, n in enumerate(names))
    return f'<ol class="road-strip{" big" if big else ""}" aria-label="発売までの流れ。今は{escape(names[now])}">{lis}</ol>'


def pictures() -> dict:
    """docs/app.js が使う絵（docs/data/drug_stages.json に入れる）。"""
    return {"road": road(), "strips": {s: strip(s) for s in STAGES}, "icons": {s: stage_icon(ROAD[position(s)][0]) for s in STAGES}}


def steps(stage: str, note: str = "") -> str:
    """治験から発売までの、今いる所。note は条件付きの承認などの補足。"""
    return f'<div class="steps">{strip(stage, True)}' + (f'<p class="small">{escape(note)}</p>' if note else "") + "</div>"


def chart(c: dict) -> str:
    """治験の数字の横棒グラフ。rows は [名前, 数, 表示, 主役か]。主役だけ濃い色にし、数字は必ず横に書く。"""
    rows = "".join(
        f'<div class="hbar{" hot" if main else ""}"><span class="hbar-name">{escape(n)}</span>'
        f'<span class="hbar-track"><i style="width:{max(v / c["max"] * 100, 1):.1f}%"></i></span><b>{escape(t)}</b></div>' for n, v, t, main in c["rows"])
    return f'<figure class="hbars"><figcaption>{escape(c["title"])}</figcaption>{rows}</figure>'
