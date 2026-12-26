# iOS 9 compatibility & testing

Target: **iOS 9.3.5 Safari / standalone home-screen web app** on **iPad mini 1 (`iPad2,5`, 768×1024)** and **iPod touch 5 (`iPod5,1`, 320×568)**, both 32-bit armv7 devices. There is no macOS/Xcode in this environment, so there is no native IPA to build or run in the iOS Simulator; verification combines automated checks, a desktop browser in mobile emulation, live archive tests, and a manual checklist for the physical devices.

---

## 1. Compatibility contract

| Area | Constraint | Enforcement |
| --- | --- | --- |
| JavaScript syntax | ES5 only: `var`, `function`, no arrows/templates/classes/`let`/`const`/destructuring/spread/async | `tests/test_frontend_es5.py` parses `static/app.js` with `esprima` and walks every AST node |
| JavaScript APIs | `XMLHttpRequest`, `JSON`, ES5 array/string methods, `addEventListener`, `getElementById`, `className`, `innerHTML`/`textContent` | AST forbidden-globals/members list + raw token checks; no `fetch`, `Promise`, `classList`, `dataset`, `closest`, `includes`, `Object.assign`, `Array.from`, … |
| CSS | Flexbox with `-webkit-` prefixes, no CSS grid, no flex `gap`, no CSS variables, no `@import`/`@font-face` | CSS test strips comments and rejects `grid*`, `gap:`, `var(--`, external URLs, `//`; requires prefixed flex rules and the 560/700/420 px breakpoints |
| Network | LAN HTTP only; remote images proxied by the backend; no CDN/external links in HTML/CSS/JS | HTML/CSS/JS checks + media proxy in `api.py` |
| Home screen | `apple-mobile-web-app-capable=yes`, `apple-mobile-web-app-status-bar-style=black-translucent`, `apple-mobile-web-app-title=RetroStore`, `viewport`, 57/76/120/152/180 `apple-touch-icon`, manifest `display: standalone` | HTML/manifest tests + PNG dimension checks |
| Layout | 320×568 single column, 768×1024 three-column grid and two-column device panel; no horizontal overflow at 320 px | CSS breakpoints + headless browser emulation described below |
| Standalone chrome | `navigator.standalone` adds a `.standalone` body class; top bar gets 20 px top padding under the translucent status bar; sticky footer via 100vh flex shell | Code review + desktop emulation (`navigator.standalone` cannot be enabled outside iOS) |
| Data size | Local assets < 2 MB total; JS < 150 KB; CSS < 80 KB | `test_frontend_asset_sizes_are_reasonable` (current: JS ≈ 53 KB, CSS ≈ 32 KB, total static ≈ 323 KiB) |

> Note: `apple-touch-startup-image` splash screens are not shipped. iOS falls back to a white/black launch image for a moment; the app itself renders immediately after the local assets load.

---

## 2. Automated test suite

Run in WSL:

```bash
scripts/test_wsl.sh
# 134 passed, 2 skipped  (skipped = opt-in live tests)
```

Live network checks:

```bash
RETROSTORE_LIVE_TESTS=1 .venv/bin/python -m pytest -m live tests/test_live_providers.py -q
# 2 passed
```

CI (`.github/workflows/ci.yml`) runs the offline suite on Python 3.12 and 3.13 for pushes to `main`/`dev` and pull requests. Live tests stay skipped in CI.

### What each layer proves

- **ES5 validator:** rejects 11 modern snippets in a self-test (arrow, `let`, `const`, template literal, shorthand property, method shorthand, class, async/await, destructuring, `for…of`, rest/spread) and passes an ES5 snippet; the real `app.js` produces zero violations. It is a static syntax/API check, not a substitute for running on Safari 9.
- **CSS/HTML checks:** no unsupported constructs, all local `href`/`src` assets exist, every generated icon/logo/app artwork has the expected PNG dimensions, the manifest is valid.
- **IPA inspector:** synthetic archives only. Covers thin/fat/byte-swapped Mach-O, armv6/armv7/armv7s/arm64, min iOS edge cases, missing executable/min iOS, largest-icon selection, legacy icon names, nested extension icons, CRC corruption, invalid ZIP and bad plist.
- **Providers:** mocked HTTP for Legacy Store and Internet Archive, including rate-politeness caching, pagination, malformed responses, timeouts, partial failures and injection-safe query construction. Demo provider fully offline.
- **Jobs:** Demo and synthetic packages through the whole state machine, cache hits, active dedupe, transfer-only fallback, offline/auth device errors, arm64 refusal, invalid ZIP, HTTP 404, size mismatch, too-large abort, slow-download cancellation, queued cancellation and restart persistence.
- **SSH backend:** actual `paramiko.Transport` over `socket.socketpair()` with our configuration helper to assert legacy KEX/host-key/cipher/MAC ordering; fake `SSHClient` for status parsing, SFTP upload, install command, cleanup, fallback, cancellation, free-space checks, error mapping and connect options.
- **API:** every route, aggregate search merging/errors, hidden internal fields, device privacy, media placeholders, install/cancel/dedupe.

---

## 3. Verification performed during development (2026-12-26)

Environment: WSL2 Ubuntu, Python 3.14.4, Paramiko 3.5.1, cryptography 44.0.3, FastAPI 0.168.5, httpx 0.29.0, pytest 9.2.0.

| Check | Result |
| --- | --- |
| Offline pytest suite | **134 passed, 2 skipped** |
| Live provider tests (`RETROSTORE_LIVE_TESTS=1`) | **2 passed** |
| Live Legacy Store real package through `JobManager` → mock device | **passed**: IPA 3571 “Doodle”, 990 198 bytes, CRC valid, `armv6`+`armv7`, min iOS 3.1, icon extracted (18 002 bytes), mock install completed; temp data deleted |
| Legacy Store live metadata/icon/screenshots/IPA redirect | verified (see `PROVIDERS.md`) |
| Internet Archive live curated listing, query, metadata, detail | verified (no IA IPA downloaded) |
| Headless Edge desktop-size screenshot at 768×1024 | UI reviewed: home, detail, jobs, device; no horizontal overflow (`scrollWidth == clientWidth == 768`) |
| Headless Edge **CDP mobile emulation** at 320×568 | `scrollWidth == clientWidth == 320` on home, detail, jobs, device; UI reviewed |
| Real browser interactions (Edge via CDP) | Search “doodle” → 33 compatible results from Legacy Store + Demo; install button → `#/jobs` → job completed; device panel “Tester la connexion” → success message |
| Native Windows launcher | `.venv-win` created, server answered on `http://127.0.0.1:8000` and LAN IP `http://192.168.1.28:8000` (`/`, `/api/health`, `/api/search`); stopped afterwards |
| PowerShell scripts syntax | `serve_windows.ps1` and `lan_setup.ps1` parse with 0 errors (UTF-8 BOM for PowerShell 5.1); `lan_setup.ps1` elevation path not executed here |
| Real iPad mini / iPod touch | **not available in this environment — not performed** |

### Honest limitations of this verification

- **No physical device was driven.** In particular, the final SSH/SFTP transfer + `ipainstaller` invocation on iOS 9 OpenSSH is verified only through Paramiko configuration tests and a fake SSH client. The status probe assumes a POSIX shell with `uname`, `sw_vers`, `command -v`, `dpkg`, `df`, `awk` — standard on jailbroken iOS 9 but worth confirming.
- **No real Safari 9 engine.** Desktop Edge with mobile viewport emulation validates layout and JS logic, not every Safari 9 rendering quirk. The static ES5/CSS checks are the main guard for Safari 9; use the manual checklist below on real hardware before relying on it.
- **iOS TLS for source links** may fail; this does not affect in-app icons/screenshots because they are proxied by the backend.
- **IA packages** were not downloaded live; only metadata/search. The job pipeline's HTTP/follow-redirect/size/ZIP logic is covered by tests and by the real Legacy Store download (which redirected to the Internet Archive file host).

---

## 4. Manual test checklist on the real devices

### Prerequisites

- iPad mini 1 (`iPad2,5`) or iPod touch 5 (`iPod5,1`) on iOS 9.3.5, jailbroken, same Wi-Fi as the PC.
- **OpenSSH** installed and running; **AppSync Unified** installed; ideally **`ipainstaller`** (if absent, prepare Filza); root password known (`alpine` by default).
- Device **Auto-Lock = Never** (Settings → General → Auto-Lock) and battery sufficiently charged.
- PC firewall allows inbound TCP 8000. For WSL2 NAT, run `lan_setup.ps1` as admin after the WSL server starts; for native Windows, `lan_setup.ps1 -Native` if needed.

### A. Home screen & rendering

- [ ] In Safari, open `http://<PC-LAN-IP>:8000`. The store loads, hero and demo cards appear (even with no Internet access).
- [ ] Share → **Add to Home Screen**; icon is the orange cassette logo, title **RetroStore**.
- [ ] Open from the home screen: no Safari address bar, status bar text is readable (dark top bar with 20 px padding; content is not hidden under the status bar).
- [ ] Rotate portrait/landscape; text is not blown up by iOS text-size adjustment; no horizontal scrolling.
- [ ] On iPod touch (320×568): header fits, filters stack, cards are readable single-column, footer and toast are visible.
- [ ] On iPad mini (768×1024): 3-column grid, detail shows two-column description/tech panel, device panel shows status/config side by side.
- [ ] Tap an app card → detail with icon, badges, description, screenshots; back link returns to results without losing the search.
- [ ] Search, provider filter, compatibility filter, pagination (Précédent/Suivant), empty state and “Réinitialiser la recherche” all work.

### B. Mock install (no device needed)

- [ ] Leave device panel on **Appareil simulé**; open **Demo → Pixel Quest → Installer sur l'appareil**.
- [ ] Queue view shows Download → Verification → Transfer → Installation → **Installé**; progress bar reaches 100 %, inspection box lists `armv7`, iOS 5.1.1, bundle id and “icône extraite”.
- [ ] Install the same app again: second job reports package reused from cache.
- [ ] Try **Néon Rush HD** with “Toutes compatibilités”: detail shows **Incompatible iOS 9**, install button disabled.
- [ ] With `--mock-mode transfer`, installing ends as **Transféré** and shows the Filza instructions.
- [ ] With `--mock-mode offline` or `auth`, job ends as **Échec** with the corresponding French message; header chip turns red.
- [ ] Start a job, tap **Annuler** while it is active: progress stops, status becomes **Annulé**, queue badge returns to 0 after completion. With two jobs queued, cancelling the second while queued shows “Tâche annulée avant démarrage.”

### C. Real SSH device

- [ ] Go to **Appareil**, select **Appareil réel (SSH + ipainstaller)**, enter IP/user/password, tap **Tester la connexion**. Expected: “Test réussi · Appareil prêt (SSH + ipainstaller)” and architecture `armv7`, iOS `9.3.5`, ipainstaller Oui, AppSync Oui. If SSH connects but `ipainstaller` is absent, expect “SSH connecté — transfert seul” with a yellow chip.
- [ ] Wrong password → “Authentification refusée…” (no crash). Device offline / wrong IP → “Appareil injoignable…” within ~8 s. Wrong port similarly.
- [ ] Tap **Enregistrer**; status card refreshes with the real device info; the password field is empty again and no password is displayed anywhere or stored in `data/retrostore.db` (check with `strings data/retrostore.db | grep -i <password>` — should be empty).
- [ ] With Auto-Lock set to Never and screen kept awake, install **Demo → Pixel Quest** on the real device. Expected: transfer progress, Installation, **Installé**; `Pixel Quest` demo icon appears on the home screen (synthetic app; launching it is not expected to do anything useful). Remote IPA removed: `ls /var/mobile/Documents/retrostore-*.ipa` via SSH returns nothing after success.
- [ ] Install a real small iOS 9-compatible app from Legacy Store (e.g. search “doodle”, choose a small app whose min iOS ≤ 9.3.5). Expected: download progress, inspection summary, transfer, installation; the app appears on the home screen. Confirm the description/source link/metadata look correct.
- [ ] If `ipainstaller` is not installed: job finishes **Transféré**; open Filza → `/var/mobile/Documents`, find `retrostore-…ipa`, tap it, install; the file stays in Documents.
- [ ] Simulate a forced install failure (e.g. temporarily rename `ipainstaller`, or use an encrypted copy): job shows **Échec** with `ipainstaller` exit code/output and the remote path; the IPA remains in Documents for Filza.
- [ ] Internet Archive: select provider **Internet Archive** and compatibility **Toutes compatibilités**. Cards show placeholder icons and “Compatibilité à vérifier”. Try installing one small item: either it succeeds (armv7 + min iOS ≤ 9.3.5) and gains an extracted icon, or it fails with an “IPA incompatible” error before transfer. A known arm64-only IA item should be refused before touching the device.
- [ ] Optional: lock the screen during a transfer to observe the expected failure/interruption behavior; confirm the job reports a clear device timeout/offline error rather than hanging forever.

### D. Network/launcher modes

- [ ] WSL mode: `scripts/serve_wsl.sh` + admin `scripts/lan_setup.ps1`; open from iPad. After a Windows/WSL restart, rerun `lan_setup.ps1` if needed.
- [ ] Native Windows mode: `scripts/serve_windows.ps1`; open `http://<LAN-IP>:8000` from iPad (firewall allowed).
- [ ] Stop the server and refresh the iPad page: the app still shows the shell, and API calls show the French “Le serveur RetroStore ne répond pas…” error rather than freezing.

---

## 5. Troubleshooting on iOS 9

| Symptom | Likely cause / fix |
| --- | --- |
| Safari spins or says server unreachable | PC firewall/public Wi-Fi profile; WSL2 NAT needs `lan_setup.ps1`; wrong IP. Verify `curl http://127.0.0.1:8000/api/health` on the PC, then from another LAN device. |
| “Appareil injoignable” | iPad/iPod not on the same Wi-Fi, OpenSSH not installed/running, wrong IP/port, or client isolation enabled on the router. |
| “Authentification SSH refusée” | Wrong username/password. Try `root` / `alpine`; if the password was changed, enter the new one. |
| “Négociation SSH impossible” | Device SSH server offers only an algorithm not available even in Paramiko 3.5.1; confirm requirements pin (`paramiko==3.5.1`, `cryptography==44.0.3`) were installed in the active venv. |
| Job hangs at Transfert / Installation | Screen locked or Auto-Lock fired; keep the device awake with Auto-Lock = Never. Cancel and retry. |
| `ipainstaller` error / installation fails | AppSync Unified missing or outdated; encrypted/arm64 IPA; insufficient storage. The error shows command output and the IPA remains in `/var/mobile/Documents` for Filza. |
| “Transféré” instead of “Installé” | `ipainstaller` not found on the device. Use Filza as instructed or install `ipainstaller`. |
| Icons missing/grey placeholder | Archive icon failed to load or IA package not analysed yet; the placeholder is intentional. Install once to extract an icon. |
| Legacy Store / IA warning in search | Provider unreachable/rate-limited; Demo results still work. Retry later. For IA, remember to switch compatibility to “Toutes compatibilités”. |
| “Taille inattendue” download error | Archive file changed or connection dropped. Retry; the partial file is deleted automatically. |
| Source link does not open | iOS 9 TLS/CA cannot negotiate modern HTTPS on the archive site; open the link on a modern computer. Installation is unaffected. |
| WSL worked yesterday, not today | WSL2 IP changed after reboot: rerun `scripts/lan_setup.ps1` as admin (or use `serve_windows.ps1`). |

---

## 6. Future testing improvements

- Capture real-device SSH transcripts (status output, `ipainstaller` output, SFTP quirks) from an iPad mini 1 and iPod touch 5 and codify them as fixtures.
- Add a Playwright/WebKit or real-device screenshot pass to CI (currently suited to a manual/lab run).
- Test a long real-device install with a 300–600 MB IPA to validate memory/timeout behavior on A5 hardware.
- Add optional certificate handling / `itms-services` only if a concrete need appears; current design intentionally keeps LAN HTTP + server-side proxy.
