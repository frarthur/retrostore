# RetroStore

**A self-hosted retro App Store for jailbroken 32-bit iOS 9 devices** — designed for the iPad mini 1 (`iPad2,5`, 768×1024) and iPod touch 5 (`iPod5,1`, 320×568) on iOS 9.3.5. Since **v0.2.0**, RetroStore is available as a **native iOS app (`.ipa`)** to install on the device, alongside the original web UI: browse classic apps, and push compatible `.ipa` packages to the device over SSH.

> **En bref :** RetroStore remplace l'App Store disparu sur les appareils iOS 9 32 bits jailbreakés. Le serveur (WSL ou Windows) interroge des archives publiques, vérifie les IPA, puis les installe sur l'appareil via SSH. Deux clients parlent au même serveur : **l'application native RetroStore** (UIKit, Objective-C, armv7, iOS 9.0+, installable en IPA) et **l'interface web** historique (Safari 9 / écran d'accueil). Tout est en français. L'IPA est construit sur Linux/WSL sans macOS ni Xcode.

**Repository:** <https://github.com/frarthur/retrostore> · **Version:** 0.2.0 · **License:** MIT · **IPA:** [RetroStore-0.2.0.ipa](https://github.com/frarthur/retrostore/releases/download/v0.2.0/RetroStore-0.2.0.ipa)

---

## Features

- **Native iOS app (`RetroStore.app`, `.ipa`)** — UIKit + Objective-C, programmatic UI (no storyboards, xibs or Swift), **armv7 32-bit**, deployment target **iOS 9.0**, built on Linux/WSL with `clang` + cctools-port `ld64` + `ldid`:
  - first launch / settings screen with server URL (default `http://192.168.1.28:8000`, editable, saved in `NSUserDefaults`), **Tester la connexion** (`GET /api/health`) and a clear “Serveur injoignable” state with retry and server settings;
  - **Boutique** tab: search bar, provider chips (Tous / Démo / Legacy Store / Internet Archive), “Compatibles iOS 9 (32-bit)” switch, paginated list with asynchronously loaded icons, version, size, provider, genre and compatibility badge, plus the backend's Internet Archive/provider notices;
  - **Détail** tab (push): icon, title, developer, bundle id, version, min iOS, architectures, size, description, horizontal screenshots, optional source link and **Installer sur l'appareil** → `POST /api/install` → live job progress polled from `/api/jobs/{id}` with success / transferred (Filza) / error messages, cancel and retry;
  - **File** tab: active and recent installs polled app-wide (1.1 s while active), progress bars, IPA inspection summary, cancel/retry, active-jobs badge on the tab;
  - **Appareil** tab: device status (connected, label, iOS, architecture, jailbreak, Cydia, Filza, `ipainstaller`, AppSync Unified, free space, notes) and mock/SSH config form with test and save (password is write-only, never stored or logged);
  - original pixel-art app icon, launch images and tab icons generated procedurally, ATS cleartext LAN HTTP allowed, French UI throughout.
- **Store UI in French, built for iOS 9 Safari** — strict ES5 + `XMLHttpRequest` (no `fetch`, arrow functions, `let/const`, promises or modern DOM APIs), flexbox CSS without grid/gap/custom properties, 100 % local assets (no CDN, no external fonts). The web client is unchanged in v0.2.0 and talks to the same API.
- **Add to Home Screen** — `apple-mobile-web-app-capable`, `apple-touch-icon` (57/76/120/152/180 px), standalone manifest and `black-translucent` status bar handling.
- **Three pluggable providers** behind one normalised schema:
  - **Démo (hors ligne)** — bundled fictional catalogue, procedurally generated pixel-art icons/screenshots and synthetic IPA packages; works with no network.
  - **Legacy Store** (`legacystore.app`) — real public archive API, filtered for iOS 9 32-bit compatibility from binary analysis.
  - **Internet Archive** (`archive.org`) — public `ipaarchive` items via `advancedsearch` + `metadata`; compatibility is checked after download.
- **Server-side IPA inspection (pure Python, no binary execution)** — reads `Payload/*.app/Info.plist`, extracts the largest `AppIcon*` image and parses Mach-O/FAT headers to detect `armv7` vs `arm64`. An app is *compatible iOS 9 (32-bit)* only when **`armv7` is present and `MinimumOSVersion` ≤ 9.3.5**.
- **Download + install queue** — one sequential worker streams packages to a cache directory (dedupe, size and ZIP/CRC checks), inspects them, refuses incompatible IPAs before touching the device, then transfers to `/var/mobile/Documents` and runs `ipainstaller` (AppSync Unified). Without `ipainstaller`, the job ends as **“Transféré — ouvrez Filza pour installer”**. Live progress is polled via XHR; cancellation is cooperative and cleans partial files.
- **Device backends** — real SSH backend using Paramiko with legacy iOS 9 algorithms enabled, plus a **mock device** (default) that simulates success, transfer-only, offline and auth-failure scenarios for tests and offline demos.
- **Device panel** — IP/port/user/password, test connection without saving, save, live status (architecture, iOS version, jailbreak, Cydia, Filza, `ipainstaller`, AppSync Unified, free space, `/var/mobile/Documents`). The password is kept **in memory only** and never returned by the API or written to disk.
- **SQLite cache** — TTL metadata cache, cached media, and persistent job history (interrupted jobs are marked failed on restart).
- **Tested** — 148 offline pytest tests + 2 opt-in live tests, including an AST-level ES5 validator (`esprima`), CSS/HTML Safari-9 checks, synthetic IPA/Mach-O fixtures, mocked HTTP for both archive APIs, fake SSH server-side client and fake providers, plus native-app tests (Info.plist contract, icon/launch image dimensions, Mach-O/IPA verifier fixtures, French UI string coverage, no-logging/no-password-persistence checks, build-script wiring). See [Testing](#testing).

---

## Quick start

### Requirements

- **Linux/WSL2:** Python 3.11+ (`python3`, `python3-venv`). The launcher creates `.venv` and installs pinned dependencies on first run.
- **Windows (native launcher):** Python 3.11+ from python.org. The launcher creates a separate `.venv-win` (the repo `.venv` is Linux and cannot be executed by Windows).
- **iPad / iPod touch:** jailbroken iOS 9.3.5, **OpenSSH** (root password `alpine` by default — change it if you can), **AppSync Unified**, and ideally `ipainstaller`; **Filza** is enough for the transfer-only fallback. The device and the PC must be on the same LAN.
- **Network:** only needed for Legacy Store / Internet Archive. The Demo provider and all UI assets work offline.

### Option A — WSL2 (recommended if you already use this repo's `.venv`)

```bash
cd /path/to/retrostore
scripts/serve_wsl.sh
```

- The first run creates `.venv`, installs `requirements.txt`, and binds **`0.0.0.0:8000`**.
- Local check: <http://127.0.0.1:8000>.
- WSL2 uses NAT by default: the iPad cannot reach the WSL IP directly. Run **once in an elevated PowerShell** (rerun after a WSL restart if the WSL IP changes):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1
```

  This adds a `netsh interface portproxy` rule (`0.0.0.0:8000 → <WSL-IP>:8000`) and a Windows Firewall rule for TCP 8000. Use `-Port 8080` to change the port, `-Remove` to undo. WSL **mirrored networking** (`networkingMode=mirrored` in `.wslconfig`) also removes the need for portproxy.
- Useful options: `scripts/serve_wsl.sh --port 8080`, `--device-backend ssh --device-host 192.168.1.50`, `--mock-mode transfer`, `--no-install`.

### Option B — Native Windows (simplest LAN access, no portproxy)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1
# e.g. with a real device and another port:
powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1 -Port 8080 -DeviceBackend ssh -DeviceHost 192.168.1.50
```

- Uses `.venv-win` and prints the LAN URLs, e.g. `http://192.168.1.28:8000`.
- If the Windows network profile is **Public** or the firewall prompts, allow Python on private networks, or add the rule once in an elevated PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1 -Native
```

> Verified on this machine: native Windows server answered on `http://192.168.1.28:8000` (`/`, `/api/health`, `/api/search`). The Windows Wi-Fi network profile was *Public*; run `lan_setup.ps1 -Native` (admin) if the iPad cannot connect.

### Option C — Install the native iOS app (IPA)

The native app is published as a GitHub Release asset: **[RetroStore-0.2.0.ipa](https://github.com/frarthur/retrostore/releases/download/v0.2.0/RetroStore-0.2.0.ipa)** (≈ 250 KB, `armv7` 32-bit, iOS 9.0+, ad-hoc signed with `ldid`).

**From the PC over SSH (device on the same Wi-Fi):**

```bash
# 1. Download the IPA (or build it locally: scripts/build_ios.sh → dist/RetroStore-0.2.0.ipa)
curl -L -o RetroStore-0.2.0.ipa \
  https://github.com/frarthur/retrostore/releases/download/v0.2.0/RetroStore-0.2.0.ipa

# 2. Copy it to the device (legacy SSH options required by iOS 9 OpenSSH)
scp -O \
  -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa \
  -o KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1 \
  -o Ciphers=+aes128-cbc,3des-cbc -o MACs=+hmac-sha1 \
  RetroStore-0.2.0.ipa root@192.168.1.42:/var/mobile/Documents/RetroStore.ipa

# 3. Install with ipainstaller (IPA Installer Console 3.4.1) and clean up
ssh -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa \
    -o KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1 \
    -o Ciphers=+aes128-cbc,3des-cbc -o MACs=+hmac-sha1 root@192.168.1.42 \
    'ipainstaller /var/mobile/Documents/RetroStore.ipa && rm -f /var/mobile/Documents/RetroStore.ipa'
```

**Or without a PC (Filza):** open the release page in Safari on the device, download the IPA, then open it from Filza (`/var/mobile/Documents` or the Downloads folder) and tap **Installer** (AppSync Unified required). Filza's built-in downloader or a Mac/PC can also drop the file into `/var/mobile/Documents`.

**First launch:** RetroStore opens on **« Connexion au serveur »**. The default address is **`http://192.168.1.28:8000`** (the LAN IP of the PC running the server); edit it if your PC has another address, tap **Tester la connexion** (`GET /api/health`), then **Enregistrer**. The address is stored on the device and can be changed later via **Serveur** (top right) or the Appareil tab. If the server is unreachable, the Boutique tab shows **« Serveur injoignable »** with **Réessayer** and **Réglages du serveur**.

**Device prerequisites:** jailbroken iOS 9.0–9.3.5, **AppSync Unified** (fakesigned IPAs), ideally **`ipainstaller`**; OpenSSH + Filza as above. The app itself never runs SSH — the backend does the transfer/install.

> Building the IPA yourself on Linux/WSL (no Xcode): `sudo bash scripts/setup_ios_toolchain.sh` once, then `scripts/build_ios.sh`. See [ios/README.md](ios/README.md) and [docs/IOS9-TESTING.md](docs/IOS9-TESTING.md).

### Open the RetroStore web UI on the iPad / iPod touch (still supported)

1. Connect the device to the **same Wi-Fi network** as the PC.
2. Open **Safari** and go to `http://<PC-LAN-IP>:8000` (example: `http://192.168.1.28:8000`).
3. Tap **Share → Add to Home Screen** (“Sur l'écran d'accueil”), keep the name **RetroStore**, tap **Add**.
4. Launch RetroStore from its home-screen icon: it runs full-screen without Safari chrome. Rotation and both 768×1024 and 320×568 layouts are supported.
5. Before installing: **Settings → General → Auto-Lock → Never** on the device, and keep RetroStore in the foreground on the device while a job is transferring. iOS may lock the screen and interrupt SSH otherwise.

> **Security:** RetroStore has no login and serves plain HTTP. Use it only on a trusted home LAN; never expose port 8000 to the Internet. Change the default `alpine` root password on the device if possible.

---

## Using RetroStore

### Native iOS app (v0.2.0)

The app has three tabs:

- **Boutique** — search bar, provider chips (**Tous**, **Démo**, **Legacy Store**, **Internet Archive**), the **« Compatibles iOS 9 (32-bit) »** switch (on by default; off = *toutes compatibilités*) and the results list. Each row shows the icon (loaded from the backend icon proxy), title, developer, provider · version · size · min iOS and a badge: **✓ Compatible iOS 9 · 32-bit**, **✕ Incompatible iOS 9** or **⚠ Compatibilité à vérifier**. Like the web UI, the backend skips Internet Archive while the compatibility switch is on and its note appears above the list; results load 12 per page and the next page loads automatically near the bottom (or via **Charger la suite**). Pull down to refresh. **Serveur** (top right) edits the server address.
- **Détail** — tap a row: dark hero card with icon, provider · genre, title, developer, badges (compatibility, version, size, min iOS, architectures, genre), install button and explanatory note; then, once an install is requested, an **Installation** card with status tag, progress bar, live message, error box, *Analyse IPA* summary, result box (**Installé sur : …** or **Fichier transféré : /var/mobile/Documents/… → Filza**) and **Annuler / Relancer / Voir la file** buttons. Below: **Fiche technique** (Fournisseur, Développeur, Genre, Identifiant, Version, Taille, iOS minimum, Architectures, compatibility note, optional **Voir la fiche source ↗**), **À propos** and a horizontal **Captures d'écran** strip.
- **File** — active and recent installations (newest first) polled live while any job is active: status, progress, message, inspection summary, result, package metadata and **Annuler / Relancer** actions. The tab badge shows the number of active jobs. Pull to refresh; when the server is unreachable the tab shows **« File momentanément indisponible »** with **Réessayer** and **Réglages du serveur**.
- **Appareil** — **État de l'appareil** card (LED + label, backend *Simulé* / *SSH réel*, message, Architecture, Version iOS, Jailbreak, Cydia, Filza, `ipainstaller` path, AppSync Unified, Espace libre, Documents accessible, Dernière vérification, notes) with **Rafraîchir**, and **Réglages de l'appareil**: mode **Simulé** / **SSH réel**, Adresse IP, Port SSH (22), Utilisateur (`root`), Mot de passe (**laisser vide pour conserver**, jamais enregistré sur l'appareil ni affiché), **Tester la connexion** (`POST /api/device/test`, sans enregistrer) and **Enregistrer** (`PUT /api/device/config`, puis rafraîchit l'état). The bottom card shows the current server address and a shortcut to **Réglages du serveur**.

The password field is write-only: an empty field leaves the server's in-memory password unchanged; the app never logs (`NSLog` is not used) and never persists it.

### Web UI (v0.1, still available)

#### Store

- The **Fournisseur** filter selects *Tous les fournisseurs*, *Démo (hors ligne)*, *Legacy Store* or *Internet Archive*.
- The **Compatibilité** filter offers **« Compatibles iOS 9 (32-bit) »** (default) and **« Toutes compatibilités »**.
  - Legacy Store and Demo entries are certified for iOS 9.3.5 32-bit (`armv7`, min iOS ≤ 9.3.5).
  - Internet Archive cannot know compatibility before reading the IPA, so it is skipped while the compatibility filter is active; the UI displays a note explaining this. Select **Toutes compatibilités** (or Internet Archive alone) to browse it. The compatibility is verified when the job downloads the IPA; an incompatible IPA is refused before any transfer.
- App cards show icon, title, developer, source, version, size, minimum iOS, badges (`Compatible iOS 9`, `32-bit`, genre, or `Compatibilité à vérifier`).
- The detail view shows description, screenshots (when the provider has them), metadata, a link to the original archive page, and the install button. Incompatible entries have installation disabled.
- The default provider target is `iPad2,5` on iOS 9.3.5, so Legacy Store returns both iPhone/iPod and iPad apps.

#### Installing

1. Open an app and tap **Installer sur l'appareil**. Demo entries install a tiny synthetic IPA; real entries download the archive package.
2. You are taken to **File d'installation** with live progress (XHR polling every ~1.1 s): download → ZIP/Info.plist/Mach-O verification → transfer → `ipainstaller` (or transfer-only fallback). Progress, package reuse from cache, extracted icon, inspection summary, errors and a **Annuler** button are shown.
3. Real IPA bytes are inspected **before** being sent to the device. If `armv7` is missing or the minimum iOS is above 9.3.5, the job fails with an explicit French error.
4. On success, the IPA is deleted from the device. If `ipainstaller` is missing, the job ends as **Transféré** with the remote path; open **Filza** → `/var/mobile/Documents` and install the `.ipa` manually.

#### Device panel

- **Appareil simulé (démo / tests)** is selected by default so the whole flow works without hardware. The mock can be started in `success`, `transfer`, `offline` or `auth` mode (`--mock-mode` / `RETROSTORE_MOCK_MODE`).
- For a real device, choose **Appareil réel (SSH + ipainstaller)**, enter the device IP (e.g. `192.168.1.50`), port (`22`), user (`root`) and password (`alpine` by default), then **Tester la connexion** (does not save) and **Enregistrer**.
- The status card reports SSH state, jailbreak, Cydia, Filza, `ipainstaller` path, AppSync Unified, architecture, iOS version, free space and `/var/mobile/Documents` accessibility.
- SSH uses a custom Paramiko transport that prioritizes the legacy algorithms required by iOS 9: `ssh-rsa` host key, `diffie-hellman-group14-sha1`, `diffie-hellman-group1-sha1`, `diffie-hellman-group-exchange-sha1`, `aes128-cbc`, `3des-cbc`, `aes128-ctr` and `hmac-sha1`. This corresponds to the OpenSSH client options:

```text
HostKeyAlgorithms=+ssh-rsa
PubkeyAcceptedAlgorithms=+ssh-rsa
KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1
Ciphers=+aes128-cbc,3des-cbc
MACs=+hmac-sha1
```

- The password lives only in server memory (also configurable through environment/CLI). It is never written to SQLite/logs nor returned by `/api/device/config` or `/api/device/status`.

---

## Providers

| Provider | Type | Network | Compatibility filter | Notes |
| --- | --- | --- | --- | --- |
| **Démo** (`demo`) | Bundled | No | Yes | 12 fictional apps (11 compatible, 1 arm64/iOS 12 deliberately incompatible), generated 192×192 icons and 320×568 screenshots, synthetic IPA built on demand. |
| **Legacy Store** (`legacystore`) | Real public archive | Yes | Yes | Public read-only JSON API at `https://legacystore.app`. One best archived compatible copy per app, binary facts included. Max 50 results per query; paginated locally. |
| **Internet Archive** (`internetarchive`) | Real public archive | Yes | No (unknown until analysis) | Public `advancedsearch` + `metadata` APIs. Empty query lists curated public items (`legacyiosapparchive`, `misc-32-bit-ios-ipas`); keyword queries search `collection:(ipaarchive)`. |

**Live verification (2026-12-26):** both real providers were exercised against their live endpoints (see [docs/PROVIDERS.md](docs/PROVIDERS.md) for endpoints and results). A real Legacy Store package (`Doodle`, IPA 3571, 990 198 bytes, `armv6`+`armv7`, min iOS 3.1) was downloaded by the job pipeline, verified, inspected and “installed” on the **mock** device; its temporary cache was removed and no IPA is committed. Internet Archive search/metadata were verified live; IA packages were **not** downloaded during verification.

RetroStore does not host any app binary, only indexes public metadata and downloads from the third-party archive at install time. See [Legal & content](#legal--content).

---

## Configuration

Environment variables are read by `python -m retrostore serve` (CLI flags override them):

| Variable | Default | Purpose |
| --- | --- | --- |
| `RETROSTORE_DATA_DIR` | `<repo>/data` | SQLite DB, package cache, icon/screenshot cache |
| `RETROSTORE_PROVIDERS` | `demo,legacystore,internetarchive` | Enabled providers and display order |
| `RETROSTORE_HOST` / `RETROSTORE_PORT` | `0.0.0.0` / `8000` | Used by `scripts/serve_wsl.sh` (CLI: `--host`, `--port`) |
| `RETROSTORE_DEVICE_BACKEND` | `mock` | `mock` or `ssh` default when the server starts |
| `RETROSTORE_DEVICE_HOST` / `RETROSTORE_DEVICE_PORT` | empty / `22` | Device IP/hostname and SSH port |
| `RETROSTORE_DEVICE_USER` / `RETROSTORE_DEVICE_PASSWORD` | `root` / `alpine` | SSH credentials (memory only) |
| `RETROSTORE_MOCK_MODE` / `RETROSTORE_MOCK_DELAY_MS` | `success` / `450` | Mock device scenario and simulated latency |
| `RETROSTORE_SSH_TIMEOUT` / `RETROSTORE_SSH_INSTALL_TIMEOUT` | `8` / `120` | SSH connect/probe and install timeouts (seconds) |
| `RETROSTORE_MAX_DOWNLOAD_MB` | `2048` | Maximum accepted IPA download size |
| `RETROSTORE_LEGACY_TTL` / `RETROSTORE_IA_SEARCH_TTL` / `RETROSTORE_IA_META_TTL` | `900` / `900` / `86400` | Cache TTLs in seconds |
| `RETROSTORE_HTTP_TIMEOUT` | `20` | Provider metadata HTTP timeout |
| `RETROSTORE_TARGET_IOS` | `9.3.5` | Compatibility ceiling and Legacy Store `os` parameter |
| `RETROSTORE_DEFAULT_DEVICE_MODEL` | `iPad2,5` | Legacy Store `device` parameter |
| `RETROSTORE_VERIFY_CRC` | `1` | Verify all ZIP CRCs during IPA inspection |

Runtime data under `data/` (`retrostore.db`, `cache/ipas`, `cache/icons`, `cache/screenshots`) is gitignored. Delete `data/cache` to reclaim disk space.

---

## Testing

```bash
# WSL/Linux: installs dev dependencies into .venv and runs the suite
scripts/test_wsl.sh

# or directly
.venv/bin/python -m pytest -q

# opt-in live network checks (metadata and small images only, never IPA downloads)
RETROSTORE_LIVE_TESTS=1 .venv/bin/python -m pytest -m live tests/test_live_providers.py -q
```

Latest local run (Python 3.14.4, WSL2): **148 passed, 2 skipped** (the two live tests, skipped by default); **2 passed** with `RETROSTORE_LIVE_TESTS=1`. GitHub Actions runs the same offline suite on Python 3.12 and 3.13 via [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

Native app checks (no device or toolchain required):

```bash
# validate the native app's Info.plist + icon/launch assets
python3 scripts/verify_ios_ipa.py --source ios/RetroStore

# build the IPA on Linux/WSL, then validate its Mach-O, signature and ZIP layout
scripts/build_ios.sh
python3 scripts/verify_ios_ipa.py --ipa dist/RetroStore-0.2.0.ipa
```

What is covered:

- `tests/test_ipa_inspector.py` — synthetic ZIP/IPA + Mach-O fixtures: thin/FAT/CIGAM headers, `armv7`/`armv7s`/`armv6`/`arm64`, Info.plist fields, largest-icon selection, legacy `CFBundleIconFiles`, CRC corruption, invalid ZIP/missing plist, compatibility rules.
- `tests/test_demo_provider.py` — offline catalogue, filters, pagination, generated PNG assets, deterministic synthetic IPA.
- `tests/test_provider_legacystore.py` — mocked emulator/detail/screenshot/icon endpoints, normalisation, caching, pagination cap, errors/timeouts, incompatible/encrypted copies.
- `tests/test_provider_internetarchive.py` — filename heuristics, token round-trip, curated listing, search query/sanitisation, metadata caching/partial failures, compatibility-filter behaviour.
- `tests/test_db_config.py` — TTL cache, persistence, version/compat/helpers, env settings, interrupted-job recovery.
- `tests/test_devices.py` — mock modes, DeviceManager privacy/cache, **real Paramiko transport legacy options**, SSH status/install/fallback/cancel/error paths with a fake SSH client.
- `tests/test_jobs.py` — full queue pipeline: cache hits, dedupe, transfer mode, offline/auth, incompatible/arm64 refusal, invalid ZIP, HTTP 404/size mismatch/too large, slow-download cancellation, queued cancellation, restart persistence.
- `tests/test_api.py` — every endpoint, aggregation with partial failures, public field filtering, device config/test, install/cancel/dedupe, media caching and validation errors.
- `tests/test_frontend_es5.py` — parses `static/app.js` with `esprima` and rejects every ES6+ node type, non-`var` declarations, shorthand properties, forbidden globals/members and modern syntax tokens; checks CSS (no grid/gap/custom properties/external URLs, prefixed flex), HTML meta/standalone tags, local-only assets, manifest/icons and PNG dimensions.
- `tests/test_ios_app.py` — native app: version consistency across `pyproject.toml`, `retrostore`, web HTML and iOS sources; Info.plist contract (bundle id, iOS 9.0, `armv7`, `UIDeviceFamily`, ATS arbitrary loads, icon lists, orientations, no storyboards/xibs); exact dimensions of every icon, launch image and RGBA tab icon; the Mach-O parser with crafted 32-bit Mach-O fixtures (valid armv7/iOS 9 signed binary; rejects armv6/arm64, iOS 10 minimum, future SDK, cryptid ≠ 0, missing signature, wrong CodeDirectory id); synthetic IPA bundle validation (junk/unsafe paths rejected); required French UI strings and API routes; no `NSLog`/`printf` and no password persistence; build-script/`.gitignore` wiring; idempotence of the SDK TBD patcher.
- `tests/test_live_providers.py` — opt-in real endpoint checks.

See [docs/IOS9-TESTING.md](docs/IOS9-TESTING.md) for the automated checks, browser/device verification performed, and a manual checklist for the physical iPad mini / iPod touch.

---

## Project layout

```text
retrostore/
  api.py              FastAPI app factory, routes, aggregation, media caching
  jobs.py             download manager + sequential install queue
  ipa.py              pure-Python IPA inspector (plist, icons, Mach-O)
  synthetic.py        harmless synthetic IPA/Mach-O builder (Demo + tests)
  pngtools.py         dependency-free pixel-art PNG generator
  demo_apps.json      12 fictional Demo apps (French)
  providers/          base interface, demo, legacystore, internetarchive, registry
  devices/            base errors, mock backend, Paramiko SSH backend, manager
  models.py / db.py / config.py / util.py / errors.py
  static/             index.html, app.js (strict ES5), style.css, manifest, local PNGs
ios/                  native iOS app (Objective-C / UIKit, armv7, iOS 9.0+)
  Makefile            cross-build: clang + cctools-port ld64 + ldid + zip + verify
  README.md           sources layout, build and install notes
  RetroStore/         Info.plist, 19 .m + 15 .h sources, Resources/ (33 generated PNGs)
scripts/              serve_wsl.sh, serve_windows.ps1, lan_setup.ps1, test_wsl.sh, generate_demo_assets.py,
                      generate_ios_assets.py, build_ios.sh, setup_ios_toolchain.sh, ios_patch_sdk_tbd.py,
                      verify_ios_ipa.py
tests/                pytest suite + helpers (incl. test_ios_app.py)
docs/                 ARCHITECTURE.md, DECISIONS.md, PROVIDERS.md, IOS9-TESTING.md
dist/                 built IPA (gitignored; attached to GitHub Releases)
data/                 runtime cache (gitignored)
```

Entry points: `python -m retrostore serve [options]` / `retrostore serve` after installation. Copy `.env`? Not needed: RetroStore reads environment variables only (no secrets files).

---

## Limitations & good to know

- **Native app verification is static, not on-device, in this environment.** The IPA is built and validated structurally on Linux (Info.plist contract, 33 PNG resources with exact dimensions, Mach-O `armv7` 32-bit `MH_EXECUTE` + PIE, `LC_VERSION_MIN_IPHONEOS 9.0`, cryptid 0, linked dylibs, `ldid` CodeDirectory, ZIP layout/exec bit) and the sources compile warning-free. There is no iOS runtime or simulator here and the target iPad was unreachable during the release build, so the app was **not launched on a physical device** during release verification — use the native checklist in [docs/IOS9-TESTING.md](docs/IOS9-TESTING.md) on the iPad mini / iPod touch. The app is ad-hoc signed for AppSync Unified (not App Store signed) and targets 32-bit armv7 iOS 9.0+ only.
- **Physical devices were not available for end-to-end SSH testing during v0.1/v0.2 verification.** Real SSH was verified at the Paramiko transport/command level (including enabled legacy algorithms and a fake client covering success/fallback/cancel/error paths); real endpoint traffic and one real Legacy Store download/inspection were verified. The final SSH transfer + `ipainstaller` run on an actual iPad mini / iPod touch must be confirmed with the checklist in [docs/IOS9-TESTING.md](docs/IOS9-TESTING.md). Expect possible iOS-specific shell quirks (status detection is defensive).
- **Native app needs the server too.** The IPA is a thin client: search, icons, screenshots, installs and device status all come from the LAN backend (default `http://192.168.1.28:8000`, editable in-app). It does not cache the catalogue offline and stops polling jobs when sent to the background. The download of the release IPA must be done on a modern device/PC (iOS 9 Safari may not open GitHub's HTTPS release page); `scp` from the PC is the reliable path.
- **Legacy Store cap.** The emulator endpoint returns at most 50 items per query and has no cursor. RetroStore caches the response and paginates those 50 locally; refine the search to discover more. The live OpenAPI document lists only older device enums for that endpoint, but `iPad2,5` and `iPod5,1` worked on 2026-12-26.
- **Internet Archive uncertainty.** Compatibility is unknown until the IPA is analysed, so IA results are hidden while “Compatibles iOS 9 (32-bit)” is active. Version/min iOS are heuristic from filenames/metadata. Multi-IPA items use the largest IPA. Downloads can be slow, large or removed; the size cap defaults to 2 GiB.
- **Serial queue.** One worker processes jobs in order (configurable via `RETROSTORE_JOB_WORKERS`, but concurrent transfers to the same device are not recommended). There is no automatic cache eviction.
- **Auto-lock.** The device screen must stay awake while transferring; RetroStore cannot prevent iOS from locking. Set Auto-Lock to Never during installs.
- **SSH assumptions.** Password auth only (no key management UI), host key auto-accepted (`AutoAddPolicy`) on the trusted LAN, `root`/`alpine` default. State detection uses POSIX shell commands (`uname`, `sw_vers`, `command -v`, `dpkg -l`, `df`, `awk`); if a device lacks one, the related status field is simply unknown/false and the transfer fallback still applies.
- **iOS 9 TLS.** Remote icon/screenshot downloads are proxied through the backend, so the old device only talks plain HTTP to the LAN server. The “Voir la source” link opens an `https://` archive page in Safari and may fail on iOS 9 due to obsolete TLS/CA support; this does not affect browsing or installation.
- **No authentication / HTTP only.** Intended strictly for a trusted LAN. Do not expose it to the Internet. The SSH password is kept in memory and is lost on restart unless re-entered or provided by env.
- **Demo sizes** are a few kilobytes because packages are synthetic; this is expected and shown with the “Démo (hors ligne)” source tag.
- **Windows networking.** `lan_setup.ps1` uses IPv4 portproxy and requires admin. If the PC's Wi-Fi profile is “Public”, add the firewall rule (`lan_setup.ps1 -Native` for the native server, or adjust the WSL rule profile) or switch the network to Private.

---

## Legal & content

RetroStore is an **index and installer helper**, not an app archive. The native RetroStore app is original code (MIT) and its icons/launch images are generated by the repository's own procedural pixel-art code. The repository hosts **no third-party binaries, no ROMs and no third-party artwork**:

- The Demo catalogue is fictional; icons, screenshots and logos are procedurally generated original pixel art; demo packages are synthetic archives containing no executable code.
- Legacy Store metadata is retrieved from its public read-only API; IPA files are downloaded from the Internet Archive at the user's request. Internet Archive metadata is retrieved from archive.org's public API. Each provider's terms, caching expectations and quirks are described in [docs/PROVIDERS.md](docs/PROVIDERS.md).
- Respect copyright and the archives' terms. Only download content you are legally entitled to use in your jurisdiction; RetroStore does not bypass DRM, FairPlay encryption or authentication. Encrypted copies are flagged and not installable.
- App names, icons and trademarks belong to their respective owners. RetroStore is not affiliated with Apple, Legacy Store or the Internet Archive.

## License

[MIT](LICENSE) © 2026 frarthur
