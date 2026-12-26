"""Small shared helpers: versions, compatibility, slugs, MIME sniffing."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import quote

USER_AGENT = "RetroStore/0.2.0 (+https://github.com/frarthur/retrostore)"
TARGET_IOS = "9.3.5"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_version(value: str | None) -> tuple[int, ...] | None:
    """Parse '9.3.5' / '9.3.5b1' into a comparable integer tuple."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = re.match(r"^(\d+(?:\.\d+)*)", text)
    if not match:
        return None
    parts = [int(p) for p in match.group(1).split(".")]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def version_lte(value: str | None, maximum: str = TARGET_IOS) -> bool:
    left = parse_version(value)
    right = parse_version(maximum)
    if left is None or right is None:
        return False
    return left <= right


def normalize_architectures(values: list[str] | tuple[str, ...] | None) -> list[str]:
    """Normalise architecture labels and keep a stable, deduplicated order."""
    order = {"armv6": 0, "armv7": 1, "armv7s": 2, "armv7k": 3, "arm64": 4, "arm64e": 5, "x86_64": 6}
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values or []:
        text = str(raw).strip().lower()
        if not text:
            continue
        aliases = {
            "arm": "armv7",
            "armv7f": "armv7",
            "arm64_32": "arm64",
            "arm64e": "arm64e",
            "x86": "i386",
            "i386": "i386",
            "x86_64": "x86_64",
        }
        text = aliases.get(text, text)
        if text not in seen:
            seen.add(text)
            cleaned.append(text)
    cleaned.sort(key=lambda a: (order.get(a, 99), a))
    return cleaned


def is_compatible_ios9(
    architectures: list[str] | tuple[str, ...] | None,
    min_ios: str | None,
    target_ios: str = TARGET_IOS,
) -> bool:
    """Compatible = an armv7 slice is present AND MinimumOSVersion <= 9.3.5."""
    archs = normalize_architectures(architectures)
    return "armv7" in archs and version_lte(min_ios, target_ios)


def describe_compat(architectures: list[str], min_ios: str | None, target_ios: str = TARGET_IOS) -> str:
    """Short French explanation for a known compatibility result."""
    arch_text = ", ".join(architectures) if architectures else "architecture inconnue"
    ios_text = f"iOS {min_ios} minimum" if min_ios else "iOS minimum inconnu"
    if is_compatible_ios9(architectures, min_ios, target_ios):
        return f"Compatible iOS {target_ios} 32 bits ({arch_text}, {ios_text})"
    reasons: list[str] = []
    if "armv7" not in architectures:
        reasons.append(f"pas de tranche armv7 ({arch_text})")
    if min_ios and not version_lte(min_ios, target_ios):
        reasons.append(f"requiert iOS {min_ios}")
    if not min_ios:
        reasons.append("iOS minimum non détecté")
    return "Incompatible : " + ", ".join(reasons)


def strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def normalize_search_text(text: str) -> str:
    return re.sub(r"\s+", " ", strip_accents(text or "").lower()).strip()


def ascii_slug(text: str, max_length: int = 48) -> str:
    text = strip_accents(text or "").lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    text = re.sub(r"-{2,}", "-", text)
    return text[:max_length].strip("-") or "app"


def safe_remote_filename(title: str, version: str | None, provider: str, app_id: str) -> str:
    """A simple ASCII filename safe for /var/mobile/Documents (no paths, no spaces)."""
    slug = ascii_slug(title, 36)
    ver = ascii_slug(version or "0", 14)
    digest = hashlib.sha1(f"{provider}:{app_id}".encode("utf-8")).hexdigest()[:8]
    name = f"retrostore-{slug}-{ver}-{digest}.ipa"
    return re.sub(r"[^a-z0-9._-]", "-", name)[:96]


def cache_key_for(*parts: object) -> str:
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:32]


def media_cache_name(provider: str, app_id: str, extra: str = "") -> str:
    return hashlib.sha1(f"{provider}:{app_id}:{extra}".encode("utf-8")).hexdigest()


def public_icon_url(provider: str, app_id: str) -> str:
    return f"/api/apps/{provider}/{quote(str(app_id), safe='')}/icon"


def public_screenshot_url(provider: str, app_id: str, index: int) -> str:
    return f"/api/apps/{provider}/{quote(str(app_id), safe='')}/screenshot/{index}"


def sniff_image_type(data: bytes | None) -> str | None:
    if not data or len(data) < 4:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


def sanitize_archive_text(value: object, limit: int = 600) -> str:
    """Strip HTML tags/entities from archive descriptions (defensive, no rendering)."""
    import html

    text = str(value or "")
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit].strip()
