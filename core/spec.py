"""Intake - turn a free-text wish into a structured VisionSpec.

The VisionSpec is the *contract* the rest of the pipeline consumes (same idea
as the spec files in your diagnose/debug/verify pipeline): one clear object
describing the board to build, so curation and layout never have to re-parse
the user's sentence.

This file ships a HEURISTIC intake (no LLM, zero cost, always works) so the
app runs out of the box and is safe to host publicly. There's a clean seam
(`build_spec`) where an LLM-powered 'intake agent' can slot in later for
smarter parsing - that's the agentic upgrade, and in the chat/MCP version the
LLM (Claude) does this step natively.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# vibe word -> a 5-color palette (hex) + the nearest Pexels color name for biasing search
VIBE_PALETTES: dict[str, tuple[list[str], str]] = {
    "warm":      (["#e8c9a0", "#d99058", "#b5651d", "#7a3b1d", "#f3e6d4"], "orange"),
    "cozy":      (["#d9b38c", "#a6714e", "#6f4518", "#e7d3bb", "#8a5a3b"], "brown"),
    "minimalist":(["#f5f5f3", "#e0ddd7", "#c2beb6", "#8f8b82", "#2b2a27"], "white"),
    "earthy":    (["#9c8469", "#6b7a4f", "#4f5d3a", "#c7b299", "#3b3224"], "green"),
    "pastel":    (["#f7d6e0", "#f2e9d0", "#d0e8f2", "#e3d0f2", "#d0f2e2"], "pink"),
    "moody":     (["#2b2d42", "#4a4e69", "#6b6d7c", "#9a8c98", "#1a1b26"], "black"),
    "vibrant":   (["#ff5d8f", "#ffb02e", "#2ec4b6", "#3a86ff", "#8338ec"], "pink"),
    "coastal":   (["#a9d6e5", "#61a5c2", "#2c7da0", "#e9edc9", "#f6f7eb"], "blue"),
    "luxe":      (["#111111", "#c9a227", "#e5d5a3", "#3a3a3a", "#f5f0e1"], "black"),
    "fresh":     (["#d8f3dc", "#95d5b2", "#52b788", "#2d6a4f", "#f1faee"], "green"),
}
DEFAULT_PALETTE = (["#e8e3da", "#c8bda9", "#a08d76", "#5f5341", "#2b2620"], None)

# map a category keyword -> a default visual search anchor
CATEGORY_HINTS = {
    "workspace": ["desk", "home office", "workspace"],
    "travel": ["travel", "landscape", "destination"],
    "wellness": ["wellness", "calm", "yoga", "self care"],
    "home": ["home interior", "cozy home", "living room"],
    "style": ["fashion", "outfit", "style"],
    "food": ["food", "healthy meal", "cafe"],
    "fitness": ["fitness", "running", "gym"],
    "nature": ["nature", "forest", "mountains"],
}

STOPWORDS = {
    "i", "me", "my", "a", "an", "the", "to", "and", "of", "for", "in", "on",
    "with", "want", "wish", "vision", "board", "year", "this", "that", "some",
    "more", "be", "being", "feel", "feeling", "like", "would", "goals", "goal",
    # vague/abstract words that make bad image searches
    "tones", "tone", "colors", "color", "colours", "palette", "things", "stuff",
    "look", "vibe", "vibes", "aesthetic", "aesthetics", "style", "lots", "bit",
}


@dataclass
class Category:
    name: str
    query: str          # what we'll actually search Pexels for
    color: str | None   # Pexels color bias for cohesion
    count: int = 6


@dataclass
class VisionSpec:
    title: str
    vibe_words: list[str]
    palette: list[str]
    categories: list[Category] = field(default_factory=list)


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z\-]+", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) > 2]


# known multi-word phrases worth keeping intact as a single, specific concept
PHRASES = [
    "home office", "morning routine", "self care", "reading nook", "coffee shop",
    "city skyline", "dream home", "work desk", "study desk", "cozy bedroom",
]


def build_spec(
    text: str,
    categories: list[str] | None = None,
    per_category: int = 6,
) -> VisionSpec:
    """Intake that actually uses the user's OWN words as the board's categories,
    then styles each search to be 'vision-boardy' (aesthetic / moodboard-leaning)
    rather than generic stock. `categories` (optional) overrides from the UI."""
    low = text.lower()

    # 1) vibe + palette
    vibes = [v for v in VIBE_PALETTES if v in low]
    if vibes:
        palette: list[str] = []
        for v in vibes:
            palette += VIBE_PALETTES[v][0]
        palette = list(dict.fromkeys(palette))[:6]
        bias_color = VIBE_PALETTES[vibes[0]][1]
    else:
        palette, bias_color = DEFAULT_PALETTE[0], DEFAULT_PALETTE[1]
    primary_vibe = vibes[0] if vibes else ""

    # 2) the board's concepts = the user's actual ideas
    if categories:
        concepts = [c.strip().lower() for c in categories if c.strip()]
    elif "," in text:
        # comma-separated = the user listed whole ideas; keep each one intact
        # ("long layered hair" stays one concept, not "long" + "hair").
        concepts = []
        for seg in low.split(","):
            words = [w for w in _tokens(seg) if w not in VIBE_PALETTES]
            if words:
                concepts.append(" ".join(words))
    else:
        concepts = []
        remaining = low
        for ph in PHRASES:                      # keep meaningful phrases whole
            if ph in remaining:
                concepts.append(ph)
                remaining = remaining.replace(ph, " ")
        for t in _tokens(remaining):            # then standalone keywords
            if t not in VIBE_PALETTES and t not in concepts:
                concepts.append(t)

    if not concepts:
        concepts = ["calm wellness", "cozy home", "travel", "style"]

    # cap so the board stays tight, keep the user's ordering (their priorities first)
    concepts = concepts[:8]

    # 3) style each query so results look curated, not stock-photo generic
    cats: list[Category] = []
    for concept in concepts:
        bits = [concept]
        if primary_vibe:
            bits.append(primary_vibe)
        bits.append("aesthetic")            # the single biggest 'vision-boardy' nudge
        query = " ".join(bits)
        cats.append(Category(name=concept.title(), query=query, color=bias_color, count=per_category))

    return VisionSpec(title=_make_title(text), vibe_words=vibes, palette=palette, categories=cats)


def _make_title(text: str) -> str:
    snippet = " ".join(_tokens(text)[:4]).title()
    return snippet or "My Vision Board"
