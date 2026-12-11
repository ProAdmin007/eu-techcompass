#!/usr/bin/env python3
"""
EU Tech Compass — social media images (Open Graph, 1200 x 630) for every page in every language.

Writes assets/img/og/<lang>/<page>.png from the titles and summaries in i18n/seo.json, plus the site-wide
assets/img/og-image.png. tools/build.py points og:image at the page image when it exists.
Run after adding a page or changing a title:  python tools/og_images.py
Needs Pillow and a TrueType font with Latin Extended (Polish) characters; Segoe UI on Windows,
DejaVu Sans / Noto Sans on Linux.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
W, H = 1200, 630
SKIP = {"search.html", "404.html"}
FONTS = {
    "bold": ["C:/Windows/Fonts/segoeuib.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"],
    "regular": ["C:/Windows/Fonts/segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"],
}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONTS[kind]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    sys.exit(f"No {kind} font found; edit FONTS in tools/og_images.py")


_BG: Image.Image | None = None


def background() -> Image.Image:
    global _BG
    if _BG is not None:
        return _BG.copy()
    img = Image.new("RGB", (W, H))
    top, bottom = (0, 51, 153), (11, 21, 48)
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        row = tuple(round(a + (b - a) * t) for a, b in zip(top, bottom))
        for x in range(W):
            px[x, y] = row
    d = ImageDraw.Draw(img)
    cx, cy, r = 1010, 315, 190
    d.ellipse((cx - 140, cy - 140, cx + 140, cy + 140), outline=(95, 125, 215), width=2)
    for i in range(12):
        a = math.radians(i * 30)
        x, y = cx + r * math.sin(a), cy - r * math.cos(a)
        d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(255, 204, 0))
    _BG = img
    return img.copy()


def wrap(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if draw.textlength(test, font=f) <= width or not line:
            line = test
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def draw_too_long(d: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont, width: int) -> bool:
    return d.textlength(text, font=f) > width


def render(title: str, summary: str, out: Path) -> None:
    img = background()
    d = ImageDraw.Draw(img)
    x, maxw = 80, 700
    d.text((x, 92), "EU TECH COMPASS", font=font("bold", 26), fill=(255, 204, 0))
    for size in (64, 58, 52, 46, 42):  # largest size that fits in three lines
        tf = font("bold", size)
        lines = wrap(d, title, tf, maxw)
        if len(lines) <= 3:
            break
    y = 150
    for ln in lines[:3]:
        d.text((x, y), ln, font=tf, fill=(255, 255, 255))
        y += int(size * 1.18)
    sf = font("regular", 30)
    y += 22
    room = 3 if len(lines) <= 2 else 2
    slines = wrap(d, summary, sf, maxw)
    if len(slines) > room:  # cut at a word and mark it, rather than stopping mid-sentence
        slines = slines[:room]
        while draw_too_long(d, slines[-1] + " …", sf, maxw):
            slines[-1] = slines[-1].rsplit(" ", 1)[0]
        slines[-1] = slines[-1].rstrip(",;:") + " …"
    for ln in slines:
        d.text((x, y), ln, font=sf, fill=(205, 216, 245))
        y += 42
    d.text((x, 540), "eu-techcompass.eu", font=font("bold", 26), fill=(255, 255, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(out, optimize=True)


def main() -> None:
    seo = json.loads((ROOT / "i18n/seo.json").read_text(encoding="utf-8"))
    count = 0
    for lang, pages in seo.items():
        if not isinstance(pages, dict):
            continue
        for file, entry in pages.items():
            if file in SKIP:
                continue
            page = ROOT / (file if lang == "en" else f"{lang}/{file}")
            if not page.exists():
                continue
            summary = entry.get("summary") or entry.get("description", "")
            render(entry["title"], summary, ROOT / f"assets/img/og/{lang}/{file.removesuffix('.html')}.png")
            count += 1
    render("Choose European Tech",
           "Independent guidance on European IT and cybersecurity alternatives, procurement and digital sovereignty.",
           ROOT / "assets/img/og-image.png")
    print(f"Wrote {count} page images and assets/img/og-image.png")


if __name__ == "__main__":
    main()
