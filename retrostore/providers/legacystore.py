"""Legacy Store provider (https://legacystore.app), public read-only API v1."""

from __future__ import annotations

import re
from typing import Any

from ..config import Settings
from ..db import SQLiteCache
from ..models import AppRecord, ProviderInfo, ProviderSearchResult
from ..util import (
    TARGET_IOS,
    describe_compat,
    is_compatible_ios9,
    normalize_architectures,
    normalize_search_text,
    public_icon_url,
    public_screenshot_url,
    sniff_image_type,
)
from .base import AppNotFound, Provider, ProviderError, ProviderUnavailable

BASE_URL = "https://legacystore.app"
EMULATOR_PATH = "/api/emulator/apps"
_DEVICE_RE = re.compile(r"^(iPad|iPod|iPhone)\d+,\d+$")
_IOS_RE = re.compile(r"^\d+(?:\.\d+){0,2}$")


def _reason_fr(reason: str) -> str:
    if reason == "encrypted":
        return "copie chiffrée (FairPlay)"
    if reason == "quarantined":
        return "copie mise en quarantaine"
    if reason == "not_analyzed":
        return "copie non analysée"
    if reason == "unavailable":
        return "copie indisponible"
    if reason.startswith("no_") and reason.endswith("_slice"):
        return f"tranche {reason[3:-6]} absente"
    if reason == "armv6_slice_contains_armv7_code":
        return "code armv7 détecté dans une tranche armv6"
    if reason.startswith("requires_ios_"):
        return f"iOS {reason[len('requires_ios_'):]} ou ultérieur requis"
    if reason == "unsupported_device_family":
        return "famille d'appareil non prise en charge"
    if reason == "family_not_requested":
        return "famille d'appareil filtrée"
    if reason.startswith("capability:!"):
        return f"capacité interdite : {reason[len('capability:!'):]}"
    if reason.startswith("capability:"):
        return f"capacité requise : {reason[len('capability:'):]}"
    return reason.replace("_", " ")


class LegacyStoreProvider(Provider):
    """Primary real provider.

    Uses the documented public emulator endpoint, which returns one best
    archived copy per app judged compatible from the binary itself. That makes
    it a great fit for iOS 9 32-bit filtering. The endpoint is capped at 50
    results and has no cursor, so RetroStore caches the response and paginates
    locally.
    """

    info = ProviderInfo(
        id="legacystore",
        name="Legacy Store",
        description=(
            "Archive communautaire de l'App Store des débuts (legacystore.app). "
            "Les copies sont analysées (tranches Mach-O, iOS minimum, chiffrement) et filtrées pour iOS 9 32 bits."
        ),
        homepage="https://legacystore.app/",
        offline=False,
        bundled=False,
        supports_compatibility_filter=True,
        legal_note=(
            "API publique en lecture seule, sans clé. Les binaires sont hébergés par l'Internet Archive ; "
            "RetroStore ne fait qu'indexer des métadonnées et télécharger à la demande."
        ),
    )

    def __init__(
        self,
        cache: SQLiteCache,
        settings: Settings,
        client=None,
        base_url: str = BASE_URL,
    ) -> None:
        super().__init__(cache, settings, client)
        self.base_url = base_url.rstrip("/")

    @staticmethod
    def _safe_device(device_model: str) -> str:
        return device_model if _DEVICE_RE.match(device_model or "") else "iPad2,5"

    def _safe_ios(self, ios_version: str) -> str:
        return ios_version if _IOS_RE.match(ios_version or "") else self.settings.target_ios

    async def _fetch_emulator(self, params: dict[str, Any], cache_key: str, ttl: int | None = None) -> dict[str, Any]:
        return await self.cached_json(
            cache_key,
            self.settings.legacy_ttl if ttl is None else ttl,
            f"{self.base_url}{EMULATOR_PATH}",
            params=params,
        )

    async def _fetch_optional(self, key: str, ttl: int, url: str) -> Any | None:
        try:
            return await self.cached_json(key, ttl, url)
        except ProviderError:
            return None

    def _normalise(self, raw: dict[str, Any]) -> AppRecord:
        ipa_id = str(raw.get("ipa_id") or "")
        if not ipa_id:
            raise ProviderUnavailable("Legacy Store a renvoyé une fiche sans identifiant de copie.")
        compat = raw.get("compat") if isinstance(raw.get("compat"), dict) else {}
        architectures = normalize_architectures(compat.get("architectures") or [])
        min_ios = compat.get("min_os") or raw.get("min_os")
        reasons = [str(r) for r in (compat.get("reasons") or [])]
        install_status = compat.get("install_status")
        source_url = raw.get("app_url")

        certified = bool(compat.get("compatible"))
        strict = is_compatible_ios9(architectures, min_ios, self.settings.target_ios)
        compatible = certified and strict
        if compatible:
            note = describe_compat(architectures, min_ios, self.settings.target_ios)
        elif reasons:
            note = "Incompatible : " + " ; ".join(_reason_fr(r) for r in reasons)
        else:
            note = describe_compat(architectures, min_ios, self.settings.target_ios)
        if install_status and install_status != "installable" and compatible:
            compatible = False
            note = f"Copie non installable ({_reason_fr(install_status)})"

        app_store_id = None
        if isinstance(source_url, str):
            match = re.search(r"/app/(\d+)", source_url)
            if match:
                app_store_id = match.group(1)

        developer = raw.get("developer")
        title = raw.get("name") or "Application archivée"
        description = (
            f"{title} — {developer or 'développeur inconnu'}\n\n"
            "Fiche indexée depuis Legacy Store (legacystore.app), une archive communautaire de l'App Store "
            "des premières années. RetroStore n'héberge aucun binaire : le paquet IPA est fourni par l'archive "
            "au moment de l'installation."
        )
        return AppRecord(
            id=ipa_id,
            provider="legacystore",
            title=title,
            developer=developer,
            bundle_id=raw.get("bundle_id"),
            version=raw.get("version"),
            description=description,
            genre=None,
            icon_url=public_icon_url("legacystore", ipa_id),
            screenshots=[],
            size=raw.get("size") if isinstance(raw.get("size"), int) else None,
            min_ios=min_ios,
            architectures=architectures,
            compatible=compatible,
            compatibility_note=note,
            installable=bool(compatible and (install_status in (None, "installable"))),
            source_url=source_url,
            download_url=raw.get("download_url") or f"{self.base_url}/ipa/{ipa_id}",
            remote_icon_url=raw.get("icon_url"),
            remote_screenshots=[],
            extra={
                "app_store_id": app_store_id,
                "sha1": raw.get("sha1"),
                "compat": compat,
                "reasons": reasons,
                "install_status": install_status,
            },
        )

    async def search(
        self,
        query: str,
        page: int,
        per_page: int,
        compatible_only: bool,
        ios_version: str,
        device_model: str,
    ) -> ProviderSearchResult:
        device = self._safe_device(device_model)
        ios = self._safe_ios(ios_version)
        q = normalize_search_text(query)
        params: dict[str, Any] = {"device": device, "os": ios, "limit": 50}
        if q:
            params["q"] = query.strip()
        cache_key = f"legacystore:emu:v1:{device}:{ios}:{q}"
        data = await self._fetch_emulator(params, cache_key)
        raw_apps = data.get("apps") if isinstance(data, dict) else None
        if not isinstance(raw_apps, list):
            raise ProviderUnavailable("Legacy Store a renvoyé une réponse inattendue.")
        records: list[AppRecord] = []
        for raw in raw_apps:
            if not isinstance(raw, dict):
                continue
            try:
                record = self._normalise(raw)
            except ProviderError:
                continue
            if compatible_only and record.compatible is not True:
                continue
            records.append(record)
        total = len(records)
        start = (page - 1) * per_page
        items = records[start : start + per_page]
        notes: list[str] = []
        if total >= 50:
            notes.append(
                "Legacy Store renvoie au maximum 50 résultats par recherche : affine le mot-clé pour découvrir d'autres applications."
            )
        return ProviderSearchResult(
            items=items,
            total=total,
            page=page,
            per_page=per_page,
            has_more=start + len(items) < total,
            notes=notes,
        )

    async def _raw_by_ipa(self, app_id: str, device: str, ios: str) -> dict[str, Any]:
        params = {"ipa_id": app_id, "device": device, "os": ios, "incompatible": "include"}
        cache_key = f"legacystore:one:v1:{app_id}:{device}:{ios}"
        data = await self._fetch_emulator(params, cache_key)
        apps = data.get("apps") if isinstance(data, dict) else None
        if not isinstance(apps, list) or not apps:
            raise AppNotFound("Copie archivée introuvable sur Legacy Store.")
        return apps[0]

    async def get_app(self, app_id: str) -> AppRecord:
        if not re.match(r"^\d+$", app_id or ""):
            raise AppNotFound("Identifiant Legacy Store invalide.")
        device = self._safe_device(self.settings.default_device_model)
        ios = self.settings.target_ios
        raw = await self._raw_by_ipa(app_id, device, ios)
        record = self._normalise(raw)

        # Optional enrichment: copy description, store metadata, screenshots.
        copy = await self._fetch_optional(
            f"legacystore:copy:v1:{app_id}", 24 * 3600, f"{self.base_url}/api/v1/copies/{app_id}"
        )
        app_store_id = None
        if isinstance(copy, dict):
            app_store_id = str(copy.get("app_store_id") or "") or None
        if not app_store_id:
            app_store_id = record.extra.get("app_store_id")
        app_detail: dict[str, Any] | None = None
        shots_payload: dict[str, Any] | None = None
        if app_store_id:
            app_detail = await self._fetch_optional(
                f"legacystore:app:v1:{app_store_id}",
                self.settings.legacy_detail_ttl,
                f"{self.base_url}/api/v1/apps/{app_store_id}",
            )
            if not isinstance(app_detail, dict):
                app_detail = None
            shots_payload = await self._fetch_optional(
                f"legacystore:shots:v1:{app_store_id}",
                self.settings.legacy_detail_ttl,
                f"{self.base_url}/api/v1/apps/{app_store_id}/screenshots",
            )
            if not isinstance(shots_payload, dict):
                shots_payload = None

        if app_detail:
            if app_detail.get("genre"):
                record.genre = str(app_detail["genre"])
            if app_detail.get("developer") and not record.developer:
                record.developer = str(app_detail["developer"])
            # Keep the richer emulator title (e.g. "Doodle Jump - BE WARNED…");
            # display_name is often a shortened store name.
            if record.title.startswith("Application archivée") and app_detail.get("name"):
                record.title = str(app_detail.get("name"))

        # Screenshots: prefer the set captured for the archived version.
        remote_shots: list[str] = []
        sets = shots_payload.get("data") if shots_payload else None
        if isinstance(sets, list) and sets:
            chosen = None
            for shot_set in sets:
                if isinstance(shot_set, dict) and str(shot_set.get("version") or "") == str(record.version or ""):
                    chosen = shot_set
                    break
            if chosen is None:
                chosen = next((s for s in sets if isinstance(s, dict) and s.get("shots")), None)
            if isinstance(chosen, dict):
                for shot in chosen.get("shots") or []:
                    if isinstance(shot, dict) and shot.get("url"):
                        remote_shots.append(str(shot["url"]))
        remote_shots = remote_shots[:6]
        record.remote_screenshots = remote_shots
        record.screenshots = [public_screenshot_url("legacystore", app_id, i) for i in range(len(remote_shots))]

        # Compose a useful French description from the available metadata.
        parts: list[str] = []
        developer_text = f" développée par {record.developer}" if record.developer else ""
        if record.genre:
            genre_l = record.genre.lower()
            if genre_l in ("games", "jeux", "jeux vidéo"):
                parts.append(f"{record.title} est un jeu{developer_text}, publié à l'époque de l'App Store classique.")
            else:
                parts.append(f"{record.title} est une application de la catégorie « {record.genre} »{developer_text}.")
        else:
            parts.append(f"{record.title} est une application archivée{developer_text}.")
        if app_detail:
            year = str(app_detail.get("original_release_date") or "")[:4]
            if year.isdigit():
                parts.append(f"Sa première publication sur l'App Store date de {year}.")
        parts.append(
            "Cette fiche provient de Legacy Store (legacystore.app), une archive communautaire consacrée aux débuts "
            "de l'App Store. RetroStore n'héberge aucun binaire : le paquet IPA est fourni par l'archive au moment de l'installation."
        )
        compat_line = record.compatibility_note or describe_compat(record.architectures, record.min_ios, self.settings.target_ios)
        copy_bits = []
        if record.version:
            copy_bits.append(f"version {record.version}")
        if record.min_ios:
            copy_bits.append(f"iOS {record.min_ios} minimum")
        if record.architectures:
            copy_bits.append("architectures " + ", ".join(record.architectures))
        copy_text = "Copie archivée" + (" : " + " · ".join(copy_bits) if copy_bits else "") + "."
        parts.append(f"{copy_text} {compat_line}.")
        if record.extra.get("install_status") == "encrypted":
            parts.append("Cette copie est chiffrée par FairPlay : elle ne peut pas être installée en l'état.")
        if remote_shots:
            parts.append(f"{len(remote_shots)} capture(s) d'écran d'époque sont affichées ci-dessous.")
        record.description = "\n\n".join(parts)
        return record

    async def fetch_icon(self, app_id: str) -> tuple[bytes, str] | None:
        device = self._safe_device(self.settings.default_device_model)
        ios = self.settings.target_ios
        icon_url: str | None = None
        cache_key = f"legacystore:iconurl:v1:{app_id}:{device}:{ios}"
        cached = self.cache.get_json(cache_key)
        if isinstance(cached, dict):
            icon_url = cached.get("icon_url")
        elif cached is None:
            try:
                raw = await self._raw_by_ipa(app_id, device, ios)
                icon_url = raw.get("icon_url")
                self.cache.set_json(cache_key, {"icon_url": icon_url}, self.settings.legacy_detail_ttl)
            except ProviderError:
                return None
        if not icon_url:
            return None
        result = await self.fetch_image(str(icon_url))
        if result is not None:
            return result
        # Some icons may be served with a non-standard content-type; trust magic bytes.
        try:
            response = await self.client.get(str(icon_url))
            if response.status_code == 200 and response.content and len(response.content) <= 8 * 1024 * 1024:
                mime = sniff_image_type(response.content)
                if mime:
                    return response.content, mime
        except Exception:
            pass
        return None

    async def fetch_screenshot(self, app_id: str, index: int) -> tuple[bytes, str] | None:
        try:
            record = await self.get_app(app_id)
        except ProviderError:
            return None
        if index < 0 or index >= len(record.remote_screenshots):
            return None
        return await self.fetch_image(record.remote_screenshots[index])
