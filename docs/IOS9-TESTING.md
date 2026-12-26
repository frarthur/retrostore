# iOS 9 compatibility & testing

Targets: **iPad mini 1 (`iPad2,5`, 768×1024, non-retina)** and **iPod touch 5 (`iPod5,1`, 320×568, retina)**, both 32-bit `armv7` devices on **iOS 9.3.5**, jailbroken, with **AppSync Unified 116.0**, `ipainstaller` (IPA Installer Console 3.4.1), OpenSSH and Filza.

Two clients are tested:

1. the **native RetroStore app** (Objective-C / UIKit, iOS 9.0+, `armv7`, shipped as `RetroStore-<version>.ipa`, built on Linux/WSL without Xcode);
2. the **iOS 9 Safari web UI** (ES5 / flexbox, standalone home-screen web app) — unchanged from v0.1.0.

There is still **no macOS, Xcode or iOS runtime** in this environment, so the native app cannot be launched here. Verification combines compilation with warnings-as-errors-level hygiene, structural validation of the bundled IPA (Info.plist, PNG dimensions, Mach-O headers, load commands, embedded `ldid` signature, ZIP layout), automated Python tests for the API the app talks to, and manual checklists for the physical devices.

---

## 1. Compatibility contract

| Area | Constraint | Enforcement |
| --- | --- | --- |
| Native CPU / OS | 32-bit `armv7` Mach-O (`MH_EXECUTE`, PIE), `LC_VERSION_MIN_IPHONEOS 9.0`, SDK 9.3.5, `cryptid 0`, no simulator dylibs | `scripts/verify_ios_ipa.py` (run on every build by `ios/Makefile`) + `tests/test_ios_app.py` |
| Native code signing | ad-hoc `ldid -S` signature with embedded CodeDirectory id `RetroStore` (installs with AppSync Unified) | same verifier; `ldid -h` inspection |
| Native runtime APIs | UIKit/Foundation/CoreGraphics only; no Swift; no storyboards/xibs (`ibtool` unavailable); APIs present in the iPhoneOS9.3 SDK and iOS 9.0+ | compiles against the 9.3 SDK headers (`scripts/build_ios.sh`); static review |
| Info.plist | `com.frarthur.retrostore`, `MinimumOSVersion 9.0`, `UIDeviceFamily [1,2]`, `UIRequiredDeviceCapabilities [armv7]`, `NSAppTransportSecurity.NSAllowsArbitraryLoads = true`, `UIStatusBarStyleLightContent`, iPhone/iPad orientations, `CFBundleIcons` + `CFBundleIcons~ipad` | `scripts/verify_ios_ipa.py --source ios/RetroStore` + `tests/test_ios_app.py` |
| Icons / launch / tabs | 14 app icon files + `iTunesArtwork` 512/1024, 7 launch images (`Default*.png`, 320×480 → 2048×1536), 9 RGBA template tab icons (25/50/75 px), placeholder | exact PNG dimension + color-type checks in the verifier and tests |
| API contract | Search `q, provider, page, per_page, compatible`; `/api/apps/{provider}/{id}`; `POST /api/install {provider, app_id}`; `/api/jobs?limit=`, `/api/jobs/{id}`, `/api/jobs/{id}/cancel`; `/api/device/config` GET/PUT, `/api/device/status?refresh=1`, `/api/device/test`; `/api/health`; error bodies `{"detail": …}` | source string checks in `tests/test_ios_app.py` + backend contract in `tests/test_api.py` |
| Privacy | device password write-only: omitted when empty, never in `NSUserDefaults`, never logged (`NSLog`/`printf` absent), never returned by API | `tests/test_ios_app.py::test_ios_sources_never_log_or_persist_the_device_password` + existing device tests |
| Web JS | ES5 only: `var`, `function`, no arrows/templates/classes/`let`/`const`/destructuring/spread/async | `tests/test_frontend_es5.py` parses `static/app.js` with `esprima` and walks every AST node |
| Web APIs | `XMLHttpRequest`, `JSON`, ES5 array/string methods, `addEventListener`, `getElementById`, `className`, `innerHTML`/`textContent` | AST forbidden-globals/members list + raw token checks |
| Web CSS | Flexbox with `-webkit-` prefixes, no CSS grid, no flex `gap`, no CSS variables, no `@import`/`@font-face`, no external URLs | CSS test strips comments and rejects unsupported constructs; requires prefixed flex rules |
| Web network | LAN HTTP only; remote images proxied by the backend; no CDN/external assets | HTML/CSS/JS checks + media proxy in `api.py` |
| Web home screen | `apple-mobile-web-app-capable=yes`, `black-translucent`, title `RetroStore`, viewport, 57–180 `apple-touch-icon`, manifest `display: standalone` | HTML/manifest tests + PNG dimension checks |
| Web layout | 320×568 single column, 768×1024 three-column grid; no horizontal overflow at 320 px | CSS breakpoints + headless browser emulation (v0.1) |

> Native launch images use the legacy `Default*.png` naming recognised by iOS 9 when no storyboard is present (there is no `UILaunchStoryboardName` / `UILaunchImages` key). If a future iOS version ignores them, adding a `UILaunchImages` dictionary is the documented fallback.

---

## 2. Automated test suite

### Python tests (no network)

```bash
scripts/test_wsl.sh
# 148 passed, 2 skipped  (skipped = opt-in live tests)
```

Live network checks (unchanged from v0.1):

```bash
RETROSTORE_LIVE_TESTS=1 .venv/bin/python -m pytest -m live tests/test_live_providers.py -q
# 2 passed
```

CI (`.github/workflows/ci.yml`) runs the offline suite on Python 3.12 and 3.13 for pushes to `main`/`dev` and pull requests. Live tests stay skipped in CI.

What each layer proves:

- **ES5 validator:** rejects 11 modern snippets in a self-test and passes an ES5 snippet; the real `app.js` produces zero violations. Static syntax/API check, not a substitute for running on Safari 9.
- **CSS/HTML checks:** no unsupported constructs, all local `href`/`src` assets exist, every generated icon/logo/app artwork has the expected PNG dimensions, the manifest is valid.
- **IPA inspector / providers / jobs / SSH / API:** see v0.1 coverage — synthetic IPA + Mach-O fixtures, mocked HTTP for Legacy Store and Internet Archive, the full job state machine, real Paramiko transport legacy options over a socketpair, fake SSH client paths, and every API route.
- **Native app (`tests/test_ios_app.py`, 14 tests):**
  - version `0.2.0` matches across `pyproject.toml`, `retrostore.__init__`, web HTML cache-busters/footer, backend user agent and the iOS user agent; Info.plist version is checked by the verifier;
  - `Info.plist` + `Resources/` pass the full verifier contract (bundle id, iOS 9.0, `armv7`, device families, ATS, icons, orientations, no storyboards/xibs);
  - all 33 PNG assets have exact expected dimensions; tab icons are 8-bit RGBA; launch images are real branded bitmaps;
  - crafted 32-bit Mach-O fixtures: accepts a valid signed armv7/iOS 9 binary; rejects armv6, arm64, iOS 10 minimum, future SDK, `cryptid = 1`, missing `LC_CODE_SIGNATURE`, wrong CodeDirectory identifier;
  - synthetic IPA built from the real plist/assets + fixture binary passes `validate_ipa`; `__MACOSX` junk, entries outside `Payload/` and missing execute bits are rejected;
  - required French UI strings (default server URL, “Tester la connexion”, “Installer sur l'appareil”, “Compatibles iOS 9 (32-bit)”, provider names, error states, …) and all API route literals are present;
  - no `NSLog`/`printf` anywhere; the only `NSUserDefaults` key is `retrostore.server_url`; no password persistence;
  - build wiring (`IOS_SDK_PATH`, `armv7-apple-ios$(MIN_IOS)`, `ld64`, `ldid -S`, `zip`, verifier calls, setup script contents) and `.gitignore` (`ios/build/`, `dist/`, `*.ipa`);
  - `scripts/ios_patch_sdk_tbd.py` is idempotent on a copy of the stubs and fails cleanly on a missing SDK.

### Native build verification (Linux/WSL)

```bash
scripts/build_ios.sh
python3 scripts/verify_ios_ipa.py --ipa dist/RetroStore-0.2.0.ipa
```

`ios/Makefile` compiles with `-Wall -Wextra` (zero warnings) and runs `verify_ios_ipa.py` on the `.app` bundle and on the final IPA on every build. See [section 3](#3-native-app-build-verification-performed-for-v020) for the recorded results.

---

## 3. Native app build verification performed for v0.2.0

Environment: WSL2 Ubuntu 26.04, `clang` 21.1.8 (compile only), cctools-port `ld64-957.1` (commit `5ec5edc`), apple-libtapi 1100.0.11, swift-corelibs-libdispatch `0c24308`, Procursus `ldid` v2.1.5-procursus8, theos/sdks `iPhoneOS9.3.sdk` (release `master-146e41f`), Info-ZIP 3.0, Python 3.14.4.

| Check | Result |
| --- | --- |
| Toolchain reproducibility | `scripts/setup_ios_toolchain.sh` encodes every step used here (apt packages, libtapi build with `<cstdint>` and CMake-policy fixes, libdispatch, cctools-port configure/make, ldid build, SDK download, TBD patch) |
| Why not LLD | lld 17, 18 and 21 reject `-arch armv7` (`missing or unsupported -arch armv7`; 32-bit ARM Mach-O removal, LLVM D150544); lld 14 from Ubuntu 22.04 accepts the flag but fails on clang 14/21 armv7 objects (`VANILLA relocation must be extern…`) → Apple `ld64` via cctools-port |
| SDK TBD gaps found | `Foundation.tbd` lacks `NSURLSession*`, `NSMutableURLRequest`, `NSHTTPURLResponse`, `NSURLResponse`, `NSURLRequest`, `NSURLCache`, `NSHTTPCookie*`, `NSURLCredential`, `NSURLProtectionSpace`, `NSURLConnection`, `NSURLProtocol` classes (18 added); `libSystem.B.tbd` re-exports missing `libsystem/liblaunch.dylib` (empty stub created) |
| Compilation | 19 `.m` files, `-target armv7-apple-ios9.0 -fobjc-arc -fblocks -O2 -Wall -Wextra -Wno-unused-parameter`, **0 warnings / 0 errors** |
| Link | `Mach-O armv7 executable, flags:<NOUNDEFS\|DYLDLINK\|TWOLEVEL\|PIE>`; linked: UIKit, Foundation, CoreGraphics, libobjc.A.dylib, libSystem.B.dylib, CoreFoundation; `LC_VERSION_MIN_IPHONEOS version 9.0 sdk 9.3.5`; `LC_ENCRYPTION_INFO cryptid 0`; `LC_MAIN` present |
| Signature | `ldid -S`: CodeDirectory v=20400, identifier `RetroStore`, hashes sha1+sha256, embedded (`LC_CODE_SIGNATURE`) |
| Bundle | `Payload/RetroStore.app`: Info.plist, executable (0755), 33 PNGs; `verify_ios_ipa.py --bundle` OK |
| IPA | `dist/RetroStore-0.2.0.ipa`, 253 579 bytes (executable 434 944 bytes), 37 ZIP entries (2 directories + 35 files), deflate, execute bits preserved, no `__MACOSX`/`.DS_Store`, entries all under `Payload/RetroStore.app/`; `unzip -t` clean; `verify_ios_ipa.py --ipa` OK |
| Python suite | **148 passed, 2 skipped** (14 new native-app tests; existing 134 unchanged in behaviour, test_api version assertion now compares `retrostore.__version__`) |
| Physical iPad mini (`192.168.1.42`) | **Unreachable during the release build** (ping: destination host unreachable / ARP incomplete, TCP 22 closed) — the IPA was **not installed or launched on a device**. Exact install commands are in [section 5](#5-install-the-ipa-on-the-ipad--ipod-touch) |
| iPod touch 5 | Not reachable in this environment — not installed |

### Honest limitations of this verification

- **The native app was never executed.** No iOS runtime, simulator or reachable device was available. Static validation cannot catch runtime layout glitches, a UIKit edge case on iOS 9.3.5, or a typo in a label; the manual checklist in section 6 is the remaining gate. The highest-risk areas are self-sizing table cells with `UIStackView`, the wrapping badge flow (`RSFlowView`), keyboard insets on 320×568, and the first-launch modal flow.
- **RLS / iPad network:** the iPad was asleep or off the Wi-Fi; `192.168.1.42` did not answer ARP. Re-run the install commands once it is awake.
- **Backend + web UI:** the v0.1.0 live verifications (Legacy Store / Internet Archive metadata, one real Legacy Store package through the job pipeline on the mock device, desktop/mobile-browser checks) were not repeated against the live archives for v0.2.0; the backend code changed only by the version string. The offline suite passes. A RetroStore server was running on the Windows host (`http://192.168.1.28:8000/api/health` → `200`, version `0.1.0` at the time of the build); the v0.2.0 backend is source-compatible with the same API.
- **Real SSH / `ipainstaller` on device** remains unverified end-to-end (same as v0.1).

---

## 4. Web UI verification performed during v0.1.0 (2026-12-26)

| Check | Result |
| --- | --- |
| Offline pytest suite (v0.1) | 134 passed, 2 skipped |
| Live provider tests (`RETROSTORE_LIVE_TESTS=1`) | 2 passed |
| Live Legacy Store real package through `JobManager` → mock device | passed: IPA 3571 “Doodle”, 990 198 bytes, CRC valid, `armv6`+`armv7`, min iOS 3.1, icon extracted, mock install completed; temp data deleted |
| Legacy Store live metadata/icon/screenshots/IPA redirect | verified (see `PROVIDERS.md`) |
| Internet Archive live curated listing, query, metadata, detail | verified (no IA IPA downloaded) |
| Headless Edge desktop-size screenshot at 768×1024 | UI reviewed: home, detail, jobs, device; no horizontal overflow |
| Headless Edge CDP mobile emulation at 320×568 | `scrollWidth == clientWidth == 320` on home, detail, jobs, device |
| Real browser interactions (Edge via CDP) | Search “doodle” → 33 compatible results; install button → job completed; device panel test → success |
| Native Windows launcher | answered on `http://192.168.1.28:8000` (`/`, `/api/health`, `/api/search`) |
| Real iPad mini / iPod touch | not available — not performed |

---

## 5. Install the IPA on the iPad / iPod touch

Prerequisites: device on the same Wi-Fi as the PC, AppSync Unified installed, `ipainstaller` available, OpenSSH running (root / `alpine` by default). From WSL/Linux (or Git Bash on Windows):

```bash
IPA=dist/RetroStore-0.2.0.ipa          # or the downloaded release asset
DEVICE=root@192.168.1.42
SSH_OPTS="-o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa \
  -o KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1 \
  -o Ciphers=+aes128-cbc,3des-cbc -o MACs=+hmac-sha1"

scp -O $SSH_OPTS "$IPA" "$DEVICE:/var/mobile/Documents/RetroStore.ipa"
ssh $SSH_OPTS "$DEVICE" 'ipainstaller /var/mobile/Documents/RetroStore.ipa; rc=$?; rm -f /var/mobile/Documents/RetroStore.ipa; exit $rc'
ssh $SSH_OPTS "$DEVICE" 'ipainstaller -l | grep -i retrostore'   # expect: com.frarthur.retrostore
```

On Windows OpenSSH the same commands work in PowerShell after replacing `IPA` with the path to the downloaded file; the legacy algorithm options are required by iOS 9's OpenSSH. If SSH is unavailable, download the IPA on the device (or transfer it with Filza's WebDAV/SFTP) and tap it in Filza → **Installer**.

After installation, launch **RetroStore** from the home screen. If the device was asleep, `ipainstaller` fails to connect: wake the device, keep it on the charger, set **Réglages → Général → Verrouillage auto → Jamais** while testing.

---

## 6. Manual test checklist on the real devices

### A. Native app — install & first launch

- [ ] `ipainstaller -l` lists `com.frarthur.retrostore`; the home-screen icon is the orange cassette on dark navy with the label **RetroStore** (no white border/gloss artifacts on iOS 9).
- [ ] Cold launch shows the branded dark launch image briefly, then **« Connexion au serveur »** (first launch only) with the URL field pre-filled `http://192.168.1.28:8000`.
- [ ] Tap **Tester la connexion** with the server running → green box “Connexion réussie · RetroStore 0.2.0 · Fournisseurs : Démo, Legacy Store, Internet Archive · Appareil configuré : … · cible iOS 9.3.5”.
- [ ] Stop the server (or use a wrong IP/port) and test again → red box “Connexion impossible. Le serveur RetroStore ne répond pas…” within ~10 s, no crash, keyboard dismisses on scroll/Done.
- [ ] Enter an invalid address (`http://`, `ftp://x`, empty) and tap Tester/Enregistrer → French validation message, nothing saved.
- [ ] Save with the correct URL → modal dismisses, **Boutique** loads with results. Kill and relaunch the app → no first-launch screen; the saved URL is reused.
- [ ] With the server stopped, launch the app → after the request fails, “Serveur injoignable” with the configured address and buttons **Réessayer** / **Réglages du serveur**; start the server, tap **Réessayer** → results load.

### B. Native app — Boutique & détail

- [ ] Header: search bar (“Rechercher une app…”), chips **Tous / Démo / Legacy Store / Internet Archive**, switch **Compatibles iOS 9 (32-bit)** on. Results show icons, titles, developer, provider · version · size · min iOS, green “✓ Compatible iOS 9 · 32-bit” badges.
- [ ] Type `doodle` + Search → results from Legacy Store + Démo; header note explains Internet Archive is skipped while the compat switch is on; numbers (“N applications trouvées pour « doodle » · page 1”) look right.
- [ ] Switch provider to **Internet Archive** with compatibility still on → empty state hint “Internet Archive ne connaît la compatibilité qu'après téléchargement de l'IPA. Choisis « Toutes compatibilités »…”; turn the switch off → IA items appear with “⚠ Compatibilité à vérifier”.
- [ ] Provider **Démo** (empty query) lists 12 apps; **Néon Rush HD** shows “✕ Incompatible iOS 9” (visible with compat switch off or in Démo list? check the 12 apps) and its detail disables installation with the explanation.
- [ ] Scroll to the bottom → next page loads automatically or via **Charger la suite**; rotating the device reflows the list without clipped text on both 320×568 and 768×1024.
- [ ] Tap an app → detail: hero card (icon, provider · genre, title, developer, badges wrap on multiple lines), install button + note, **Fiche technique** rows, compatibility note box, **À propos** paragraphs, **Captures d'écran** horizontal strip for Demo apps (images load and scroll), **Voir la fiche source ↗** opens Safari when a source URL exists.
- [ ] Rapidly switch filters while a search is still loading → the last selection wins (stale responses ignored).
- [ ] Server becomes unreachable then **Serveur** → change URL, save → Boutique reloads from the new server (and the image cache is cleared, no stale icons).

### C. Native app — installation & File tab

- [ ] With device backend **Simulé**: Demo → **Pixel Quest** → **Installer sur l'appareil**. Button shows “Envoi de la demande…”, then the **Installation** card appears: **En attente → Téléchargement → Vérification → Transfert → Installation → Installé**, progress bar advances, message updates, inspection line “Analyse IPA : architectures : armv7 · iOS min : … · bundle : … · version : … · icône extraite”, result “Installé sur : …”.
- [ ] **File** tab shows the same job (and older ones) as cards with progress, status tag, inspection, metadata (“paquet : … · terminé le …”), buttons; while a job is active the tab badge shows the count and updates every ~1.1 s; badge clears when done.
- [ ] Install the same app again while the first is still active → backend dedupes, detail/File show the same job (no duplicate).
- [ ] Install two apps back-to-back → second stays **En attente**; **Annuler** on the queued job → status **Annulé** immediately (“Tâche annulée avant démarrage.”), **Relancer** creates a new job.
- [ ] **Annuler** a running job → “Annulation…”, job ends **Annulé**, partial files cleaned (server-side behaviour).
- [ ] Server started with `--mock-mode transfer` → job ends **Transféré** with “Fichier transféré : /var/mobile/Documents/… Ouvre Filza…” (yellow box). With `offline` / `auth` mock modes → red error box with the French device message and **Relancer** shown; for an incompatible IPA the error is shown and **Relancer** is hidden.
- [ ] **Voir la file** switches to the File tab. Leave the app during a job → polling stops (no unnecessary requests); come back → badge and File refresh immediately.
- [ ] Real SSH device: switch the Appareil tab to **SSH réel**, enter IP/user/password, **Tester la connexion** → “Test réussi · Appareil prêt (SSH + ipainstaller)…” with architecture `armv7`, iOS `9.3.5`, ipainstaller Oui, AppSync Oui. Install **Pixel Quest** (synthetic) on the real device → Installation → **Installé**; the demo icon appears on the home screen; `ls /var/mobile/Documents/retrostore-*.ipa` via SSH returns nothing.
- [ ] Wrong password → “Test en échec · Authentification SSH refusée…” / offline IP → “Test en échec · Appareil injoignable…” after ~8 s, no crash, fields remain editable.
- [ ] **Enregistrer** → password field clears, result box “Réglages enregistrés. Test de l'appareil…”, status card refreshes with the real device; the password is not present in the app's preferences (`/var/mobile/Library/Preferences/com.frarthur.retrostore.plist` should only contain `retrostore.server_url`).

### D. Native app — Appareil tab details

- [ ] Status card values on the real iPad: Architecture `armv7`, Version iOS `9.3.5`, Jailbreak Oui, ipainstaller path `/usr/bin/ipainstaller` (green), AppSync Unified Oui, Espace libre in Go/Mo, Documents accessible Oui, Dernière vérification date in French, notes listed, **Rafraîchir** re-probes (`?refresh=1`) with the spinner row.
- [ ] Switch **Simulé / SSH réel** → SSH fields enable/disable and the help text changes. Simulated test → “Test réussi · Appareil simulé prêt…” (or the configured mock mode).
- [ ] Server card shows the current address; **Réglages du serveur** opens the settings modal with **Annuler** / **Enregistrer**.
- [ ] Keyboard: focusing Port SSH shows the numeric pad with a **Terminé** toolbar; focusing lower fields scrolls them above the keyboard on 320×568; no content is permanently hidden after dismissing the keyboard.

### E. Web UI (v0.1 checklist, still valid)

- [ ] Safari → `http://<PC-LAN-IP>:8000`; cards and hero load; Share → Add to Home Screen gives the cassette icon and **RetroStore** title; standalone launch hides Safari chrome.
- [ ] Mock install, transfer/offline/auth modes, cancel/retry, device panel save/test and real SSH install behave as in v0.1 (see the v0.1 manual checklist in git history for the full list).

---

## 7. Troubleshooting on iOS 9

| Symptom | Likely cause / fix |
| --- | --- |
| `ipainstaller` fails: “Could not install…”, “signature” or immediate crash on launch | AppSync Unified missing/outdated; verify the IPA with `python3 scripts/verify_ios_ipa.py --ipa …` and reinstall with `ldid -S` signing intact (do not re-zip the app after signing without keeping the binary untouched) |
| App installs but icon is blank/white | Info.plist icon names must match the PNG base names in `Payload/RetroStore.app`; reinstall the official release IPA |
| App opens to a white/black screen | Reinstall the IPA; capture logs with `idevicesyslog`/`deviceconsole` if available and report the crash; confirm iOS ≥ 9.0 and armv7 (32-bit) |
| “Le serveur RetroStore ne répond pas” in the app | Server not running, wrong URL/port, PC firewall/profile, WSL2 NAT without `lan_setup.ps1` (use the native Windows launcher or the portproxy), or device not on the same Wi-Fi. Check `curl http://127.0.0.1:8000/api/health` on the PC and from another LAN device. Tap **Réglages du serveur** in the app. |
| “Ce serveur ne semble pas être RetroStore” | The URL answers HTTP 200 but not with RetroStore's `/api/health` JSON (wrong host/port or another web server) |
| First-launch screen keeps coming back | The URL must be saved with **Enregistrer**; nothing is saved until then |
| Search empty or only Démo results | Legacy Store / Internet Archive unreachable or rate-limited; the note/error box above the list names the failing provider; Demo works offline |
| Internet Archive shows nothing | Compatibility switch is on; Internet Archive is skipped until compatibility can be analysed. Switch to *toutes compatibilités* or select Internet Archive alone |
| Jobs stuck at “En attente” | Another job is running (serial queue) or the server is unreachable; check the File tab error banner and pull to refresh |
| “Transféré” instead of “Installé” | `ipainstaller` not found on the device; open Filza → `/var/mobile/Documents` and install the IPA manually |
| Keyboard covers a field on the Device/Serveur screen | Scroll the form (insets adjust automatically); report the field if it cannot be reached |
| WSL worked yesterday, not today | WSL2 IP changed after reboot: rerun `scripts/lan_setup.ps1` as admin or use `serve_windows.ps1` |
| SDK/build errors (`NSURLSession` undefined, `liblaunch.dylib` missing) | Run `python3 scripts/ios_patch_sdk_tbd.py ~/theos/sdks/iPhoneOS9.3.sdk` (also done automatically by `scripts/build_ios.sh`) |
| `ld64.lld: error: missing or unsupported -arch armv7` | LLD no longer supports armv7; use cctools-port `ld64` from `scripts/setup_ios_toolchain.sh` |

---

## 8. Future testing improvements

- Install and exercise `dist/RetroStore-0.2.0.ipa` on the iPad mini 1 and iPod touch 5 once they are reachable; capture screenshots at 768×1024 and 320×568 and crash logs (if any).
- Capture real-device SSH transcripts (status output, `ipainstaller` output, SFTP quirks) and codify them as fixtures.
- Add a macOS CI job that builds the same sources with Xcode/iOS Simulator (9.3 or closest available) to run UI smoke tests.
- Add a Playwright/WebKit or real-device screenshot pass for the web UI.
- Once devices are available, test a long real-device install (300–600 MB IPA) to validate memory/timeout behaviour on A5 hardware, with the native app in the foreground and the screen kept awake.
