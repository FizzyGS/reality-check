"""Deep check: asks Sightengine, an outside company, whether pictures are AI-made. Only after a tap in the app, never by itself.

The two keys are in keys.env next to this file. They stay on this laptop and are never printed.
"""
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image

KEYS = Path(__file__).with_name("keys.env")
URL = "https://api.sightengine.com/1.0/check.json"
AI_FROM = 0.5  # measured in bench/tiktok_squeeze.py
# The app shows the Deep check button only when this is True and the keys are filled in. Set it once Sightengine found at least
# 17 of the 20 squeezed AI clips and flagged no real one: python bench/tiktok_squeeze.py deep, then table.
TESTED = False


def ready():
    return TESTED and keys() is not None


def keys():
    """(user, secret), or None when they are not filled in."""
    if not KEYS.exists():
        return None
    pairs = dict(line.split("=", 1) for line in KEYS.read_text().splitlines() if "=" in line and not line.startswith("#"))
    found = [pairs.get(k, "").strip().strip('"') for k in ("SIGHTENGINE_USER", "SIGHTENGINE_SECRET")]
    return found if all(found) else None


def ask_one(img, user_secret):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=95)
    user, secret = user_secret
    r = requests.post(URL, files={"media": ("frame.jpg", buf.getvalue(), "image/jpeg")}, timeout=20,
                      data={"models": "genai", "api_user": user, "api_secret": secret})
    d = r.json()
    if d.get("status") != "success":
        return {"error": str((d.get("error") or {}).get("type", "refused"))}
    kinds = d["type"].get("ai_generators") or {}
    best = max(kinds, key=kinds.get, default=None)
    return {"p": float(d["type"]["ai_generated"]), "maker": best if best and best != "other" and kinds[best] >= 0.5 else None,
            "operations": d.get("request", {}).get("operations")}


def deep_check(blobs):
    """One to three encoded pictures -> the average score, the named generator, or the reason there is no answer."""
    out = {"p": None, "ai": False, "maker": None, "pictures": 0, "problem": None}
    k = keys()
    if k is None:
        return {**out, "problem": "Not set up on the laptop yet"}
    try:
        imgs = [Image.open(io.BytesIO(b)) for b in blobs[:3]]
        with ThreadPoolExecutor(3) as pool:
            got = list(pool.map(lambda i: ask_one(i, k), imgs))
    except requests.RequestException:  # its text can hold the address, so it is not passed on
        return {**out, "problem": "No internet on the laptop"}
    except (ValueError, KeyError, OSError):
        return {**out, "problem": "Sightengine gave no clear answer"}
    good = [g for g in got if "p" in g]
    if not good:
        limit = any("limit" in g["error"] for g in got)
        return {**out, "problem": "Today's free checks are used up" if limit else "Sightengine refused the request"}
    p = sum(g["p"] for g in good) / len(good)
    makers = [g["maker"] for g in good if g["maker"]]
    return {**out, "p": round(p, 4), "ai": p >= AI_FROM, "maker": max(set(makers), key=makers.count) if makers else None, "pictures": len(good)}
