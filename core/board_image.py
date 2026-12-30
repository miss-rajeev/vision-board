"""Render the vision board as a real A4 PNG — an OVERLAPPING collage.

Not a tidy grid: photos are scaled larger than their slot, tilted a few
degrees, given a little white frame + soft shadow, and layered so they overlap
their neighbours (the scrapbook / Pinterest moodboard look). Empty cells are
filled by repeating photos, so the sheet is ALWAYS full no matter how many
photos there are. The "{year} vision board" title is painted last, in bold
pink, on top of everything.
"""
from __future__ import annotations

import io
import random

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .compose import AFFIRMATIONS, _text_on
from .spec import VisionSpec

# A4 portrait at ~150 DPI
W, H = 1240, 1754
FRAME = 7           # white border around each photo (scrapbook look)
OVERLAP = 1.34      # tiles are this much bigger than their cell -> they overlap
JITTER = 0.07       # random positional wiggle, as a fraction of cell size
MAX_TILT = 7        # degrees

_FONT_CANDIDATES = {
    # chic elegant serif (display weight) for the big year
    "serif_display": ["C:/Windows/Fonts/constanb.ttf", "constanb.ttf",
                      "C:/Windows/Fonts/palab.ttf", "palab.ttf",
                      "C:/Windows/Fonts/cambriab.ttf", "cambriab.ttf",
                      "C:/Windows/Fonts/georgiab.ttf", "georgiab.ttf",
                      "DejaVuSerif-Bold.ttf"],
    # soft serif italic for the 'vision board' line
    "serif_italic": ["C:/Windows/Fonts/constani.ttf", "constani.ttf",
                     "C:/Windows/Fonts/palai.ttf", "palai.ttf",
                     "C:/Windows/Fonts/cambriai.ttf", "cambriai.ttf",
                     "C:/Windows/Fonts/georgiai.ttf", "georgiai.ttf",
                     "DejaVuSerif-Italic.ttf"],
    "sans_bold":  ["arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf"],
    # clean bold serif for the "2027" (the original look)
    "serif_clean": ["C:/Windows/Fonts/georgiab.ttf", "georgiab.ttf",
                    "C:/Windows/Fonts/timesbd.ttf", "timesbd.ttf",
                    "DejaVuSerif-Bold.ttf"],
    # script/cursive for the "vision board" line
    "script": ["C:/Windows/Fonts/segoesc.ttf", "segoesc.ttf",
               "C:/Windows/Fonts/gabriola.ttf", "gabriola.ttf",
               "C:/Windows/Fonts/comici.ttf"],
}
PINK = (233, 30, 120)
GOLD = (201, 162, 39)   # title gold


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
        r = requests.get(url, timeout=15, headers={"User-Agent": "VisionBoardStudio/1.0"})
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception:
        return None


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    w, h = max(1, w), max(1, h)
    sr, dr = img.width / img.height, w / h
    if sr > dr:
        nw, nh = int(h * sr), h
    else:
        nw, nh = w, int(w / sr)
    img = img.resize((nw, nh), Image.LANCZOS)
    l, t = (nw - w) // 2, (nh - h) // 2
    return img.crop((l, t, l + w, t + h))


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


def _photo_tile(img: Image.Image, w: int, h: int) -> Image.Image:
    """A photo with a small white frame, as an RGBA tile."""
    inner = _cover(img, w - 2 * FRAME, h - 2 * FRAME)
    framed = ImageOps.expand(inner, border=FRAME, fill="white")
    return framed.convert("RGBA")


def _aff_tile(text: str, w: int, h: int, bg: str) -> Image.Image:
    """A pastel affirmation card as an RGBA tile."""
    card = Image.new("RGBA", (w, h), bg)
    d = ImageDraw.Draw(card)
    d.rectangle([0, 0, w - 1, h - 1], outline="white", width=FRAME)
    f = _font("sans_bold", max(22, h // 7))
    lines = _wrap(d, text, f, w - 30)
    lh = f.getbbox("Ay")[3] - f.getbbox("Ay")[1] + 8
    ty = (h - lh * len(lines)) // 2
    col = _text_on(bg)
    for ln in lines:
        lw = d.textlength(ln, font=f)
        d.text(((w - lw) // 2, ty), ln, font=f, fill=col)
        ty += lh
    return card


def _paste_tilted(canvas: Image.Image, tile: Image.Image, cx: int, cy: int, angle: float):
    """Drop a soft shadow, then paste the tile rotated about its center."""
    # shadow
    shadow = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle([0, 0, tile.size[0], tile.size[1]], fill=(0, 0, 0, 90))
    shadow = shadow.rotate(angle, expand=True, resample=Image.BICUBIC)
    shadow = shadow.filter(ImageFilter.GaussianBlur(7))
    sx, sy = cx - shadow.width // 2 + 8, cy - shadow.height // 2 + 10
    canvas.alpha_composite(shadow, (sx, sy))
    # tile
    rot = tile.rotate(angle, expand=True, resample=Image.BICUBIC)
    px, py = cx - rot.width // 2, cy - rot.height // 2
    canvas.alpha_composite(rot, (px, py))


def gather_photos(photo_urls: list[str], uploaded: list[Image.Image],
                  n_photos: int) -> list[Image.Image]:
    """Download the fetched photos + keep the user's uploads (uploads first).
    Pulled out of rendering so the app can fetch ONCE and then reshuffle the
    layout without re-downloading anything."""
    photos: list[Image.Image] = list(uploaded)[:n_photos]
    for url in photo_urls:
        if len(photos) >= n_photos:
            break
        im = _fetch(url)
        if im:
            photos.append(im)
    return photos


def render_board_png(
    spec: VisionSpec,
    photos: list[Image.Image],
    year: int,
    seed: int = 0,
) -> bytes:
    """Render the collage from already-loaded photos. `seed` changes the
    arrangement (which photos land on top + their positions/tilt) so the app
    can offer a 'reshuffle' button."""
    palette = spec.palette or ["#f7d6e0", "#f2e9d0", "#d0e8f2", "#e3d0f2"]
    bg_hex = max(palette, key=lambda c: sum(int(c.lstrip('#')[i:i+2], 16) for i in (0, 2, 4)))
    canvas = Image.new("RGBA", (W, H), bg_hex)

    photos = list(photos)
    if not photos:
        photos = [Image.new("RGB", (400, 500), c) for c in palette]  # never fully empty

    base = sum(ord(c) for c in spec.title)
    rnd = random.Random(base + seed * 7919)
    rnd.shuffle(photos)   # reshuffle -> different photos end up on top / repositioned

    n_photos = len(photos)
    n_aff = max(1, min(4, n_photos // 4))
    affs = [AFFIRMATIONS[(base + i * 5) % len(AFFIRMATIONS)] for i in range(n_aff)]

    # build the item list ONCE — every photo/card is unique, never repeated
    items: list[tuple[str, object]] = []
    pi = ai = 0
    while pi < len(photos) or ai < len(affs):
        for _ in range(3):
            if pi < len(photos):
                items.append(("photo", photos[pi])); pi += 1
        if ai < len(affs):
            items.append(("aff", affs[ai])); ai += 1

    total = len(items)
    base_cols = 2 if total <= 4 else (3 if total <= 9 else 4)
    rows_total = max(1, -(-total // base_cols))  # ceil

    # Spread the items EVENLY across the rows (e.g. 7 -> 3,2,2) so there's never
    # a lonely stretched tile and the sheet fills edge to edge — every image
    # placed exactly once (no duplicates), tiles overlap to hide any seams.
    per_base, extra = divmod(total, rows_total)
    row_counts = [per_base + (1 if r < extra else 0) for r in range(rows_total)]
    cell_h = H / rows_total

    idx = 0
    for row, row_count in enumerate(row_counts):
        cell_w = W / row_count
        for c in range(row_count):
            kind, payload = items[idx]
            cx = int((c + 0.5) * cell_w + rnd.uniform(-JITTER, JITTER) * cell_w)
            cy = int((row + 0.5) * cell_h + rnd.uniform(-JITTER, JITTER) * cell_h)
            angle = rnd.uniform(-MAX_TILT, MAX_TILT)
            tw, th = int(cell_w * OVERLAP), int(cell_h * OVERLAP)
            if kind == "photo":
                tile = _photo_tile(payload, tw, th)
            else:
                tile = _aff_tile(payload, int(cell_w * 0.92), int(cell_h * 0.6),
                                 palette[idx % len(palette)])
            _paste_tilted(canvas, tile, cx, cy, angle)
            idx += 1

    _draw_title(canvas, year)

    out = io.BytesIO()
    canvas.convert("RGB").save(out, format="PNG")
    return out.getvalue()


def _draw_spaced(draw, text, font, cx, y, tracking, fill):
    """Draw letter-spaced text centered at cx, with a white halo for contrast."""
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        for dx in (-3, 0, 3):
            for dy in (-3, 0, 3):
                draw.text((x + dx, y + dy), ch, font=font, fill=(255, 255, 255, 235))
        draw.text((x, y), ch, font=font, fill=fill)
        x += w + tracking


def _draw_title(canvas: Image.Image, year: int):
    """GOLD title: solid bold-serif '2027', and a SEE-THROUGH script
    'vision board' (translucent, so the photos underneath show through)."""
    draw = ImageDraw.Draw(canvas)
    fy = _font("serif_clean", 172)
    fs = _font("script", 100)
    yr, sub = str(year), "vision board"
    cx, cy = W // 2, int(H * 0.40)

    # "2027" — solid gold with a dark halo for contrast
    yw = draw.textlength(yr, font=fy)
    yx, yy = cx - yw // 2, cy - 130
    for dx in (-3, 0, 3):
        for dy in (-3, 0, 3):
            draw.text((yx + dx, yy + dy), yr, font=fy, fill=(0, 0, 0, 170))
    draw.text((yx, yy), yr, font=fy, fill=GOLD)

    # "vision board" — drawn on a translucent layer so the collage shows through
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    sw = od.textlength(sub, font=fs)
    sx, sy = cx - sw // 2, cy + 70
    od.text((sx, sy), sub, font=fs,
            fill=(GOLD[0], GOLD[1], GOLD[2], 120),      # ~47% opacity gold
            stroke_width=2, stroke_fill=(90, 70, 10, 130))  # faint edge to keep it legible
    canvas.alpha_composite(overlay)
