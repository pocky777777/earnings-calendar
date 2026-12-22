"""XやLINEにリンクを貼ったときに出る画像（1200×630）を作る。

会社ごとのページは会社名と次回の決算日、今週の決算のページは今週発表する会社を入れて、docs/c/og/ に書き出す。
scraper/pages.py の build() から毎晩呼ばれる。中身が変わらない画像は書き直さない（リポジトリを太らせないため）。

LINE などは画像の真ん中だけを正方形に切り抜くことがあるので、文字は中央にそろえる。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

FONT = Path(__file__).resolve().parent / "fonts" / "NotoSansJP-Bold.subset.ttf"   # JIS第1・第2水準の漢字まで
DESIGN = "1"   # 見た目を変えたら上げる（全部の画像が作り直される）
W, H = 1200, 630
BG, SURFACE, LINE = "#f4f6f9", "#ffffff", "#dde3ec"
NAVY, ORANGE, INK, MUTED = "#12306e", "#e8711a", "#1a2230", "#5b6676"
# バッジの色（文字, 地, 枠）。docs/style.css のバッジと合わせる
BADGE = {"確定": ("#ffffff", "#1f4fd1", "#1f4fd1"), "予想": ("#3d4757", "#ffffff", "#8a94a3"),
         "時期のみ": ("#8a4b00", "#fde7c8", "#fde7c8")}


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


def fit(text: str, size: int, width: int) -> ImageFont.FreeTypeFont:
    """幅に収まるまで文字を小さくする。"""
    while size > 24 and font(size).getlength(text) > width:
        size -= 2
    return font(size)


def center(d: ImageDraw.ImageDraw, y: int, text: str, f: ImageFont.FreeTypeFont, fill: str) -> None:
    d.text((W / 2, y), text, font=f, fill=fill, anchor="mm")


def draw(spec: dict) -> Image.Image:
    """spec: top（上の小さい行）, title, label（枠の見出し）, badge, lines（枠の中。1行目を大きく）, brand"""
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 14), fill=NAVY)
    center(d, 66, spec["top"], fit(spec["top"], 32, 1040), MUTED)
    center(d, 158, spec["title"], fit(spec["title"], 100, 1080), NAVY)

    d.rounded_rectangle((100, 252, W - 100, 526), radius=20, fill=SURFACE, outline=LINE, width=2)
    lf, bf = font(34), font(28)
    lw = lf.getlength(spec["label"])
    bw = bf.getlength(spec["badge"]) + 36 if spec["badge"] else 0
    x = (W - lw - (bw + 20 if bw else 0)) / 2
    d.text((x, 304), spec["label"], font=lf, fill=ORANGE, anchor="lm")
    if bw:
        ink, bg, edge = BADGE[spec["badge"]]
        x += lw + 20
        d.rounded_rectangle((x, 280, x + bw, 328), radius=8, fill=bg, outline=edge, width=2)
        d.text((x + bw / 2, 304), spec["badge"], font=bf, fill=ink, anchor="mm")
    first, *rest = spec["lines"]
    center(d, 396 if rest else 420, first, fit(first, 84, 920), INK)
    if rest:
        center(d, 478, rest[0], fit(rest[0], 34, 920), MUTED)

    center(d, 578, spec["brand"], font(32), NAVY)
    return im


def write(path: Path, spec: dict) -> str:
    """画像を書き出し、中身を表す短い文字列を返す。URL の ?v= に付けると、X などが古い画像を使い続けない。"""
    key = hashlib.sha256((DESIGN + json.dumps(spec, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:10]
    if path.exists():
        with Image.open(path) as old:
            if old.info.get("spec") == key:
                return key
    meta = PngImagePlugin.PngInfo()
    meta.add_text("spec", key)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 色数を絞ると文字中心の画像は見た目を変えずに小さくなる
    draw(spec).quantize(128, dither=Image.Dither.NONE).save(path, pnginfo=meta, optimize=True)
    return key
