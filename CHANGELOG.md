# Changelog

All notable changes to RetroStore are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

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
