"""Curation - the fan-out + cohesion step.

For each category in the spec, search the provider (biased to the palette
color), collect candidates, de-dupe, and balance. This mirrors the 'worker
agents fan out, then a verify/cohesion gate' shape of a spec-driven agentic
system: here the gate is simple (dedupe + palette bias + count balancing),
and it's the natural place to later drop an LLM 'cohesion agent' that re-ranks
images for how well they match the vibe.

Security note: a Photo's `alt` text comes from the web (user-generated on
Pexels). We only ever DISPLAY it or treat it as plain data - we never feed it
back into an instruction/prompt without treating it as untrusted input. That's
the discipline that prevents prompt-injection via scraped/returned metadata.
"""
from __future__ import annotations

from dataclasses import dataclass

from .provider import PexelsProvider, Photo
from .spec import VisionSpec


@dataclass
class CuratedCategory:
    name: str
    photos: list[Photo]


def curate(spec: VisionSpec, provider: PexelsProvider) -> list[CuratedCategory]:
    seen: set[int] = set()
    out: list[CuratedCategory] = []
    for cat in spec.categories:
        try:
            # over-fetch a little so de-duping still leaves enough
            found = provider.search(cat.query, per_page=cat.count + 4, color=cat.color)
        except Exception as e:  # a failed category shouldn't kill the whole board
            found = []
            print(f"[curate] '{cat.query}' failed: {e}")
        picked: list[Photo] = []
        for p in found:
            if p.id in seen:
                continue
            seen.add(p.id)
            picked.append(p)
            if len(picked) >= cat.count:
                break
        out.append(CuratedCategory(name=cat.name, photos=picked))
    return out
