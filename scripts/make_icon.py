"""Draws the program icon (the same shapes as maestro/app/static/icon.svg) as .png, .icns and .ico.

    python scripts/make_icon.py <folder>
"""
import os
import struct
import sys
import zlib

import numpy as np

BARS = [(13.25, 26, 12), (23.75, 18, 28), (34.25, 11, 42), (44.75, 21, 22)]       # x, y, height in a 64 x 64 square


def rounded(size, x, y, w, h, r):
    """Coverage 0..1 of a rounded rectangle, with smooth edges."""
    yy, xx = np.mgrid[0:size, 0:size] + 0.5
    dx = np.maximum(np.maximum(x + r - xx, xx - (x + w - r)), 0)
    dy = np.maximum(np.maximum(y + r - yy, yy - (y + h - r)), 0)
    return np.clip(r - np.hypot(dx, dy) + 0.5, 0, 1)


def draw(size, margin):
    inner = size * (1 - 2 * margin)
    off, k = size * margin, inner / 64
    plate = rounded(size, off, off, inner, inner, 14 * k)
    marks = np.zeros((size, size))
    for x, y, h in BARS:
        marks = np.maximum(marks, rounded(size, off + x * k, off + y * k, 6 * k, h * k, 3 * k))
    img = np.zeros((size, size, 4))
    img[..., :3] = np.array([35, 90, 107]) * (1 - marks[..., None]) + 255 * marks[..., None]
    img[..., 3] = plate * 255
    return img.round().astype(np.uint8)


def png(img):
    h, w, _ = img.shape
    raw = b"".join(b"\0" + row.tobytes() for row in img)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main(folder):
    os.makedirs(folder, exist_ok=True)
    mac = {n: png(draw(n, 0.0977)) for n in (32, 64, 128, 256, 512, 1024)}       # Apple's grid has a margin
    win = {n: png(draw(n, 0)) for n in (16, 24, 32, 48, 64, 128, 256)}
    body = b"".join(kind + struct.pack(">I", len(mac[n]) + 8) + mac[n] for kind, n in (
        (b"ic11", 32), (b"ic12", 64), (b"ic07", 128), (b"ic13", 256), (b"ic08", 256), (b"ic14", 512), (b"ic09", 512), (b"ic10", 1024)))
    with open(os.path.join(folder, "icon.icns"), "wb") as f:
        f.write(b"icns" + struct.pack(">I", len(body) + 8) + body)
    offset, entries = 6 + 16 * len(win), b""
    for n, data in win.items():
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    with open(os.path.join(folder, "icon.ico"), "wb") as f:
        f.write(struct.pack("<HHH", 0, 1, len(win)) + entries + b"".join(win.values()))
    with open(os.path.join(folder, "icon.png"), "wb") as f:
        f.write(mac[1024])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "build")
