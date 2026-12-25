"""Writes engine/known.npz: the shape points of famous AI fakes that fact-checkers exposed. Crops were picked by eye from group_known.py.

Usage: python bench/make_known.py [folder to draw the crops in]
"""
import io
import pickle
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from group_known import rows
from known import points

# name shown to people, picture (k = known set, l = live test set), crop or None
POPE, PENTAGON, ARREST = "Pope in a white puffer jacket, 2023", "Explosion at the Pentagon, 2023", "Arrest of Donald Trump, 2023"
GIRL, SIGN, EIFFEL = "Girl with a puppy after Hurricane Helene, 2024", "Hollywood sign on fire, 2025", "Eiffel Tower on fire"
KATY, NEPAL = "Katy Perry at the Met Gala, 2024", "Nepal flood before and after, 2026"
REFS = [
    (POPE, "k", 1, (0, 0, 360, 429)), (POPE, "k", 1, (391, 0, 713, 429)), (PENTAGON, "k", 372, (8, 111, 480, 583)),
    (ARREST, "k", 741, (152, 0, 565, 407)), (ARREST, "k", 708, None), (ARREST, "l", 393, None), (ARREST, "l", 396, None), (ARREST, "l", 391, None),
    (GIRL, "k", 124, (26, 26, 343, 343)), (GIRL, "k", 124, (385, 26, 700, 343)), (SIGN, "k", 469, (30, 87, 398, 381)), (SIGN, "k", 461, None),
    ("Burj Khalifa on fire, 2026", "k", 803, None), ("All eyes on Rafah, 2024", "k", 185, (0, 0, 173, 204)), (KATY, "k", 589, (0, 0, 121, 164)), (KATY, "k", 589, (125, 0, 246, 164)),
    ("Shrimp Jesus", "k", 906, (0, 0, 500, 500)), (EIFFEL, "k", 204, (122, 305, 479, 536)), (EIFFEL, "k", 225, (46, 38, 153, 227)),
    ("Captured US soldiers in Iran, 2026", "k", 990, (212, 16, 388, 183)), ("Michael Jackson drone show in Dubai", "k", 646, None),
    (NEPAL, "k", 1095, (0, 0, 290, 350)), (NEPAL, "k", 1095, (300, 0, 590, 350)),
]


def main():
    K = rows()
    L = [r for r in pickle.loads((ROOT / "data/tests/live_google.pkl").read_bytes()) if r[2] == 1]
    xy, d, count, sheet = [], [], [], Image.new("RGB", (8 * 180, 3 * 195))
    for n, (name, src, i, box) in enumerate(REFS):
        img = Image.open(io.BytesIO((K if src == "k" else L)[i][0])).convert("RGB")
        img = img.crop(box) if box else img
        p, q = points(img, 700)
        xy.append(p)
        d.append(np.round(q * 255).astype(np.uint8))
        count.append(len(p))
        img.thumbnail((178, 178))
        sheet.paste(img, (n % 8 * 180, n // 8 * 195 + 14))
        ImageDraw.Draw(sheet).text((n % 8 * 180 + 2, n // 8 * 195), f"{n} {name[:18]} {count[-1]}", fill="yellow")
    np.savez_compressed(ROOT.parent / "engine/known.npz", names=np.array([r[0] for r in REFS]), xy=np.concatenate(xy), d=np.concatenate(d), count=np.array(count))
    if len(sys.argv) > 1:
        sheet.save(Path(sys.argv[1]) / "refs.jpg", quality=90)
    print(len(REFS), "pictures,", len(set(r[0] for r in REFS)), "fakes")


if __name__ == "__main__":
    main()
