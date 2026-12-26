"""Bundled offline Demo provider: fictional apps + generated assets."""

from __future__ import annotations

import json
from pathlib import Path

from ..config import Settings
from ..db import SQLiteCache
from ..models import AppRecord, ProviderInfo, ProviderSearchResult
from ..pngtools import generate_app_icon, generate_screenshot
from ..synthetic import make_synthetic_ipa
from ..util import (
    describe_compat,
    is_compatible_ios9,
    normalize_architectures,
    normalize_search_text,
    public_icon_url,
    public_screenshot_url,
)
from .base import AppNotFound, Provider

_DATA_FILE = Path(__file__).resolve().parent.parent / "demo_apps.json"


class DemoProvider(Provider):
    """Offline demo catalogue.

    Apps are fictional, icons/screenshots are procedurally generated pixel art
    and installable packages are synthetic IPAs created on demand. No
    copyrighted binaries are bundled.
    """

    info = ProviderInfo(
        id="demo",
        name="Démo (hors ligne)",
        description=(
            "Catalogue fictif intégré : icônes et captures générées localement, paquets IPA synthétiques. "
            "Idéal pour découvrir RetroStore et tester les installations sans réseau ni contenu réel."
        ),
        homepage="https://github.com/frarthur/retrostore",
        offline=True,
        bundled=True,
        supports_compatibility_filter=True,
        legal_note="Applications fictives et paquets synthétiques créés pour RetroStore. Aucun contenu tiers.",
    )

    def __init__(self, cache: SQLiteCache, settings: Settings, client=None) -> None:
        super().__init__(cache, settings, client)
        self.specs: list[dict] = json.loads(_DATA_FILE.read_text(encoding="utf-8"))["apps"]
        self._by_slug: dict[str, dict] = {spec["slug"]: spec for spec in self.specs}
        self._ipa_cache: dict[str, bytes] = {}
        self._records: dict[str, AppRecord] = {}
        for spec in self.specs:
            self._records[spec["slug"]] = self._build_record(spec)

    def _ipa_bytes(self, slug: str) -> bytes:
        if slug not in self._ipa_cache:
            spec = self._by_slug[slug]
            self._ipa_cache[slug] = make_synthetic_ipa(
                bundle_id=spec["bundle_id"],
                name=spec["title"],
                version=spec["version"],
                min_ios=spec["min_ios"],
                architectures=list(spec["architectures"]),
                device_family=[1, 2],
                icon_png=self._icon_bytes(spec),
            )
        return self._ipa_cache[slug]

    def _icon_bytes(self, spec: dict) -> bytes:
        path = self.settings.static_dir / "demo" / "icons" / f"{spec['slug']}.png"
        if path.is_file():
            return path.read_bytes()
        return generate_app_icon(spec)

    def _screenshot_bytes(self, spec: dict, index: int) -> bytes:
        path = self.settings.static_dir / "demo" / "screens" / f"{spec['slug']}-{index + 1}.png"
        if path.is_file():
            return path.read_bytes()
        return generate_screenshot(spec, index)

    def _build_record(self, spec: dict) -> AppRecord:
        slug = spec["slug"]
        archs = normalize_architectures(spec["architectures"])
        min_ios = spec["min_ios"]
        compatible = is_compatible_ios9(archs, min_ios, self.settings.target_ios)
        note = describe_compat(archs, min_ios, self.settings.target_ios)
        if compatible:
            note += " · Fiche fictive de démonstration"
        screenshot_paths = [
            public_screenshot_url("demo", slug, 0),
            public_screenshot_url("demo", slug, 1),
        ]
        return AppRecord(
            id=slug,
            provider="demo",
            title=spec["title"],
            developer=spec.get("developer"),
            bundle_id=spec["bundle_id"],
            version=spec["version"],
            description=spec["description"],
            genre=spec.get("genre"),
            icon_url=public_icon_url("demo", slug),
            screenshots=screenshot_paths,
            size=len(self._ipa_bytes(slug)),
            min_ios=min_ios,
            architectures=archs,
            compatible=compatible,
            compatibility_note=note,
            installable=compatible,
            source_url=None,
            download_url=f"demo://{slug}",
            remote_screenshots=[],
            extra={"slug": slug, "release_year": spec.get("release_year")},
        )

    def _search_blob(self, spec: dict) -> str:
        return normalize_search_text(
            " ".join(
                [
                    spec.get("title", ""),
                    spec.get("short_title", ""),
                    spec.get("developer", ""),
                    spec.get("genre", ""),
                    spec.get("tagline", ""),
                    spec.get("description", ""),
                ]
            )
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
        tokens = [t for t in normalize_search_text(query).split(" ") if t]
        matches: list[AppRecord] = []
        for spec in self.specs:
            record = self._records[spec["slug"]]
            if compatible_only and record.compatible is not True:
                continue
            if tokens:
                blob = self._search_blob(spec)
                if not all(token in blob for token in tokens):
                    continue
            matches.append(record)
        total = len(matches)
        start = (page - 1) * per_page
        items = matches[start : start + per_page]
        return ProviderSearchResult(
            items=items,
            total=total,
            page=page,
            per_page=per_page,
            has_more=start + len(items) < total,
        )

    async def get_app(self, app_id: str) -> AppRecord:
        record = self._records.get(app_id)
        if record is None:
            raise AppNotFound("Application de démonstration introuvable.")
        return record

    async def fetch_icon(self, app_id: str) -> tuple[bytes, str] | None:
        spec = self._by_slug.get(app_id)
        if spec is None:
            return None
        return self._icon_bytes(spec), "image/png"

    async def fetch_screenshot(self, app_id: str, index: int) -> tuple[bytes, str] | None:
        spec = self._by_slug.get(app_id)
        if spec is None or index < 0 or index >= 2:
            return None
        return self._screenshot_bytes(spec, index), "image/png"

    def materialize_ipa(self, app_id: str, destination: Path) -> int:
        """Write the synthetic demo IPA for a demo app; returns bytes written."""
        if app_id not in self._by_slug:
            raise AppNotFound("Application de démonstration introuvable.")
        data = self._ipa_bytes(app_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        return len(data)
