"""Fresh pictures from public search pages on the day of the test, as people really meet them. Only for testing, never for training.

Usage: python bench/get_live.py youtube|google <free port>
Uses the page reader of get_real_sites.py: a throwaway browser without an account; a login or robot check is left alone.
AI: searches for things known to be AI-made. Real: things posted before 2020. The AI groups can hold some real pictures, so they are
looked at by eye before they count (data/tests/live_*.pkl keeps the search words with every picture).
"""
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

import get_real_sites as G

old = " before:2020-01-01"
YT = [("youtube", 0, q + old) for q in ("breaking news", "news report protest", "politician speech", "storm damage footage", "interview celebrity", "explosion caught on camera", "documentary", "podcast clip")]
YT += [("youtube", 1, q) for q in ("ai generated news anchor veo 3", "ai generated fake news video", "ai thumbnail tutorial midjourney", "ai movie trailer midjourney",
                                   "ai music video suno cover", "ai generated history documentary", "ai cat story shorts", "nano banana pro tutorial")]
GO = [("google images", 0, q) for q in ("press conference", "flood street rescue", "protest crowd", "earthquake damage", "president speech", "airport crowd")]
GO += [("google images", 1, q) for q in ("ai generated fake news photo", "pope puffer jacket ai", "pentagon explosion ai fake image", "ai generated hurricane fake photo", "midjourney fake arrest photo", "gpt image fake screenshot", "ai generated protest photo")]

if __name__ == "__main__":
    which, port = sys.argv[1], int(sys.argv[2])
    if which == "youtube":
        G.PAGES = [(s, y, G.YT + quote(q)) for s, y, q in YT]
    else:
        G.PAGES = [("google images", y, "https://www.google.com/search?q=" + quote(q) + (G.OLD if y == 0 else "&udm=2")) for _, y, q in GO]
    # keep the older collection as it is and write this one next to it
    keep = G.ROOT / f"data/tests/real_sites_{'youtube' if which == 'youtube' else 'google'}.pkl"
    before = keep.read_bytes() if keep.exists() else None
    try:
        G.main(Path(tempfile.mkdtemp(prefix="rc-live-")), "youtube" if which == "youtube" else "google images", port)
        (G.ROOT / f"data/tests/live_{which}.pkl").write_bytes(keep.read_bytes())
    finally:
        if before:
            keep.write_bytes(before)
