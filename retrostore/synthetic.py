"""Synthetic, harmless IPA packages used by the Demo provider and tests.

These archives contain a plist, a fake Mach-O header and a generated PNG icon.
They are not installable software: the executable is only a 32-byte header so
RetroStore's inspector can report the architecture.
"""

from __future__ import annotations

import io
import plistlib
import struct
import zipfile
from typing import Any

from .pngtools import generate_app_icon

_FAT_MAGIC = 0xCAFEBABE
_FAT_CIGAM = 0xBEBAFECA
_MH_MAGIC = 0xFEEDFACE
_MH_CIGAM = 0xCEFAEDFE
_MH_MAGIC_64 = 0xFEEDFACF
_MH_CIGAM_64 = 0xCFFAEDFE
_CPU_TYPE_ARM = 12
_CPU_TYPE_ARM64 = 0x0100000C
_ARM_SUBTYPES = {"armv6": 6, "armv7": 9, "armv7s": 11, "armv7k": 12}

_FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def _cpu_for(arch: str) -> tuple[int, int]:
    arch = arch.lower()
    if arch in _ARM_SUBTYPES:
        return _CPU_TYPE_ARM, _ARM_SUBTYPES[arch]
    if arch == "arm64e":
        return _CPU_TYPE_ARM64, 2
    if arch == "arm64":
        return _CPU_TYPE_ARM64, 0
    raise ValueError(f"unsupported synthetic architecture: {arch}")


def synth_macho_header(architectures: list[str]) -> bytes:
    """Return a minimal FAT Mach-O header advertising the given slices."""
    if not architectures:
        raise ValueError("at least one architecture is required")
    archs = [_cpu_for(a) for a in architectures]
    if len(archs) == 1:
        cputype, subtype = archs[0]
        if cputype == _CPU_TYPE_ARM64:
            return struct.pack("<IIIIIIII", _MH_MAGIC_64, cputype, subtype, 2, 0, 0, 0, 0)
        return struct.pack("<IIIIIII", _MH_MAGIC, cputype, subtype, 2, 0, 0, 0)
    # Universal binary: fat header + one 20-byte fat_arch entry per slice.
    # Offsets/sizes are fake but plausible; no code is ever executed.
    out = io.BytesIO()
    out.write(struct.pack(">II", _FAT_MAGIC, len(archs)))
    offset = 0x1000
    for cputype, subtype in archs:
        out.write(struct.pack(">IIIII", cputype, subtype, offset, 0x1000, 12))
        offset += 0x1000
    return out.getvalue()


def synth_thin_macho(arch: str) -> bytes:
    """A thin (non-fat) little-endian Mach-O header for tests."""
    cputype, subtype = _cpu_for(arch)
    if cputype == _CPU_TYPE_ARM64:
        return struct.pack("<IIIIIIII", _MH_MAGIC_64, cputype, subtype, 2, 0, 0, 0, 0)
    return struct.pack("<IIIIIII", _MH_MAGIC, cputype, subtype, 2, 0, 0, 0)


def fat_swap_header(arch: str) -> bytes:
    """Byte-swapped (FAT_CIGAM) universal header for parser tests.

    FAT_CIGAM is stored as the big-endian bytes BE BA FE CA, with the fat_arch
    fields themselves in little-endian order.
    """
    cputype, subtype = _cpu_for(arch)
    return b"\xbe\xba\xfe\xca" + struct.pack("<IIIIII", 1, cputype, subtype, 0x1000, 0x1000, 12)


def make_synthetic_ipa(
    *,
    bundle_id: str = "fr.retrostore.synthetic.test",
    name: str = "Synthetic App",
    version: str = "1.0.0",
    min_ios: str = "8.0",
    architectures: list[str] | None = None,
    device_family: list[int] | None = None,
    icon_png: bytes | None = None,
    extra_entries: dict[str, bytes] | None = None,
    include_executable: bool = True,
    plist_extra: dict[str, Any] | None = None,
) -> bytes:
    """Build a valid synthetic IPA archive in memory."""
    archs = architectures if architectures is not None else ["armv7"]
    family = device_family if device_family is not None else [1, 2]
    executable = "SyntheticApp"
    info: dict[str, Any] = {
        "CFBundleIdentifier": bundle_id,
        "CFBundleName": name,
        "CFBundleDisplayName": name,
        "CFBundleExecutable": executable,
        "CFBundleShortVersionString": version,
        "CFBundleVersion": "42",
        "MinimumOSVersion": min_ios,
        "UIDeviceFamily": family,
    }
    if plist_extra:
        info.update(plist_extra)
    icon = icon_png if icon_png is not None else generate_app_icon(
        {
            "title": name,
            "colors": ["#3b82f6", "#172554", "#facc15", "#ffffff"],
            "glyph": ["..####..", ".#....#.", "#..##..#", "#.#..#.#", "#.#..#.#", "#..##..#", ".#....#.", "..####.."],
        }
    )
    prefix = f"Payload/{name.replace(' ', '')}.app/"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        def write(arcname: str, data: bytes) -> None:
            zi = zipfile.ZipInfo(arcname, date_time=_FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, data)

        write(prefix + "Info.plist", plistlib.dumps(info, fmt=plistlib.FMT_XML))
        if include_executable and archs:
            write(prefix + executable, synth_macho_header(archs) + b"\x00" * 64)
        write(prefix + "AppIcon60x60@2x.png", icon)
        for arcname, data in (extra_entries or {}).items():
            write(arcname, data)
    return buf.getvalue()
