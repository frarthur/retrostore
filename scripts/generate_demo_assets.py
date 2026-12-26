#!/usr/bin/env python3
"""Regenerate RetroStore's original placeholder assets (demo icons/screens, logo, favicon).

Usage:  .venv/bin/python scripts/generate_demo_assets.py
All images are procedurally drawn by retrostore.pngtools (no third-party art).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from retrostore.pngtools import (  # noqa: E402
    generate_app_icon,
    generate_logo_icon,
    generate_placeholder_icon,
    generate_screenshot,
)


def main() -> int:
    static = ROOT / "retrostore" / "static"
    icons_dir = static / "demo" / "icons"
    screens_dir = static / "demo" / "screens"
    img_dir = static / "img"
    for path in (icons_dir, screens_dir, img_dir):
        path.mkdir(parents=True, exist_ok=True)

    specs = json.loads((ROOT / "retrostore" / "demo_apps.json").read_text(encoding="utf-8"))["apps"]
    for spec in specs:
        slug = spec["slug"]
        (icons_dir / f"{slug}.png").write_bytes(generate_app_icon(spec))
        for index in range(2):
            (screens_dir / f"{slug}-{index + 1}.png").write_bytes(generate_screenshot(spec, index))

    for size in (57, 76, 120, 152, 180, 192, 512):
        (img_dir / f"icon-{size}.png").write_bytes(generate_logo_icon(size))
    (img_dir / "apple-touch-icon.png").write_bytes(generate_logo_icon(180))
    (img_dir / "apple-touch-icon-152.png").write_bytes(generate_logo_icon(152))
    (img_dir / "apple-touch-icon-120.png").write_bytes(generate_logo_icon(120))
    (img_dir / "apple-touch-icon-76.png").write_bytes(generate_logo_icon(76))
    (img_dir / "apple-touch-icon-57.png").write_bytes(generate_logo_icon(57))
    (img_dir / "favicon.png").write_bytes(generate_logo_icon(57))
    (img_dir / "logo.png").write_bytes(generate_logo_icon(192))
    (img_dir / "placeholder.png").write_bytes(generate_placeholder_icon(192))

    counts = {
        "demo_icons": len(list(icons_dir.glob("*.png"))),
        "demo_screens": len(list(screens_dir.glob("*.png"))),
        "img": len(list(img_dir.glob("*.png"))),
    }
    print("Generated:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
