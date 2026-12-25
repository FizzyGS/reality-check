"""Puts the brand (name, slogan, colours, logo) into the phone app and the PC extension.

1. Edit brand.json.
2. Optional: save the logo next to it as logo.png, and a bare version for tiny places as mark.png
   (transparent backgrounds, at least 512 pixels wide). cut_logo.py makes both from Gemini's drawing.
3. Run: engine\\.venv\\Scripts\\python.exe brand\\apply.py   then rebuild the phone app with build-android.ps1
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RES = ROOT / "android/app/src/main/res"
KT = ROOT / "android/app/src/main/java/com/realitycheck/app/Brand.kt"
b = json.loads((HERE / "brand.json").read_text(encoding="utf8"))
colours = {k: v for k, v in b.items() if k not in ("name", "slogan")}
for k, v in colours.items():
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
        sys.exit(f"{k}: '{v}' is not a colour like #3EA6FF")


def light(c):
    """Relative luminance, to pick readable text for coloured surfaces."""
    ch = [int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, bl = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch)
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl


def contrast(a, c):
    hi, lo = sorted((light(a), light(c)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


colours["on_accent"] = max(("#0B0D11", "#FFFFFF"), key=lambda c: contrast(c, b["accent"]))
for a, c, what in (("text", "background", "text on the background"), ("text", "tile", "text on tiles"), ("muted", "tile", "small text on tiles")):
    if contrast(b[a], b[c]) < 4.5:
        print(f"Warning: {what} is hard to read ({contrast(b[a], b[c]):.1f}, should be 4.5 or more)")

quote = lambda s: json.dumps(s, ensure_ascii=False).replace("$", "\\$")
KT.write_text(
    "package com.realitycheck.app\n\n/** Written by brand/apply.py from brand/brand.json. Change it there, not here. */\nobject Brand {\n"
    + f"    const val NAME = {quote(b['name'])}\n    const val SLOGAN = {quote(b['slogan'])}\n"
    + "".join(f"    const val {k.upper()} = 0xFF{v[1:].upper()}.toInt()\n" for k, v in colours.items())
    + "}\n",
    encoding="utf8",
)
(RES / "values/brand.xml").write_text(
    '<?xml version="1.0" encoding="utf-8"?>\n<!-- Written by brand/apply.py -->\n<resources>\n'
    + f'    <color name="ink">{b["background"]}</color>\n    <color name="accent">{b["accent"]}</color>\n</resources>\n',
    encoding="utf8",
)
(ROOT / "extension/brand.js").write_text(
    "// Written by brand/apply.py from brand/brand.json. Change it there, not here.\nvar RC_BRAND = "
    + json.dumps({"name": b["name"], "slogan": b["slogan"], "colours": colours}, ensure_ascii=False, indent=2)
    + ";\n",
    encoding="utf8",
)

logo = HERE / "logo.png"
if logo.exists():
    from PIL import Image

    def load(path):
        im = Image.open(path).convert("RGBA")
        return im.crop(im.getchannel("A").getbbox() or (0, 0, *im.size))

    im = load(logo)
    mark = load(HERE / "mark.png") if (HERE / "mark.png").exists() else im

    def fit(im, side, share, ground=None):
        out = Image.new("RGBA", (side, side), ground or (0, 0, 0, 0))
        s = im.copy()
        s.thumbnail((int(side * share),) * 2, Image.LANCZOS)
        out.alpha_composite(s, ((side - s.width) // 2, (side - s.height) // 2))
        return out

    for old in ("logo.xml", "ic_fg.xml"):
        (RES / "drawable" / old).unlink(missing_ok=True)
    fit(im, 384, 1).save(RES / "drawable/logo.png")
    fit(mark, 96, 0.92).save(RES / "drawable/ic_note.png")  # the status bar keeps only the outline of a symbol
    fit(im, 432, 0.6).save(RES / "drawable/ic_fg.png")  # launchers cut the outer third of an icon away
    for s in (16, 48, 128):
        fit(mark if s == 16 else im, s, 1).save(ROOT / f"extension/icon{s}.png")
    print("Logo added")
else:
    print("No logo.png yet, keeping the placeholder")
print(f"Done: {b['name']}. {b['slogan']}")
