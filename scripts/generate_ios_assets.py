#!/usr/bin/env python3
"""Generate RetroStore's native iOS image assets (app icons, launch images, tab icons).

Everything is drawn procedurally from the original RetroStore pixel-art palette in
``retrostore.pngtools`` so the repository contains no third-party artwork. Run from
the repository root:

    python3 scripts/generate_ios_assets.py

Outputs go to ``ios/RetroStore/Resources/`` and are committed (small PNG files).
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from retrostore.pngtools import (  # noqa: E402
    Canvas,
    encode_png,
    generate_logo_icon,
    generate_placeholder_icon,
    hex_rgb,
    mix,
)

OUT = ROOT / "ios" / "RetroStore" / "Resources"

INK = hex_rgb("#0e1224")
DEEP = hex_rgb("#1b2342")
ORANGE = hex_rgb("#ff6b3d")
CREAM = hex_rgb("#f7f0df")
MINT = hex_rgb("#4fe0bd")

# (filename, pixel size) — iOS 9 icon bundle names (loose files + CFBundleIconFiles).
ICONS = [
    ("AppIcon29x29.png", 29),
    ("AppIcon29x29@2x.png", 58),
    ("AppIcon29x29@3x.png", 87),
    ("AppIcon40x40.png", 40),
    ("AppIcon40x40@2x.png", 80),
    ("AppIcon40x40@3x.png", 120),
    ("AppIcon57x57.png", 57),
    ("AppIcon57x57@2x.png", 114),
    ("AppIcon60x60@2x.png", 120),
    ("AppIcon60x60@3x.png", 180),
    ("AppIcon72x72.png", 72),
    ("AppIcon72x72@2x.png", 144),
    ("AppIcon76x76.png", 76),
    ("AppIcon76x76@2x.png", 152),
    ("iTunesArtwork.png", 512),
    ("iTunesArtwork@2x.png", 1024),
]

# (filename, width, height, landscape)
LAUNCH = [
    ("Default.png", 320, 480, False),
    ("Default@2x.png", 640, 960, False),
    ("Default-568h@2x.png", 640, 1136, False),
    ("Default-Portrait~ipad.png", 768, 1024, False),
    ("Default-Portrait@2x~ipad.png", 1536, 2048, False),
    ("Default-Landscape~ipad.png", 1024, 768, True),
    ("Default-Landscape@2x~ipad.png", 2048, 1536, True),
]

# Template tab-bar icons (RGBA with transparency; rendered as template images).
TAB_ICONS = [
    ("TabStore", 25),
    ("TabJobs", 25),
    ("TabDevice", 25),
]


def blit(dst: Canvas, src: Canvas, x: int, y: int) -> None:
    """Copy an opaque RGB canvas into another one (clipped)."""
    for sy in range(src.height):
        ty = y + sy
        if ty < 0 or ty >= dst.height:
            continue
        sx0 = max(0, -x)
        sx1 = min(src.width, dst.width - x)
        if sx1 <= sx0:
            continue
        src_off = (sy * src.width + sx0) * 3
        dst_off = (ty * dst.width + (x + sx0)) * 3
        dst.pixels[dst_off : dst_off + (sx1 - sx0) * 3] = src.pixels[src_off : src_off + (sx1 - sx0) * 3]


def launch_image(width: int, height: int, landscape: bool) -> bytes:
    canvas = Canvas(width, height)
    canvas.vertical_gradient(DEEP, INK)
    short = min(width, height)

    # Subtle pixel grid lines, echoing the web UI background.
    step = max(16, short // 28)
    for y in range(0, height, step):
        canvas.fill_rect(0, y, width, 1, (255, 255, 255), alpha=0.025)
    for x in range(0, width, step):
        canvas.fill_rect(x, 0, 1, height, (255, 255, 255), alpha=0.025)

    tile = int(short * 0.36)
    tile -= tile % 2
    tile = max(96, tile)
    logo = Canvas(tile, tile)
    raw_logo = generate_logo_icon(tile)
    # generate_logo_icon returns an encoded PNG; decode our own trivial encoder output.
    pixels = decode_png_rgb(raw_logo)
    for i, value in enumerate(pixels):
        logo.pixels[i] = value

    # Frame + hard shadow behind the icon tile.
    lx = (width - tile) // 2
    ly = (height - tile) // 2 - int(short * 0.07)
    frame = max(3, tile // 28)
    canvas.rounded_rect(lx + frame * 2, ly + frame * 3, tile + frame * 2, tile + frame * 2, tile // 8, (0, 0, 0), alpha=0.35)
    canvas.rounded_rect(lx - frame, ly - frame, tile + frame * 2, tile + frame * 2, tile // 7, CREAM)
    blit(canvas, logo, lx, ly)

    # Pixel-art wordmark under the tile.
    text = "RETROSTORE"
    text_scale = max(2, int(tile * 0.036))
    tw = canvas.text_width(text, text_scale, spacing=1)
    while tw > int(width * 0.82) and text_scale > 1:
        text_scale -= 1
        tw = canvas.text_width(text, text_scale, spacing=1)
    ty = ly + tile + frame + max(18, tile // 8)
    canvas.draw_text(width // 2, ty, text, CREAM, scale=text_scale, spacing=1, shadow=ORANGE, shadow_offset=(1, 1), align="center")

    # Accent bars (orange + mint), like the cassette label.
    bar_w = max(30, tw // 5)
    bar_y = ty + text_scale * 7 + max(10, text_scale * 2)
    canvas.fill_rect(width // 2 - bar_w - 6, bar_y, bar_w, max(3, text_scale), ORANGE)
    canvas.fill_rect(width // 2 + 6, bar_y, bar_w, max(3, text_scale), MINT)

    # Corner pixel accents.
    corner = max(5, short // 64)
    canvas.fill_rect(corner * 2, corner * 2, corner * 3, corner, MINT)
    canvas.fill_rect(corner * 2, corner * 2, corner, corner * 3, MINT)
    canvas.fill_rect(width - corner * 5, height - corner * 3, corner * 3, corner, ORANGE)
    canvas.fill_rect(width - corner * 3, height - corner * 5, corner, corner * 3, ORANGE)

    _ = landscape
    return canvas.to_png()


def decode_png_rgb(data: bytes) -> bytes:
    """Decode the simple filter-0 RGB PNGs produced by retrostore.pngtools.encode_png."""
    pos = 8
    width = height = 0
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height = struct.unpack(">II", body[:8])
        elif kind == b"IDAT":
            idat.extend(body)
        elif kind == b"IEND":
            break
    raw = zlib.decompress(bytes(idat))
    stride = width * 3
    out = bytearray()
    for y in range(height):
        start = y * (stride + 1)
        assert raw[start] == 0, "only filter type 0 is supported"
        out.extend(raw[start + 1 : start + 1 + stride])
    return bytes(out)


class RGBA:
    """Tiny transparent canvas for template tab-bar icons."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.pixels = bytearray(size * size * 4)

    def _blend(self, x: int, y: int, alpha: float) -> None:
        if 0 <= x < self.size and 0 <= y < self.size:
            i = (y * self.size + x) * 4
            old = self.pixels[i + 3] / 255.0
            new = alpha + old * (1.0 - alpha)
            if new > 0:
                self.pixels[i] = 255
                self.pixels[i + 1] = 255
                self.pixels[i + 2] = 255
                self.pixels[i + 3] = int(round(new * 255))

    def rect(self, x: int, y: int, w: int, h: int, alpha: float = 1.0) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self._blend(xx, yy, alpha)

    def rounded(self, x: int, y: int, w: int, h: int, r: int, alpha: float = 1.0) -> None:
        r = max(0, min(r, w // 2, h // 2))
        r2 = r * r
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                dx = dy = 0
                if xx < x + r:
                    dx = x + r - xx - 0.5
                elif xx >= x + w - r:
                    dx = xx - (x + w - r) + 0.5
                if yy < y + r:
                    dy = y + r - yy - 0.5
                elif yy >= y + h - r:
                    dy = yy - (y + h - r) + 0.5
                if dx and dy and dx * dx + dy * dy > r2:
                    continue
                self._blend(xx, yy, alpha)

    def circle(self, cx: float, cy: float, radius: float, alpha: float = 1.0) -> None:
        r2 = radius * radius
        for yy in range(self.size):
            for xx in range(self.size):
                dx, dy = xx + 0.5 - cx, yy + 0.5 - cy
                if dx * dx + dy * dy <= r2:
                    self._blend(xx, yy, alpha)

    def png(self) -> bytes:
        raw = bytearray()
        stride = self.size * 4
        for y in range(self.size):
            raw.append(0)
            raw.extend(self.pixels[y * stride : (y + 1) * stride])

        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", self.size, self.size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b"")
        )


def tab_store(size: int) -> bytes:
    """Cassette silhouette for the Boutique tab."""
    c = RGBA(size)
    u = size / 25.0

    def s(v: float) -> int:
        return int(round(v * u))

    # Cassette body with transparent label window and reel cut-outs.
    c.rounded(s(2), s(5), s(21), s(15), s(3), 1.0)
    _cut_rounded(c, s(4.5), s(7), s(16), s(4.5), s(1))
    _cut_circle(c, s(8.5), s(15), s(3.2))
    _cut_circle(c, s(16.5), s(15), s(3.2))
    # Reel centers + bottom window.
    c.circle(s(8.5), s(15), s(1.1), 1.0)
    c.circle(s(16.5), s(15), s(1.1), 1.0)
    c.rect(s(9), s(17), s(7), s(1), 1.0)
    return c.png()


def _cut_circle(c: RGBA, cx: float, cy: float, radius: float) -> None:
    r2 = radius * radius
    for yy in range(c.size):
        for xx in range(c.size):
            dx, dy = xx + 0.5 - cx, yy + 0.5 - cy
            if dx * dx + dy * dy <= r2:
                i = (yy * c.size + xx) * 4
                c.pixels[i + 3] = 0


def _cut_rounded(c: RGBA, x: int, y: int, w: int, h: int, r: int) -> None:
    r = max(0, min(r, w // 2, h // 2))
    r2 = r * r
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            dx = dy = 0
            if xx < x + r:
                dx = x + r - xx - 0.5
            elif xx >= x + w - r:
                dx = xx - (x + w - r) + 0.5
            if yy < y + r:
                dy = y + r - yy - 0.5
            elif yy >= y + h - r:
                dy = yy - (y + h - r) + 0.5
            if dx and dy and dx * dx + dy * dy > r2:
                continue
            i = (yy * c.size + xx) * 4
            c.pixels[i + 3] = 0


def tab_jobs(size: int) -> bytes:
    """Download arrow + tray for the File d'installation tab."""
    c = RGBA(size)
    u = size / 25.0

    def s(v: float) -> int:
        return int(round(v * u))

    # Arrow shaft + head.
    c.rect(s(11), s(2), s(3), s(11), 1.0)
    for i in range(s(5)):
        width = (s(5) - i) * 2 + s(3)
        x = s(12.5) - width // 2
        c.rect(x, s(12) + i, width, 1, 1.0)
    # Tray.
    c.rounded(s(3), s(17), s(19), s(5), s(2), 1.0)
    _cut_rounded(c, s(5), s(19), s(15), s(4), s(1))
    return c.png()


def tab_device(size: int) -> bytes:
    """Tablet/phone silhouette for the Appareil tab."""
    c = RGBA(size)
    u = size / 25.0

    def s(v: float) -> int:
        return int(round(v * u))

    c.rounded(s(5), s(2), s(15), s(21), s(3), 1.0)
    _cut_rounded(c, s(7), s(4), s(11), s(14), s(1))
    c.circle(s(12.5), s(20), s(1.1), 1.0)
    return c.png()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size in ICONS:
        (OUT / name).write_bytes(generate_logo_icon(size))
    for name, width, height, landscape in LAUNCH:
        (OUT / name).write_bytes(launch_image(width, height, landscape))
    (OUT / "placeholder.png").write_bytes(generate_placeholder_icon(96))

    drawers = {"TabStore": tab_store, "TabJobs": tab_jobs, "TabDevice": tab_device}
    for base, size in TAB_ICONS:
        (OUT / f"{base}.png").write_bytes(drawers[base](size))
        (OUT / f"{base}@2x.png").write_bytes(drawers[base](size * 2))
        (OUT / f"{base}@3x.png").write_bytes(drawers[base](size * 3))

    total = 0
    for path in sorted(OUT.glob("*.png")):
        total += path.stat().st_size
        dims = struct.unpack(">II", path.read_bytes()[16:24]) if path.name != "" else (0, 0)
        print(f"{path.name:34s} {dims[0]:4d}x{dims[1]:<4d} {path.stat().st_size:7d} o")
    print(f"{len(list(OUT.glob('*.png')))} files, {total} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
