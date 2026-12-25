"""Builds the advert from the real recordings: logo, PC window, phone, end card with the Android and Windows badges. The results on the screens are never edited; the
phone's swipe is evened out by smooth_swipe.py.

ad.py            the whole advert, to "video/Reality Check ad.mp4"
ad.py 4.5 12 ... single pictures at those seconds, to the folder in --out
"""
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FPS, END = 60, 37.0
BLUE, AMBER, RED, WHITE, MUTED = (62, 166, 255), (255, 193, 69), (255, 75, 58), (244, 246, 250), (157, 176, 204)

LOGO_END, PC, REEL, PHONE, LAST = 3.0, 6.4, 23.0, 27.0, 35.2
CUT = PC - LOGO_END  # a question used to stand between the logo and the PC window; the moments below still count it
# (start, end, headline, colour, lines below)
CAPTIONS = [
    (6.8, 9.75, "Likely real", BLUE, ["Every photo gets checked", "while you scroll."]),
    (9.95, 13.5, "Unverified", AMBER, ["When it isn't sure,", "it says so."]),
    (14.9, 17.5, "Likely AI", RED, ["And it tells you", "how sure it is."]),
    (17.7, 22.9, "Want to know why?", WHITE, ["Click the pill at the top.", "It shows what was checked."]),
    (23.1, 26.8, "Videos too", WHITE, ["Reels get checked", "while they play."]),
    (27.4, 35.0, "On your phone too", WHITE, ["The same tags,", "on Android."]),
]
# advert time to recording time. A repeated advert time is a cut across a stretch where nothing moves.
X = ([6.4, 9.8, 9.801, 13.6, 13.601, 17.6, 17.601, 23.0], [0.1, 3.5, 5.3, 9.1, 11.8, 15.8, 16.2, 21.6])
IG = ([23.0, 27.0], [0.2, 4.2])
FB = ([27.0, 28.4, 29.9, 31.3, 32.4, 35.2], [9.4, 10.8, 12.5, 13.9, 15.3, 15.9])
# advert time, centre in the recorded page (960 x 760), zoom
CAMERA = [(6.4, 480, 380, 1), (7.4, 480, 380, 1), (8.1, 560, 255, 1.5), (9.4, 560, 255, 1.5), (9.8, 480, 380, 1), (10.7, 480, 380, 1), (11.4, 560, 255, 1.5), (13.2, 560, 255, 1.5),
          (13.6, 480, 380, 1), (15.0, 480, 380, 1), (15.7, 530, 275, 1.4), (18.6, 520, 275, 1.4), (19.4, 480, 200, 1.65), (22.99, 480, 200, 1.7), (23.0, 480, 380, 1), (23.8, 480, 380, 1), (24.5, 540, 290, 1.4), (27, 540, 290, 1.45)]


def ease(u):
    u = min(1, max(0, u))
    return 1 - (1 - u) ** 4


def smooth(u):
    u = min(1, max(0, u))
    return u * u * (3 - 2 * u)


@lru_cache(None)
def font(size, weight):
    f = ImageFont.truetype("C:/Windows/Fonts/SegUIVar.ttf", size)
    f.set_variation_by_axes([weight, 36 if size > 30 else 14])
    return f


def layer(im):
    """A PIL picture as colour (BGR) and see-through part, colour already multiplied."""
    a = np.asarray(im.convert("RGBA")).astype(np.float32) / 255
    return np.dstack([a[..., 2::-1] * a[..., 3:], a[..., 3:]])


@lru_cache(None)
def text(s, size, colour, weight=600):
    f = font(size, weight)
    x0, _, x1, _ = f.getbbox(s)
    im = Image.new("RGBA", (x1 - x0 + 8, int(size * 1.5)), colour + (0,))
    ImageDraw.Draw(im).text((4 - x0, 0), s, font=f, fill=colour + (255,))
    return layer(im)


def put(img, l, x, y, alpha=1.0, scale=1.0):
    """Lay a layer on the picture; x, y is its top left and may fall between pixels, so slow moves stay smooth."""
    if alpha <= 0:
        return
    h, w = l.shape[:2]
    X0, Y0 = int(np.floor(x)), int(np.floor(y))
    W, H = int(np.ceil(w * scale)) + 1, int(np.ceil(h * scale)) + 1
    ax, ay, bx, by = max(0, X0), max(0, Y0), min(1920, X0 + W), min(1080, Y0 + H)
    if ax >= bx or ay >= by:
        return
    m = np.float32([[scale, 0, x - ax], [0, scale, y - ay]])
    p = cv2.warpAffine(l, m, (bx - ax, by - ay), flags=cv2.INTER_LINEAR if scale > 0.7 else cv2.INTER_AREA) * alpha
    img[ay:by, ax:bx] = img[ay:by, ax:bx] * (1 - p[..., 3:]) + p[..., :3] * 255


@lru_cache(None)
def rounded(w, h, r):
    im = Image.new("L", (w * 4, h * 4))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), r * 4, fill=255)
    return np.asarray(im.resize((w, h), Image.LANCZOS)).astype(np.float32)[..., None] / 255


def card(pic, r):
    m = rounded(pic.shape[1], pic.shape[0], r)
    return np.dstack([pic.astype(np.float32) / 255 * m, m])


@lru_cache(None)
def shadow(w, h, r):
    a = np.zeros((h + 160, w + 160), np.float32)
    a[80:-80, 80:-80] = rounded(w, h, r)[..., 0]
    a = cv2.GaussianBlur(a, (0, 0), 28) * 0.55
    return np.dstack([np.zeros((*a.shape, 3), np.float32), a])


@lru_cache(None)
def back():
    yy, xx = np.mgrid[0:1080, 0:1920].astype(np.float32)
    glow = np.exp(-(((xx - 1280) / 900) ** 2 + ((yy - 520) / 620) ** 2))[..., None]
    out = np.array([31, 16, 7], np.float32) + glow * np.array([46, 24, 9], np.float32)
    return out + np.random.default_rng(1).uniform(-.6, .6, out.shape).astype(np.float32)  # keeps the soft light free of stripes


@lru_cache(None)
def logo():
    full = Image.open(ROOT / "brand/logo.png").convert("RGBA").crop((119, 272, 904, 751))
    a = layer(full)
    h, w = a.shape[:2]
    pulse = np.zeros((h, w), bool)
    pulse[90:-90, 130:-130] = True
    fill = a[h // 2 + 60, w // 2 - 100].copy()  # the dark inside of the pill
    line = np.clip((a[..., 0] - fill[0]) / (a[..., 0].max() - fill[0]), 0, 1)[..., None]
    inside = a[..., 3:] * fill
    pulse, ring = a * line * pulse[..., None], a * line * ~pulse[..., None]
    yy, xx = np.mgrid[0:h, 0:w]
    turn = (np.arctan2(yy - h / 2, xx - w / 2) + np.pi) / (2 * np.pi)
    return inside, ring, pulse, turn.astype(np.float32), (xx / w).astype(np.float32)


def draw_logo(img, t, cx, cy, scale, alpha=1.0):
    """The ring closes, then the pulse runs in and turns into squares."""
    inside, ring, pulse, turn, across = logo()
    a, b = smooth(t / 0.9), smooth((t - 0.45) / 0.95)
    l = ring * np.clip((a * 1.04 - turn) / 0.03, 0, 1)[..., None] + pulse * np.clip((b * 1.1 - 0.05 - across) / 0.015, 0, 1)[..., None]
    l = inside * smooth(t / 0.5) * (1 - l[..., 3:]) + l
    if scale < 0.6:
        l, scale = cv2.resize(l, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), scale * 2
    put(img, l, cx - l.shape[1] * scale / 2, cy - l.shape[0] * scale / 2, alpha, scale)


def centred(img, s, size, colour, y, t, weight=600, cx=960, out=1.0):
    l, u = text(s, size, colour, weight), ease(t / 0.6)
    put(img, l, cx - l.shape[1] / 2, y + (1 - u) * 34, u * out)


class Film:
    """Reads a recording forwards, and jumps only when asked for a far moment."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(str(path))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.n, self.frame = -1, None

    def at(self, t):
        want = int(round(t * self.fps))
        if want < self.n or want > self.n + 90:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, want)
            self.n = want - 1
        while self.n < want:
            ok, f = self.cap.read()
            self.n += 1
            if not ok:
                break
            self.frame = f
        return self.frame


@lru_cache(None)
def film(name):
    return Film(HERE / name)


def camera(t):
    i = max(j for j, p in enumerate(CAMERA) if p[0] <= t)
    p, q = CAMERA[i], CAMERA[min(i + 1, len(CAMERA) - 1)]
    u = 0 if p is q else smooth((t - p[0]) / (q[0] - p[0]))
    return (p[j] + (q[j] - p[j]) * u for j in (1, 2, 3))


def window(t):
    """The browser window, 1080 x 897, with the camera moving over the recorded page."""
    f = film("ad-ig.mp4").at(np.interp(t, *IG)) if t >= REEL else film("ad-x.mp4").at(np.interp(t, *X))
    x, y, z = camera(t)
    x, y = np.clip(x, 480 / z, 960 - 480 / z), np.clip(y, 380 / z, 760 - 380 / z)
    s = 1080 / 960 * z / 2
    m = np.float32([[s, 0, 540 - x * 2 * s], [0, s, 427.5 - y * 2 * s]])
    page = cv2.warpAffine(f, m, (1080, 855), flags=cv2.INTER_AREA if s < 0.7 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    if s < 0.7:  # shrinking: soften first, so thin lines do not shimmer
        page = cv2.warpAffine(cv2.GaussianBlur(f, (0, 0), 0.55), m, (1080, 855), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    out = np.empty((897, 1080, 3), np.uint8)
    out[:42], out[42:] = (51, 34, 22), page
    for i in range(3):
        cv2.circle(out, (26 + i * 22, 21), 6, (110, 88, 70), -1, cv2.LINE_AA)
    return card(out, 20)


@lru_cache(None)
def phone_body(w, h):
    m = rounded(w, h, 82)
    return np.dstack([np.full((h, w, 3), (0.13, 0.095, 0.07), np.float32) * m, m])


def render(t):
    img = back().copy()
    if t >= LOGO_END:
        t += CUT
    else:
        out = 1 - smooth((t - 2.65) / 0.35)
        up = 1 + 0.03 * t / 3
        draw_logo(img, t - 0.1, 960, 400, 0.62 * up, out)
        centred(img, "Reality Check", 104, WHITE, 590, t - 0.85, 650, out=out)
        centred(img, "Know what's real.", 44, MUTED, 736, t - 1.15, 400, out=out)
        return img
    if t < LAST:
        a = min(ease((t - PC) / 0.5), 1 - smooth((t - LAST + 0.35) / 0.35))
        draw_logo(img, 9, 150, 120, 0.13, a)
        put(img, text("Reality Check", 30, WHITE, 600), 214, 98, a)
        for s, e, head, colour, below in CAPTIONS:
            if s <= t < e:
                out = 1 - smooth((t - e + 0.25) / 0.25)
                size = 84 if len(head) < 13 else 66
                u = ease((t - s) / 0.55)
                put(img, text(head, size, colour, 650), 96, 400 + (1 - u) * 36, u * out)
                for i, line in enumerate(below):
                    u = ease((t - s - 0.14 - 0.08 * i) / 0.55)
                    put(img, text(line, 38, MUTED, 400), 96, 526 + 54 * i + (1 - u) * 30, u * out)
    if t < PHONE + 0.45:
        u, gone = ease((t - PC) / 0.8), smooth((t - PHONE) / 0.45)
        x, y = 750 + (1 - u) * 260, 92 + gone * 140
        put(img, shadow(1080, 897, 20), x - 80, y - 66, u * (1 - gone))
        put(img, window(min(t, PHONE - 0.01)), x, y, u * (1 - gone))
    if PHONE <= t < LAST:
        c = t - PHONE
        u, gone = ease((c - 0.25) / 0.9), smooth((t - LAST + 0.4) / 0.4)
        w, h, x = 640, 1422, 1010
        y = 84 + (1 - u) * 900 - 24 * smooth(c / 8.2)
        f = film("phone/fb60-even.mp4").at(np.interp(t, *FB))
        put(img, shadow(w + 28, h + 28, 82), x - 94, y - 80, u * (1 - gone))
        put(img, phone_body(w + 28, h + 28), x - 14, y - 14, u * (1 - gone))
        put(img, card(cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA), 68), x, y, u * (1 - gone))
    if t >= LAST:
        c = t - LAST
        draw_logo(img, c * 1.4, 960, 330, 0.5)
        centred(img, "Know what's real.", 100, WHITE, 500, c - 0.45, 650)
        for i, name in enumerate(("Android", "Windows")):
            u, l = ease((c - 0.8 - 0.15 * i) / 0.6), badge(name)
            put(img, l, 960 - 24 - l.shape[1] if i == 0 else 960 + 24, 716 + (1 - u) * 40, u)
    return img


@lru_cache(None)
def badge(name):
    """A download badge: the system's symbol, a small line and its name."""
    k, w, h = 4, 440, 136
    im = Image.new("RGBA", (w * k, h * k))
    d = ImageDraw.Draw(im)
    box = lambda x0, y0, x1, y1: (x0 * k, y0 * k, x1 * k, y1 * k)
    d.rounded_rectangle(box(1, 1, w - 1, h - 1), 30 * k, fill=(17, 30, 51, 255), outline=(62, 84, 118, 255), width=2 * k)
    if name == "Windows":
        for x in (36, 71):
            for y in (36, 71):
                d.rectangle(box(x, y, x + 31, y + 31), fill=(0, 164, 239, 255))
    else:
        green = (61, 220, 132, 255)
        d.pieslice(box(32, 46, 104, 118), 180, 360, fill=green)
        for x0, x1 in ((45, 53), (91, 83)):
            d.line(box(x0, 38, x1, 55), fill=green, width=4 * k)
            d.ellipse(box(x0 - 2, 36, x0 + 2, 40), fill=green)
        for x in (52, 84):
            d.ellipse(box(x - 4, 62, x + 4, 70), fill=(17, 30, 51, 255))
    im = im.resize((w, h), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    d.text((132, 26), "Downloadable on", font=font(24, 400), fill=MUTED + (255,))
    d.text((131, 54), name, font=font(46, 650), fill=WHITE + (255,))
    return layer(im)


def chunk(job):
    a, b, out = job
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1920x1080", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                          "-threads", "2", "-pix_fmt", "yuv420p", "-video_track_timescale", "60000", out], stdin=subprocess.PIPE)
    cv2.setNumThreads(2)
    for k in range(a, b):
        p.stdin.write(np.clip(render(k / FPS) + 0.5, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    p.wait()
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1:
        folder = Path(sys.argv[sys.argv.index("--out") + 1])
        for s in sys.argv[1:sys.argv.index("--out")]:
            cv2.imwrite(str(folder / f"ad_{float(s):05.2f}.png"), np.clip(render(float(s)), 0, 255).astype(np.uint8))
        sys.exit()
    n, parts = int(END * FPS), 14
    tmp = HERE / ".screenplay"
    jobs = [(n * i // parts, n * (i + 1) // parts, str(tmp / f"ad_{i:02}.mp4")) for i in range(parts)]
    # Only parts that are missing are made. After a change, delete video/screenplay/.screenplay/ad_*.mp4 for the seconds it touches.
    with ProcessPoolExecutor(7) as ex:
        list(ex.map(chunk, [j for j in jobs if not Path(j[2]).exists()]))
    files = [j[2] for j in jobs]
    (tmp / "ad.txt").write_text("".join(f"file '{Path(f).name}'\n" for f in files))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", str(tmp / "ad.txt"), "-c", "copy", "-movflags", "+faststart", str(HERE.parent / "Reality Check ad.mp4")], check=True)
