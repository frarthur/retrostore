"""Internet Archive provider (archive.org public APIs).

Two modes:
* empty query -> curated public preservation items (legacyiosapparchive,
  misc-32-bit-ios-ipas), paginated across their .ipa files;
* keyword query -> advancedsearch across the public `ipaarchive` collection
  (reasonably sized items only), then each item's metadata to locate its IPA.

Compatibility is unknown until the IPA is downloaded and inspected, so this
provider contributes nothing when the "Compatible iOS 9" filter is active.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import re
from typing import Any
from urllib.parse import quote

from ..config import Settings
from ..db import SQLiteCache
from ..models import AppRecord, ProviderInfo, ProviderSearchResult
from ..util import (
    public_icon_url,
    sanitize_archive_text,
)
from .base import AppNotFound, Provider, ProviderError, ProviderUnavailable

CURATED_ITEMS: tuple[str, ...] = ("legacyiosapparchive", "misc-32-bit-ios-ipas")
MAX_QUERY_PAGES = 100
MIN_ITEM_SIZE = 100_000
MAX_ITEM_SIZE = 4_000_000_000


def encode_token(identifier: str, name: str) -> str:
    raw = f"{identifier}\n{name}".encode("utf-8")
    token = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return "ia_" + token


def decode_token(app_id: str) -> tuple[str, str] | None:
    if not app_id.startswith("ia_"):
        return None
    token = app_id[3:]
    if not token or len(token) > 700:
        return None
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    if "\n" not in raw:
        return None
    identifier, name = raw.split("\n", 1)
    if not re.match(r"^[A-Za-z0-9._-]{1,200}$", identifier) or not name or len(name) > 512:
        return None
    return identifier, name


def _valid_min_ios(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip().replace("_", ".")
    match = re.match(r"^(\d+(?:\.\d+){0,2})", text)
    if not match:
        return None
    version = match.group(1)
    major = int(version.split(".")[0])
    if 1 <= major <= 20:
        return version
    return None


def min_ios_from_text(text: str) -> str | None:
    # "ios_4.3", "iOS6.0", "-iOS 4.3" and "iOS 9.3.5" are all accepted, but the
    # "ios" token must not be the tail of an ordinary word (e.g. "studios5").
    patterns = (
        r"(?i)minimum\s+iOS\s+version\s*[:=]?\s*(\d+(?:\.\d+){0,2})",
        r"(?i)(?:^|[^a-z])ios[ _-]?(\d+(?:\.\d+){0,2})",
        r"(?i)(?:^|[^a-z])requires\s+iOS[ _-]?(\d+(?:\.\d+){0,2})",
    )
    for pattern in patterns:
        match = re.search(pattern, text or "")
        if match:
            value = _valid_min_ios(match.group(1))
            if value:
                return value
    return None


def parse_ia_filename(name: str, item_title: str | None = None) -> dict[str, str | None]:
    """Heuristically extract title, version and minimum iOS from an IA IPA filename."""
    filename = name.rsplit("/", 1)[-1]
    stem = filename[:-4] if filename.lower().endswith(".ipa") else filename
    min_ios = min_ios_from_text(stem)
    if min_ios is None:
        # Old collections encode "os32" / "os43" for iOS 3.2 / 4.3.
        match = re.search(r"(?i)(?:^|[-_ ])os[ _-]?(\d)(\d)(?=[-_ .]|$)", stem)
        if match:
            min_ios = f"{int(match.group(1))}.{int(match.group(2))}"

    # Everything from "(Clutch..." or "--iOS..." on is metadata, not title/version.
    work = re.sub(r"(?i)[-_ ]*\(?clutch.*$", "", stem).rstrip("-_ ")
    work = re.sub(r"(?i)--.*$", "", work).rstrip("-_ ")

    version: str | None = None
    match = re.search(r"(?i)(?:^|[-_ ])v(\d+(?:\.\d+){0,3})(?=[-_ .]|$)", work)
    if match:
        version = match.group(1)
        title_part = work[: match.start()]
    else:
        match = re.search(r"(?:^|[-_ ])(\d+(?:\.\d+){1,3})(?=[-_ .]|$)", work)
        if match:
            version = match.group(1)
            title_part = work[: match.start()]
        else:
            title_part = work

    clean = title_part
    clean = re.sub(r"(?i)[-_ .]+(?:ios|os)\s*\d.*$", " ", clean)
    clean = re.sub(r"(?i)\s*\((?:iphone|ipad|ipod|universal|retina)[^)]*\)", " ", clean)
    clean = re.sub(r"(?i)[-_ ]+(?:ipa|decrypted|cracked|patched|unlocked|hs)$", " ", clean)
    clean = re.sub(r"[_-]+", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" -_.")
    title = clean if len(clean) >= 2 and re.search(r"[0-9A-Za-zÀ-ÿ]", clean) else None
    if title is None:
        fallback = re.sub(r"(?i)\s*\([^)]*\)", " ", item_title or "")
        fallback = re.sub(r"(?i)\s+v?\d+(?:\.\d+)+\s*(?:ipa)?\s*$", " ", fallback)
        fallback = re.sub(r"\s+", " ", fallback).strip(" -_.")
        title = fallback if len(fallback) >= 2 else "Application archivée"
    return {"title": title, "version": version, "min_ios": min_ios}


class InternetArchiveProvider(Provider):
    info = ProviderInfo(
        id="internetarchive",
        name="Internet Archive",
        description=(
            "Recherche dans les items IPA publics de l'Internet Archive (collection ipaarchive). "
            "La compatibilité iOS 9 n'est connue qu'après téléchargement et analyse de l'archive."
        ),
        homepage="https://archive.org/",
        offline=False,
        bundled=False,
        supports_compatibility_filter=False,
        legal_note=(
            "API publique archive.org (advancedsearch, metadata, download). RetroStore n'héberge rien et ne fait "
            "que référencer des fichiers déposés par des tiers ; l'utilisateur reste responsable de leur usage."
        ),
    )

    def __init__(
        self,
        cache: SQLiteCache,
        settings: Settings,
        client=None,
        base_url: str = "https://archive.org",
    ) -> None:
        super().__init__(cache, settings, client)
        self.base_url = base_url.rstrip("/")

    # -- metadata helpers ---------------------------------------------------

    def _meta_url(self, identifier: str) -> str:
        return f"{self.base_url}/metadata/{quote(identifier, safe='')}"

    def _download_url(self, identifier: str, name: str) -> str:
        return f"{self.base_url}/download/{quote(identifier, safe='')}/{quote(name, safe='/')}"

    def _source_url(self, identifier: str) -> str:
        return f"{self.base_url}/details/{quote(identifier, safe='')}"

    async def _get_metadata(self, identifier: str, *, allow_missing: bool = False) -> dict[str, Any] | None:
        if not re.match(r"^[A-Za-z0-9._-]{1,200}$", identifier or ""):
            raise AppNotFound("Identifiant Internet Archive invalide.")
        key = f"ia:meta:v2:{identifier}"
        try:
            data = await self.cached_json(
                key, self.settings.ia_meta_ttl, self._meta_url(identifier)
            )
        except AppNotFound:
            if allow_missing:
                return None
            raise
        if not isinstance(data, dict) or not isinstance(data.get("files"), list):
            if allow_missing:
                return None
            raise AppNotFound("Item Internet Archive introuvable ou sans fichiers.")
        return data

    @staticmethod
    def _ipa_files(metadata: dict[str, Any], *, largest_first: bool = False) -> list[dict[str, Any]]:
        files: list[dict[str, Any]] = []
        for entry in metadata.get("files") or []:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "")
            low = name.lower()
            if not low.endswith(".ipa"):
                continue
            basename = name.rsplit("/", 1)[-1]
            if name.startswith("__MACOSX/") or basename.startswith("._") or basename.startswith("-"):
                # Hidden AppleDouble files and uploads whose app name was lost.
                continue
            try:
                size = int(entry.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            item = dict(entry)
            item["name"] = name
            item["_size"] = size
            files.append(item)
        if largest_first:
            files.sort(key=lambda f: (-f["_size"], f["name"].lower()))
        else:
            files.sort(key=lambda f: f["name"].lower())
        return files

    @staticmethod
    def _meta_description(meta: dict[str, Any]) -> str:
        raw = meta.get("description")
        if isinstance(raw, list):
            raw = " ".join(str(x) for x in raw)
        text = sanitize_archive_text(raw, 700)
        return text

    def _normalise(self, identifier: str, entry: dict[str, Any], metadata: dict[str, Any]) -> AppRecord:
        meta = metadata.get("metadata") if isinstance(metadata.get("metadata"), dict) else {}
        name = str(entry.get("name") or "")
        parsed = parse_ia_filename(name, meta.get("title"))
        title = str(parsed["title"] or "Application archivée")
        version = parsed["version"]
        min_ios = parsed["min_ios"] or min_ios_from_text(" ".join(str(meta.get(k) or "") for k in ("description", "title")))
        size = entry.get("_size")
        if not isinstance(size, int) or size <= 0:
            try:
                size = int(entry.get("size"))
            except (TypeError, ValueError):
                size = None
        bundle_id = meta.get("original_bundle_id") if isinstance(meta.get("original_bundle_id"), str) else None
        if not bundle_id:
            match = re.search(r"(?i)Bundle\s*ID\s*[:=]\s*([A-Za-z0-9._-]+)", str(meta.get("description") or ""))
            if match:
                bundle_id = match.group(1)

        token = encode_token(identifier, name)
        boilerplate = (
            "Fichier IPA archivé publiquement sur l'Internet Archive (item "
            f"« {identifier} »). RetroStore n'héberge pas ce fichier : il est téléchargé depuis archive.org, "
            "puis analysé (Info.plist, architectures Mach-O) avant tout transfert vers l'appareil."
        )
        archive_desc = self._meta_description(meta)
        description = f"{archive_desc}\n\n{boilerplate}" if archive_desc else boilerplate
        if len(description) > 1400:
            description = description[:1390].rstrip() + "…"
        return AppRecord(
            id=token,
            provider="internetarchive",
            title=title,
            developer=None,
            bundle_id=bundle_id,
            version=version,
            description=description,
            genre="Archive Internet",
            icon_url=public_icon_url("internetarchive", token),
            screenshots=[],
            size=size,
            min_ios=min_ios,
            architectures=[],
            compatible=None,
            compatibility_note=(
                "Compatibilité à vérifier après téléchargement : l'IPA doit contenir une tranche armv7 "
                "et exiger iOS 9.3.5 ou moins."
            ),
            installable=None,
            source_url=self._source_url(identifier),
            download_url=self._download_url(identifier, name),
            remote_icon_url=None,
            remote_screenshots=[],
            extra={
                "identifier": identifier,
                "filename": name,
                "sha1": entry.get("sha1"),
                "md5": entry.get("md5"),
            },
        )

    # -- providers API ------------------------------------------------------

    async def _curated(self) -> list[AppRecord]:
        results = await asyncio.gather(
            *(self._get_metadata(identifier, allow_missing=True) for identifier in CURATED_ITEMS),
            return_exceptions=True,
        )
        records: list[AppRecord] = []
        failures = 0
        for identifier, metadata in zip(CURATED_ITEMS, results):
            if isinstance(metadata, Exception) or metadata is None:
                failures += 1
                continue
            for entry in self._ipa_files(metadata):
                records.append(self._normalise(identifier, entry, metadata))
        if failures == len(CURATED_ITEMS):
            raise ProviderUnavailable("Internet Archive est injoignable (métadonnées des collections illisibles).")
        return records

    async def search(
        self,
        query: str,
        page: int,
        per_page: int,
        compatible_only: bool,
        ios_version: str,
        device_model: str,
    ) -> ProviderSearchResult:
        if compatible_only:
            return ProviderSearchResult(
                items=[],
                total=0,
                page=page,
                per_page=per_page,
                has_more=False,
                notes=[
                    "Internet Archive ne connaît pas la compatibilité iOS 9 avant l'analyse de l'IPA : "
                    "choisis « Tous » pour afficher ses résultats, ou télécharge l'IPA pour vérifier."
                ],
            )

        tokens = re.findall(r"[\w'-]+", query or "", flags=re.UNICODE)
        tokens = [t[:40] for t in tokens if t.strip("'-")][:6]
        if not tokens:
            records = await self._curated()
            total = len(records)
            start = (page - 1) * per_page
            items = records[start : start + per_page]
            return ProviderSearchResult(
                items=items,
                total=total,
                page=page,
                per_page=per_page,
                has_more=start + len(items) < total,
                notes=["Internet Archive : compatibilité iOS 9 inconnue tant que l'IPA n'a pas été analysé."],
            )

        clauses = " AND ".join(f'(title:"{t}" OR description:"{t}")' for t in tokens)
        solr_q = (
            f"collection:(ipaarchive) AND item_size:[{MIN_ITEM_SIZE} TO {MAX_ITEM_SIZE}] AND ({clauses})"
        )
        params = [
            ("q", solr_q),
            ("fl[]", "identifier"),
            ("fl[]", "title"),
            ("fl[]", "description"),
            ("fl[]", "item_size"),
            ("fl[]", "downloads"),
            ("sort[]", "downloads desc"),
            ("rows", per_page),
            ("page", page),
            ("output", "json"),
        ]
        cache_key = f"ia:search:v2:{'|'.join(tokens)}:{page}:{per_page}"
        data = await self.cached_json(cache_key, self.settings.ia_search_ttl, f"{self.base_url}/advancedsearch.php", params=params)
        response = data.get("response") if isinstance(data, dict) else None
        if not isinstance(response, dict) or not isinstance(response.get("docs"), list):
            raise ProviderUnavailable("Internet Archive a renvoyé une réponse de recherche inattendue.")
        docs = [d for d in response["docs"] if isinstance(d, dict) and d.get("identifier")]
        try:
            found = int(response.get("numFound") or 0)
        except (TypeError, ValueError):
            found = 0

        semaphore = asyncio.Semaphore(4)

        async def load(doc: dict[str, Any]) -> AppRecord | None:
            identifier = str(doc["identifier"])
            async with semaphore:
                try:
                    metadata = await self._get_metadata(identifier, allow_missing=True)
                except ProviderError:
                    return None
            if not metadata:
                return None
            files = self._ipa_files(metadata, largest_first=True)
            if not files:
                return None
            return self._normalise(identifier, files[0], metadata)

        loaded = await asyncio.gather(*(load(doc) for doc in docs), return_exceptions=True)
        items = [r for r in loaded if isinstance(r, AppRecord)]
        total = found
        has_more = page * per_page < min(total, MAX_QUERY_PAGES * per_page) and bool(items)
        return ProviderSearchResult(
            items=items,
            total=total,
            page=page,
            per_page=per_page,
            has_more=has_more,
            notes=["Internet Archive : compatibilité iOS 9 inconnue tant que l'IPA n'a pas été analysé."],
        )

    async def get_app(self, app_id: str) -> AppRecord:
        decoded = decode_token(app_id)
        if decoded is None:
            raise AppNotFound("Identifiant Internet Archive invalide.")
        identifier, name = decoded
        metadata = await self._get_metadata(identifier)
        if not metadata:
            raise AppNotFound("Item Internet Archive introuvable.")
        for entry in self._ipa_files(metadata):
            if entry["name"] == name:
                return self._normalise(identifier, entry, metadata)
        raise AppNotFound("Fichier IPA introuvable dans cet item Internet Archive.")

    async def fetch_icon(self, app_id: str) -> tuple[bytes, str] | None:
        return None

    async def fetch_screenshot(self, app_id: str, index: int) -> tuple[bytes, str] | None:
        return None
