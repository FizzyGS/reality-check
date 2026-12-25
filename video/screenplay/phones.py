"""Puts the three phone recordings side by side and moves a camera over them. Nothing on the phone screens is changed, only the speed."""
import subprocess
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
S = 2  # draw at double size so the close-ups stay sharp
PH, PW, FPS, LENGTH = 980 * S, 441 * S, 30, 11.2
# video time to recording time, in seconds. The jump in x cuts the swipe, where the old tag trails behind for a moment.
TIMES = {"x": ([0, 1.5, 1.501, 3.2, 11.2], [4.5, 5.6, 8.6, 12.4, 13.4]), "ig": ([0, 5.3, 6.9, 11.2], [6.5, 12.4, 13.2, 13.2]), "fb": ([0, 11.2], [3.8, 6.2])}
CENTRE = {"x": 400, "ig": 960, "fb": 1520}
CAMERA = [(0, 960, 540, 1), (0.7, 960, 540, 1), (1.3, 400, 330, 2), (4.3, 400, 330, 2.1), (4.8, 960, 330, 2), (6.8, 960, 330, 2.1), (7.3, 1520, 330, 2), (9.2, 1520, 330, 2.1), (9.9, 960, 540, 1), (11.2, 960, 540, 1.03)]


def load(name):
    cap, out = cv2.VideoCapture(str(HERE / f"phone/{name}.mp4")), []
    while True:
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        ok, f = cap.read()
        if not ok:
            return [t for t, _ in out], [f for _, f in out]
        out.append((cap.get(cv2.CAP_PROP_POS_MSEC) / 1000, cv2.resize(f, (PW, PH), interpolation=cv2.INTER_AREA)))


def rounded(w, h, r):
    m = np.zeros((h, w), np.uint8)
    cv2.rectangle(m, (r, 0), (w - r, h), 255, -1)
    cv2.rectangle(m, (0, r), (w, h - r), 255, -1)
    for c in ((r, r), (w - r, r), (r, h - r), (w - r, h - r)):
        cv2.circle(m, c, r, 255, -1, cv2.LINE_AA)
    return m[..., None].astype(np.float32) / 255


def paste(img, what, mask, x, y):
    h, w = mask.shape[:2]
    img[y:y + h, x:x + w] = (img[y:y + h, x:x + w] * (1 - mask) + what * mask).astype(np.uint8)


g = ((np.linspace(0, 1, 1920 * S)[None, :] * 1920 + np.linspace(0, 1, 1080 * S)[:, None] * 1080) / 3000)[..., None]
back = (np.array([31, 16, 7]) * (1 - g) + np.array([122, 66, 23]) * g).astype(np.uint8)
body, glass = rounded(PW + 20 * S, PH + 20 * S, 56 * S), rounded(PW, PH, 46 * S)
for c in CENTRE.values():
    paste(back, np.array([26, 20, 16]), body, c * S - PW // 2 - 10 * S, 50 * S - 10 * S)
clips = {n: load(n) for n in TIMES}
out = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1920x1080", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", str(HERE / "phones.mp4")], stdin=subprocess.PIPE)
img, shown = back.copy(), {}
for k in range(int(LENGTH * FPS)):
    t = k / FPS
    for n, (a, b) in TIMES.items():
        ts, fr = clips[n]
        f = max(0, np.searchsorted(ts, np.interp(t, a, b), "right") - 1)
        if shown.get(n) != f:
            paste(img, fr[f], glass, CENTRE[n] * S - PW // 2, 50 * S)
            shown[n] = f
    i = max(j for j, p in enumerate(CAMERA) if p[0] <= t)
    p, q = CAMERA[i], CAMERA[min(i + 1, len(CAMERA) - 1)]
    u = 0 if p is q else (t - p[0]) / (q[0] - p[0])
    u = u * u * (3 - 2 * u)
    x, y, z = (p[j] + (q[j] - p[j]) * u for j in (1, 2, 3))
    x, y = np.clip(x, 960 / z, 1920 - 960 / z), np.clip(y, 540 / z, 1080 - 540 / z)
    m = np.float32([[z / S, 0, 960 - x * z], [0, z / S, 540 - y * z]])
    out.stdin.write(cv2.warpAffine(img, m, (1920, 1080), flags=cv2.INTER_AREA if z < 1.5 else cv2.INTER_LINEAR).tobytes())
out.stdin.close()
out.wait()
