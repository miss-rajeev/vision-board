"""Render the vision board as a real A4 PNG image (Pillow).

Why an image instead of HTML: a vision board is a *poster* — one fixed page,
not a scrolling web layout. Rendering to a PNG gives us exactly that: a fixed
A4 portrait, everything fits on one page (no scroll), and it's directly
downloadable. It also lets us mix the user's OWN uploaded photos in with the
fetched ones, pixel for pixel.

Layout: a grid that fills the A4 sheet exactly with `n_photos` photos plus a
few pastel affirmation cards, and the "{year} / vision board" title overlaid
in the center — the classic moodboard look.
"""
from __future__ import annotations

import io
import os

import requests
from PIL import Image, ImageDraw, ImageFont

from .compose import AFFIRMATIONS, _text_on
from .spec import VisionSpec

# A4 portrait at ~150 DPI — good quality, sensible file size.
W, H = 1240, 1754
MARGIN, GAP, RADIUS = 28, 10, 18

# Candidate font files per platform (Windows local now; we'll bundle one for
# Linux hosting later). Falls back to Pillow's default if none are found.
_FONT_CANDIDATES = {
    "serif_bold": ["georgiab.ttf", "C:/Windows/Fonts/georgiab.ttf", "arialbd.ttf",
                   "DejaVuSerif-Bold.ttf"],
    "script":     ["segoesc.ttf", "C:/Windows/Fonts/segoesc.ttf", "comici.ttf",
                   "C:/Windows/Fonts/comici.ttf"],
    "sans_bold":  ["arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf"],
}


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for path in _FONT_CANDIDATES.get(kind, []):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.truetype("arial.ttf", size)
    except Exception:
        return ImageFont.load_default()


def _fetch(url: str) -> Image.Image | None:
    try:
        r = requests.get(url, timeout=15,
                         headers={"User-Agent": "VisionBoardStudio/1.0"})
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception:
        return None


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    """Resize+center-crop so the image fills a w×h cell with no distortion."""
    w, h = max(1, w), max(1, h)
    src_ratio, dst_ratio = img.width / img.height, w / h
    if src_ratio > dst_ratio:          # too wide -> scale by height, crop sides
        nh = h
        nw = int(h * src_ratio)
    else:                               # too tall -> scale by width, crop top/bottom
        nw = w
        nh = int(w / src_ratio)
    img = img.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


def _rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.width, img.height], radius, fill=255)
    out = Image.new("RGBA", img.size)
    out.paste(img, (0, 0), mask)
    return out


def _wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def render_board_png(
    spec: VisionSpec,
    photo_urls: list[str],
    uploaded: list[Image.Image],
    n_photos: int,
    year: int,
) -> bytes:
    palette = spec.palette or ["#f7d6e0", "#f2e9d0", "#d0e8f2", "#e3d0f2"]
    bg = Image.new("RGB", (W, H), "#efe9e2")
    draw = ImageDraw.Draw(bg)

    # --- assemble the photo images: user uploads first, then fetched ---
    photos: list[Image.Image] = list(uploaded)[:n_photos]
    for url in photo_urls:
        if len(photos) >= n_photos:
            break
        im = _fetch(url)
        if im:
            photos.append(im)

    # a few affirmation cards sprinkled among the photos
    n_aff = max(1, min(4, n_photos // 5))
    seed = sum(ord(c) for c in spec.title)
    affs = [AFFIRMATIONS[(seed + i * 5) % len(AFFIRMATIONS)] for i in range(n_aff)]

    total = len(photos) + len(affs)
    if total == 0:
        total = 1
    cols = 3 if total <= 9 else 4
    rows = -(-total // cols)  # ceil
    cell_w = (W - 2 * MARGIN - (cols - 1) * GAP) // cols
    cell_h = (H - 2 * MARGIN - (rows - 1) * GAP) // rows

    # interleave: every ~4th tile is an affirmation card (until we run out)
    tiles: list[tuple[str, object]] = []
    pi = ai = 0
    while pi < len(photos) or ai < len(affs):
        for _ in range(4):
            if pi < len(photos):
                tiles.append(("photo", photos[pi])); pi += 1
        if ai < len(affs):
            tiles.append(("aff", affs[ai])); ai += 1

    # --- place tiles into the grid ---
    for idx, (kind, payload) in enumerate(tiles[:cols * rows]):
        r, c = divmod(idx, cols)
        x = MARGIN + c * (cell_w + GAP)
        y = MARGIN + r * (cell_h + GAP)
        if kind == "photo":
            tile = _rounded(_cover(payload, cell_w, cell_h), RADIUS)
            bg.paste(tile, (x, y), tile)
        else:
            color = palette[idx % len(palette)]
            draw.rounded_rectangle([x, y, x + cell_w, y + cell_h], RADIUS, fill=color)
            fcard = _font("sans_bold", 30)
            lines = _wrap(draw, payload, fcard, cell_w - 36)
            th = sum(fcard.getbbox(ln)[3] - fcard.getbbox(ln)[1] + 8 for ln in lines)
            ty = y + (cell_h - th) // 2
            tcol = _text_on(color)
            for ln in lines:
                lw = draw.textlength(ln, font=fcard)
                draw.text((x + (cell_w - lw) // 2, ty), ln, font=fcard, fill=tcol)
                ty += (fcard.getbbox(ln)[3] - fcard.getbbox(ln)[1]) + 8

    # --- title overlaid in the center ---
    _draw_title(bg, draw, year)
    out = io.BytesIO()
    bg.save(out, format="PNG")
    return out.getvalue()


def _draw_title(bg, draw, year: int):
    fy = _font("serif_bold", 150)
    fs = _font("script", 78)
    yr_txt, sub_txt = str(year), "vision board"
    yw = draw.textlength(yr_txt, font=fy)
    sw = draw.textlength(sub_txt, font=fs)
    cx, cy = W // 2, int(H * 0.40)

    def _shadowed(text, font, x, y):
        for dx, dy in ((3, 3), (-2, 2), (2, -2)):
            draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0, 160))
        draw.text((x, y), text, font=font, fill="white")

    _shadowed(yr_txt, fy, cx - yw // 2, cy - 110)
    _shadowed(sub_txt, fs, cx - sw // 2, cy + 55)
