#!/usr/bin/env python3
"""Validate a built RetroStore.app bundle or RetroStore-<version>.ipa.

Checks performed:
  * Info.plist keys: bundle id, name, version, minimum iOS 9.0, device families,
    armv7 capability, ATS cleartext LAN allowance, status bar, orientations and
    CFBundleIcons / CFBundleIcons~ipad icon lists;
  * every required icon, launch image and tab icon exists with the exact pixel size
    (and RGBA for template tab icons);
  * the executable is a 32-bit armv7 Mach-O (MH_EXECUTE, PIE), built for iOS 9.0,
    not simulator, with cryptid 0, linking UIKit/Foundation/libobjc/libSystem and
    carrying an embedded ldid code signature whose CodeDirectory identifier matches;
  * IPA structure: Payload/RetroStore.app/..., no __MACOSX/.DS_Store/absolute paths.

Usage:
  verify_ios_ipa.py --bundle ios/build/Payload/RetroStore.app
  verify_ios_ipa.py --ipa dist/RetroStore-0.2.0.ipa
  verify_ios_ipa.py --source ios/RetroStore      (Info.plist + resources only)
"""

from __future__ import annotations

import argparse
import os
import plistlib
import struct
import sys
import tempfile
import zipfile

APP_NAME = "RetroStore"
BUNDLE_ID = "com.frarthur.retrostore"
MIN_IOS = "9.0"
SDK_VERSION = "9.3.5"

EXPECTED_ICONS = {
    "AppIcon29x29.png": (29, 29),
    "AppIcon29x29@2x.png": (58, 58),
    "AppIcon29x29@3x.png": (87, 87),
    "AppIcon40x40.png": (40, 40),
    "AppIcon40x40@2x.png": (80, 80),
    "AppIcon40x40@3x.png": (120, 120),
    "AppIcon57x57.png": (57, 57),
    "AppIcon57x57@2x.png": (114, 114),
    "AppIcon60x60@2x.png": (120, 120),
    "AppIcon60x60@3x.png": (180, 180),
    "AppIcon72x72.png": (72, 72),
    "AppIcon72x72@2x.png": (144, 144),
    "AppIcon76x76.png": (76, 76),
    "AppIcon76x76@2x.png": (152, 152),
    "iTunesArtwork.png": (512, 512),
    "iTunesArtwork@2x.png": (1024, 1024),
}

EXPECTED_LAUNCH = {
    "Default.png": (320, 480),
    "Default@2x.png": (640, 960),
    "Default-568h@2x.png": (640, 1136),
    "Default-Portrait~ipad.png": (768, 1024),
    "Default-Portrait@2x~ipad.png": (1536, 2048),
    "Default-Landscape~ipad.png": (1024, 768),
    "Default-Landscape@2x~ipad.png": (2048, 1536),
}

EXPECTED_TEMPLATE_ICONS = {
    "TabStore.png": (25, 25),
    "TabStore@2x.png": (50, 50),
    "TabStore@3x.png": (75, 75),
    "TabJobs.png": (25, 25),
    "TabJobs@2x.png": (50, 50),
    "TabJobs@3x.png": (75, 75),
    "TabDevice.png": (25, 25),
    "TabDevice@2x.png": (50, 50),
    "TabDevice@3x.png": (75, 75),
}

REQUIRED_DYLIBS = (
    "/System/Library/Frameworks/UIKit.framework/UIKit",
    "/System/Library/Frameworks/Foundation.framework/Foundation",
    "/usr/lib/libobjc.A.dylib",
    "/usr/lib/libSystem.B.dylib",
)

MH_MAGIC = 0xFEEDFACE
CPU_TYPE_ARM = 12
CPU_SUBTYPE_ARM_V7 = 9
MH_EXECUTE = 2
MH_PIE = 0x200000
LC_LOAD_DYLIB = 0x0C
LC_CODE_SIGNATURE = 0x1D
LC_ENCRYPTION_INFO = 0x21
LC_VERSION_MIN_IPHONEOS = 0x25
LC_BUILD_VERSION = 0x32
CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
CSMAGIC_CODEDIRECTORY = 0xFADE0C02


class VerifyError(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise VerifyError(message)


def png_info(data: bytes) -> tuple[int, int, int, int]:
    """Return (width, height, bit_depth, color_type) from a PNG IHDR chunk."""
    check(data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG file")
    check(data[12:16] == b"IHDR", "PNG missing IHDR")
    width, height = struct.unpack(">II", data[16:24])
    bit_depth, color_type = data[24], data[25]
    return width, height, bit_depth, color_type


def version_tuple(encoded: int) -> tuple[int, int, int]:
    return ((encoded >> 16) & 0xFFFF, (encoded >> 8) & 0xFF, encoded & 0xFF)


def parse_version(text: str) -> tuple[int, int, int]:
    parts = [int(p) for p in text.split(".")]
    while len(parts) < 3:
        parts.append(0)
    return parts[0], parts[1], parts[2]


def parse_macho(data: bytes) -> dict:
    """Parse the 32-bit little-endian Mach-O header and the load commands we care about."""
    check(len(data) >= 28, "Mach-O file is too small")
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags = struct.unpack_from("<7I", data, 0)
    check(magic == MH_MAGIC, f"not a 32-bit little-endian Mach-O (magic 0x{magic:08x})")
    result = {
        "cputype": cputype,
        "cpusubtype": cpusubtype & 0x00FFFFFF,
        "filetype": filetype,
        "flags": flags,
        "version_min": None,
        "sdk": None,
        "dylibs": [],
        "cryptid": None,
        "code_signature": None,
        "build_version": None,
        "cd_identifier": None,
        "cd_exists": False,
    }
    offset = 28
    end = 28 + sizeofcmds
    check(end <= len(data), "load commands exceed file size")
    for _ in range(ncmds):
        check(offset + 8 <= end, "truncated load command")
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        check(cmdsize >= 8 and offset + cmdsize <= end, "invalid load command size")
        if cmd == LC_VERSION_MIN_IPHONEOS:
            version, sdk = struct.unpack_from("<II", data, offset + 8)
            result["version_min"] = version_tuple(version)
            result["sdk"] = version_tuple(sdk)
        elif cmd == LC_BUILD_VERSION:
            platform, minos, sdk, _ntools = struct.unpack_from("<IIII", data, offset + 8)
            result["build_version"] = (platform, version_tuple(minos), version_tuple(sdk))
        elif cmd == LC_LOAD_DYLIB:
            name_offset = struct.unpack_from("<I", data, offset + 8)[0]
            name_start = offset + name_offset
            name_end = data.find(b"\x00", name_start, offset + cmdsize)
            check(name_end > name_start, "invalid dylib load command")
            result["dylibs"].append(data[name_start:name_end].decode("utf-8", "replace"))
        elif cmd == LC_ENCRYPTION_INFO:
            _cryptoff, _cryptsize, cryptid = struct.unpack_from("<III", data, offset + 8)
            result["cryptid"] = cryptid
        elif cmd == LC_CODE_SIGNATURE:
            dataoff, datasize = struct.unpack_from("<II", data, offset + 8)
            result["code_signature"] = (dataoff, datasize)
        offset += cmdsize

    signature = result["code_signature"]
    if signature is not None:
        dataoff, datasize = signature
        check(dataoff + datasize <= len(data), "code signature exceeds file size")
        blob = data[dataoff : dataoff + datasize]
        check(len(blob) >= 12, "code signature blob too small")
        sb_magic, _sb_length, count = struct.unpack_from(">III", blob, 0)
        if sb_magic == CSMAGIC_EMBEDDED_SIGNATURE:
            for index in range(count):
                _slot_type, slot_off = struct.unpack_from(">II", blob, 12 + index * 8)
                check(slot_off + 8 <= len(blob), "code signature slot out of range")
                blob_magic, blob_len = struct.unpack_from(">II", blob, slot_off)
                if blob_magic == CSMAGIC_CODEDIRECTORY and blob_len >= 44:
                    # CodeDirectory (version >= 0x20100): magic, length, version, flags,
                    # hashOffset, identOffset, ...
                    ident_offset = struct.unpack_from(">I", blob, slot_off + 20)[0]
                    ident_start = slot_off + ident_offset
                    ident_end = blob.find(b"\x00", ident_start, slot_off + blob_len)
                    if ident_end > ident_start:
                        result["cd_identifier"] = blob[ident_start:ident_end].decode("utf-8", "replace")
                        result["cd_exists"] = True
                    break
    return result


def validate_macho(data: bytes) -> dict:
    info = parse_macho(data)
    check(info["cputype"] == CPU_TYPE_ARM, f"CPU type is not ARM (got {info['cputype']})")
    check(info["cpusubtype"] == CPU_SUBTYPE_ARM_V7, f"CPU subtype is not armv7 (got {info['cpusubtype']})")
    check(info["filetype"] == MH_EXECUTE, "Mach-O is not an executable (MH_EXECUTE)")
    check(bool(info["flags"] & MH_PIE), "Mach-O is not position independent (MH_PIE)")
    if info["build_version"] is not None:
        platform, minos, _sdk = info["build_version"]
        check(platform == 2, f"Mach-O platform is not iOS (got {platform})")
        check(minos == parse_version(MIN_IOS), f"minimum iOS is {minos}, expected {parse_version(MIN_IOS)}")
    else:
        check(info["version_min"] == parse_version(MIN_IOS),
              f"LC_VERSION_MIN_IPHONEOS is {info['version_min']}, expected {parse_version(MIN_IOS)}")
        check(info["sdk"] is not None and info["sdk"] >= parse_version(MIN_IOS) and info["sdk"] <= parse_version(SDK_VERSION),
              f"unexpected SDK version {info['sdk']} (expected <= {SDK_VERSION})")
    check(info["cryptid"] == 0, "binary must not be FairPlay-encrypted (cryptid 0)")
    for dylib in REQUIRED_DYLIBS:
        check(dylib in info["dylibs"], f"missing linked library {dylib}")
    for dylib in info["dylibs"]:
        check("Simulator" not in dylib, f"simulator library linked: {dylib}")
    check(info["code_signature"] is not None, "no LC_CODE_SIGNATURE (ldid pseudo-signature) found")
    check(info["cd_exists"], "embedded CodeDirectory not found in code signature")
    check(info["cd_identifier"] == APP_NAME, f"CodeDirectory identifier is {info['cd_identifier']!r}, expected {APP_NAME!r}")
    return info


def validate_info_plist(info: dict, resources_dir: str, expected_version: str | None = None) -> None:
    check(info.get("CFBundleIdentifier") == BUNDLE_ID, f"CFBundleIdentifier must be {BUNDLE_ID}")
    check(info.get("CFBundleExecutable") == APP_NAME, f"CFBundleExecutable must be {APP_NAME}")
    check(info.get("CFBundleDisplayName") == APP_NAME, f"CFBundleDisplayName must be {APP_NAME}")
    check(info.get("CFBundleName") == APP_NAME, f"CFBundleName must be {APP_NAME}")
    check(info.get("CFBundlePackageType") == "APPL", "CFBundlePackageType must be APPL")
    version = info.get("CFBundleShortVersionString", "")
    check(bool(version) and info.get("CFBundleVersion") == version, "CFBundleVersion must equal CFBundleShortVersionString")
    if expected_version is not None:
        check(version == expected_version, f"bundle version {version} != expected {expected_version}")
    check(info.get("MinimumOSVersion") == MIN_IOS, f"MinimumOSVersion must be {MIN_IOS}")
    check(info.get("LSRequiresIPhoneOS") is True, "LSRequiresIPhoneOS must be true")
    check(info.get("UIDeviceFamily") == [1, 2], "UIDeviceFamily must be [1, 2] (iPhone + iPad)")
    check("armv7" in (info.get("UIRequiredDeviceCapabilities") or []), "UIRequiredDeviceCapabilities must include armv7")
    ats = info.get("NSAppTransportSecurity") or {}
    check(ats.get("NSAllowsArbitraryLoads") is True, "NSAppTransportSecurity.NSAllowsArbitraryLoads must be true")
    check(info.get("UIStatusBarStyle") == "UIStatusBarStyleLightContent", "UIStatusBarStyle must be light content")
    check(info.get("UIViewControllerBasedStatusBarAppearance") is False, "UIViewControllerBasedStatusBarAppearance must be false")
    check(len(info.get("UISupportedInterfaceOrientations") or []) >= 3, "iPhone orientations missing")
    check(len(info.get("UISupportedInterfaceOrientations~ipad") or []) >= 4, "iPad orientations missing")

    for key in ("CFBundleIcons", "CFBundleIcons~ipad"):
        icons = info.get(key) or {}
        primary = icons.get("CFBundlePrimaryIcon") or {}
        files = primary.get("CFBundleIconFiles") or []
        check(len(files) > 0, f"{key}.CFBundlePrimaryIcon.CFBundleIconFiles is empty")
        for base in files:
            candidates = [f"{base}.png", f"{base}@2x.png", f"{base}@3x.png"]
            check(any(c in EXPECTED_ICONS for c in candidates), f"{key} references unknown icon base {base!r}")

    for name, (w, h) in EXPECTED_ICONS.items():
        path = os.path.join(resources_dir, name)
        check(os.path.isfile(path), f"missing app icon {name}")
        with open(path, "rb") as fh:
            pw, ph, _depth, _ctype = png_info(fh.read())
        check((pw, ph) == (w, h), f"{name} is {pw}x{ph}, expected {w}x{h}")

    for name, (w, h) in EXPECTED_LAUNCH.items():
        path = os.path.join(resources_dir, name)
        check(os.path.isfile(path), f"missing launch image {name}")
        with open(path, "rb") as fh:
            pw, ph, _depth, _ctype = png_info(fh.read())
        check((pw, ph) == (w, h), f"{name} is {pw}x{ph}, expected {w}x{h}")

    for name, (w, h) in EXPECTED_TEMPLATE_ICONS.items():
        path = os.path.join(resources_dir, name)
        check(os.path.isfile(path), f"missing tab icon {name}")
        with open(path, "rb") as fh:
            pw, ph, depth, ctype = png_info(fh.read())
        check((pw, ph) == (w, h), f"{name} is {pw}x{ph}, expected {w}x{h}")
        check(ctype == 6 and depth == 8, f"{name} must be 8-bit RGBA (color type 6) for template rendering")

    placeholder = os.path.join(resources_dir, "placeholder.png")
    check(os.path.isfile(placeholder), "missing placeholder.png")


def validate_bundle(app_dir: str, expected_version: str | None = None, require_executable: bool = True) -> dict:
    plist_path = os.path.join(app_dir, "Info.plist")
    check(os.path.isfile(plist_path), f"missing {plist_path}")
    with open(plist_path, "rb") as fh:
        info = plistlib.load(fh)
    validate_info_plist(info, app_dir, expected_version=expected_version)
    summary = {
        "bundle_id": info["CFBundleIdentifier"],
        "version": info["CFBundleShortVersionString"],
        "min_ios": info["MinimumOSVersion"],
    }
    if require_executable:
        exe_path = os.path.join(app_dir, info["CFBundleExecutable"])
        check(os.path.isfile(exe_path), f"missing executable {exe_path}")
        check(os.access(exe_path, os.X_OK), "executable is not marked executable")
        with open(exe_path, "rb") as fh:
            data = fh.read()
        macho = validate_macho(data)
        summary.update(
            {
                "arch": "armv7",
                "version_min": macho["version_min"] or (macho["build_version"][1] if macho["build_version"] else None),
                "dylibs": macho["dylibs"],
                "exe_size": len(data),
                "cdhash_identifier": macho["cd_identifier"],
            }
        )
    return summary


def validate_ipa(ipa_path: str, expected_version: str | None = None) -> dict:
    check(os.path.isfile(ipa_path), f"IPA not found: {ipa_path}")
    size = os.path.getsize(ipa_path)
    check(size > 0, "IPA is empty")
    check(zipfile.is_zipfile(ipa_path), "IPA is not a ZIP archive")
    prefix = f"Payload/{APP_NAME}.app/"
    with zipfile.ZipFile(ipa_path) as archive:
        bad = archive.testzip()
        check(bad is None, f"corrupt ZIP entry: {bad}")
        names = archive.namelist()
        check(any(n == prefix + "Info.plist" for n in names), f"missing {prefix}Info.plist")
        check(any(n == prefix + APP_NAME for n in names), f"missing {prefix}{APP_NAME}")
        for name in names:
            check(not name.startswith("/") and ".." not in name.split("/"), f"unsafe path in IPA: {name}")
            check("__MACOSX" not in name and not name.endswith(".DS_Store"), f"junk file in IPA: {name}")
            check(name.startswith("Payload/"), f"unexpected entry outside Payload/: {name}")
        exe_info = archive.getinfo(prefix + APP_NAME)
        check((exe_info.external_attr >> 16) & 0o111 != 0, "executable inside IPA lacks execute permission bits")
        icon_infos = [n for n in names if n.startswith(prefix) and n.lower().endswith(".png")]
        check(len(icon_infos) >= len(EXPECTED_ICONS) + len(EXPECTED_LAUNCH) + len(EXPECTED_TEMPLATE_ICONS) + 1,
              "IPA does not contain all expected PNG resources")
        with tempfile.TemporaryDirectory() as tmp:
            archive.extractall(tmp)
            app_dir = os.path.join(tmp, "Payload", f"{APP_NAME}.app")
            # zipfile.extractall() does not restore Unix permissions; mirror the ZIP mode bits.
            os.chmod(os.path.join(app_dir, APP_NAME), 0o755)
            summary = validate_bundle(app_dir, expected_version=expected_version)
    summary["ipa_size"] = size
    summary["ipa_entries"] = len(names)
    return summary


def print_summary(summary: dict, label: str) -> None:
    print(f"OK {label}")
    print(f"   bundle id : {summary['bundle_id']}  version : {summary['version']}  min iOS : {summary['min_ios']}")
    if "arch" in summary:
        vmin = summary["version_min"]
        vmin_text = ".".join(str(p) for p in vmin) if vmin else "?"
        print(f"   Mach-O    : {summary['arch']} 32-bit, version-min iOS {vmin_text}, {summary['exe_size']} bytes, ldid id {summary['cdhash_identifier']}")
        print(f"   dylibs    : {', '.join(d.split('/')[-1] for d in summary['dylibs'])}")
    if "ipa_size" in summary:
        print(f"   IPA       : {summary['ipa_size']} bytes, {summary['ipa_entries']} entries, Payload/{APP_NAME}.app")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ipa", help="path to a RetroStore-<version>.ipa")
    group.add_argument("--bundle", help="path to a built RetroStore.app directory")
    group.add_argument("--source", help="path to ios/RetroStore (Info.plist + Resources/ only)")
    parser.add_argument("--expect-version", help="expected CFBundleShortVersionString")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    try:
        if args.ipa:
            summary = validate_ipa(args.ipa, expected_version=args.expect_version)
            if not args.quiet:
                print_summary(summary, args.ipa)
        elif args.bundle:
            summary = validate_bundle(args.bundle, expected_version=args.expect_version)
            if not args.quiet:
                print_summary(summary, args.bundle)
        else:
            resources = os.path.join(args.source, "Resources")
            with open(os.path.join(args.source, "Info.plist"), "rb") as fh:
                info = plistlib.load(fh)
            validate_info_plist(info, resources, expected_version=args.expect_version)
            if not args.quiet:
                print(f"OK {args.source} (Info.plist + resources)")
    except VerifyError as exc:
        print(f"ECHEC: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
