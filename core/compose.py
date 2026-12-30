"""Compose - lay the curated photos out as a REAL vision board.

Not boring category rows: a dense, edge-to-edge photo mosaic with a big title
overlaid in the middle and pastel affirmation cards woven between the photos -
the Pinterest / "2026 vision board" look.

Pure presentation: given the spec (title + palette) and the curated photos,
return a self-contained HTML string. Attribution (required by Unsplash) is kept
as a subtle on-hover credit plus a footer line, so the board looks clean but
photographers are still credited.
"""
from __future__ import annotations

import html
from datetime import datetime

from .curate import CuratedCategory
from .spec import VisionSpec

# A pool of affirmations; we pick a few per board (stable per title).
AFFIRMATIONS = [
    "I am healthy.",
    "Blessed, thankful & focused.",
    "Be the energy you want to attract.",
    "I am becoming her.",
    "Good things are coming.",
    "Calm mind, full heart.",
    "I am worthy of my dreams.",
    "Rest is productive.",
    "Soft life, strong mind.",
    "I am at peace with my past, in love with my present, excited for my future.",
    "Trust the timing of your life.",
    "She believed she could, so she did.",
]


def _esc(s: str) -> str:
    return html.escape(s or "")


def _text_on(hex_color: str) -> str:
    """Pick black or white text for readability on a given bg color."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return "#1c1c1c"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
    return "#1c1c1c" if luminance > 0.6 else "#ffffff"


def _interleave(curated: list[CuratedCategory]):
    """Round-robin across categories so the board mixes topics (not big blocks
    of one category) - that's what makes it feel like a collage."""
    pools = [list(c.photos) for c in curated]
    out = []
    while any(pools):
        for p in pools:
            if p:
                out.append(p.pop(0))
    return out


def build_board_html(spec: VisionSpec, curated: list[CuratedCategory]) -> str:
    photos = _interleave(curated)

    # pick affirmations deterministically from the title so a board is stable
    seed = sum(ord(c) for c in spec.title)
    picks = [AFFIRMATIONS[(seed + i * 5) % len(AFFIRMATIONS)] for i in range(5)]
    card_colors = spec.palette or ["#f7d6e0", "#f2e9d0", "#d0e8f2"]

    # build tiles: photos, with an affirmation card slipped in every few tiles
    tiles = []
    aff_i = 0
    for idx, p in enumerate(photos):
        tiles.append(
            f"<figure class='t'>"
            f"<img src='{_esc(p.src)}' alt='{_esc(p.alt)}' loading='lazy'>"
            f"<figcaption><a href='{_esc(p.url)}' target='_blank' rel='noopener'>"
            f"{_esc(p.photographer)}</a></figcaption></figure>"
        )
        if idx % 4 == 3 and aff_i < len(picks):
            bg = card_colors[aff_i % len(card_colors)]
            tiles.append(
                f"<div class='t aff' style='background:{bg};color:{_text_on(bg)}'>"
                f"<span>{_esc(picks[aff_i])}</span></div>"
            )
            aff_i += 1

    year = datetime.now().year + (1 if datetime.now().month == 12 else 0)

    return f"""
<div class="vb">
  <style>
    .vb {{ position:relative; font-family: ui-sans-serif,-apple-system,"Segoe UI",Roboto,sans-serif; }}
    .vb .mosaic {{ column-count:4; column-gap:6px; }}
    @media (max-width:900px){{ .vb .mosaic{{column-count:3;}} }}
    @media (max-width:600px){{ .vb .mosaic{{column-count:2;}} }}
    .vb .t {{ break-inside:avoid; margin:0 0 6px; border-radius:10px; overflow:hidden;
      position:relative; box-shadow:0 1px 6px rgba(0,0,0,.12); }}
    .vb .t img {{ width:100%; display:block; }}
    .vb .t figcaption {{ position:absolute; bottom:0; left:0; right:0; font-size:9px;
      padding:14px 6px 4px; color:#fff; opacity:0; transition:.2s;
      background:linear-gradient(transparent, rgba(0,0,0,.5)); }}
    .vb .t:hover figcaption {{ opacity:1; }}
    .vb .t figcaption a {{ color:#fff; text-decoration:none; }}
    .vb .aff {{ display:flex; align-items:center; justify-content:center; text-align:center;
      padding:22px 16px; font-weight:700; font-size:15px; line-height:1.35;
      min-height:90px; letter-spacing:.2px; }}
    .vb .title {{ position:absolute; top:30%; left:0; right:0; text-align:center;
      pointer-events:none; z-index:5; mix-blend-mode:normal; }}
    .vb .title .yr {{ font-family:Georgia,"Times New Roman",serif; font-size:84px;
      font-weight:700; color:#fff; letter-spacing:4px; line-height:1;
      text-shadow:0 2px 18px rgba(0,0,0,.45); }}
    .vb .title .sub {{ font-family:"Segoe Script","Bradley Hand",cursive; font-size:40px;
      color:#fff; text-shadow:0 2px 14px rgba(0,0,0,.5); margin-top:-6px; }}
    .vb .credit {{ text-align:center; color:#9aa; font-size:11px; margin-top:14px; }}
  </style>

  <div class="title">
    <div class="yr">{year}</div>
    <div class="sub">vision board</div>
  </div>

  <div class="mosaic">{''.join(tiles)}</div>

  <p class="credit">“{_esc(spec.title)}” &middot; photos via Unsplash / Openverse (hover to credit)</p>
</div>
"""
