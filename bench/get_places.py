"""Real, old photos of the very places and people in the famous fakes: the known-fake check must stay silent on them.

Usage: python bench/get_places.py <0|1|2> <free port>
"""
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

import get_real_sites as G

REAL = ["pentagon building", "hollywood sign", "hollywood sign night", "eiffel tower night", "eiffel tower fireworks", "burj khalifa night", "burj khalifa crowd",
        "pope francis white coat", "donald trump police officers", "katy perry met gala 2018", "girl life jacket boat flood", "smoke explosion building", "refugee camp aerial tents", "michael jackson statue"]

if __name__ == "__main__":
    part, port = int(sys.argv[1]), int(sys.argv[2])
    G.PAGES = [("google images", REAL.index(q), "https://www.google.com/search?q=" + quote(q) + G.OLD) for q in REAL[part::3]]
    G.ROOT = Path(tempfile.mkdtemp(prefix="rc-places-"))
    (G.ROOT / "data/tests").mkdir(parents=True)
    G.main(Path(tempfile.mkdtemp(prefix="rc-live-")), "google images", port)
    out = next((G.ROOT / "data/tests").glob("*.pkl"))
    (Path(__file__).resolve().parent / f"data/tests/places_{part}.pkl").write_bytes(out.read_bytes())
