# Architecture

RetroStore is a single Python process that serves an iOS 9 friendly single-page frontend and a JSON API, runs a small background job queue, and talks to archive providers and the jailbroken device. Two clients talk to the same API over the LAN: the v0.1 **web UI** (Safari / home-screen standalone) and, since v0.2.0, the **native UIKit app** shipped as an IPA (`ios/`, see section 8). Everything is local to one machine on a trusted LAN.

```text
┌──────────────────────────────┐        HTTP (plain, LAN)        ┌──────────────────────────────────────────────┐
│ iPad mini / iPod touch 5     │  GET /, /static/*, /api/*        │ FastAPI + uvicorn  (retrostore/api.py)        │
│ A) Safari / standalone web UI│  XHR polling /api/jobs           │  - SPA shell + JSON API                       │
│ B) Native RetroStore.app     │  NSURLSession JSON + polling     │  - aggregate search (asyncio.gather)          │
│    (UIKit, armv7, iOS 9+)    │ ───────────────────────────────▶ │  - media proxy/cache  /api/apps/.../icon      │
└──────────────────────────────┘                                 │  - device config/status (in memory)           │
                                                                 │  - device config/status (in memory)           │
                                                                 └───────────────┬──────────────────────────────┘
                                                                                 │
                    ┌───────────────────────────┬────────────────────────────────┼──────────────────────────────┐
                    ▼                           ▼                                ▼                              ▼
        ┌───────────────────────┐   ┌────────────────────────┐       ┌─────────────────────────┐    ┌──────────────────────┐
        │ ProviderRegistry      │   │ SQLiteCache            │       │ JobManager              │    │ DeviceManager        │
        │ demo / legacystore /  │   │ kv_cache (TTL)         │       │ ThreadPoolExecutor(1)   │    │ current config       │
        │ internetarchive       │   │ jobs (persistent JSON) │       │ download → verify →     │    │ probe cache (3 s)    │
        └──────────┬────────────┘   └────────────────────────┘       │ transfer → install      │    └──────────┬───────────┘
                   │ httpx.AsyncClient                                └───────────┬─────────────┘               │
                   ▼                                                              │                             │
     Legacy Store API / Internet Archive API                                     ▼                             ▼
                                                                    ipa cache (data/cache/ipas)     MockDeviceBackend
                                                                    ZIP CRC + Info.plist + Mach-O   SSHDeviceBackend (Paramiko)
                                                                    icon cache (data/cache/icons)   SFTP → /var/mobile/Documents
                                                                                                    ipainstaller (or Filza fallback)
```

## 1. Backend composition

`retrostore/api.py::create_app()` is the composition root and supports dependency injection (used heavily by tests):

- `Settings` (`config.py`) — environment/CLI configuration. `data_dir` holds `retrostore.db` and `cache/{ipas,icons,screenshots}`.
- `SQLiteCache` (`db.py`) — one SQLite database with two tables: `kv_cache(key, value, created_at, expires_at)` and `jobs(job_id, updated_at, data)`. Each operation opens a short-lived connection (`WAL`, busy timeout). A per-instance write lock avoids `database is locked` between the API thread pool and the job worker.
- `ProviderRegistry` — enabled providers in configured order. The frontend and `/api/search` treat the order as display order.
- `DeviceManager` — holds the current `DeviceConfig` (backend `mock` or `ssh`, host, port, username, password) **in memory only**, caches probe results for 3 s, builds the backend on demand, and builds status objects from typed `DeviceError`s.
- `JobManager` — owns the background worker, the in-memory job index backed by SQLite, cooperative cancel events, and the download/inspect/install pipeline.

FastAPI serves:

- `/` → `static/index.html` (`Cache-Control: no-store`)
- `/static/*` → local JS, CSS, manifest, icons and generated demo assets
- `/api/*` → JSON API (below)
- `/api/openapi.json` — OpenAPI schema (Swagger UI is disabled because it loads CDN assets that iOS 9 cannot use offline).

Shutdown (lifespan) cancels active jobs, waits for the worker, closes provider HTTP clients. On startup, every job still in an active state is marked `failed` with `error_code="server_restarted"`.

### API surface

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Status, version, enabled providers, active jobs, default device backend |
| `GET` | `/api/providers` | Provider metadata (`supports_compatibility_filter`, `offline`, `legal_note`, …) |
| `GET` | `/api/search` | Query: `q`, `provider` (`all` or id), `page` (1–100), `per_page` (1–50, default 12), `compatible` (bool, default true), `device_model` |
| `GET` | `/api/apps/{provider}/{app_id}` | Normalised `AppRecord` detail (enriched description and screenshots when available) |
| `GET` | `/api/apps/{provider}/{app_id}/icon` | Icon proxy: cached extracted icon → provider remote icon → local placeholder PNG |
| `GET` | `/api/apps/{provider}/{app_id}/screenshot/{index}` | Screenshot proxy/cache (0–9) |
| `POST` | `/api/install` | Body `{provider, app_id}` → `202 {job, deduplicated}`; `409` if known incompatible; dedupes an active job for the same app |
| `GET` | `/api/jobs` | `{jobs: [...], active: n}` newest first (`limit` 1–200) |
| `GET` | `/api/jobs/{job_id}` | One job (polled by the frontend) |
| `POST` | `/api/jobs/{job_id}/cancel` | Requests cancellation; queued jobs become `cancelled` immediately, running jobs stop cooperatively |
| `GET` / `PUT` | `/api/device/config` | Public config (never the password) / update config and invalidate probe |
| `GET` | `/api/device/status` | Probe device (`?refresh=1` bypasses the 3 s cache) |
| `POST` | `/api/device/test` | Probe submitted form values **without persisting** them |
| `POST` | `/api/cache/clear` | Clears `kv_cache` (jobs and downloaded IPA files are kept) |

Errors use `{"detail": "<message français>"}` with appropriate status (`400` validation, `404` unknown provider/app/job, `409` incompatible, `422` schema, `502` provider unavailable). Provider failures during aggregate search are not fatal: they are returned in `SearchResponse.errors` and the remaining providers' results are shown.

### Search aggregation

`_search_impl()` in `api.py`:

- Single provider: returns its page directly; provider errors become `404`/`502`.
- `provider=all`: runs every enabled provider that supports the active filters concurrently. Providers with `supports_compatibility_filter=False` (Internet Archive) are skipped while `compatible=1`, with an explanatory note. Items are merged **round-robin** by provider so page 1 mixes sources. `total` is the sum of provider totals; `has_more` is true if any provider has more; failures are listed per provider; duplicate notes are de-duplicated.

### Normalised schema (`models.py::AppRecord`)

Public fields: `id`, `provider`, `title`, `developer`, `bundle_id`, `version`, `description`, `genre`, `icon_url`, `screenshots`, `size`, `min_ios`, `architectures`, `compatible` (`true`/`false`/`null` = unknown), `compatibility_note`, `installable`, `source_url`.

Internal fields (`download_url`, `remote_icon_url`, `remote_screenshots`, `extra`) are declared with `exclude=True`, so they can drive downloads/proxies but never leak through API responses or cached public JSON. Each provider-local `id` is URL-safe: Demo uses slugs, Legacy Store uses the numeric `ipa_id`, Internet Archive uses an opaque `ia_<base64url(identifier\\nfilename)>` token validated on decode.

## 2. Providers

`providers/base.py::Provider` defines the contract:

```python
async def search(query, page, per_page, compatible_only, ios_version, device_model) -> ProviderSearchResult
async def get_app(app_id) -> AppRecord
async def fetch_icon(app_id) -> tuple[bytes, str] | None
async def fetch_screenshot(app_id, index) -> tuple[bytes, str] | None
```

`cached_json(key, ttl, url, params)` performs GET + SQLite caching + uniform French errors (`ProviderUnavailable`, `AppNotFound`). `fetch_image()` downloads a small image safely (size/type checks, `None` on failure).

- **DemoProvider** builds `AppRecord`s from `demo_apps.json` (12 fictional apps). Icons/screenshots are generated PNGs in `static/demo/`; `materialize_ipa()` writes deterministic synthetic ZIPs built by `synthetic.py`.
- **LegacyStoreProvider** calls the public emulator endpoint for search (`limit=50`, cached and paginated locally), resolves details through `/api/emulator/apps?ipa_id=…&incompatible=include`, `/api/v1/copies/{id}`, `/api/v1/apps/{app_store_id}` and `/api/v1/apps/{app_store_id}/screenshots` (optional, cached). Compatibility is `compat.compatible AND armv7 in architectures AND min_ios ≤ target`. Screenshots prefer the set captured for the archived version.
- **InternetArchiveProvider** lists `.ipa` files from curated metadata items when the query is empty, or queries `advancedsearch.php` for reasonably sized items in `collection:(ipaarchive)` and picks the largest IPA from each item's metadata. Filename heuristics derive title/version/min iOS. Compatibility is always `null`.

See [PROVIDERS.md](PROVIDERS.md) for endpoints, TTLs, live verification and legal notes.

## 3. Media proxy and caches

The iPad never fetches archive images directly:

- `/api/apps/{provider}/{id}/icon`: checks `data/cache/icons/<sha1(provider:id:)>.img`. A successful job writes the icon extracted from the inspected IPA there, so Internet Archive apps gain a real icon once installed/analysed. Otherwise the provider is asked for its icon (Legacy Store remote icon, Demo local PNG) and the result is cached. On any failure the local generated `static/img/placeholder.png` is returned with `200`.
- `/api/apps/{provider}/{id}/screenshot/{index}` checks `data/cache/screenshots/<sha1(provider:id:index)>.img`, then calls the provider, caches, or returns `404`.
- Image bytes are sniffed (PNG/JPEG/GIF) rather than trusting remote headers.
- SQLite TTLs: Legacy search 900 s; Legacy detail metadata/screenshots 6 h; Legacy copy/icon lookup 24 h; IA search 900 s; IA metadata 24 h. Search/response caching lives inside each provider; the API itself is `no-store`.

## 4. Download and install pipeline (`jobs.py`)

State machine:

```text
queued ──▶ downloading ──▶ verifying ──▶ transferring ──▶ installing ──▶ completed
  │            │              │               │                │
  ├────────────┴──────────────┴───────────────┴────────────────┴──▶ cancelled   (cooperative cancel)
  └──────────────────────────────────────────────────────────────▶ failed      (error_code + French error)
                                                                  transferred  (ipainstaller unavailable)
```

Overall progress weights: download 1–68 %, verified 72 %, transfer 75–95 %, installing 97 %, terminal 100 %. `bytes_downloaded`, `total_bytes`, `bytes_transferred`, `transfer_total_bytes` expose details for the UI.

Pipeline in `_run_job()`:

1. **Cache check** — target path `data/cache/ipas/<sha256(provider|app_id|download_url|version)[:32]>.ipa`. If present, inspect it (`verify_crc` configurable); a valid file sets `cache_hit=True` and skips the download. Corrupt files are deleted and re-downloaded.
2. **Acquire package**:
   - `download_url` starting with `demo://` → call the provider's `materialize_ipa()` (synthetic package).
   - Otherwise `httpx.Client.stream("GET", url, follow_redirects=True)` with dedicated connect/read timeouts and `RetroStore/0.2.0` User-Agent. Bytes go to `<target>.ipa.part` in 64 KiB chunks. The expected size comes from `Content-Length`, falling back to the provider's `size`. Exceeding `max_download_bytes` (2 GiB default) aborts. A final size mismatch, empty body, HTTP error or timeout fails with a stable `error_code` (`too_large`, `size_mismatch`, `empty_download`, `http_error`, `download_timeout`, `download_failed`). Partial files are always removed; success renames into place atomically (`os.replace`).
3. **Verify + inspect** (`ipa.py`): ZIP open/CRC (`testzip()`), `Info.plist` parsing, Mach-O header parsing, largest icon extraction. Invalid archives fail as `invalid_ipa` and the cached file is removed. Extracted icons are written to the icon cache.
4. **Compatibility gate**: `armv7` must be present and `MinimumOSVersion ≤ 9.3.5`. Failure raises `IncompatibleIpaError` (`incompatible_ipa`) **before** DeviceManager is called; the job still carries the inspection summary for transparency. This is the authoritative check for every provider (including Internet Archive and even Legacy Store, which is already filtered).
5. **Device install**: `DeviceManager.install()` picks the current backend. Transfer callbacks update progress at most every ~120 ms; stage callbacks switch status to `installing`.
6. **Final state**: backend outcome `installed` → `completed`; `transferred` → `transferred`; exceptions map to `failed` with `device_*` or `install_failed` codes.

Cancellation: `cancel()` sets `cancel_requested`; if the future has not started (`Future.cancel()` succeeds) the job becomes `cancelled` immediately with “Tâche annulée avant démarrage.” Otherwise the event is set and is checked at every chunk, stage boundary and inside the SSH upload loop; partial downloads and remote files are cleaned up and the worker marks the job `cancelled`. Finished jobs are never modified.

Persistence: every job update is saved to SQLite (`jobs.data` JSON). Startup recovery marks any leftover active job as `failed` (`server_restarted`). In-memory history is pruned to the newest 200 jobs, SQLite to 150.

Remaining failure codes exposed by jobs: `incompatible_ipa`, `invalid_ipa`, `download_*`, `http_error`, `too_large`, `size_mismatch`, `empty_download`, `provider_unavailable`, `unknown_provider`, `device_offline`, `device_timeout`, `device_auth_failed`, `device_error`, `install_failed`, `internal_error`.

## 5. IPA inspector (`ipa.py`)

Pure Python, reads only inside the ZIP (never extracts to disk or executes anything):

- Finds the shallowest `*.app/Info.plist` (ignores Watch/extension nested bundles).
- Reads `CFBundleIdentifier`, display/name/executable, short version/build, `MinimumOSVersion`, `UIDeviceFamily`.
- Reads up to 64 KiB of `Payload/<App>.app/<CFBundleExecutable>` and parses Mach-O headers: thin 32/64-bit, `FAT_MAGIC`/`FAT_MAGIC_64` (big-endian fields), byte-swapped `FAT_CIGAM`/`FAT_CIGAM_64` (little-endian fields). CPU types map to `armv6`, `armv7`, `armv7s`, `armv7k`, `armv8`, `arm64`, `arm64e`, `i386`, `x86_64`; results are normalised in a stable order.
- Icon selection: top-level files inside the main `.app` whose names match `AppIcon*.(png|jpg|jpeg)`, plus files referenced by `CFBundleIcons`/`CFBundleIcons~ipad`/`CFBundleIconFiles*`/`CFBundleIconFile`, then any `*icon*` image, then root `iTunesArtwork`. PNG/JPEG dimensions are read from headers; the largest pixel area wins (tie-break: AppIcon-named, then byte size). Files over 6 MiB are skipped. Content type is sniffed from magic bytes.
- `verify_crc=True` calls `ZipFile.testzip()` before reading metadata; a corrupt entry raises `IpaFormatError`.
- Compatibility helper: `is_compatible_ios9(archs, min_ios, "9.3.5")` → `"armv7" in archs and parse_version(min_ios) <= (9,3,5)`. armv6-only and arm64-only packages are not compatible.

Synthetic fixtures (`synthetic.py`) build valid IPAs with fake Mach-O headers; no real IPA is committed or needed by tests.

## 6. Device layer (`devices/`)

Typed errors carry `code`, `state` and a French `label`: `DeviceOfflineError` (`device_offline`/`offline`), `DeviceTimeoutError` (`device_timeout`/`offline`), `DeviceAuthError` (`device_auth_failed`/`auth_failed`), `DeviceInstallError` (`install_failed`), `DeviceError` (`device_error`).

### MockDeviceBackend

- `success`: status `ready`, simulated `ipainstaller`, upload/install delays split into steps, outcome `installed`.
- `transfer`: status `transferred_only`, outcome `transferred` (“Transféré — ouvrez Filza pour installer”).
- `offline` / `auth`: raise the matching typed error for both status and install.

### SSHDeviceBackend

Constructed per operation from the in-memory config (`timeout=8 s`, `banner/auth/channel` timeouts, `install_timeout=120 s`, `allow_agent=False`, `look_for_keys=False`, `AutoAddPolicy`). `SSHClient.connect(..., transport_factory=legacy_transport_factory)` receives a factory that builds `paramiko.Transport` and calls `configure_legacy_algorithms()` before the handshake:

- KEX order: `diffie-hellman-group14-sha1`, `diffie-hellman-group1-sha1`, `diffie-hellman-group-exchange-sha1`, then modern algorithms.
- Host key types: `ssh-rsa` first, modern types retained. `_preferred_pubkeys` also prioritises `ssh-rsa` (password auth is used, but this keeps public-key auth possible).
- Ciphers: `aes128-cbc`, `3des-cbc`, `aes128-ctr`, then modern.
- MACs: `hmac-sha1` first.

Paramiko is pinned to **3.5.1** and `cryptography` to **44.0.3**: Paramiko 4+/5+ removed `ssh-rsa` support and newer cryptography removed TripleDES (needed for `3des-cbc`). This pin is load-bearing for iOS 9 interoperability.

**Status command** (one composite POSIX shell line, parsed from `RS_KEY=value` lines): `uname -m`, `sw_vers -productVersion`, `command -v ipainstaller`, Filza detection, Cydia app dir, `dpkg -l | grep -qi appsync`, `df -k /var/mobile/Documents`, Documents dir check. If `ipainstaller` exists → `ready`; otherwise → `transferred_only` (with notes for missing AppSync/jailbreak/auto-lock reminder).

**Install**:

1. Connect, re-read status on the same connection, check free space (`file_size + 1 MiB <= free bytes` when known), `mkdir -p /var/mobile/Documents`.
2. Open SFTP, write the local IPA in 64 KiB chunks to `/var/mobile/Documents/<safe_filename>` with non-pipelined writes. `safe_remote_filename()` produces `retrostore-<ascii-slug>-<version>-<sha1(provider:app_id)[:8]>.ipa` (≤96 chars, `[a-z0-9._-]`); the backend additionally reduces the name with `posixpath.basename()` and rejects anything not matching `^[A-Za-z0-9._-]+\.ipa$`.
3. If cancellation is requested during upload: remove the remote file and raise `JobCancelledError`.
4. No `ipainstaller`: return `transferred`, keeping the file for Filza.
5. Run `<ipainstaller_path> <remote_path>` with `install_timeout`. Non-zero exit → `DeviceInstallError` including truncated output and the remote path (file kept for Filza). Success → remove remote file, return `installed`.
6. Connection/SFTP errors are mapped to the typed errors; cleanup always closes SFTP/client.

`DeviceManager` never logs or serialises the password. `update_config` requires a host for SSH and invalidates the 3 s status cache. `test()` probes merged form values without mutating the saved configuration.

## 7. Frontend (`retrostore/static/`)

- `index.html`: French `lang="fr"`, viewport, `apple-mobile-web-app-capable`, `black-translucent` status bar, `apple-mobile-web-app-title`, five `apple-touch-icon` sizes, `manifest.webmanifest`, local CSS/JS with `?v=0.2.0`. No inline event handlers, no external links in markup.
- `app.js`: one strict-mode IIFE, only `var`/`function`, ES5 array/string methods, `XMLHttpRequest` via a single `api(method, url, body, callback, timeout)` helper with a manual JS timeout (does not rely on `xhr.timeout`), JSON parsing, hash routing (`#/`, `#/app/{provider}/{id}`, `#/jobs`, `#/device`), delegated click handling on `#view` via `data-action`, direct `onchange`/`onsubmit` handlers. Escapes every dynamic value with `escapeHtml` before inserting HTML; descriptions become escaped paragraphs; source links are restricted to `/^https?:\/\//`.
- Views: store (hero only on first empty-query page, filters, notices, card grid, pager, empty state), detail (badges, install button with disabled state and explanation, metadata table, compatibility box, horizontal screenshot scroller), jobs (cards with progress bar, status, error box, inspection box, remote path, cancel/retry), device (status card + configuration form + test result).
- Polling: `refreshJobs()` runs on boot and when opening the queue; while any job is active, `setInterval(pollJobs, 1100)` polls `/api/jobs`; polling stops when `active=0`. The header badge shows the active count. Install submits and navigates to `#/jobs`.
- `style.css`: hand-written, no build step. Flexbox with `-webkit-` prefixes, no CSS grid, no flex `gap` (margins/negative gutters instead), no CSS custom properties, no `@import`/`@font-face`, no external URLs. Breakpoints: cards 1 column (≤559 px), 2 columns (≥560 px), 3 columns (≥760 px); device panel stacks and switches to 44/56 % columns at ≥760 px; compact header ≤420 px. 768×1024 and 320×568 were visually checked in headless Edge via CDP device emulation (scrollWidth equals viewport width).
- Standalone handling: `window.navigator.standalone` adds `.standalone` to `<body>`, which adds 20 px top padding under the translucent status bar. Sticky footer layout uses a `100vh` flex column shell.
- Offline behaviour: if Legacy Store/IA are unreachable, aggregate search still returns Demo results and displays provider errors; Demo works with no network.

## 8. Native iOS client (`ios/`, v0.2.0)

`ios/RetroStore/` is a programmatic UIKit app (Objective-C, ARC, no storyboards/xibs/Swift) for 32-bit `armv7` iOS 9.0+ devices (iPad mini 1, iPod touch 5). Bundle id `com.frarthur.retrostore`, version read from `ios/RetroStore/Info.plist`. `Info.plist` allows cleartext LAN HTTP via `NSAppTransportSecurity.NSAllowsArbitraryLoads`, declares `UIRequiredDeviceCapabilities = [armv7]`, device family 1+2, four `CFBundleIcons*` groups, and relies on loose `Default*.png` launch images.

```text
┌────────────────────────── RSRootTabBarController (UITabBarController) ───────────────────────────┐
│  Boutique (UINavigationController)     File (UINavigationController)     Appareil                 │
│  RSStoreViewController                 RSJobsViewController              RSDeviceViewController    │
│   ├─ UISearchBar / provider chips      ├─ RSJobCell (progress, actions)  ├─ status card             │
│   ├─ compat UISwitch                   └─ RSJobMonitor-driven            └─ mock/SSH form (test/save)│
│   ├─ RSAppCell + RSImageLoader                                                     │              │
│   └─ RSAppDetailViewController ──► job panel polling /api/jobs/{id}                │              │
│        (install → POST /api/install, screenshots, metadata, source link)           │              │
└────────────────────────────────────────────────────────────────────────────────────┼──────────────┘
                    │  RSAPIClient (NSURLSession, French NSError mapping)              │
                    ▼                                                                  ▼
   RSJobMonitor (GET /api/jobs?limit=60; 1.1 s active / 5 s idle)          RSServerSettingsViewController
   → tab badge + File list + notifications                                 (GET /api/health, NSUserDefaults URL)
```

**Modules** (`ios/RetroStore/`): `RSAPIClient` (single request core + typed endpoints), `RSURLBuilder` (URL normalisation/percent-encoding/ordered query pairs), `RSSettings` (server URL in `NSUserDefaults`, default `http://192.168.1.28:8000`, posts `RSServerDidChangeNotification`), `RSModels` (defensive JSON parsing for `AppRecord`, `RSSearchResponse`, `RSJob`, `RSDeviceStatus`, `RSDeviceConfig`, …), `RSFormatter` (French bytes/date/label formatting), `RSJobMonitor`, `RSImageLoader` (NSCache + in-flight dedupe, cleared on server change), `RSTheme`/`RSViews` (palette, tags, flow layout, cards, buttons, progress bar, empty/loading/error state, remote image view, form fields), and the view controllers/cells listed above.

**API usage** (identical to the web UI, verified against `api.py`/`models.py` by `tests/test_ios_app.py`):

| Screen | Calls |
| --- | --- |
| First launch / `Serveur` | `GET /api/health` against the typed URL (test), save normalised URL locally |
| Boutique | `GET /api/providers` (chips, fallback list if unreachable), `GET /api/search?q=&provider=&page=&per_page=12&compatible=1|0` |
| Détail | `GET /api/apps/{provider}/{app_id}`, icons/screenshots via `/api/apps/.../icon` and `/screenshot/{i}`, `POST /api/install {provider, app_id}`, `GET /api/jobs/{id}` polling, `POST /api/jobs/{id}/cancel` |
| File | app-wide `GET /api/jobs?limit=60`, `POST /api/jobs/{id}/cancel`, `POST /api/install` for retry |
| Appareil | `GET /api/device/config`, `PUT /api/device/config`, `GET /api/device/status?refresh=1`, `POST /api/device/test` |

**Behaviour notes:**

- The first launch (no saved server URL) presents `RSServerSettingsViewController` modally (“Connexion au serveur”); the URL is tested against the typed value, then persisted. Unreachable servers produce a French error state with “Réessayer” and “Réglages du serveur” on the Store and File tabs.
- The Store mirrors the web semantics: Internet Archive is skipped by the backend when `compatible=1` and its explanatory note is displayed in the table header (along with provider errors); the empty-state hint explains switching to “Toutes compatibilités” for Internet Archive. Pagination is automatic near the bottom of the list plus a “Charger la suite” footer (blocked after a failure until tapped again).
- Detail installability, notes and button labels follow the web rules (`compatible === false` or `installable === false` disables installation; unknown compatibility installs after analysis). The job panel shows status, progress, message, error, inspection summary, Filza instructions for `transferred`, device label for `completed`, and cancel/retry buttons.
- Device password handling matches D15: the field is write-only, omitted when empty (server keeps previous password), never stored in `NSUserDefaults`, never logged (`NSLog` is not used in the app) and never displayed back.
- The app polls in the foreground only (`applicationDidBecomeActive` starts, `applicationWillResignActive` stops `RSJobMonitor`); iOS background execution is intentionally not used because installs must stay in the foreground.

**Cross-build pipeline (Linux/WSL, no Xcode):** `ios/Makefile` compiles each `.m` with `clang -target armv7-apple-ios9.0 -isysroot $IOS_SDK_PATH -fobjc-arc -fblocks -O2 -Wall -Wextra -Wno-unused-parameter`, links with cctools-port `ld64` (`-arch armv7 -platform_version ios 9.0 9.3.5 -syslibroot $SDK … -framework UIKit -framework Foundation -framework CoreGraphics -lobjc -lSystem`), fakesigns with `ldid -S`, copies `Info.plist` + `Resources/*.png` into `Payload/RetroStore.app`, zips it to `dist/RetroStore-<version>.ipa`, and validates both bundle and IPA with `scripts/verify_ios_ipa.py`. `scripts/build_ios.sh` downloads the SDK if missing, patches its TBD stubs (idempotent `scripts/ios_patch_sdk_tbd.py`) and invokes the Makefile; `scripts/setup_ios_toolchain.sh` builds libtapi, libdispatch, cctools-port ld64, Procursus ldid and the SDK once. Assets are generated procedurally by `scripts/generate_ios_assets.py` (`retrostore.pngtools.generate_logo_icon` + custom RGBA tab icons and launch images). Details and rejected alternatives: D23–D26 in [DECISIONS.md](DECISIONS.md).

**Verification limits:** the IPA is validated structurally (Info.plist, 33 PNGs with exact dimensions, Mach-O `armv7` 32-bit `MH_EXECUTE` + PIE, `LC_VERSION_MIN_IPHONEOS 9.0`, cryptid 0, linked dylibs, embedded CodeDirectory identifier, ZIP layout/exec bit). It is not executed in a simulator (no iOS runtime on Linux); on-device checks are listed in [IOS9-TESTING.md](IOS9-TESTING.md).

## 9. Security boundaries

- Trusted-LAN tool: no user accounts, plain HTTP, permissive CORS not needed (same-origin only).
- No archive credentials or API keys exist; only public read-only endpoints are called.
- Server-side media proxy and opaque IA tokens avoid exposing arbitrary URLs; screenshot index is bounded (0–9); `AppNotFound`/404 for invalid tokens.
- IPA contents are never extracted to disk; only plist/headers/icon are read in memory. The archive is never executed on the server.
- Remote device filenames are generated, slugged, hashed and validated; shell arguments are `shlex.quote`d.
- `data/` and `.venv*` are gitignored; `.ipa` files are explicitly ignored to prevent accidental commits.
