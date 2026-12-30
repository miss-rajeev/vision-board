"""Vision Board Studio - the hosted web app (Streamlit).

This is the 'shell': all the actual work lives in core/. The app's job is just
to collect input, call the brain, and render the result. Keeping it this thin
is what lets the same core power a chat/MCP version later.

Run locally:   .venv\\Scripts\\python.exe -m streamlit run streamlit_app.py
Secrets:       put PEXELS_API_KEY in .streamlit/secrets.toml (git-ignored) locally,
               or in the Streamlit Cloud 'Secrets' box when hosting.
"""
from __future__ import annotations

import os
from datetime import datetime

import streamlit as st
from PIL import Image

from core.board_image import gather_photos, render_board_png
from core.curate import curate
from core.provider import DemoProvider, OpenverseProvider, PexelsProvider, UnsplashProvider
from core.spec import CATEGORY_HINTS, build_spec

st.set_page_config(page_title="Vision Board Studio", page_icon="✨", layout="wide")


def get_secret(name: str) -> str | None:
    # Read from Streamlit secrets (local .streamlit/secrets.toml OR Cloud), then env.
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.environ.get(name)


st.title("✨ Vision Board Studio")
st.caption("Describe your vision — a little crew curates a cohesive board for you.")

with st.sidebar:
    st.header("📷 Photo source")
    st.markdown(
        "For the prettiest, most *vision-boardy* photos, paste a free "
        "**Unsplash Access Key**:\n\n"
        "1. Go to [unsplash.com/developers](https://unsplash.com/developers)\n"
        "2. **New Application** → accept terms → copy the **Access Key**\n"
        "3. Paste it below (instant, no approval wait)\n\n"
        "No key? It falls back to **Openverse** (free, but less curated)."
    )
    unsplash_key_input = st.text_input(
        "Unsplash Access Key", type="password",
        help="Used only for this session; never written to disk.",
    )

unsplash_key = unsplash_key_input or get_secret("UNSPLASH_ACCESS_KEY")

with st.form("vision"):
    text = st.text_area(
        "Your vision",
        placeholder="e.g. a calm minimalist 2027 — cozy home office, warm neutrals, "
                    "plants, morning routines, and a trip to Japan",
        height=110,
    )
    col1, col2 = st.columns([3, 1])
    with col1:
        cats = st.multiselect(
            "Categories (optional — leave empty to let it infer from your words)",
            options=sorted(CATEGORY_HINTS.keys()),
        )
    with col2:
        n_photos = st.selectbox("How many photos on the board?", [6, 9, 12, 16, 20], index=2)

    uploads = st.file_uploader(
        "Add your own photos (optional) — these go on the board first",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
    )
    demo = st.checkbox(
        "Demo mode (random placeholder photos instead of themed ones)",
        value=False,
    )
    go = st.form_submit_button("✨ Create my A4 vision board", use_container_width=True)

if go:
    if not text.strip():
        st.error("Tell me your vision first 🙂")
    else:
        # your uploaded photos go on the board first; we fetch the rest
        uploaded_imgs = []
        for f in uploads or []:
            try:
                uploaded_imgs.append(Image.open(f).convert("RGB"))
            except Exception:
                st.warning(f"Couldn't read {f.name} — skipping it.")
        n_fetch = max(0, n_photos - len(uploaded_imgs))

        spec = build_spec(text, categories=cats or None, per_category=max(3, n_fetch))

        with st.spinner("Curating your board…"):
            if demo:
                provider = DemoProvider()
            elif unsplash_key:
                provider = UnsplashProvider(unsplash_key)
            else:
                provider = OpenverseProvider()
            curated = curate(spec, provider)
            # interleave across categories for variety, skip duplicate images,
            # then take just what we need
            pools = [list(c.photos) for c in curated]
            photo_urls: list[str] = []
            seen: set[str] = set()
            while any(pools) and len(photo_urls) < n_fetch:
                for pool in pools:
                    if pool and len(photo_urls) < n_fetch:
                        src = pool.pop(0).src
                        if src not in seen:
                            seen.add(src)
                            photo_urls.append(src)

        if demo:
            st.info("Using **random placeholder images** (demo mode).", icon="🎨")
        elif not unsplash_key:
            st.info(
                "Using **Openverse** (free, no key) — decent but not the pretty stuff. "
                "Paste a free **Unsplash key** in the sidebar ◀ for gorgeous, vision-boardy photos.",
                icon="✨",
            )

        if n_fetch > 0 and not photo_urls and not uploaded_imgs:
            st.error("No images came back — try different wording, or (if on Openverse) wait a minute for the rate limit.")
        else:
            year = datetime.now().year + (1 if datetime.now().month == 12 else 0)
            with st.spinner("Gathering your photos…"):
                photos = gather_photos(photo_urls, uploaded_imgs, n_photos)
            # Keep the loaded photos + spec in session so we can reshuffle the
            # layout later WITHOUT re-fetching, and so the board survives the
            # rerun that a button click triggers.
            st.session_state["board_photos"] = photos
            st.session_state["board_spec"] = spec
            st.session_state["board_year"] = year
            st.session_state["board_seed"] = 0
            with st.spinner("Painting your A4 board…"):
                st.session_state["board_png"] = render_board_png(spec, photos, year, seed=0)

# Render the board from session_state (persists across reruns / downloads)
if "board_png" in st.session_state:
    spec = st.session_state["board_spec"]
    year = st.session_state["board_year"]
    st.success("Your vision board is ready 🌟")
    st.image(st.session_state["board_png"], caption=f"{spec.title} — {year}", use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("🔀 Reshuffle layout", use_container_width=True,
                     help="Rearrange the same photos — different ones on top, new positions"):
            st.session_state["board_seed"] += 1
            st.session_state["board_png"] = render_board_png(
                spec, st.session_state["board_photos"], year,
                seed=st.session_state["board_seed"],
            )
            st.rerun()
    with c2:
        st.download_button(
            "⬇️ Download (A4 PNG)",
            data=st.session_state["board_png"],
            file_name=f"vision_board_{year}.png",
            mime="image/png",
            use_container_width=True,
        )
