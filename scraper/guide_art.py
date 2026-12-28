"""薬の解説ページのイラスト。このファイルの図形で描く。発売までの段階の絵だけは、ほかのページと同じ立体の絵（docs/img/stage.webp）。

drug_guides.json の art に [絵の名前, 説明] を3つ書くと、「作る → 入れる → 働く」の流れの図になる。
stage には今の段階（STAGES の名前）を書く。chart は治験の数字の横棒グラフ。
"""
from __future__ import annotations

from html import escape

NAVY, BLUE, ORANGE, SOFT, RED, SKIN, LINE = "#12306e", "#4f7be0", "#e8711a", "#dbe5fb", "#d9655b", "#f7d9c4", "#8a94a3"


def _cells(c: str, *at: tuple[int, int, int]) -> str:
    return "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/><circle cx="{x}" cy="{y}" r="{r * .38:.1f}" fill="{NAVY}"/>' for x, y, r in at)


def _spikes(cx: int, cy: int, r: int, c: str) -> str:
    """とげのある丸（ウイルス）。"""
    from math import cos, pi, sin
    s = ""
    for k in range(8):
        a = k * pi / 4
        x, y = cx + (r + 7) * cos(a), cy + (r + 7) * sin(a)
        s += f'<path d="M{cx + r * cos(a):.1f} {cy + r * sin(a):.1f}L{x:.1f} {y:.1f}" stroke="{c}" stroke-width="3"/><circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{c}"/>'
    return s + f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{c}"/>'


def _person(x: int, k: float = 1, c: str = NAVY, y: int = 60) -> str:
    return (f'<g transform="translate({x} {y}) scale({k})"><circle cy="-24" r="15" fill="{c}" stroke="#fff" stroke-width="2"/>'
            f'<path d="M-26 34v-10q0-24 26-24t26 24v10Z" fill="{c}" stroke="#fff" stroke-width="2"/></g>')


_HEART = "M60 96C20 70 14 44 30 31c11-9 25-4 30 8 5-12 19-17 30-8 16 13 10 39-30 65Z"
_SYRINGE = (f'<g transform="rotate(45 60 60)"><rect x="50" y="26" width="20" height="48" rx="3" fill="#fff" stroke="{NAVY}" stroke-width="3"/>'
            f'<rect x="52" y="46" width="16" height="26" fill="{BLUE}"/><path d="M60 74v26M60 26V12M50 12h20M44 26h32" stroke="{NAVY}" stroke-width="3" stroke-linecap="round"/></g>')
_CANCER = f'<path d="M60 26c14-8 30 2 30 16 12 8 10 26-2 32-2 16-20 22-32 13-15 6-30-5-28-20-11-9-7-27 6-31 2-12 16-17 26-10Z" fill="{RED}"/><circle cx="48" cy="52" r="7" fill="{NAVY}"/><circle cx="70" cy="66" r="9" fill="{NAVY}"/>'

ICONS = {
    "ips": f'<path d="M22 50h76l-7 34q-1 6-7 6H36q-6 0-7-6Z" fill="{SOFT}" stroke="{NAVY}" stroke-width="3"/><path d="M18 50h84" stroke="{NAVY}" stroke-width="4" stroke-linecap="round"/>' + _cells(ORANGE, (44, 70, 9), (62, 74, 9), (79, 69, 9)),
    "ball": _cells(ORANGE, (60, 44, 12), (44, 54, 12), (76, 54, 12), (50, 73, 12), (70, 73, 12), (60, 59, 12)),
    "sheet": f'<path d="M16 72 44 38h62L78 72Z" fill="{SKIN}" stroke="{ORANGE}" stroke-width="3"/><path d="M16 72v6h62l28-34v-6" fill="none" stroke="{ORANGE}" stroke-width="3"/>' + _cells(ORANGE, (48, 55, 6), (66, 50, 6), (82, 46, 6), (58, 63, 6), (74, 60, 6)),
    "heart": f'<path d="{_HEART}" fill="{RED}"/><path d="M26 62h18l7-14 10 26 8-18 4 6h21" fill="none" stroke="#fff" stroke-width="4" stroke-linejoin="round"/>',
    "heart_in": f'<path d="{_HEART}" fill="{RED}"/>' + _cells(ORANGE, (50, 54, 7), (66, 50, 7), (60, 68, 7)) + f'<path d="M96 14 72 40" stroke="{NAVY}" stroke-width="4"/><path d="m104 6-10 10 8 8 10-10Z" fill="{BLUE}"/>',
    "heart_sheet": f'<path d="{_HEART}" fill="{RED}"/><path d="M46 44q18-10 38 0l-4 24q-16 8-30 0Z" fill="{SKIN}" stroke="{ORANGE}" stroke-width="3" stroke-dasharray="5 3"/>',
    "virus": _spikes(60, 58, 24, BLUE) + '<circle cx="52" cy="51" r="4" fill="#fff"/><circle cx="68" cy="62" r="5" fill="#fff"/>',
    "syringe": _SYRINGE,
    "cancer": _CANCER,
    "cancer_break": f'<g transform="translate(-6 4)"><path d="M56 26c-12-5-24 1-25 12-13 4-17 22-6 31-2 15 13 26 28 20l8-18-9-14 10-15Z" fill="{RED}"/></g><g transform="translate(8 0)"><path d="M62 24c14-6 28 4 28 18 12 8 10 26-2 32-2 13-14 19-26 16l7-18-9-14 9-16Z" fill="{RED}"/></g>' + _spikes(60, 58, 8, BLUE),
    "marrow": f'<g transform="rotate(-35 60 60)"><rect x="32" y="50" width="56" height="20" fill="#fff" stroke="{NAVY}" stroke-width="3"/><path d="M34 50a11 11 0 1 0-10 10 11 11 0 1 0 10 10M86 50a11 11 0 1 1 10 10 11 11 0 1 1-10 10" fill="#fff" stroke="{NAVY}" stroke-width="3"/></g>' + _cells(ORANGE, (50, 67, 7), (68, 54, 7)),
    "brain": f'<path d="M58 26c-10-8-26 0-25 12-12 4-14 20-5 27-3 13 10 24 21 19 3 5 9 5 9 0Z" fill="#f0a9a0" stroke="{RED}" stroke-width="3"/><path d="M62 26c10-8 26 0 25 12 12 4 14 20 5 27 3 13-10 24-21 19-3 5-9 5-9 0Z" fill="#f0a9a0" stroke="{RED}" stroke-width="3"/><path d="M42 44q8 0 8 8M40 66q9-2 12 5M78 44q-8 0-8 8M80 66q-9-2-12 5" fill="none" stroke="{RED}" stroke-width="3"/>',
    "brain_cell": f'<path d="M58 26c-10-8-26 0-25 12-12 4-14 20-5 27-3 13 10 24 21 19 3 5 9 5 9 0Z" fill="#f0a9a0" stroke="{RED}" stroke-width="3"/><path d="M62 26c10-8 26 0 25 12 12 4 14 20 5 27 3 13-10 24-21 19-3 5-9 5-9 0Z" fill="#f0a9a0" stroke="{RED}" stroke-width="3"/>' + _cells(ORANGE, (74, 48, 7), (82, 62, 6), (70, 66, 6)),
    "walk": f'<circle cx="62" cy="22" r="10" fill="{NAVY}"/><path d="M60 36 56 64 40 96M56 64l20 12 4 22M60 40l20 14M58 42 38 56" fill="none" stroke="{NAVY}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/><path d="M20 104h80" stroke="{ORANGE}" stroke-width="4" stroke-linecap="round"/>',
    "drip": f'<path d="M34 14v92M34 18h44" stroke="{LINE}" stroke-width="4" stroke-linecap="round"/><rect x="62" y="20" width="32" height="42" rx="7" fill="#fff" stroke="{NAVY}" stroke-width="3"/><path d="M64 40h28v15q0 5-5 5H69q-5 0-5-5Z" fill="{BLUE}"/><path d="M78 62v22q0 14 16 14" fill="none" stroke="{NAVY}" stroke-width="3"/>',
    "lung": f'<path d="M60 18v34M60 44 46 56M60 44l14 12" stroke="{NAVY}" stroke-width="5" stroke-linecap="round" fill="none"/><path d="M50 40C34 34 18 62 18 84c0 12 10 14 20 9 9-4 14-6 14-18ZM70 40c16-6 32 22 32 44 0 12-10 14-20 9-9-4-14-6-14-18Z" fill="#f0a9a0" stroke="{RED}" stroke-width="3"/>' + _cells(ORANGE, (36, 74, 6), (84, 72, 6)),
    "protein": f'<path d="M24 78c0-26 22-6 24-28s26-26 28-6-18 20-8 34 28 0 28-16" fill="none" stroke="{BLUE}" stroke-width="9" stroke-linecap="round"/><circle cx="24" cy="78" r="8" fill="{ORANGE}"/><circle cx="96" cy="62" r="8" fill="{ORANGE}"/>',
    "voice": f'<path d="M34 98V82q-16-8-16-30 0-28 30-28 28 0 30 26l8 14-9 4v10q0 6-8 6h-7v14" fill="{SKIN}" stroke="{NAVY}" stroke-width="3" stroke-linejoin="round"/><path d="M88 50q6 7 0 15M97 43q12 14 0 29" fill="none" stroke="{ORANGE}" stroke-width="4" stroke-linecap="round"/>',
    "nerve": f'<path d="M60 12v96" stroke="{ORANGE}" stroke-width="6"/>' + "".join(f'<path d="M40 {y}q20-8 40 0v11q-20 8-40 0Z" fill="#fff" stroke="{NAVY}" stroke-width="3"/>' for y in (20, 42, 64, 86)),
    "tcell": _CANCER + "".join(f'<circle cx="{x}" cy="{y}" r="10" fill="{BLUE}" stroke="#fff" stroke-width="2"/>' for x, y in ((22, 30), (99, 34), (100, 84), (24, 92))),
    "three": "".join(f'<rect x="{x}" y="42" width="24" height="48" rx="4" fill="{c}" stroke="{NAVY}" stroke-width="3"/><rect x="{x + 4}" y="30" width="16" height="12" fill="#fff" stroke="{NAVY}" stroke-width="3"/>' for x, c in ((14, ORANGE), (48, SOFT), (82, BLUE))),
    "pill": f'<g transform="rotate(-40 60 60)"><rect x="20" y="42" width="80" height="36" rx="18" fill="#fff" stroke="{NAVY}" stroke-width="3"/><path d="M60 42h22a18 18 0 0 1 0 36H60Z" fill="{ORANGE}" stroke="{NAVY}" stroke-width="3"/></g>',
    "rna": f'<path d="M14 60q12-34 23 0t23 0 23 0 23 0" fill="none" stroke="{BLUE}" stroke-width="7" stroke-linecap="round"/><path d="m44 84 32-48M44 36l32 48" stroke="{RED}" stroke-width="6" stroke-linecap="round"/>',
    "blood": f'<path d="M60 14C44 40 30 54 30 73a30 30 0 0 0 60 0c0-19-14-33-30-59Z" fill="{RED}"/>' + _cells("#fff", (50, 72, 8), (68, 78, 8)),
    "ring": "".join(f'<circle cx="{x}" cy="{y}" r="10" fill="{c}" stroke="#fff" stroke-width="2"/>' for x, y, c in ((60, 26, ORANGE), (86, 40, BLUE), (92, 68, NAVY), (72, 90, ORANGE), (44, 90, BLUE), (28, 68, NAVY), (34, 40, BLUE))),
    "ray": f'<circle cx="60" cy="60" r="13" fill="{ORANGE}"/>' + "".join(f'<path d="M60 36V16" stroke="{ORANGE}" stroke-width="6" stroke-linecap="round" transform="rotate({a} 60 60)"/>' for a in range(0, 360, 45)),
    "skin": f'<rect x="16" y="44" width="88" height="16" rx="4" fill="{SKIN}" stroke="{NAVY}" stroke-width="3"/><rect x="16" y="60" width="88" height="34" rx="4" fill="#f0a9a0" stroke="{NAVY}" stroke-width="3"/><path d="M48 44h24v15H48Z" fill="#fff" stroke="{RED}" stroke-width="3" stroke-dasharray="4 3"/>' + _cells(ORANGE, (44, 78, 6), (60, 72, 6), (76, 78, 6)),
    "vessel": f'<path d="M14 40q46 22 92 0M14 74q46 22 92 0" fill="none" stroke="{RED}" stroke-width="8" stroke-linecap="round"/><path d="M50 50q-6-24 10-34M72 84q4 14 20 18" fill="none" stroke="{ORANGE}" stroke-width="6" stroke-linecap="round" stroke-dasharray="9 6"/>',
    "leg": f'<path d="M46 12h30v56q0 8 8 12l16 8q8 4 6 14H42Z" fill="{SKIN}" stroke="{NAVY}" stroke-width="3" stroke-linejoin="round"/><circle cx="72" cy="88" r="8" fill="{RED}"/>',
    "dna": f'<path d="M42 12c0 32 36 32 36 64 0 12-6 22-6 32M78 12c0 32-36 32-36 64 0 12 6 22 6 32" fill="none" stroke="{BLUE}" stroke-width="6" stroke-linecap="round"/><path d="M46 26h28M50 38h20M50 56h20M45 72h30M47 88h26" stroke="{ORANGE}" stroke-width="5" stroke-linecap="round"/>',
    "person": _person(60),
    "people": _person(36, .8, BLUE) + _person(84, .8, BLUE) + _person(60),
    "crowd": "".join(_person(x, .62, BLUE, 38) for x in (24, 60, 96)) + "".join(_person(x, .7, NAVY, 74) for x in (18, 46, 74, 102)),
    "paper": f'<path d="M32 14h40l18 18v74H32Z" fill="#fff" stroke="{NAVY}" stroke-width="3" stroke-linejoin="round"/><path d="M42 44h36M42 58h36M42 72h22" stroke="{LINE}" stroke-width="4" stroke-linecap="round"/><circle cx="80" cy="88" r="15" fill="{ORANGE}"/><path d="m73 88 5 6 10-11" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>',
    "bottle": f'<rect x="38" y="16" width="44" height="16" rx="3" fill="{ORANGE}"/><path d="M42 32h36v8q10 4 10 14v42q0 8-8 8H40q-8 0-8-8V54q0-10 10-14Z" fill="#fff" stroke="{NAVY}" stroke-width="3"/><rect x="32" y="60" width="56" height="26" fill="{BLUE}"/><path d="M60 64v18M51 73h18" stroke="#fff" stroke-width="5" stroke-linecap="round"/>',
}

# 新しい薬が売られるまで（申請・承認の予定のページの図）
ROAD = (("dna", "研究", "薬の候補を見つけ、動物などで調べる"), ("person", "第1相", "少ない人数で、安全かと量を調べる"),
        ("people", "第2相", "対象の患者で、効きそうかを調べる"), ("crowd", "第3相", "大人数で、本当に効くかを確かめる"),
        ("paper", "申請・審査", "国が、売ってよいかを調べる"), ("bottle", "承認・発売", "値段が決まり、病院で使われる"))

STAGES = ("研究", "第1相", "第2相", "第3相", "申請", "承認", "発売")


def icon(name: str, size: int = 96) -> str:
    return f'<svg viewBox="0 0 120 120" width="{size}" height="{size}" aria-hidden="true" focusable="false">{ICONS[name]}</svg>'


def flow(art: list[list[str]]) -> str:
    """薬の働き方の3コマの図。"""
    return '<ol class="art-flow">' + "".join(
        f'<li><span class="art-pic">{icon(n)}</span><span class="art-cap"><b>{k}</b>{escape(t)}</span></li>' for k, (n, t) in enumerate(art, 1)) + "</ol>"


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
