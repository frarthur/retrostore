"""IPA inspector tests using only synthetic archives and Mach-O headers."""

from __future__ import annotations

import io
import struct
import zipfile

import pytest

from retrostore.ipa import (
    IpaFormatError,
    detect_macho_architectures,
    image_dimensions,
    inspect_ipa,
)
from retrostore.synthetic import fat_swap_header, make_synthetic_ipa, synth_macho_header, synth_thin_macho
from retrostore.util import is_compatible_ios9
from tests.helpers import make_png


def test_detect_fat_armv7_arm64_headers():
    header = synth_macho_header(["armv7", "arm64"])
    assert detect_macho_architectures(header) == ["armv7", "arm64"]


def test_detect_fat_order_is_normalised_and_deduplicated():
    header = synth_macho_header(["arm64", "armv7s", "armv7", "armv7"])
    assert detect_macho_architectures(header) == ["armv7", "armv7s", "arm64"]


def test_detect_thin_headers():
    assert detect_macho_architectures(synth_thin_macho("armv7")) == ["armv7"]
    assert detect_macho_architectures(synth_thin_macho("arm64")) == ["arm64"]
    assert detect_macho_architectures(synth_thin_macho("armv6")) == ["armv6"]


def test_detect_fat_cigam_little_endian_header():
    assert detect_macho_architectures(fat_swap_header("armv7")) == ["armv7"]


def test_detect_unknown_or_short_headers():
    assert detect_macho_architectures(b"") == []
    assert detect_macho_architectures(b"not a mach-o file") == []
    assert detect_macho_architectures(struct.pack(">II", 0xCAFEBABE, 0)) == []
    assert detect_macho_architectures(struct.pack(">II", 0xCAFEBABE, 999)) == []


def test_inspect_valid_synthetic_ipa():
    ipa = make_synthetic_ipa(
        bundle_id="com.example.pixelquest",
        name="Pixel Quest",
        version="1.4.2",
        min_ios="5.1.1",
        architectures=["armv7"],
        device_family=[1, 2],
    )
    result = inspect_ipa(ipa)
    assert result.bundle_id == "com.example.pixelquest"
    assert result.name == "Pixel Quest"
    assert result.display_name == "Pixel Quest"
    assert result.version == "1.4.2"
    assert result.build == "42"
    assert result.min_ios == "5.1.1"
    assert result.device_family == [1, 2]
    assert result.executable == "SyntheticApp"
    assert result.executable_found is True
    assert result.architectures == ["armv7"]
    assert result.icon_bytes is not None
    assert result.icon_content_type == "image/png"
    assert result.icon_filename == "AppIcon60x60@2x.png"
    assert image_dimensions(result.icon_bytes)[0] > 0
    assert result.file_size == len(ipa)
    assert result.is_compatible("9.3.5") is True
    assert "Compatible iOS 9.3.5" in result.compatibility_note("9.3.5")

    summary = result.to_summary("9.3.5")
    assert summary.architectures == ["armv7"]
    assert summary.icon_found is True
    assert summary.version == "1.4.2"


def test_inspect_chooses_largest_appicon():
    small = make_png(24, 24, "#ff0000")
    big = make_png(128, 128, "#00ff00")
    ipa = make_synthetic_ipa(name="IconTest", icon_png=small, extra_entries={"Payload/IconTest.app/AppIcon76x76@2x~ipad.png": big})
    result = inspect_ipa(ipa)
    assert result.icon_bytes == big
    assert result.icon_filename == "AppIcon76x76@2x~ipad.png"


def test_inspect_uses_cfbundleiconfiles_name():
    small = make_png(20, 20, "#ff0000")
    legacy = make_png(114, 114, "#0000ff")
    ipa = make_synthetic_ipa(
        name="LegacyIcon",
        icon_png=small,
        extra_entries={"Payload/LegacyIcon.app/Icon-114.png": legacy},
        plist_extra={"CFBundleIconFiles": ["Icon-114"]},
    )
    result = inspect_ipa(ipa)
    assert result.icon_bytes == legacy
    assert result.icon_filename == "Icon-114.png"


def test_inspect_ignores_nested_extension_icons():
    small = make_png(20, 20, "#ff0000")
    nested = make_png(190, 190, "#00ff00")
    ipa = make_synthetic_ipa(
        name="Nested",
        icon_png=small,
        extra_entries={"Payload/Nested.app/PlugIns/Widget.app/AppIcon99x99.png": nested},
    )
    result = inspect_ipa(ipa)
    assert result.icon_filename == "AppIcon60x60@2x.png"
    assert result.icon_bytes == small


def test_inspect_handles_jpeg_icon_dimensions():
    # Minimal SOF0 segment: 768x512.
    jpeg = b"\xff\xd8\xff\xc0\x00\x11\x08\x02\x00\x03\x00\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01\xff\xd9"
    assert image_dimensions(jpeg) == (768, 512)
    assert image_dimensions(b"\xff\xd8\xff\xd9") == (0, 0)


def test_min_ios_too_recent_is_incompatible():
    ipa = make_synthetic_ipa(min_ios="10.0", architectures=["armv7"])
    result = inspect_ipa(ipa)
    assert result.architectures == ["armv7"]
    assert result.is_compatible("9.3.5") is False
    assert "iOS 10.0" in result.compatibility_note("9.3.5")


def test_arm64_only_is_incompatible_even_with_old_min_ios():
    ipa = make_synthetic_ipa(min_ios="8.0", architectures=["arm64"])
    result = inspect_ipa(ipa)
    assert result.architectures == ["arm64"]
    assert result.is_compatible("9.3.5") is False
    assert "armv7" in result.compatibility_note("9.3.5")


def test_fat_armv7_plus_arm64_is_compatible():
    ipa = make_synthetic_ipa(min_ios="9.3.5", architectures=["armv7", "arm64"])
    result = inspect_ipa(ipa)
    assert result.architectures == ["armv7", "arm64"]
    assert result.is_compatible("9.3.5") is True


def test_armv6_only_is_not_compatible_with_ios9_requirement():
    # RetroStore requires an explicit armv7 slice for iOS 9.3.5 32-bit devices.
    assert is_compatible_ios9(["armv6"], "4.3") is False
    ipa = make_synthetic_ipa(min_ios="4.3", architectures=["armv6"])
    result = inspect_ipa(ipa)
    assert result.is_compatible("9.3.5") is False


def test_missing_executable_means_unknown_architecture_and_incompatible():
    ipa = make_synthetic_ipa(include_executable=False)
    result = inspect_ipa(ipa)
    assert result.executable_found is False
    assert result.architectures == []
    assert result.is_compatible("9.3.5") is False


def test_missing_minimum_os_is_not_compatible():
    ipa = make_synthetic_ipa(min_ios="")
    result = inspect_ipa(ipa)
    assert result.min_ios is None
    assert result.is_compatible("9.3.5") is False


def test_inspect_accepts_path_and_file_object(tmp_path):
    ipa = make_synthetic_ipa(name="PathTest")
    path = tmp_path / "PathTest.ipa"
    path.write_bytes(ipa)
    from_path = inspect_ipa(path)
    from_file = inspect_ipa(io.BytesIO(ipa))
    assert from_path.bundle_id == from_file.bundle_id
    assert from_path.architectures == from_file.architectures == ["armv7"]
    assert from_path.file_size == len(ipa)
    assert from_file.file_size == len(ipa)


def test_invalid_zip_raises_format_error():
    with pytest.raises(IpaFormatError) as excinfo:
        inspect_ipa(b"this is definitely not a zip archive")
    assert "ZIP" in str(excinfo.value)


def test_missing_info_plist_raises_format_error():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Payload/Test.app/readme.txt", "hello")
    with pytest.raises(IpaFormatError) as excinfo:
        inspect_ipa(buf.getvalue())
    assert "Info.plist" in str(excinfo.value)


def test_bad_plist_raises_format_error():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Payload/Test.app/Info.plist", b"<plist><broken")
    with pytest.raises(IpaFormatError):
        inspect_ipa(buf.getvalue())


def test_crc_corruption_detected_only_when_verification_enabled():
    buf = io.BytesIO()
    icon = make_png(16, 16)
    executable = synth_macho_header(["armv7"])
    plist = b"<?xml version=\"1.0\"?><plist version=\"1.0\"><dict><key>CFBundleExecutable</key><string>X</string><key>CFBundleIdentifier</key><string>t.c</string><key>MinimumOSVersion</key><string>8.0</string></dict></plist>"
    junk = b"CORRUPT-ME-PLEASE-0123456789"
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("Payload/X.app/Info.plist", plist)
        zf.writestr("Payload/X.app/X", executable)
        zf.writestr("Payload/X.app/AppIcon60x60@2x.png", icon)
        zf.writestr("Payload/X.app/junk.bin", junk)
    raw = bytearray(buf.getvalue())
    index = raw.find(junk)
    assert index > 0
    raw[index] ^= 0xFF
    with pytest.raises(IpaFormatError) as excinfo:
        inspect_ipa(bytes(raw), verify_crc=True)
    assert "CRC" in str(excinfo.value)
    # Without CRC verification the plist and Mach-O header are still readable.
    result = inspect_ipa(bytes(raw), verify_crc=False)
    assert result.architectures == ["armv7"]
    assert result.bundle_id == "t.c"
