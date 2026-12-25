"""Evens out the swipe in the phone recording: the emulator drops frames while the page moves. The page is taken from the
recording itself and moved the same distance in the same time, only at an even pace. Tags and results are not touched."""
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent / "phone"
START, STOP = 12.5, 14.0  # the recording is still at both moments
cap, frames = cv2.VideoCapture(str(HERE / "fb60.mp4")), []
fps = cap.get(cv2.CAP_PROP_FPS)
while True:
    ok, f = cap.read()
    if not ok:
        break
    frames.append(f)
a, b = int(START * fps), int(STOP * fps)
change = np.mean([np.abs(frames[a].astype(int) - frames[i])[:, 40:1040].mean((1, 2)) for i in range(a + 18, b, 6)], 0) > 4
TOP, LOW = int(np.argmax(change)), int(len(change) - np.argmax(change[::-1]))  # the part of the screen that moves
print("moving part:", TOP, LOW)


def moved(p, q):
    """How many pixels the page went up from picture p to picture q, and how well that fits."""
    best = (0, 0)
    for y in range(TOP + 60, LOW - 260, 200):
        piece = q[y:y + 240, 30:1000]
        if piece.std() < 12:
            continue
        r = cv2.matchTemplate(p[TOP:LOW, 30:1000], piece, cv2.TM_CCOEFF_NORMED)
        _, v, _, at = cv2.minMaxLoc(r)
        if v > best[1]:
            best = (at[1] + TOP - y, v)
    return best


offsets = [0]
for i in range(a + 1, b + 1):
    d, fit = moved(frames[i - 1], frames[i]) if np.abs(frames[i].astype(int) - frames[i - 1]).mean() > 0.3 else (0, 1)
    offsets.append(offsets[-1] + (d if fit > 0.9 else 0))
total = offsets[-1]
print("page offsets:", offsets, "fit of the ends:", moved(frames[a], frames[b]))
first = next(i for i, o in enumerate(offsets) if o > 0)
last = max(i for i, o in enumerate(offsets) if o < total) + 1
strip = np.zeros((LOW - TOP + total, 1080, 3), np.uint8)
filled = offsets[first]
strip[:filled] = frames[a][TOP:TOP + filled]
for i in range(first, len(offsets)):  # add to the page only what each picture newly shows at its bottom
    end = offsets[i] + LOW - TOP
    if end > filled:
        strip[filled:end] = frames[a + i][filled - offsets[i] + TOP:LOW]
        filled = end
n = last - first + 1
for k in range(n + 1):
    u = k / n
    s = total * (1 - (1 - u) ** 3.4) * min(1, 0.35 + u * 4)
    out = frames[a + first - 1 + k].copy()
    out[TOP:LOW] = cv2.warpAffine(strip, np.float32([[1, 0, 0], [0, 1, -s]]), (1080, LOW - TOP), flags=cv2.INTER_LINEAR)
    frames[a + first - 1 + k] = out
p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1080x2400", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "12", "-preset", "fast", "-pix_fmt", "yuv420p", str(HERE / "fb60-even.mp4")], stdin=subprocess.PIPE)
for f in frames:
    p.stdin.write(f.tobytes())
p.stdin.close()
p.wait()
print("swipe", first / fps + START, "to", last / fps + START)
sheet = [cv2.resize(frames[a + first - 2 + k], (180, 400)) for k in range(0, n + 8, max(1, (n + 8) // 24))][:26]
cv2.imwrite(sys.argv[1], np.hstack([cv2.resize(frames[a + first - 1 + k], (432, 960)) for k in (-1, 1, 4, 8, 14, 24, n, n + 1)]))
