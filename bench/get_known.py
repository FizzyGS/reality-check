"""Collects copies of famous, fact-checked AI fakes from Google Images, to build and to test the known-fake check.

Usage: python bench/get_known.py <0|1|2> <free port>      three parts that can run side by side
"""
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

import get_real_sites as G

FAKES = ["pope francis white puffer jacket ai image", "pentagon explosion fake ai image may 2023", "trump arrest ai midjourney image police",
         "hurricane helene girl puppy boat ai fake", "hollywood sign on fire ai fake image", "burj khalifa on fire ai fake image fact check",
         "all eyes on rafah ai image", "katy perry met gala ai fake dress", "shrimp jesus facebook ai", "eiffel tower on fire ai fake",
         "prince william harry hug coronation ai fake", "captured us soldiers iran ai fake image", "macron protest garbage ai fake image",
         "michael jackson drone show burj khalifa ai fake", "nepal flood before after ai fake image", "people climbing burj khalifa ai image"]

if __name__ == "__main__":
    part, port = int(sys.argv[1]), int(sys.argv[2])
    G.PAGES = [("google images", FAKES.index(q), "https://www.google.com/search?udm=2&q=" + quote(q)) for q in FAKES[part::3]]
    G.ROOT = Path(tempfile.mkdtemp(prefix="rc-known-"))
    (G.ROOT / "data/tests").mkdir(parents=True)
    G.main(Path(tempfile.mkdtemp(prefix="rc-live-")), "google images", port)
    out = next((G.ROOT / "data/tests").glob("*.pkl"))
    (Path(__file__).resolve().parent / f"data/tests/known_{part}.pkl").write_bytes(out.read_bytes())
