"""Pure-Python IPA inspection: Info.plist, icons and Mach-O architectures.

An .ipa is a ZIP archive:

    Payload/<Name>.app/Info.plist
    Payload/<Name>.app/<CFBundleExecutable>   (Mach-O, possibly a fat binary)
    Payload/<Name>.app/AppIcon*.png

The inspector never extracts files to disk and never executes anything.
"""

from __future__ import annotations

import io
import os
import plistlib
import re
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from .models import InspectionSummary
from .util import (
    TARGET_IOS,
    describe_compat,
    is_compatible_ios9,
    normalize_architectures,
    sniff_image_type,
)

# Mach-O / fat constants
FAT_MAGIC = 0xCAFEBABE
FAT_CIGAM = 0xBEBAFECA
FAT_MAGIC_64 = 0xCAFEBABF
FAT_CIGAM_64 = 0xBFBAFECA
CPU_TYPE_ARM = 12
CPU_TYPE_ARM64 = 0x0100000C
CPU_TYPE_X86 = 7
CPU_TYPE_X86_64 = 0x01000007

_TIMES = ("CPU_TYPE_ARM",)
_ARM_SUBTYPES = {
    6: "armv6",
    7: "armv5",
    9: "armv7",
    10: "armv7",
    11: "armv7s",
    12: "armv7k",
    13: "armv8",
    14: "armv6",
}


class IpaError(Exception):
    """Base class for IPA inspection failures."""


class IpaFormatError(IpaError):
    """The file is not a ZIP, has no usable Info.plist, or is corrupt."""


def _arch_name(cputype: int, cpusubtype: int) -> str:
    subtype = cpusubtype & 0x00FFFFFF
    if cputype == CPU_TYPE_ARM:
        return _ARM_SUBTYPES.get(subtype, "armv7" if subtype == 0 else "arm-unknown")
    if cputype == CPU_TYPE_ARM64:
        return "arm64e" if subtype == 2 else "arm64"
    if cputype == CPU_TYPE_X86:
        return "i386"
    if cputype == CPU_TYPE_X86_64:
        return "x86_64"
    return f"cpu-{cputype:#x}"


def _thin_arch(data: bytes) -> str | None:
    if len(data) < 12:
        return None
    magic = data[:4]
    if magic in (b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf"):
        endian = ">"
    elif magic in (b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe"):
        endian = "<"
    else:
        return None
    cputype, cpusubtype = struct.unpack_from(endian + "II", data, 4)
    return _arch_name(cputype, cpusubtype)


def detect_macho_architectures(data: bytes) -> list[str]:
    """Return normalised architecture labels found in a Mach-O header/binary.

    Supports thin 32/64-bit Mach-O and FAT (universal) archives, including
    little-endian FAT_CIGAM headers. Only the header needs to be present, so a
    short prefix (e.g. 64 KiB read from the ZIP) is enough.
    """
    if len(data) < 8:
        return []
    magic_be = struct.unpack_from(">I", data, 0)[0]
    archs: list[str] = []
    if magic_be in (FAT_MAGIC, FAT_MAGIC_64):
        endian = ">"
        is64 = magic_be == FAT_MAGIC_64
    elif magic_be in (FAT_CIGAM, FAT_CIGAM_64):
        endian = "<"
        is64 = magic_be == FAT_CIGAM_64
    else:
        thin = _thin_arch(data)
        return normalize_architectures([thin] if thin else [])

    nfat = struct.unpack_from(endian + "I", data, 4)[0]
    if nfat == 0 or nfat > 64:
        return []
    entry_size = 32 if is64 else 20
    offset = 8
    for _ in range(nfat):
        if offset + 8 > len(data):
            break
        cputype, cpusubtype = struct.unpack_from(endian + "II", data, offset)
        archs.append(_arch_name(cputype, cpusubtype))
        offset += entry_size
    return normalize_architectures(archs)


def image_dimensions(data: bytes | None) -> tuple[int, int]:
    """Best-effort PNG/JPEG dimension reader for icon scoring."""
    if not data or len(data) < 4:
        return 0, 0
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return struct.unpack_from(">II", data, 16)
    if data[:2] == b"\xff\xd8":
        index = 2
        while index + 9 < len(data):
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
                index += 2
                continue
            if index + 4 > len(data):
                break
            seg_len = struct.unpack_from(">H", data, index + 2)[0]
            if seg_len < 2:
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if index + 9 <= len(data):
                    height, width = struct.unpack_from(">HH", data, index + 5)
                    return width, height
                break
            index += 2 + seg_len
    return 0, 0


@dataclass
class IpaInspection:
    bundle_id: str | None = None
    name: str | None = None
    display_name: str | None = None
    version: str | None = None
    build: str | None = None
    min_ios: str | None = None
    device_family: list[int] = field(default_factory=list)
    executable: str | None = None
    executable_found: bool = False
    architectures: list[str] = field(default_factory=list)
    icon_bytes: bytes | None = None
    icon_filename: str | None = None
    icon_content_type: str | None = None
    file_size: int | None = None
    icon_count_scanned: int = 0

    def is_compatible(self, target_ios: str = TARGET_IOS) -> bool:
        return is_compatible_ios9(self.architectures, self.min_ios, target_ios)

    def compatibility_note(self, target_ios: str = TARGET_IOS) -> str:
        return describe_compat(self.architectures, self.min_ios, target_ios)

    def to_summary(self, target_ios: str = TARGET_IOS, file_size: int | None = None) -> InspectionSummary:
        return InspectionSummary(
            bundle_id=self.bundle_id,
            name=self.display_name or self.name,
            version=self.version,
            build=self.build,
            min_ios=self.min_ios,
            device_family=list(self.device_family),
            architectures=list(self.architectures),
            executable=self.executable,
            icon_found=self.icon_bytes is not None,
            icon_bytes=len(self.icon_bytes) if self.icon_bytes else None,
            file_size=file_size if file_size is not None else self.file_size,
        )


def _as_str(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (str, int, float)):
        text = str(value).strip()
        return text or None
    return None


def _device_family(value: object) -> list[int]:
    if isinstance(value, (list, tuple)):
        result: list[int] = []
        for item in value:
            try:
                result.append(int(item))
            except (TypeError, ValueError):
                continue
        return result
    return []


def _find_info_plist(names: list[str]) -> str | None:
    candidates = [
        n
        for n in names
        if n.endswith(".app/Info.plist") and not n.startswith("__MACOSX/") and not n.endswith("/._Info.plist")
    ]
    if not candidates:
        return None
    # Prefer the shallowest .app bundle (the main app, not a Watch/extension app).
    candidates.sort(key=lambda n: (n.count("/"), len(n)))
    return candidates[0]


def _icon_plist_names(info: dict) -> list[str]:
    names: list[str] = []

    def add(value: object) -> None:
        if isinstance(value, str):
            if value.strip():
                names.append(value.strip())
        elif isinstance(value, (list, tuple)):
            for item in value:
                add(item)

    for icon_key in ("CFBundleIcons", "CFBundleIcons~ipad"):
        icons = info.get(icon_key)
        if isinstance(icons, dict):
            primary = icons.get("CFBundlePrimaryIcon")
            if isinstance(primary, dict):
                add(primary.get("CFBundleIconFiles"))
                add(primary.get("CFBundleIconName"))
    for key in ("CFBundleIconFiles", "CFBundleIconFiles~ipad", "CFBundleIconFile"):
        add(info.get(key))
    return names


def _select_icon(zf: zipfile.ZipFile, prefix: str, names: list[str], info: dict, max_bytes: int = 6 * 1024 * 1024) -> tuple[bytes | None, str | None, str | None, int]:
    top_level = [n for n in names if n.startswith(prefix) and "/" not in n[len(prefix) :] and not n.endswith("/")]
    appicon_re = re.compile(r"(?:^|[/~])appicon[^/]*\.(?:png|jpe?g)$", re.IGNORECASE)
    icon_re = re.compile(r"icon[^/]*\.(?:png|jpe?g)$", re.IGNORECASE)

    candidates: list[str] = []
    for name in top_level:
        if appicon_re.search("/" + name[len(prefix) :]):
            candidates.append(name)
    # Names referenced explicitly in Info.plist (old iOS 3-6 style).
    for base in _icon_plist_names(info):
        stem = base.rsplit(".", 1)[0] if base.lower().endswith((".png", ".jpg", ".jpeg")) else base
        for name in top_level:
            filename = name[len(prefix) :]
            fname_stem = filename.rsplit(".", 1)[0]
            if fname_stem == stem or fname_stem.startswith(stem + "@") or fname_stem.startswith(stem + "~") or fname_stem == stem + "_small":
                if name not in candidates:
                    candidates.append(name)
    if not candidates:
        for name in top_level:
            if icon_re.search("/" + name[len(prefix) :]):
                candidates.append(name)
    if not candidates:
        # iTunesArtwork sits at the archive root in old IPAs.
        for name in ("iTunesArtwork", "iTunesArtwork@2x"):
            if name in names:
                candidates.append(name)
    if not candidates:
        return None, None, None, 0

    best: tuple[tuple[int, int, int], str, bytes, str] | None = None
    scanned = 0
    for name in candidates:
        try:
            info_zip = zf.getinfo(name)
        except KeyError:
            continue
        if info_zip.file_size <= 0 or info_zip.file_size > max_bytes:
            continue
        scanned += 1
        try:
            data = zf.read(name)
        except Exception:
            continue
        mime = sniff_image_type(data)
        if not mime:
            continue
        width, height = image_dimensions(data)
        prefer_appicon = 1 if "appicon" in name.lower() else 0
        score = (width * height, prefer_appicon, len(data))
        if best is None or score > best[0]:
            best = (score, name.rsplit("/", 1)[-1], data, mime)
    if best is None:
        return None, None, None, scanned
    return best[2], best[1], best[3], scanned


def inspect_ipa(source: str | os.PathLike[str] | bytes | BinaryIO, *, verify_crc: bool = True) -> IpaInspection:
    """Inspect an IPA given as a path, bytes, or binary file object."""
    file_size: int | None = None
    if isinstance(source, (str, os.PathLike)):
        path = Path(source)
        try:
            file_size = path.stat().st_size
        except OSError as exc:
            raise IpaFormatError(f"IPA introuvable : {exc}") from exc
        stream: object = path
    elif isinstance(source, (bytes, bytearray)):
        file_size = len(source)
        stream = io.BytesIO(bytes(source))
    else:
        stream = source
        try:
            current = source.tell()
            source.seek(0, os.SEEK_END)
            file_size = source.tell()
            source.seek(current)
        except Exception:
            file_size = None

    try:
        zf = zipfile.ZipFile(stream, "r")  # type: ignore[arg-type]
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise IpaFormatError("Fichier IPA illisible : archive ZIP invalide ou tronquée.") from exc

    with zf:
        names = zf.namelist()
        info_path = _find_info_plist(names)
        if info_path is None:
            raise IpaFormatError("Info.plist de l'application introuvable dans l'IPA (Payload/*.app/Info.plist).")
        prefix = info_path[: -len("Info.plist")]

        if verify_crc:
            try:
                bad = zf.testzip()
            except (zipfile.BadZipFile, OSError, EOFError, ValueError) as exc:
                raise IpaFormatError("Archive IPA corrompue : contrôle CRC impossible.") from exc
            if bad is not None:
                raise IpaFormatError(f"Archive IPA corrompue : CRC invalide pour « {bad} ».")

        try:
            plist_data = zf.read(info_path)
            info = plistlib.loads(plist_data)
        except Exception as exc:
            raise IpaFormatError("Info.plist illisible ou mal formé.") from exc
        if not isinstance(info, dict):
            raise IpaFormatError("Info.plist invalide : un dictionnaire est attendu.")

        name = _as_str(info.get("CFBundleDisplayName")) or _as_str(info.get("CFBundleName")) or _as_str(info.get("CFBundleExecutable"))
        executable = _as_str(info.get("CFBundleExecutable"))
        architectures: list[str] = []
        executable_found = False
        if executable:
            exe_path = prefix + executable
            try:
                with zf.open(exe_path, "r") as handle:
                    header = handle.read(65536)
                executable_found = True
                architectures = detect_macho_architectures(header)
            except KeyError:
                executable_found = False
            except Exception:
                executable_found = False

        icon_bytes, icon_filename, icon_mime, scanned = _select_icon(zf, prefix, names, info)

    return IpaInspection(
        bundle_id=_as_str(info.get("CFBundleIdentifier")),
        name=_as_str(info.get("CFBundleName")),
        display_name=name,
        version=_as_str(info.get("CFBundleShortVersionString")) or _as_str(info.get("CFBundleVersion")),
        build=_as_str(info.get("CFBundleVersion")),
        min_ios=_as_str(info.get("MinimumOSVersion")),
        device_family=_device_family(info.get("UIDeviceFamily")),
        executable=executable,
        executable_found=executable_found,
        architectures=architectures,
        icon_bytes=icon_bytes,
        icon_filename=icon_filename,
        icon_content_type=icon_mime,
        file_size=file_size,
        icon_count_scanned=scanned,
    )
