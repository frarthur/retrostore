# Changelog

All notable changes to RetroStore are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [0.2.0] — 2026-12-26

Native, installable IPA companion app for RetroStore (plus the unchanged web UI and backend). Built on Linux/WSL without macOS or Xcode.

### Added

- **Native iOS app “RetroStore”** (`ios/RetroStore/`, Objective-C + UIKit, programmatic UI, no storyboards/xibs/Swift):
  - `com.frarthur.retrostore`, version 0.2.0, deployment target iOS 9.0, **armv7 32-bit**, device families iPhone + iPad, `NSAppTransportSecurity.NSAllowsArbitraryLoads` for cleartext LAN HTTP, full icon set + launch images + RGBA tab icons generated procedurally from the RetroStore pixel-art palette;
  - first-launch / **Serveur** settings screen: URL field (default `http://192.168.1.28:8000`, persisted in `NSUserDefaults`), **Tester la connexion** (`GET /api/health` on the typed URL), save, validation messages;
  - **Boutique**: search bar, provider chips (Tous / Démo / Legacy Store / Internet Archive), “Compatibles iOS 9 (32-bit)” switch, paginated results (`per_page=12`, infinite scroll + “Charger la suite”), rows with async icon, title, developer, provider · version · size · min iOS, genre and compatibility badge, header notices mirroring the backend (Internet Archive skipped while compat filter is on, provider errors), pull-to-refresh, explicit “Serveur injoignable” / empty states with retry and server settings;
  - **Détail**: hero card with icon/badges, install button and note with the web UI's installability rules, live **Installation** card (status tag, progress bar, message, error, IPA inspection summary, success/transferred-Filza/error results, **Annuler / Relancer / Voir la file**) polling `/api/jobs/{id}`, fiche technique, description, horizontal screenshots, optional source link;
  - **File**: active and recent installs with live updates from an app-wide `/api/jobs?limit=60` poller (1.1 s while active, 5 s idle, paused in background), tab badge, cancel/retry, error state;
  - **Appareil**: status card (label/backend, architecture, iOS, jailbreak, Cydia, Filza, ipainstaller, AppSync Unified, free space, Documents, notes) with refresh, mock/SSH configuration form (host, port, user, write-only password) with test (`POST /api/device/test`) and save (`PUT /api/device/config`); password never stored client-side, never logged, never displayed back;
  - French UI throughout, Avenir Next + Menlo, RetroStore palette.
- **Linux cross-build toolchain and scripts**:
  - `scripts/setup_ios_toolchain.sh` — one-time reproducible setup: apt packages, apple-libtapi 1100.0.11, swift-corelibs-libdispatch, cctools-port `ld64` (armv7 support), Procursus `ldid` v2.1.5, theos `iPhoneOS9.3.sdk` download;
  - `scripts/ios_patch_sdk_tbd.py` — idempotent patch for the theos SDK stubs (adds missing Foundation Objective-C classes such as `NSURLSession*`/`NSMutableURLRequest` and the missing `liblaunch.tbd` stub);
  - `scripts/build_ios.sh` + `ios/Makefile` — compiles with `clang -target armv7-apple-ios9.0`, links with cctools-port `ld64`, pseudo-signs with `ldid -S`, packages `Payload/RetroStore.app` into `dist/RetroStore-<version>.ipa` and validates the bundle and IPA;
  - `scripts/verify_ios_ipa.py` — validates Info.plist keys, every icon/launch/tab PNG dimension, Mach-O headers/load commands (armv7 32-bit, PIE, iOS 9.0 minimum, SDK ≤ 9.3.5, cryptid 0, linked dylibs, embedded CodeDirectory identifier) and ZIP layout/execute bits;
  - `scripts/generate_ios_assets.py` — regenerates all 33 iOS PNG assets (14 app icons + `iTunesArtwork` 512/1024, 7 launch images, 9 template tab icons, placeholder);
  - `ios/README.md`, documentation updates (`README.md`, `docs/ARCHITECTURE.md` section 8, `docs/DECISIONS.md` D23–D26, `docs/IOS9-TESTING.md`).
- **Tests**: `tests/test_ios_app.py` (14 tests) — version lockstep, Info.plist + resource contract, Mach-O/IPA verifier with crafted fixtures, synthetic IPA acceptance/rejection, French UI strings and API routes, no logging / no password persistence, build-script wiring, SDK patcher idempotence.
- **Release asset**: `RetroStore-0.2.0.ipa` attached to the GitHub Release `v0.2.0` (not committed; `*.ipa`, `dist/` and `ios/build/` stay gitignored).

### Changed

- Version bumped to **0.2.0** everywhere (`pyproject.toml`, `retrostore/__init__.py`, API `/api/health`, web asset query strings/footer, `RetroStore/0.2.0` user agent, iOS bundle).
- `tests/test_api.py` health version assertion now compares `retrostore.__version__` instead of a hard-coded string.
- `docs/ARCHITECTURE.md` section numbering: native client added as section 8, security boundaries moved to section 9.

### Verified

- Offline pytest suite: **148 passed, 2 skipped** (was 134 passed, 2 skipped; +14 native-app tests).
- Native sources: 19 `.m` files compile with `-Wall -Wextra`, **0 warnings**; link against the iPhoneOS9.3 SDK with cctools-port `ld64-957.1`; `ldid -S` signature embedded.
- `dist/RetroStore-0.2.0.ipa`: 37 entries (35 files), 253 579 bytes (executable 434 944 bytes); `scripts/verify_ios_ipa.py` OK (bundle id `com.frarthur.retrostore`, version 0.2.0, min iOS 9.0, Mach-O `armv7` 32-bit `MH_EXECUTE`+PIE, `LC_VERSION_MIN_IPHONEOS 9.0`/SDK 9.3.5, cryptid 0, dylibs UIKit/Foundation/CoreGraphics/libobjc/libSystem/CoreFoundation, CodeDirectory id `RetroStore`).
- **Not verified on device:** the iPad mini (`192.168.1.42`) was unreachable (asleep/off Wi-Fi) during the release build, so the IPA was not installed or launched on real hardware; see `docs/IOS9-TESTING.md` for the exact install commands and manual checklist. The app was not run in a simulator (no iOS runtime on Linux).
- Web UI and backend behaviour unchanged apart from the version bump; v0.1 live verifications were not repeated against the live archives.

### Known limitations

- Native app runtime behaviour on iOS 9.3.5 is validated statically only; first real-device run may reveal layout or UIKit edge cases.
- The native app is a thin LAN client (needs the server; no offline catalogue; polling paused in background) and is ad-hoc signed for AppSync Unified, not App Store signed.
- `ld64` prints harmless “built for iOS Simulator” warnings for the multi-platform SDK `.tbd` stubs (filtered by the Makefile); the theos SDK needs the TBD patch for `NSURLSession`.
- Carried over from 0.1.0: Legacy Store 50-result cap, Internet Archive compatibility unknown until analysis, no IPA cache eviction, trusted LAN / plain HTTP only, source links over HTTPS may not open on iOS 9.

[0.2.0]: https://github.com/frarthur/retrostore/releases/tag/v0.2.0

## [0.1.0] — 2026-12-26

First public release: a self-hosted retro App Store for jailbroken 32-bit iOS 9.3.5 devices (iPad mini 1, iPod touch 5).

### Added

- **French retro-modern web UI** served by the backend, usable full-screen from the iOS home screen:
  - home-screen meta tags, 57–180 px touch icons, local manifest, standalone status-bar padding, local-only assets;
  - store with logo/search header, provider and compatibility filters (“Compatibles iOS 9 (32-bit)”), responsive app cards, pagination, notices and empty/error states;
  - app detail view with description, screenshots, metadata, source link and install button;
  - live install queue (XHR polling) with progress, inspection summary, cancel/retry, clear errors;
  - device panel with status, IP/port/user/password, test connection, save, mock/SSH switch;
  - strictly ES5 JavaScript + `XMLHttpRequest` and flexbox CSS with Safari 9 prefixes (no grid, gap, CSS variables, CDN, web fonts or external URLs).
- **Backend** (FastAPI + uvicorn + httpx + Pydantic) with SQLite metadata cache and persistent job history.
- **Providers** behind a pluggable interface/registry:
  - `demo` — 12 fictional apps, procedurally generated pixel-art icons/screenshots, deterministic synthetic IPA packages, fully offline;
  - `legacystore` — Legacy Store public API (emulator catalogue, copies, apps, screenshots, icon proxy, IPA redirect);
  - `internetarchive` — Internet Archive `advancedsearch` + `metadata` with curated collections and query search.
- **Pure-Python IPA inspector**: `Info.plist` parsing, largest `AppIcon` extraction, thin/FAT/CIGAM Mach-O architecture detection, CRC/ZIP sanity checks, `armv7` + min iOS ≤ 9.3.5 compatibility gate, synthetic fixtures only.
- **Download + install pipeline**: streaming download with size checks, `.part` cleanup, cache reuse, server-side IPA inspection before device contact, progress stages, cooperative cancellation, dedupe of active jobs, interrupted-job recovery.
- **Device backends**:
  - mock device with `success`, `transfer`, `offline`, `auth` scenarios;
  - Paramiko 3.5.1 SSH backend with legacy iOS 9 algorithms prioritized (`ssh-rsa`, SHA-1 KEX, `aes128-cbc`/`3des-cbc`, `hmac-sha1`), status probe, SFTP upload to `/var/mobile/Documents`, `ipainstaller` install and cleanup, transfer-only Filza fallback, safe hashed filenames, cancellation cleanup, typed French errors, in-memory credentials.
- **API**: health, providers, search (aggregate/single provider), app detail, icon/screenshot proxy and cache, install, jobs, cancel, device config/status/test, cache clear.
- **Launchers and LAN helpers**: `scripts/serve_wsl.sh` (auto `.venv` + deps, binds `0.0.0.0:8000`), `scripts/serve_windows.ps1` (native `.venv-win`, prints LAN URLs), `scripts/lan_setup.ps1` (admin WSL2 portproxy + firewall, `-Native` firewall mode, `-Remove`), `scripts/test_wsl.sh`.
- **Tests** (pytest): 134 offline tests + 2 opt-in live tests covering inspector, demo assets, providers with mocked HTTP, cache/config, mock/SSH devices, job pipeline, API, ES5 validator, CSS/HTML/manifest/static checks.
- **Documentation**: README, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROVIDERS.md`, `docs/IOS9-TESTING.md`, this changelog, MIT license, GitHub Actions CI workflow.

### Verified

- Offline suite: 134 passed, 2 skipped; live providers: 2 passed (2026-12-26).
- Legacy Store live search/detail/icon/screenshot; real package IPA 3571 “Doodle” (990 198 bytes) downloaded, inspected (`armv6`+`armv7`, min iOS 3.1) and installed on the mock device during verification; temporary cache removed.
- Internet Archive live curated listing, search, metadata and detail.
- UI reviewed in headless Edge at 768×1024 and via CDP mobile emulation at 320×568; browser install flow and device test interaction exercised.
- Native Windows launcher answered on the Windows LAN IP (`http://192.168.1.28:8000`).

### Known limitations

- Physical iPad mini / iPod touch end-to-end SSH installation was not performed in this environment; see `docs/IOS9-TESTING.md` for the manual checklist.
- Legacy Store search caps at 50 results per query (locally paginated); Internet Archive compatibility is unknown until IPA analysis and IA packages were not downloaded during live verification.
- No authentication and plain HTTP: trusted LAN only. No automatic IPA cache eviction. Source links to modern HTTPS archives may not open on iOS 9.

[0.1.0]: https://github.com/frarthur/retrostore/releases/tag/v0.1.0
