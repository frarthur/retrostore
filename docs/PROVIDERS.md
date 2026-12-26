# Providers

RetroStore normalises every provider to one `AppRecord` schema. Providers are read-only indexers: no archive credentials, tokens or API keys are used, and **no app binary is hosted in this repository**.

| id | Name | Base URL | Auth | Offline | Compatibility filter | Live metadata verified |
| --- | --- | --- | --- | --- | --- | --- |
| `demo` | Démo (hors ligne) | — (bundled) | none | yes | yes | n/a (local) |
| `legacystore` | Legacy Store | `https://legacystore.app` | none | no | yes | **yes — 2026-12-26** |
| `internetarchive` | Internet Archive | `https://archive.org` | none | no | no (unknown until IPA analysis) | **yes — 2026-12-26** |

Enable/disable/order providers with `RETROSTORE_PROVIDERS=demo,legacystore,internetarchive` or `--providers`.

---

## 1. Démo (hors ligne) — `demo`

**Purpose:** make the store fully browsable and installable with no network, and give tests deterministic data.

- **Data:** `retrostore/demo_apps.json` — 12 fictional apps (11 certified compatible: armv7 and min iOS 4.2–8.0; one deliberately incompatible: `Néon Rush HD`, arm64, min iOS 12.0). French descriptions, genres, developers, years, pixel-art glyph definitions and colour palettes.
- **Assets:** `scripts/generate_demo_assets.py` draws 192×192 icons, 320×568 “screenshots”, the 57/76/120/152/180/192/512 logo set, favicon and placeholder using `retrostore/pngtools.py` (pure stdlib PNG writer + 5×7 pixel font). All assets are committed under `retrostore/static/demo` and `retrostore/static/img`; regenerate with `.venv/bin/python scripts/generate_demo_assets.py`.
- **Search:** accent-insensitive substring match over title, short title, developer, genre and description; compatibility filter; local pagination. No caching needed.
- **Detail:** generated screenshots (two per app) via `/api/apps/demo/{slug}/screenshot/{0|1}`.
- **Packages:** `materialize_ipa()` builds a deterministic synthetic ZIP (`Payload/<App>.app/Info.plist`, `AppIcon60x60@2x.png`, fake Mach-O header, 64 zero bytes). Compatible apps advertise `armv7`; the incompatible one advertises `arm64`. Packages are ~3–5 KB and contain **no executable code**; they exist to exercise the inspector and install pipeline. `size` on cards is the real synthetic ZIP size.
- **Legal:** fictional apps and procedurally generated original art; no third-party content.

---

## 2. Legacy Store — `legacystore`

Legacy Store (<https://legacystore.app>) is a community preservation archive of early App Store metadata. Its public API is documented at <https://legacystore.app/api> with an OpenAPI file at <https://legacystore.app/openapi.yaml>. Binaries referenced by the API are hosted on the Internet Archive, not by Legacy Store itself.

### Endpoints used

| Purpose | Request | Cache TTL | Notes |
| --- | --- | --- | --- |
| Search / best compatible copies | `GET /api/emulator/apps?device=iPad2,5&os=9.3.5&limit=50[&q=<query>]` | 900 s per device/os/query | Public emulator catalogue: one record per app with its best archived copy that runs on the target. `limit` is effectively 25 or 50. |
| Resolve detail by IPA id | `GET /api/emulator/apps?ipa_id=<ipa_id>&device=iPad2,5&os=9.3.5&incompatible=include` | 900 s per id/device/os | `incompatible=include` lets detail pages work for non-compatible copies. |
| Copy metadata | `GET /api/v1/copies/<ipa_id>` | 24 h | Filename, app_store_id, bundle_id, binary analysis (optional enrichment). |
| Catalogue metadata | `GET /api/v1/apps/<app_store_id>` | 6 h | Genre, release date, developer, name (optional enrichment). |
| Screenshots | `GET /api/v1/apps/<app_store_id>/screenshots` | 6 h | Sets keyed by captured version; the set matching the archived version is chosen, up to 6 shots. |
| Icon / screenshots | URLs from `icon_url` and selected screenshot `shots[].url` | media cache on disk | Fetched through RetroStore's proxy endpoints. |
| Package | `GET /ipa/<ipa_id>` → `302` to `https://ia*.us.archive.org/.../*.ipa` | job IPA cache | Followed by the download manager with redirects enabled. |

All requests use `User-Agent: RetroStore/0.2.0 (+https://github.com/frarthur/retrostore)`. Search/detail metadata is cached in SQLite; remote icons/screenshots are cached on disk and served via local HTTP.

### Normalisation

- `id` = `str(ipa_id)`; `download_url` = `https://legacystore.app/ipa/<ipa_id>`; `source_url` = emulator `app_url` (`https://legacystore.app/app/<app_store_id>`).
- `compatible = compat.compatible AND "armv7" in architectures AND min_ios ≤ target (9.3.5)`. `installable = compatible AND compat.install_status in (None, "installable")`.
- Reason codes from `compat.reasons` are translated for the UI: `encrypted` → “copie chiffrée (FairPlay)”, `no_armv7_slice` → “tranche armv7 absente”, `requires_ios_12.0` → “iOS 12.0 ou ultérieur requis”, `quarantined`, `not_analyzed`, `unavailable`, `armv6_slice_contains_armv7_code`, `unsupported_device_family`, `family_not_requested`, `capability:<key>` / `capability:!<key>`.
- Detail enriches `genre`, release year, composer description in French, and screenshots. The richer emulator title (e.g. “Doodle Jump - BE WARNED: Insanely Addictive!”) is kept instead of the shortened catalogue `display_name`.

### Quirks and caveats

- **50-result cap, no cursor**: pagination is local over the cached 50-item response. When 50 results are returned, the UI displays a note asking the user to refine the search.
- **Device enum mismatch**: the published OpenAPI currently lists only `iPod1,1`, `iPod2,1`, `iPad1,1` for the emulator endpoint, but the live API accepted `iPod5,1` and `iPad2,5` on 2026-12-26 and returned 25/50 compatible records. RetroStore defaults to `iPad2,5` (iPad runs iPhone/iPod and iPad apps) and falls back to `iPad2,5` for unrecognised `device_model` values.
- **Emulator-only fields**: the emulator endpoint does not include a long description; RetroStore composes one from developer/genre/year/copy/compatibility facts and links to the source page for the archive's own presentation.
- **Rate limits**: the API asks users to cache and keep request rates reasonable. RetroStore caches search 15 min, details 6 h, copies/icon lookups 24 h, and never fans out per-app requests during search.
- **Availability**: `GET /api/emulator/apps` may be slow or fail; aggregate search reports the provider error and still shows other providers. Detail enrichment calls are optional and never break a detail page.
- **Live verification 2026-12-26**:
  - `GET /api/emulator/apps?device=iPod5,1&os=9.3.5&limit=3` → HTTP 200; `q=doodle` returned 33 compatible items (e.g. Doodle Jump v3.16, IPA 17830, armv7, 33.8 MB).
  - Detail for IPA 17830: `/api/v1/copies/17830`, `/api/v1/apps/123456` (real app_store_id resolved), `/screenshots` → HTTP 200, screenshots proxied (JPEG delivered as `image/jpeg`), icon `image/png` 22 147 bytes.
  - `GET /ipa/83040` → HTTP 302 to `https://ia601401.us.archive.org/35/items/subway-surfers-v-1.118-hs_202502/…ipa`.
  - **End-to-end live pipeline check:** IPA 3571 (“Doodle”, 990 198 bytes) was downloaded by `JobManager`, CRC-verified, inspected (`com.recreationalsoftware.doodle`, v1.5, min iOS 3.1, `armv6`+`armv7`, icon 18 002 bytes) and “installed” on the mock device. The temporary cache was deleted; no IPA was committed. This verifies the real download → inspect → mock-install path; real-device SSH installation was not performed.

### Terms / legal notes

- Public, read-only JSON API; no authentication or API key. The documentation explicitly invites caching and reasonable use; this provider does both and never bulk-crawls.
- Metadata and images belong to Legacy Store / their respective owners; binaries are served by the Internet Archive. Always keep the `source_url` visible so users can visit the original archive page.
- RetroStore does not bypass encryption: encrypted copies are flagged and not installable. Users are responsible for how they use archived software.

---

## 3. Internet Archive — `internetarchive`

The Internet Archive exposes public metadata/search APIs (<https://archive.org/developers/>). RetroStore uses them read-only and downloads files only from `archive.org/download/...`.

### Endpoints used

| Purpose | Request | Cache TTL | Notes |
| --- | --- | --- | --- |
| Item search | `GET /advancedsearch.php?q=<solr>&fl[]=identifier&fl[]=title&fl[]=description&fl[]=item_size&fl[]=downloads&sort[]=downloads desc&rows=<per_page>&page=<page>&output=json` | 900 s per tokens/page/per_page | Solr query: `collection:(ipaarchive) AND item_size:[100000 TO 4000000000] AND (title:"t1" OR description:"t1") AND …` (max 6 tokens, sanitised to `[\w'-]+` and quoted). |
| Curated listing (empty query) | `GET /metadata/legacyiosapparchive` and `GET /metadata/misc-32-bit-ios-ipas` | 24 h | Public collections with hundreds of IPA files each. |
| Item metadata (query results / detail) | `GET /metadata/<identifier>` | 24 h | Files list, title, description, original_bundle_id; up to 4 concurrent metadata requests during search. |
| Package download | `GET https://archive.org/download/<identifier>/<url-encoded filename>` | job IPA cache | Download happens only when the user installs, after which the IPA is inspected and refused if incompatible. |

### Normalisation and heuristics

- `id` = `ia_<base64url(identifier + "\n" + filename)>`; decoded only if the identifier matches `^[A-Za-z0-9._-]{1,200}$` and the filename is non-empty (≤512 chars). Invalid tokens → `AppNotFound`.
- `.ipa` files only; `__MACOSX/`, AppleDouble `._*` files and basenames starting with `-` (uploads whose app name was lost) are skipped.
- **Title/version/min iOS** are heuristic from filenames + item metadata:
  - `1Password-v4.3.2--iOS6.0-(Clutch-1.4.6).ipa` → 1Password, 4.3.2, min 6.0
  - `Plants_vs__Zombies_1.9.9_ios_4.3.ipa` → Plants vs Zombies, 1.9.9, min 4.3
  - `2XL_Rally_HD_v1.1.1_os32.ipa` → 2XL Rally HD, 1.1.1, min 3.2 (legacy `osXY` → X.Y)
  - Text hints like `Minimum iOS Version: 4.3` in item metadata are used as fallback. If no name is recoverable, the cleaned item title is used.
- `compatible` is always `null` (unknown), `architectures` is `[]`, `installable` is `null`. The UI shows **“Compatibilité à vérifier”**, and the job pipeline downloads + inspects + refuses if not armv7 / min iOS ≤ 9.3.5.
- Query results: each IA item becomes one app record using its **largest IPA** (within the 4 GB item-size window); items without IPA files or with metadata errors are skipped. Empty query lists files from the two curated items sorted by filename, paginated server-side (≈913 records on 2026-12-26).
- Icons/screenshots: none from IA metadata. The UI shows the local placeholder until a package is downloaded; the extracted IPA icon is then cached and served by `/api/apps/internetarchive/{id}/icon`.
- `source_url` = `https://archive.org/details/<identifier>`; `download_url` = `https://archive.org/download/<identifier>/<name>`.

### Quirks and caveats

- **Compatibility filter:** with “Compatibles iOS 9 (32-bit)” active, IA is skipped in aggregate search (with a note) because it cannot certify compatibility before downloading. Pick “Toutes compatibilités” or Internet Archive alone to browse it.
- **Item search vs files:** `advancedsearch` matches item-level title/description, not individual `.ipa` filenames. Results depend on uploader metadata quality; some titles are noisy (e.g. “PvZ HD”), and multi-version items expose only the largest IPA.
- **Huge items avoided:** IA's largest collections (e.g. `iOSObscura`, `ios-ipa-collection`) have >1 TB item sizes and multi-megabyte metadata documents that timed out during research. The `item_size` filter and curated smaller items keep requests fast; if you need those collections, raise the limit deliberately and expect slow metadata.
- **Availability:** files can disappear or be rate-limited; HTTP errors fail the job with a French message. IA downloads were **not** exercised in live verification (metadata/search only); the download URL pattern matches archive.org's documented download URLs.
- **Offline face:** if IA fails during aggregate search, its error appears in the warning box and other providers still render.

### Live verification 2026-12-26

- `advancedsearch.php?q=collection:(ipaarchive)` → `numFound: 84 329`.
- `advancedsearch.php` with size filter + `plants` → `numFound: 100`, first results including `pvz-hd-archive_202306`, `popcap-ios-archive`, `plants-vs-zombies-hd-v-1.9.7`.
- `/metadata/legacyiosapparchive` → 702 files, 680 `.ipa`; `/metadata/misc-32-bit-ios-ipas` → 239 files, 235 `.ipa`; `/metadata/com_popcap_pvz_1.9.9` → one IPA with `Minimum iOS Version: 4.3`, `Bundle ID: com.popcap.PvZ`.
- Through RetroStore: curated listing returned 913 records after cleanup; query `plants vs zombies` returned 67 items with normalised titles/versions and archive.org links; detail round-trip works; response caching verified. Automated live test passes with `RETROSTORE_LIVE_TESTS=1`.

### Terms / legal notes

- Only public, documented JSON endpoints (`advancedsearch.php`, `metadata/<id>`, `download/<id>/<file>`) are used. No scraping of HTML search pages, no login-walled content, no uploaded credentials or cookies.
- Internet Archive items are uploaded by third parties; metadata and files may be subject to copyright. RetroStore does not host, mirror or re-upload any of it and does not circumvent encryption/DRM. Users must verify they have the right to download/use each item in their jurisdiction and comply with archive.org's terms.
- Requests are cached and metadata lookups are bounded (curated items, max 6 query tokens, at most `per_page` items per page, 4 concurrent metadata fetches). Keep usage polite if you fork or extend this.

---

## Adding a new provider

1. Create `retrostore/providers/<name>.py` subclassing `Provider`:

```python
class MyArchiveProvider(Provider):
    info = ProviderInfo(
        id="myarchive", name="My Archive", description="…",
        homepage="https://example.org/", supports_compatibility_filter=True,
        legal_note="…",
    )

    async def search(self, query, page, per_page, compatible_only, ios_version, device_model):
        data = await self.cached_json(
            f"myarchive:search:{query}:{page}:{per_page}", 900,
            "https://example.org/api/search", params={"q": query, "page": page},
        )
        items = [self._normalise(raw) for raw in data["items"]]
        return ProviderSearchResult(items=items, total=data["total"], page=page,
                                    per_page=per_page, has_more=(page * per_page < data["total"]))

    async def get_app(self, app_id): ...
    async def fetch_icon(self, app_id): ...        # return (bytes, mime) or None
    async def fetch_screenshot(self, app_id, index): ...
```

2. In `_normalise`, produce an `AppRecord` with public fields and internal `download_url` / `remote_icon_url` / `remote_screenshots`. Use `public_icon_url(provider, id)` and `public_screenshot_url(provider, id, index)` so media goes through the proxy. Set `compatible` only when you can certify `armv7` + min iOS ≤ 9.3.5; otherwise `None`. If the provider cannot certify compatibility at search time, set `supports_compatibility_filter=False`.
3. Register it in `providers/registry.py::build_registry` and add its id to `config.ALL_PROVIDER_IDS` (so `--providers` accepts it). Add a frontend style for its source tag if desired (`.source-<id>`).
4. Cache polite TTLs via `cached_json`; never put secrets or tokens in the repo; use environment variables if a future provider needs a key (none of the shipped providers do).
5. Add `tests/test_provider_<name>.py` using `httpx.MockTransport` fixtures for every endpoint/edge case, plus a docs section in this file (endpoints, quirks, verification date, ToS). Optional live checks go in `tests/test_live_providers.py` guarded by `RETROSTORE_LIVE_TESTS=1`.
6. Nothing else is required for jobs: the job pipeline downloads `download_url`, inspects the IPA, enforces compatibility and installs through the current device backend.
