"""Cuts Gemini's drawing (pill/pill-logo-2.png) out of its black background.

Writes logo.png (the whole pill) and mark.png (only the line and the pixel tick, for places too small for the pill).
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
brand = json.loads((HERE / "brand.json").read_text(encoding="utf8"))
rgb = lambda c: np.array([int(c[i : i + 2], 16) for i in (1, 3, 5)], float)
blue, navy = rgb(brand["accent"]), rgb(brand["background"])

im = Image.open(HERE / "pill/pill-logo-2.png").convert("RGB")
lit = (np.asarray(im, float)[..., 2] - navy[2]) / (blue[2] - navy[2])  # 0 = dark, 1 = full blue
lit = np.clip((lit - 0.12) / 0.76, 0, 1)  # flattens the noise in the drawing

# The dark area outside the pill, and the dark area inside it
flat = Image.fromarray((lit > 0.5).astype("uint8") * 255).copy()
ImageDraw.floodfill(flat, (0, 0), 100)
ImageDraw.floodfill(flat, (im.width // 2, int(np.argmax(lit[:, im.width // 2] > 0.5)) + 60), 200)
zone = np.asarray(flat)
inside = zone == 200
ys, xs = np.nonzero(inside)
near = np.zeros_like(inside)  # what the outline surrounds: between the first and last inner dark pixel of each row
for y in range(ys.min(), ys.max() + 1):
    row = np.nonzero(inside[y])[0]
    if len(row):
        near[y, row[0] : row[-1] + 1] = True

colour = navy + (blue - navy) * lit[..., None]
outside = zone == 100
alpha = np.where(near, 1, lit)
colour[~near] = blue
alpha[(zone == 255) & ~near] = np.maximum(lit, 0.5)[(zone == 255) & ~near]
Image.fromarray(np.dstack([colour, alpha * 255]).round().astype("uint8"), "RGBA").save(HERE / "logo.png")

core = np.zeros_like(near)  # a little in from the outline, so none of its soft edge comes along
pad = 12
core[pad:-pad, pad:-pad] = near[pad:-pad, pad:-pad] & near[2 * pad :, pad:-pad] & near[: -2 * pad, pad:-pad] & near[pad:-pad, 2 * pad :] & near[pad:-pad, : -2 * pad]
mark = np.dstack([np.broadcast_to(blue, colour.shape), np.where(core, lit, 0) * 255])
Image.fromarray(mark.round().astype("uint8"), "RGBA").save(HERE / "mark.png")
