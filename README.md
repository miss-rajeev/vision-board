# ✨ Vision Board Studio

Describe your vision in plain words → get a **downloadable A4 vision board** —
a real moodboard poster with a photo mosaic, a big title, and pastel
affirmation cards, in your chosen color vibe.

Built as a small **spec-driven, agentic-style pipeline**: your words become a
structured *spec*, worker steps fetch + curate photos, and a composer paints
the final poster. Runs as a **Streamlit web app**.

## What it does

- **Type a vision** (or a comma-separated list of ideas) — e.g.
  `pilates body, money, paris, long layered hair, dancing, enjoying life, luxe`
- It builds a **spec**: a title, a color **palette** (from vibe words like
  *luxe / pastel / cozy / minimalist*), and a themed, "aesthetic"-styled image
  search per idea.
- It **curates photos** from an image provider, **mixes in your own uploads**,
  and renders a **fixed A4 PNG** you can **download** (not a scrolly web page —
  a real poster).
- Affirmation cards ("I am healthy", "Be the energy you want to attract", …)
  are woven between the photos, and the "{year} vision board" title is overlaid
  in the center.

## Image sources (swappable `provider` interface)

| Provider | Key needed? | Quality |
|----------|-------------|---------|
| **Unsplash** | free Access Key (instant signup) | ⭐ best, most "vision-boardy" |
| **Openverse** | none | ok, Creative-Commons, rate-limited |
| **Demo** | none | random placeholders (layout preview) |

Paste an Unsplash key in the app's sidebar for the prettiest results.

## Architecture (the "brain vs. shell" split)

```
core/                ← reusable brain (no UI)
  spec.py            ← intake: your words → a VisionSpec (concepts, palette, queries)
  provider.py        ← image providers (Unsplash / Openverse / Demo), one interface
  curate.py          ← fan-out search per concept + cohesion
  board_image.py     ← render the A4 PNG poster (Pillow)
  compose.py         ← affirmations pool + helpers
streamlit_app.py     ← the web UI (the thin shell)
```

Keeping the brain UI-agnostic means the same core could later power a chat / MCP
version.

## Run it locally

```bash
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m streamlit run streamlit_app.py
```

Then open http://localhost:8501 (or the port it prints), paste an Unsplash key
in the sidebar (optional), describe your vision, and download your board.

## Notes

- **Secrets stay out of git** — API keys go in the app's sidebar box or
  `.streamlit/secrets.toml` (git-ignored), never in the code.
- On a corporate network, `truststore` makes HTTPS use the OS certificate store
  so image requests don't fail SSL verification.
- Photo attribution (required by Unsplash) is kept on hover / in credits.

Prototype — a fun project to learn building a themed, agentic-style media
pipeline with a real downloadable output.
