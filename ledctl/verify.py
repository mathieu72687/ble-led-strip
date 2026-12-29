"""Webcam verification helpers (macOS `imagesnap` + Pillow average-RGB, no vision model).
Used by the CLI's --verify flag and tools/verify_all.py."""
import os
import subprocess
import time

CAP_DIR = os.environ.get("LEDCTL_CAPDIR", "captures")


def _avg_rgb(path, crop_center=True):
    from PIL import Image
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if crop_center:
        im = im.crop((int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8)))
    im = im.resize((64, 64))
    px = list(im.getdata())
    n = len(px)
    return (sum(p[0] for p in px) / n, sum(p[1] for p in px) / n, sum(p[2] for p in px) / n)


def snap(label="verify", warmup=1.0):
    """Capture a webcam frame; return (path, (r,g,b), dominant). warmup>=0.8 for exposure."""
    os.makedirs(CAP_DIR, exist_ok=True)
    path = os.path.join(CAP_DIR, f"verify_{label}.jpg")
    subprocess.run(["imagesnap", "-w", str(warmup), path],
                   capture_output=True, check=False)
    r, g, b = _avg_rgb(path)
    dom = max((r, "R"), (g, "G"), (b, "B"))[1]
    return path, (round(r), round(g), round(b)), dom


def luminance(rgb):
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def expected_dominant(r, g, b):
    """Dominant channel we expect the webcam to see for a commanded color (None if ~gray)."""
    mx = max(r, g, b)
    if mx == 0:
        return None
    chans = [("R", r), ("G", g), ("B", b)]
    chans.sort(key=lambda x: -x[1])
    if chans[0][1] - chans[1][1] < 0.20 * 255:
        return None  # too balanced to judge a single dominant channel
    return chans[0][0]


def check_color(label, r, g, b, settle=0.7):
    time.sleep(settle)
    path, rgb, dom = snap(label)
    exp = expected_dominant(r, g, b)
    ok = (exp is None) or (dom == exp)
    return ok, rgb, dom, exp
