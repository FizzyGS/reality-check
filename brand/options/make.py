"""Draws the brand boards. Usage: python brand/options/make.py   (uses logo-*.png, drawn by Gemini, recoloured per direction)"""
import base64
import io
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WAYS = [
    dict(key="pearl", name="Pearl", logo=3, slogan="Trust your eyes again.", idea="In 1930 Bahrain banned man-made pearls to protect the real ones. Now the fakes are pictures and voices.",
         bg="#08201F", tile="#12322F", accent="#2CDCC3", on="#06201D", text="#F6F1E7", muted="#9DB8B2", ai="#FF5F4A", unsure="#F2C66D", names=["Deep sea", "Gulf", "Pearl", "Coral", "Sand"]),
    dict(key="stamp", name="Stamp", logo=1, slogan="Checked before you share.", idea="Like the stamp in a passport: someone looked, and it holds up. Bright instead of dark.",
         bg="#EEF0F6", tile="#FFFFFF", accent="#2337FF", on="#FFFFFF", text="#0D1238", muted="#5C6385", ai="#F0321E", unsure="#E09A00", names=["Paper", "Ink blue", "Night ink", "Reject red", "Amber"]),
    dict(key="mono", name="Only red", logo=4, slogan="Know what's real.", idea="Everything stays black and white. Colour appears only when something is fake, so red always means it.",
         bg="#0B0B0C", tile="#1B1B1E", accent="#FFFFFF", on="#0B0B0C", text="#FFFFFF", muted="#A3A3AB", ai="#FF3B1F", unsure="#C9C9CF", names=["Black", "White", "", "Alarm red", "Grey"]),
]
G = {"ai": "..###..|..###..|..###..|..###..|.......|..###..|..###..", "real": ".......|......#|.....##|#...##.|##.##..|.###...|..#...."}


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


def recolour(path, way):
    """The drawing is two flat colours on black: background, blue and white. Each pixel is mixed anew from this direction's colours."""
    a = np.asarray(Image.open(path).convert("RGB").resize((640, 640), Image.LANCZOS), np.float32)
    ink, blue, white = np.median(np.concatenate([a[:20].reshape(-1, 3), a[-20:].reshape(-1, 3)]), 0), rgb("#3EA6FF"), rgb("#FFFFFF")
    m = np.stack([blue - ink, white - ink], 1)
    w = np.clip((a - ink).reshape(-1, 3) @ np.linalg.pinv(m).T * 1.2 - 0.1, 0, 1)  # drops the faint noise of the JPEG
    w /= np.maximum(1, w.sum(1, keepdims=True))
    second = way["text"] if way["accent"] != way["text"] else way["muted"]
    out = rgb(way["bg"]) + w @ np.stack([rgb(way["accent"]) - rgb(way["bg"]), rgb(second) - rgb(way["bg"])])
    buf = io.BytesIO()
    Image.fromarray(out.clip(0, 255).astype(np.uint8).reshape(640, 640, 3)).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def glyph(n):
    d = "".join(f"M{x + .06} {y + .06}h.88v.88h-.88z" for y, r in enumerate(G[n].split("|")) for x, c in enumerate(r) if c == "#")
    return f'<svg viewBox="0 0 7 7"><path d="{d}"/></svg>'


def picture(name):
    return "data:image/jpeg;base64," + base64.b64encode((HERE.parent.parent / "demo/media" / name).read_bytes()).decode()


def board(w):
    logo = recolour(HERE / f"logo-{w['logo']}.png", w)
    sw = "".join(f'<li style="background:{c};color:{ink}"><b>{n}</b>{c}</li>' for n, c, ink in zip(
        w["names"], (w["bg"], w["accent"], w["text"], w["ai"], w["unsure"]), (w["text"], w["on"], w["bg"], "#fff", "#111")) if n)
    return f"""<section style="--bg:{w['bg']};--tile:{w['tile']};--accent:{w['accent']};--on:{w['on']};--text:{w['text']};--muted:{w['muted']};--ai:{w['ai']}">
<div class="id"><img src="{logo}"><div><h1>Reality Check</h1><h2>{w['slogan']}</h2><p>{w['idea']}</p></div></div><ul>{sw}</ul>
<div class="use"><figure><img src="{picture('p01.jpg')}"><span class="tag ai">{glyph('ai')}Likely AI <b>99%</b></span></figure>
<figure><img src="{picture('p27.jpg')}"><span class="tag">{glyph('real')}Likely real</span></figure>
<div class="app"><img src="{logo}"><strong>AI video found</strong><span>Tap to see why</span><em>Inspect</em></div></div></section>"""


CSS = """*{box-sizing:border-box;margin:0}body{width:1200px;font:20px/1.4 "Segoe UI Variable Display","Segoe UI",sans-serif}
section{background:var(--bg);color:var(--text);padding:56px;height:850px}
.id{display:flex;gap:40px;align-items:center}.id>img{width:300px;height:300px;margin:-20px 0 -20px -30px}
h1{font:700 76px/1 "Bahnschrift","Segoe UI",sans-serif;letter-spacing:-2px}h2{font:400 38px/1.2 "Bahnschrift","Segoe UI",sans-serif;color:var(--accent);margin:14px 0 18px}p{color:var(--muted);max-width:640px;font-size:21px}
ul{list-style:none;padding:0;display:flex;margin:34px 0;border-radius:24px;overflow:hidden;outline:1px solid color-mix(in srgb,var(--text) 18%,transparent)}
li{flex:1;padding:18px 20px;height:104px;font-size:16px}li:nth-child(-n+2){flex:2}li b{display:block;font-size:20px}
.use{display:grid;grid-template-columns:1fr 1fr 1fr;gap:22px;height:300px}figure{position:relative;border-radius:26px;overflow:hidden}figure img{width:100%;height:100%;object-fit:cover}
.tag{position:absolute;left:14px;top:14px;display:flex;align-items:center;gap:10px;background:var(--bg);color:var(--text);border-radius:24px;padding:6px 16px 6px 6px;font-weight:600;font-size:19px;line-height:1}
.tag svg{width:34px;height:34px;padding:7px;border-radius:50%;background:var(--accent);fill:var(--on)}.tag.ai svg{background:var(--ai);fill:#fff}.tag b{color:var(--ai)}
.app{background:var(--tile);border-radius:26px;padding:24px;display:flex;flex-direction:column}.app img{width:92px;height:92px;border-radius:24px}.app strong{font-size:25px;color:var(--ai);margin-top:12px}.app span{color:var(--muted)}
.app em{font-style:normal;font-weight:600;text-align:center;background:var(--accent);color:var(--on);border-radius:24px;padding:10px;margin-top:auto}"""

if __name__ == "__main__":
    for w in WAYS:
        page = HERE / f"{w['key']}.html"
        page.write_text(f"<!doctype html><meta charset=utf-8><style>{CSS}</style>{board(w)}", "utf8")
        subprocess.run([EDGE, "--headless=new", "--hide-scrollbars", "--window-size=1200,850", f"--screenshot={HERE / (w['key'] + '.png')}", page.as_uri()], capture_output=True, timeout=40)
        page.unlink()
