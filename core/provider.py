"""Image provider - the only thing that talks to Pexels.

Why isolate this: the rest of the app shouldn't care *where* photos come from.
If we later add Unsplash, we add another provider with the same `search()`
shape and nothing else changes. That's the 'provider interface' / dependency-
inversion idea - the app depends on a shape, not on Pexels specifically.

Security: the API key is a SECRET. This module never hardcodes it - it takes
it as an argument (the app passes it from env / Streamlit secrets, both
git-ignored). Keys never live in code or in git.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import requests

PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"

# Pexels' `color` search param accepts these named colors. We map our palette
# to the nearest one to bias results toward the board's vibe (cheap cohesion).
PEXELS_COLORS = [
    "red", "orange", "yellow", "green", "turquoise", "blue",
    "violet", "pink", "brown", "black", "gray", "white",
]


@dataclass
class Photo:
    id: int
    url: str          # the Pexels page (for attribution link)
    src: str          # direct image URL to display
    photographer: str
    alt: str


class PexelsProvider:
    def __init__(self, api_key: str | None = None):
        # Fall back to env var so it works locally without passing anything.
        self.api_key = api_key or os.environ.get("PEXELS_API_KEY", "")
        if not self.api_key:
            raise RuntimeError(
                "No Pexels API key. Set PEXELS_API_KEY (env) or pass api_key. "
                "Get a free key at https://www.pexels.com/api/."
            )

    def search(
        self,
        query: str,
        per_page: int = 6,
        color: str | None = None,
        orientation: str | None = None,
    ) -> list[Photo]:
        """Return up to `per_page` photos for a query. `color` biases the vibe.
        Content safety: Pexels enforces its own safe library, and we never
        request anything NSFW - but we still treat returned alt-text as DATA,
        never as instructions (see note in curate.py)."""
        params: dict[str, str | int] = {"query": query, "per_page": per_page}
        if color in PEXELS_COLORS:
            params["color"] = color
        if orientation in ("landscape", "portrait", "square"):
            params["orientation"] = orientation

        resp = requests.get(
            PEXELS_SEARCH_URL,
            headers={"Authorization": self.api_key},
            params=params,
            timeout=15,
        )
        resp.raise_for_status()  # a bad key -> 401 here, surfaced loudly (no silent empty board)
        data = resp.json()
        return [
            Photo(
                id=p["id"],
                url=p.get("url", ""),
                src=p["src"]["large"],
                photographer=p.get("photographer", "Unknown"),
                alt=(p.get("alt") or query),
            )
            for p in data.get("photos", [])
        ]


UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"


class UnsplashProvider:
    """Unsplash - the beautiful, curated, 'vision-boardy' source. Needs a free
    Access Key (instant signup at unsplash.com/developers, no approval wait for
    the 50 req/hour demo tier). Same `search()` shape as the others.

    Security: key is passed in (from the app's secret box / Streamlit secrets),
    never hardcoded. Attribution: Unsplash requires crediting the photographer
    with a link back, which we include."""

    def __init__(self, access_key: str | None = None):
        self.access_key = access_key or os.environ.get("UNSPLASH_ACCESS_KEY", "")
        if not self.access_key:
            raise RuntimeError("No Unsplash access key provided.")

    def search(self, query: str, per_page: int = 6, color=None, orientation=None) -> list[Photo]:
        params: dict[str, str | int] = {"query": query, "per_page": per_page}
        if orientation in ("landscape", "portrait", "squarish"):
            params["orientation"] = orientation
        resp = requests.get(
            UNSPLASH_SEARCH_URL,
            headers={"Authorization": f"Client-ID {self.access_key}",
                     "Accept-Version": "v1"},
            params=params,
            timeout=15,
        )
        resp.raise_for_status()  # bad key -> 401 surfaced loudly, not a silent empty board
        results = resp.json().get("results", [])
        return [
            Photo(
                id=abs(hash(r["id"])) % 10_000_000,
                url=r.get("links", {}).get("html", ""),
                src=r.get("urls", {}).get("regular") or r.get("urls", {}).get("small", ""),
                photographer=(r.get("user", {}).get("name") or "Unknown"),
                alt=(r.get("alt_description") or query),
            )
            for r in results
        ]


OPENVERSE_SEARCH_URL = "https://api.openverse.org/v1/images/"


class OpenverseProvider:
    """Free, keyword-searchable, Creative-Commons photos with NO API key.
    Same `search()` shape as the others. This is the default provider so the
    app works out of the box for anyone - no signup, no secret to manage.

    Content safety: we pass `mature=false` so adult content is excluded.
    Attribution: CC images need crediting, so we keep creator + a link.
    """

    def __init__(self, *_args, **_kwargs):
        pass

    def search(self, query: str, per_page: int = 6, color=None, orientation=None) -> list[Photo]:
        params = {"q": query, "page_size": per_page, "mature": "false"}
        resp = requests.get(
            OPENVERSE_SEARCH_URL,
            params=params,
            headers={"User-Agent": "VisionBoardStudio/1.0 (personal project)"},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        out = []
        for r in data.get("results", []):
            # thumbnail is Openverse-hosted and reliable to display (avoids
            # some source sites that block hotlinking).
            src = r.get("thumbnail") or r.get("url")
            if not src:
                continue
            out.append(Photo(
                id=abs(hash(r.get("id", src))) % 10_000_000,
                url=r.get("foreign_landing_url", ""),
                src=src,
                photographer=r.get("creator") or "Unknown",
                alt=(r.get("title") or query),
            ))
        return out


class DemoProvider:
    """A no-key stand-in that returns free placeholder photos (Lorem Picsum).
    Same `search()` shape as PexelsProvider, so the rest of the app can't tell
    the difference - that's the payoff of the provider interface. Images are
    random (not themed), just to show the board layout before you get a key."""

    def __init__(self, *_args, **_kwargs):
        pass

    def search(self, query: str, per_page: int = 6, color=None, orientation=None) -> list[Photo]:
        import hashlib
        out = []
        for i in range(per_page):
            seed = hashlib.md5(f"{query}-{i}".encode()).hexdigest()[:10]
            out.append(Photo(
                id=int(seed, 16) % 1_000_000,
                url="https://picsum.photos",
                src=f"https://picsum.photos/seed/{seed}/420/520",
                photographer="Lorem Picsum (demo)",
                alt=query,
            ))
        return out
