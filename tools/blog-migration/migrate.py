#!/usr/bin/env python3
"""Download blog images listed in manifest.json, convert to WebP, save to blog/."""
import io
import json
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "blog")
MAX_WIDTH = 1600
QUALITY = 82
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def convert(data):
    im = Image.open(io.BytesIO(data))
    fmt = im.format
    if getattr(im, "is_animated", False) and im.n_frames > 1:
        frames = []
        durations = []
        for i in range(im.n_frames):
            im.seek(i)
            frame = im.convert("RGBA")
            if frame.width > MAX_WIDTH:
                frame = frame.resize(
                    (MAX_WIDTH, round(frame.height * MAX_WIDTH / frame.width)),
                    Image.LANCZOS,
                )
            frames.append(frame)
            durations.append(im.info.get("duration", 100))
        buf = io.BytesIO()
        frames[0].save(
            buf, "WEBP", save_all=True, append_images=frames[1:],
            duration=durations, loop=0, quality=QUALITY, method=6,
        )
        return buf.getvalue(), fmt
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "transparency" in im.info else "RGB")
    if im.width > MAX_WIDTH:
        im = im.resize(
            (MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS
        )
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=QUALITY, method=6)
    out = buf.getvalue()
    # Keep the original bytes when they are already WebP and smaller.
    if fmt == "WEBP" and len(data) <= len(out):
        return data, fmt
    return out, fmt


def process(entry):
    dest = os.path.join(OUT, entry["name"])
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return entry["name"], "exists", os.path.getsize(dest)
    local_dir = os.environ.get("LOCAL_FILES_DIR")
    if local_dir:
        with open(os.path.join(local_dir, entry["src"]), "rb") as fh:
            data = fh.read()
    else:
        data = fetch(entry["url"])
    out, _ = convert(data)
    with open(dest, "wb") as fh:
        fh.write(out)
    return entry["name"], "ok", len(out)


def main():
    os.makedirs(OUT, exist_ok=True)
    entries = json.load(open(os.path.join(HERE, "manifest.json")))
    failures = []
    total = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for name, status, size in pool.map(
            lambda e: _safe(e, failures), entries
        ):
            total += size
    print(f"done: {len(entries) - len(failures)}/{len(entries)} ok, "
          f"total {total} bytes, failures {len(failures)}")
    for name, err in failures:
        print("FAIL", name, err)
    return 1 if failures else 0


def _safe(entry, failures):
    try:
        return process(entry)
    except Exception as exc:  # noqa: BLE001
        failures.append((entry["name"], repr(exc)))
        return entry["name"], "fail", 0


if __name__ == "__main__":
    sys.exit(main())
