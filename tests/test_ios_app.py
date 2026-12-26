"""Static tests for the native iOS app sources, assets, build scripts and IPA verifier.

The app itself cannot be executed in this Linux/Windows environment (no iOS runtime), so
these tests cover everything that can be checked hermetically: version consistency,
Info.plist contract, icon/launch image dimensions, the Mach-O/IPA validator (with crafted
Mach-O fixtures), French UI strings, absence of logging and build-script wiring.
"""

from __future__ import annotations

import importlib.util
import plistlib
import re
import struct
import zipfile
from pathlib import Path

import pytest

from retrostore import __version__

ROOT = Path(__file__).resolve().parent.parent
IOS_DIR = ROOT / "ios"
SRC_DIR = IOS_DIR / "RetroStore"
RES_DIR = SRC_DIR / "Resources"


def load_verifier():
    spec = importlib.util.spec_from_file_location("retrostore_verify_ios_ipa", ROOT / "scripts" / "verify_ios_ipa.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VERIFY = load_verifier()


def load_info() -> dict:
    with open(SRC_DIR / "Info.plist", "rb") as fh:
        return plistlib.load(fh)


def build_macho(
    *,
    cputype: int = 12,
    cpusubtype: int = 9,
    filetype: int = 2,
    flags: int = 0x200001,
    version_min: int = 0x00090000,
    sdk: int = 0x00090305,
    cryptid: int = 0,
    dylibs: tuple[str, ...] = VERIFY.REQUIRED_DYLIBS,
    signed: bool = True,
    cd_identifier: str = "RetroStore",
) -> bytes:
    commands = bytearray()
    ncmds = 0

    def add(payload: bytes) -> None:
        nonlocal ncmds
        commands.extend(payload)
        ncmds += 1

    add(struct.pack("<IIII", 0x25, 16, version_min, sdk))          # LC_VERSION_MIN_IPHONEOS
    add(struct.pack("<IIIII", 0x21, 20, 0, 0, cryptid))            # LC_ENCRYPTION_INFO
    for name in dylibs:                                             # LC_LOAD_DYLIB
        raw = name.encode() + b"\x00"
        size = 24 + len(raw)
        size += (-size) % 4
        raw = raw.ljust(size - 24, b"\x00")
        add(struct.pack("<IIIIII", 0x0C, size, 24, 0, 0, 0) + raw)
    sig_cmd_offset = 28 + len(commands)
    if signed:
        add(struct.pack("<IIII", 0x1D, 16, 0, 0))                   # LC_CODE_SIGNATURE (patched below)
    header = struct.pack("<7I", 0xFEEDFACE, cputype, cpusubtype, filetype, ncmds, len(commands), flags)
    data = bytearray(header + commands)
    if signed:
        ident = cd_identifier.encode() + b"\x00"
        # CodeDirectory: magic, length, version, flags, hashOffset, identOffset, nSpecialSlots,
        # nCodeSlots, codeLimit, hashSize, hashType, platform, pageSize, spare2 (the fixture is not
        # hashed; only the embedded blob structure and identifier matter to the verifier).
        cd_header = (
            struct.pack(">9I", 0xFADE0C02, 44 + len(ident), 0x20100, 0, 0, 44, 0, 0, 0)
            + struct.pack(">4B", 32, 2, 0, 0)
            + struct.pack(">I", 0)
        )
        assert len(cd_header) == 44
        cd = cd_header + ident
        blob = struct.pack(">III", 0xFADE0CC0, 12 + 8 + len(cd), 1) + struct.pack(">II", 0, 20) + cd
        struct.pack_into("<II", data, sig_cmd_offset + 8, len(data), len(blob))
        data.extend(blob)
    return bytes(data)


# --------------------------------------------------------------------------- version


def test_versions_are_consistent_everywhere():
    commit_version = "0.2.0"
    assert __version__ == commit_version
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{commit_version}"' in pyproject
    info = load_info()
    assert info["CFBundleShortVersionString"] == commit_version
    assert info["CFBundleVersion"] == commit_version
    html = (ROOT / "retrostore" / "static" / "index.html").read_text(encoding="utf-8")
    assert f"v{commit_version}" in html
    assert f"?v={commit_version}" in html
    util = (ROOT / "retrostore" / "util.py").read_text(encoding="utf-8")
    assert f"RetroStore/{commit_version}" in util
    api_client = (SRC_DIR / "RSAPIClient.m").read_text(encoding="utf-8")
    assert f"RetroStore-iOS/{commit_version}" in api_client


# --------------------------------------------------------------------------- plist / assets


def test_info_plist_and_resources_match_the_ios9_contract():
    info = load_info()
    VERIFY.validate_info_plist(info, str(RES_DIR), expected_version=__version__)
    assert info["CFBundleIdentifier"] == "com.frarthur.retrostore"
    assert info["MinimumOSVersion"] == "9.0"
    assert info["NSAppTransportSecurity"]["NSAllowsArbitraryLoads"] is True
    assert info["UIRequiredDeviceCapabilities"] == ["armv7"]
    assert info["UIDeviceFamily"] == [1, 2]
    for key in ("CFBundleIcons", "CFBundleIcons~ipad"):
        primary = info[key]["CFBundlePrimaryIcon"]
        assert primary["CFBundleIconFiles"]
        for base in primary["CFBundleIconFiles"]:
            variants = [RES_DIR / f"{base}{suffix}.png" for suffix in ("", "@2x", "@3x")]
            assert any(v.is_file() for v in variants), f"no icon file for {base}"
    # iPhone 60pt icons only exist at @2x/@3x; every other base has a 1x file too.
    assert (RES_DIR / "AppIcon60x60@2x.png").is_file() and (RES_DIR / "AppIcon60x60@3x.png").is_file()


def test_no_storyboards_or_xibs_are_used():
    assert not list(IOS_DIR.rglob("*.storyboard"))
    assert not list(IOS_DIR.rglob("*.xib"))
    assert not list(IOS_DIR.rglob("*.nib"))
    info = load_info()
    assert "UIMainStoryboardFile" not in info
    assert "UIMainStoryboardFile~ipad" not in info
    assert "UILaunchStoryboardName" not in info


def test_launch_images_and_template_icons_are_branded_and_sized():
    # Launch images are dark branded bitmaps (not 1x1 placeholders), tab icons RGBA.
    for name, (w, h) in VERIFY.EXPECTED_LAUNCH.items():
        data = (RES_DIR / name).read_bytes()
        assert VERIFY.png_info(data)[:2] == (w, h)
        assert len(data) > 2000
    for name in VERIFY.EXPECTED_TEMPLATE_ICONS:
        width, height, depth, color_type = VERIFY.png_info((RES_DIR / name).read_bytes())
        assert color_type == 6 and depth == 8


# --------------------------------------------------------------------------- Mach-O / IPA verifier


def test_macho_validator_accepts_a_valid_armv7_ios9_binary():
    info = VERIFY.validate_macho(build_macho())
    assert info["cputype"] == 12
    assert info["cpusubtype"] == 9
    assert info["version_min"] == (9, 0, 0)
    assert info["cd_identifier"] == "RetroStore"


def test_macho_validator_rejects_wrong_arch_version_encryption_and_signature():
    with pytest.raises(VERIFY.VerifyError, match="CPU type|CPU subtype"):
        VERIFY.validate_macho(build_macho(cputype=12, cpusubtype=0))  # armv6
    with pytest.raises(VERIFY.VerifyError, match="CPU type|CPU subtype"):
        VERIFY.validate_macho(build_macho(cputype=0x0100000C))  # arm64
    with pytest.raises(VERIFY.VerifyError, match="LC_VERSION_MIN_IPHONEOS|minimum iOS"):
        VERIFY.validate_macho(build_macho(version_min=0x000A0000))  # iOS 10.0
    with pytest.raises(VERIFY.VerifyError, match="SDK version"):
        VERIFY.validate_macho(build_macho(sdk=0x000A0000))  # built against a future SDK
    with pytest.raises(VERIFY.VerifyError, match="encrypted"):
        VERIFY.validate_macho(build_macho(cryptid=1))
    with pytest.raises(VERIFY.VerifyError, match="LC_CODE_SIGNATURE"):
        VERIFY.validate_macho(build_macho(signed=False))
    with pytest.raises(VERIFY.VerifyError, match="CodeDirectory identifier"):
        VERIFY.validate_macho(build_macho(cd_identifier="com.example.other"))


def test_png_parser_rejects_non_png():
    with pytest.raises(VERIFY.VerifyError):
        VERIFY.png_info(b"not a png at all, definitely not")


def _make_ipa(path: Path, *, junk: bool = False, extra_member: str | None = None) -> Path:
    info_bytes = (SRC_DIR / "Info.plist").read_bytes()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Payload/RetroStore.app/Info.plist", info_bytes)
        for png in sorted(RES_DIR.glob("*.png")):
            archive.write(png, f"Payload/RetroStore.app/{png.name}")
        exe = zipfile.ZipInfo("Payload/RetroStore.app/RetroStore")
        exe.external_attr = 0o100755 << 16
        archive.writestr(exe, build_macho())
        if junk:
            archive.writestr("__MACOSX/._RetroStore", b"junk")
        if extra_member:
            archive.writestr(extra_member, b"nope")
    return path


def test_ipa_validator_accepts_a_well_formed_retrostore_ipa(tmp_path):
    ipa = _make_ipa(tmp_path / "RetroStore-0.2.0.ipa")
    summary = VERIFY.validate_ipa(str(ipa), expected_version=__version__)
    assert summary["bundle_id"] == "com.frarthur.retrostore"
    assert summary["version"] == __version__
    assert summary["arch"] == "armv7"
    assert summary["min_ios"] == "9.0"
    assert summary["dylibs"]


def test_ipa_validator_rejects_junk_and_unsafe_paths(tmp_path):
    with pytest.raises(VERIFY.VerifyError, match="junk file"):
        VERIFY.validate_ipa(str(_make_ipa(tmp_path / "junk.ipa", junk=True)))
    with pytest.raises(VERIFY.VerifyError, match="outside Payload|unsafe path"):
        VERIFY.validate_ipa(str(_make_ipa(tmp_path / "extra.ipa", extra_member="RetroStore.app/Info.plist")))


def test_bundle_validator_requires_execute_bit_and_signature(tmp_path):
    app = tmp_path / "RetroStore.app"
    app.mkdir()
    (app / "Info.plist").write_bytes((SRC_DIR / "Info.plist").read_bytes())
    for png in RES_DIR.glob("*.png"):
        (app / png.name).write_bytes(png.read_bytes())
    exe = app / "RetroStore"
    exe.write_bytes(build_macho(signed=False))
    exe.chmod(0o755)
    with pytest.raises(VERIFY.VerifyError, match="LC_CODE_SIGNATURE"):
        VERIFY.validate_bundle(str(app))
    exe.write_bytes(build_macho())
    exe.chmod(0o644)
    with pytest.raises(VERIFY.VerifyError, match="executable"):
        VERIFY.validate_bundle(str(app))
    exe.chmod(0o755)
    assert VERIFY.validate_bundle(str(app))["arch"] == "armv7"


# --------------------------------------------------------------------------- sources


def test_ios_sources_cover_the_required_french_ui_flows():
    sources = {p.name: p.read_text(encoding="utf-8") for p in sorted(SRC_DIR.glob("*.[hm]"))}
    assert len([n for n in sources if n.endswith(".m")]) >= 18
    joined = "\n".join(sources.values())
    required_strings = [
        "http://192.168.1.28:8000",          # default server URL
        "Tester la connexion",               # health check + device test
        "Installer sur l'appareil",          # detail install button
        "Compatibles iOS 9 (32-bit)",        # compatibility toggle
        "Rechercher une app…",               # search bar
        "Enregistrer",                       # save server / device config
        "Legacy Store",
        "Internet Archive",
        "Démo",
        "File d'installation",
        "Annuler",
        "Relancer",
        "Serveur injoignable",
        "Réglages du serveur",
        "Tester la connexion",               # device panel
        "Laisser vide pour conserver",       # password placeholder
        "AppSync Unified",
        "ipainstaller",
    ]
    for text in required_strings:
        assert text in joined, f"missing French UI string: {text}"
    # Web UI behaviours mirrored by the native client.
    assert '"/api/health"' in joined
    assert '"/api/search"' in joined
    assert '"/api/install"' in joined
    assert '"/api/jobs"' in joined
    assert '"/api/jobs/%@"' in joined and "/cancel" in joined
    assert '"/api/device/config"' in joined
    assert '"/api/device/status"' in joined
    assert '"/api/device/test"' in joined
    assert '@[@"q", query' in joined and '@[@"per_page"' in joined and '@[@"compatible"' in joined
    assert load_info()["NSAppTransportSecurity"]["NSAllowsArbitraryLoads"] is True  # ATS cleartext LAN


def test_ios_sources_never_log_or_persist_the_device_password():
    for path in sorted(SRC_DIR.glob("*.[hm]")):
        text = path.read_text(encoding="utf-8")
        assert "NSLog(" not in text, f"NSLog found in {path.name}"
        assert "printf(" not in text, f"printf found in {path.name}"
    settings = (SRC_DIR / "RSSettings.m").read_text(encoding="utf-8")
    # The only NSUserDefaults key is the server address.
    keys = re.findall(r'@"([a-z0-9_.]+)"', settings)
    assert "retrostore.server_url" in keys
    assert not any("password" in key.lower() for key in keys)
    payload = (SRC_DIR / "RSModels.m").read_text(encoding="utf-8")
    assert "password" in payload  # only sent when non-empty
    # Password is never written to user defaults / files anywhere.
    for path in sorted(SRC_DIR.glob("*.[hm]")):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "password" in line.lower() and ("NSUserDefaults" in line or "writeToFile" in line or "setObject:" in line and "password" in line.lower()):
                pytest.fail(f"password persisted in {path.name}: {line.strip()}")


def test_ios_build_wiring_and_gitignore():
    makefile = (IOS_DIR / "Makefile").read_text(encoding="utf-8")
    assert "IOS_SDK_PATH" in makefile and "iPhoneOS9.3.sdk" in makefile
    assert "armv7-apple-ios$(MIN_IOS)" in makefile
    assert "arm-apple-darwin11-ld" in makefile
    assert "ldid" in makefile and "-S" in makefile
    assert "zip -qry" in makefile and "Payload" in makefile
    assert "verify_ios_ipa.py" in makefile
    build_sh = (ROOT / "scripts" / "build_ios.sh").read_text(encoding="utf-8")
    assert "IOS_SDK_PATH" in build_sh
    assert "iPhoneOS9.3.sdk.tar.xz" in build_sh
    assert "ios_patch_sdk_tbd.py" in build_sh
    assert "setup_ios_toolchain.sh" in build_sh
    setup_sh = (ROOT / "scripts" / "setup_ios_toolchain.sh").read_text(encoding="utf-8")
    for needle in ("apple-libtapi", "cctools-port", "arm-apple-darwin11-ld", "ProcursusTeam/ldid", "iPhoneOS9.3.sdk"):
        assert needle in setup_sh
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "ios/build/" in gitignore
    assert "dist/" in gitignore and "*.ipa" in gitignore


def test_sdk_tbd_patcher_is_idempotent_on_a_copy(tmp_path):
    # Copy the two stub files into a fake SDK tree and run the patcher twice.
    fake = tmp_path / "iPhoneOS9.3.sdk"
    foundation = fake / "System/Library/Frameworks/Foundation.framework/Foundation.tbd"
    foundation.parent.mkdir(parents=True)
    foundation.write_text(
        "---\narchs: [ armv7 ]\nplatform: ios\ninstall-name: /System/Library/Frameworks/Foundation.framework/Foundation\n"
        "exports:\n  - archs: [ armv7 ]\n    objc-classes: [ _NSObject, _NSString ]\n...\n",
        encoding="utf-8",
    )
    import subprocess
    import sys

    script = str(ROOT / "scripts" / "ios_patch_sdk_tbd.py")
    subprocess.run([sys.executable, script, str(fake)], check=True, capture_output=True)
    first = foundation.read_text(encoding="utf-8")
    assert "_NSURLSession" in first and "_NSMutableURLRequest" in first
    assert first.count("_NSURLSession,") == 1
    assert (fake / "usr/lib/system/liblaunch.tbd").is_file()
    second_run = subprocess.run([sys.executable, script, str(fake)], check=True, capture_output=True, text=True)
    assert "already patched" in second_run.stdout
    assert foundation.read_text(encoding="utf-8") == first
    missing = subprocess.run([sys.executable, script, str(tmp_path / "missing.sdk")], capture_output=True, text=True)
    assert missing.returncode != 0 and "SDK not found" in missing.stderr
