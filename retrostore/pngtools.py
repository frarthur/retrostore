"""Dependency-free PNG generation for RetroStore demo assets.

Everything here is original procedural pixel art: no third-party images and no
copyrighted material. The same helpers generate demo app icons, placeholder
screenshots, the cassette logo and the fallback icon.
"""

from __future__ import annotations

import struct
import zlib
from typing import Sequence

RGB = tuple[int, int, int]

FONT_5X7: dict[str, tuple[str, ...]] = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", "##..."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "#...#", ".###."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", "..#..", "..#.."),
    ",": (".....", ".....", ".....", ".....", "..#..", "..#..", ".#..."),
    ":": (".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."),
    "-": (".....", ".....", ".....", ".###.", ".....", ".....", "....."),
    "_": (".....", ".....", ".....", ".....", ".....", ".....", "#####"),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    "'": ("..#..", "..#..", ".....", ".....", ".....", ".....", "....."),
    "/": ("....#", "...#.", "...#.", "..#..", ".#...", ".#...", "#...."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "=": (".....", ".....", "#####", ".....", "#####", ".....", "....."),
    "(": ("...#.", "..#..", ".#...", ".#...", ".#...", "..#..", "...#."),
    ")": (".#...", "..#..", "...#.", "...#.", "...#.", "..#..", ".#..."),
    "*": (".....", "#.#.#", ".###.", "#####", ".###.", "#.#.#", "....."),
    "#": (".#.#.", ".#.#.", "#####", ".#.#.", "#####", ".#.#.", ".#.#."),
    "<": ("...#.", "..#..", ".#...", "#....", ".#...", "..#..", "...#."),
    ">": (".#...", "..#..", "...#.", "....#", "...#.", "..#..", ".#..."),
    "&": (".##..", "#..#.", "#.#..", ".#...", "#.#.#", "#..#.", ".##.#"),
}


def hex_rgb(value: str) -> RGB:
    text = value.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def mix(a: RGB, b: RGB, ratio: float) -> RGB:
    ratio = max(0.0, min(1.0, ratio))
    return (
        int(round(a[0] + (b[0] - a[0]) * ratio)),
        int(round(a[1] + (b[1] - a[1]) * ratio)),
        int(round(a[2] + (b[2] - a[2]) * ratio)),
    )


def encode_png(width: int, height: int, pixels: bytes | bytearray) -> bytes:
    if len(pixels) != width * height * 3:
        raise ValueError("pixel buffer has the wrong size")
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter type: None
        raw.extend(pixels[y * stride : (y + 1) * stride])

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def png_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


class Canvas:
    def __init__(self, width: int, height: int, background: RGB = (0, 0, 0)) -> None:
        self.width = width
        self.height = height
        self.pixels = bytearray(bytes(background) * (width * height))

    def set_pixel(self, x: int, y: int, color: RGB) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            index = (y * self.width + x) * 3
            self.pixels[index : index + 3] = bytes(color)

    def blend_pixel(self, x: int, y: int, color: RGB, alpha: float) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            index = (y * self.width + x) * 3
            old = (self.pixels[index], self.pixels[index + 1], self.pixels[index + 2])
            self.pixels[index : index + 3] = bytes(mix(old, color, alpha))

    def fill_rect(self, x: int, y: int, w: int, h: int, color: RGB, alpha: float = 1.0) -> None:
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.width, x + w), min(self.height, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        if alpha >= 1.0:
            row = bytes(color) * (x1 - x0)
            for yy in range(y0, y1):
                start = (yy * self.width + x0) * 3
                self.pixels[start : start + len(row)] = row
        else:
            for yy in range(y0, y1):
                for xx in range(x0, x1):
                    self.blend_pixel(xx, yy, color, alpha)

    def vertical_gradient(self, top: RGB, bottom: RGB) -> None:
        for y in range(self.height):
            row = bytes(mix(top, bottom, y / max(1, self.height - 1))) * self.width
            start = y * self.width * 3
            self.pixels[start : start + len(row)] = row

    def circle(self, cx: float, cy: float, radius: float, color: RGB, alpha: float = 1.0) -> None:
        r2 = radius * radius
        for y in range(max(0, int(cy - radius - 1)), min(self.height, int(cy + radius + 2))):
            for x in range(max(0, int(cx - radius - 1)), min(self.width, int(cx + radius + 2))):
                dx, dy = x + 0.5 - cx, y + 0.5 - cy
                if dx * dx + dy * dy <= r2:
                    if alpha >= 1.0:
                        self.set_pixel(x, y, color)
                    else:
                        self.blend_pixel(x, y, color, alpha)

    def rounded_rect(self, x: int, y: int, w: int, h: int, radius: int, color: RGB, alpha: float = 1.0) -> None:
        r = max(0, min(radius, w // 2, h // 2))
        r2 = r * r
        for yy in range(y, y + h):
            if yy < 0 or yy >= self.height:
                continue
            for xx in range(x, x + w):
                if xx < 0 or xx >= self.width:
                    continue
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
                if alpha >= 1.0:
                    self.set_pixel(xx, yy, color)
                else:
                    self.blend_pixel(xx, yy, color, alpha)

    def draw_bitmap(
        self,
        x: int,
        y: int,
        rows: Sequence[str],
        scale: int,
        color: RGB,
        shadow: RGB | None = None,
        shadow_offset: tuple[int, int] = (0, 0),
        alpha: float = 1.0,
    ) -> None:
        if shadow is not None:
            sx, sy = x + shadow_offset[0], y + shadow_offset[1]
            for ry, row in enumerate(rows):
                for rx, ch in enumerate(row):
                    if ch != ".":
                        self.fill_rect(sx + rx * scale, sy + ry * scale, scale, scale, shadow, alpha=alpha)
        for ry, row in enumerate(rows):
            for rx, ch in enumerate(row):
                if ch != ".":
                    self.fill_rect(x + rx * scale, y + ry * scale, scale, scale, color, alpha=alpha)

    def text_width(self, text: str, scale: int, spacing: int = 1) -> int:
        if not text:
            return 0
        return (len(text) * 5 + (len(text) - 1) * spacing) * scale

    def draw_text(
        self,
        x: int,
        y: int,
        text: str,
        color: RGB,
        scale: int = 2,
        spacing: int = 1,
        shadow: RGB | None = None,
        shadow_offset: tuple[int, int] = (1, 1),
        align: str = "left",
        alpha: float = 1.0,
    ) -> None:
        upper = text.upper()
        width = self.text_width(upper, scale, spacing)
        if align == "center":
            x = x - width // 2
        elif align == "right":
            x = x - width
        if shadow is not None:
            self._draw_text_raw(x + shadow_offset[0] * scale, y + shadow_offset[1] * scale, upper, shadow, scale, spacing, alpha)
        self._draw_text_raw(x, y, upper, color, scale, spacing, alpha)

    def _draw_text_raw(self, x: int, y: int, text: str, color: RGB, scale: int, spacing: int, alpha: float) -> None:
        cursor = x
        for ch in text:
            glyph = FONT_5X7.get(ch, FONT_5X7["?"])
            for gy, row in enumerate(glyph):
                for gx, cell in enumerate(row):
                    if cell == "#":
                        self.fill_rect(cursor + gx * scale, y + gy * scale, scale, scale, color, alpha)
            cursor += (5 + spacing) * scale

    def to_png(self) -> bytes:
        return encode_png(self.width, self.height, self.pixels)


def generate_app_icon(spec: dict, size: int = 192) -> bytes:
    """Pixel-art app icon from a demo app spec."""
    bg1, bg2 = hex_rgb(spec["colors"][0]), hex_rgb(spec["colors"][1])
    accent = hex_rgb(spec["colors"][2])
    fg = hex_rgb(spec["colors"][3])
    ink = mix(bg2, (0, 0, 0), 0.55)
    canvas = Canvas(size, size)
    canvas.vertical_gradient(bg1, bg2)
    unit = size / 192.0

    # Subtle CRT scanlines + diagonal glow.
    for y in range(0, size, max(2, int(8 * unit))):
        canvas.fill_rect(0, y, size, max(1, int(2 * unit)), (0, 0, 0), alpha=0.06)
    canvas.circle(size * 0.82, size * 0.18, size * 0.36, accent, alpha=0.22)
    canvas.circle(size * 0.12, size * 0.9, size * 0.28, fg, alpha=0.08)

    # Pixel frame markers.
    m = int(14 * unit)
    arm = int(18 * unit)
    thick = max(2, int(5 * unit))
    for (x, y, w, h) in (
        (m, m, arm, thick),
        (m, m, thick, arm),
        (size - m - arm, m, arm, thick),
        (size - m - thick, m, thick, arm),
        (m, size - m - thick, arm, thick),
        (m, size - m - arm, thick, arm),
        (size - m - arm, size - m - thick, arm, thick),
        (size - m - thick, size - m - arm, thick, arm),
    ):
        canvas.fill_rect(x, y, w, h, fg, alpha=0.35)

    glyph = spec.get("glyph") or ["########"] * 8
    scale = max(8, int(size * 0.085))
    gx = (size - len(glyph[0]) * scale) // 2
    gy = (size - len(glyph) * scale) // 2 - int(8 * unit)
    offset = max(3, int(size * 0.028))
    canvas.draw_bitmap(gx, gy, glyph, scale, fg, shadow=ink, shadow_offset=(offset, offset))

    # Bottom accent bars.
    bar_y = size - int(30 * unit)
    canvas.fill_rect(int(24 * unit), bar_y, int(46 * unit), max(3, int(7 * unit)), accent)
    canvas.fill_rect(int(78 * unit), bar_y, int(14 * unit), max(3, int(7 * unit)), fg, alpha=0.8)
    canvas.fill_rect(int(98 * unit), bar_y, int(8 * unit), max(3, int(7 * unit)), accent, alpha=0.7)
    return canvas.to_png()


def generate_screenshot(spec: dict, index: int = 0, width: int = 320, height: int = 568) -> bytes:
    """Original placeholder screenshot in a retro handheld UI style."""
    bg1, bg2 = hex_rgb(spec["colors"][0]), hex_rgb(spec["colors"][1])
    accent = hex_rgb(spec["colors"][2])
    fg = hex_rgb(spec["colors"][3])
    ink = (18, 20, 34)
    paper = (247, 240, 223)
    canvas = Canvas(width, height)
    canvas.vertical_gradient(mix(bg1, ink, 0.35), mix(bg2, ink, 0.6))
    # Scanlines.
    for y in range(0, height, 4):
        canvas.fill_rect(0, y, width, 1, (0, 0, 0), alpha=0.07)
    # Decorative circles.
    canvas.circle(width - 20, 96 + index * 22, 82, accent, alpha=0.25)
    canvas.circle(18, height - 110, 100, fg, alpha=0.07)

    # Status bar.
    canvas.draw_text(14, 13, "9:41", fg, scale=2)
    canvas.fill_rect(width - 66, 14, 42, 14, fg, alpha=0.25)
    canvas.fill_rect(width - 63, 17, 26 - index * 4, 8, fg, alpha=0.9)
    canvas.fill_rect(width - 20, 18, 8, 6, accent)

    # App title.
    name = spec.get("short_title") or spec["title"]
    canvas.draw_text(width // 2, 48, name, paper, scale=3, shadow=ink, shadow_offset=(2, 2), align="center")
    canvas.draw_text(width // 2, 78, spec.get("tagline", "DEMO RETROSTORE"), accent, scale=1, align="center")

    # Main retro window.
    win_x, win_y, win_w, win_h = 20, 104 + index * 6, width - 40, 268
    canvas.fill_rect(win_x + 7, win_y + 7, win_w, win_h, (0, 0, 0), alpha=0.35)
    canvas.rounded_rect(win_x, win_y, win_w, win_h, 10, paper)
    canvas.rounded_rect(win_x, win_y, win_w, 26, 10, accent)
    canvas.fill_rect(win_x, win_y + 16, win_w, 10, accent)
    for i in range(3):
        canvas.circle(win_x + 17 + i * 15, win_y + 13, 4.5, ink if i else paper)
    canvas.draw_text(win_x + win_w - 12, win_y + 8, "ECRAN %d" % (index + 1), ink, scale=1, align="right")

    # Inner panel.
    inner_x, inner_y, inner_w, inner_h = win_x + 16, win_y + 42, win_w - 32, 150
    canvas.rounded_rect(inner_x, inner_y, inner_w, inner_h, 8, mix(bg1, bg2, 0.5))
    for yy in range(inner_y, inner_y + inner_h, 5):
        canvas.fill_rect(inner_x, yy, inner_w, 1, (255, 255, 255), alpha=0.05)
    glyph = spec.get("glyph") or ["########"] * 8
    scale = 11
    gx = width // 2 - len(glyph[0]) * scale // 2
    gy = inner_y + (inner_h - len(glyph) * scale) // 2 - 2
    canvas.draw_bitmap(gx + 8, gy + 8, glyph, scale, (0, 0, 0), alpha=0.35)
    canvas.draw_bitmap(gx, gy, glyph, scale, fg)
    # Stars / pixels around glyph, deterministic from index.
    for i in range(8):
        px = inner_x + 12 + ((i * 53 + index * 29 + len(spec["title"]) * 7) % (inner_w - 24))
        py = inner_y + 12 + ((i * 31 + index * 17) % (inner_h - 24))
        canvas.fill_rect(px, py, 4, 4, accent if i % 2 else paper, alpha=0.8)

    # Text and fake buttons below the window.
    lines = spec.get("screens") or ["APPUYEZ POUR COMMENCER", "VOTRE AVENTURE RETRO"]
    line = lines[index % len(lines)]
    canvas.draw_text(width // 2, win_y + win_h + 20, line, paper, scale=2, shadow=ink, align="center")

    btn_y = height - 94
    canvas.rounded_rect(48 + 5, btn_y + 5, width - 96, 38, 12, (0, 0, 0), alpha=0.4)
    canvas.rounded_rect(48, btn_y, width - 96, 38, 12, accent)
    btn_label = "JOUER" if index == 0 else "CONTINUER"
    canvas.draw_text(width // 2, btn_y + 12, btn_label, ink, scale=2, align="center")

    canvas.draw_text(width // 2, height - 36, "RETROSTORE - DEMO", fg, scale=1, align="center", alpha=0.75)
    return canvas.to_png()


def generate_logo_icon(size: int = 180) -> bytes:
    """Retro cassette logo used for apple-touch-icon / favicon / header."""
    canvas = Canvas(size, size)
    ink = hex_rgb("#0e1224")
    deep = hex_rgb("#1b2342")
    orange = hex_rgb("#ff6b3d")
    orange_dark = hex_rgb("#c94724")
    cream = hex_rgb("#f7f0df")
    mint = hex_rgb("#4fe0bd")
    canvas.vertical_gradient(deep, ink)
    u = size / 180.0

    def s(v: float) -> int:
        return int(round(v * u))

    # Pixel corner accents.
    canvas.fill_rect(s(12), s(12), s(22), s(6), mint)
    canvas.fill_rect(s(12), s(12), s(6), s(22), mint)
    canvas.fill_rect(size - s(34), size - s(18), s(22), s(6), orange)
    canvas.fill_rect(size - s(18), size - s(34), s(6), s(22), orange)

    # Cassette shadow + body.
    bx, by, bw, bh = s(24), s(42), s(132), s(96)
    canvas.rounded_rect(bx + s(5), by + s(6), bw, bh, s(12), (0, 0, 0), alpha=0.35)
    canvas.rounded_rect(bx, by, bw, bh, s(12), orange)
    canvas.rounded_rect(bx, by + bh - s(10), bw, s(10), s(6), orange_dark)

    # Label strip.
    lx, ly, lw, lh = s(40), s(52), s(100), s(28)
    canvas.rounded_rect(lx, ly, lw, lh, s(5), cream)
    if size >= 120:
        canvas.draw_text(size // 2, ly + s(7), "RS", ink, scale=max(1, s(2)), spacing=2, align="center")
    else:
        canvas.fill_rect(lx + s(12), ly + s(11), lw - s(24), s(5), ink)
    canvas.fill_rect(lx + s(8), ly + lh - s(6), s(24), s(3), orange)
    canvas.fill_rect(lx + lw - s(32), ly + lh - s(6), s(24), s(3), mint)

    # Reels.
    for cx in (s(62), s(118)):
        canvas.circle(cx, s(105), s(21), ink)
        canvas.circle(cx, s(105), s(15), cream, alpha=0.16)
        canvas.circle(cx, s(105), s(7), mint)
        canvas.circle(cx, s(105), s(2.5), ink)

    # Bottom trapezoid window.
    wy = s(128)
    canvas.fill_rect(s(70), wy, s(40), s(4), ink, alpha=0.55)
    canvas.fill_rect(s(82), wy + s(6), s(16), s(3), ink, alpha=0.35)
    return canvas.to_png()


def generate_placeholder_icon(size: int = 192) -> bytes:
    canvas = Canvas(size, size)
    top = hex_rgb("#2b3350")
    bottom = hex_rgb("#181d31")
    muted = hex_rgb("#8d97b5")
    cream = hex_rgb("#f7f0df")
    canvas.vertical_gradient(top, bottom)
    for y in range(0, size, max(2, size // 24)):
        canvas.fill_rect(0, y, size, 1, (0, 0, 0), alpha=0.10)
    canvas.rounded_rect(size // 2 - size * 38 // 100, size // 2 - size * 30 // 100, size * 76 // 100, size * 60 // 100, size // 14, muted, alpha=0.28)
    canvas.rounded_rect(size // 2 - size * 30 // 100, size // 2 - size * 18 // 100, size * 26 // 100, size * 22 // 100, size // 30, cream, alpha=0.55)
    canvas.rounded_rect(size // 2 + size * 4 // 100, size // 2 - size * 18 // 100, size * 26 // 100, size * 22 // 100, size // 30, cream, alpha=0.55)
    canvas.draw_text(size // 2, size // 2 + size * 12 // 100, "?", cream, scale=max(3, size // 24), align="center")
    return canvas.to_png()
