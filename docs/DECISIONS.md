# Design decisions

Each section records a decision, the reasoning, and alternatives that were rejected. The guiding constraints were: **iOS 9.3.5 compatibility** (Safari for the web UI, UIKit for the native app), **no macOS/Xcode**, **offline usability**, **testability**, and a **small maintainable stack**.

> v0.1 shipped as a web app (D1). v0.2.0 keeps the web UI and backend and adds a native, installable IPA companion app: see **D23–D26** at the end of this document.

---

## D1 — Web app added to the home screen instead of a native IPA

**Decision:** Ship RetroStore as a self-hosted FastAPI web app whose UI runs full-screen in iOS 9 standalone mode after “Add to Home Screen”.

**Why:** Building a native IPA needs macOS, Xcode and an iOS 9-era SDK, none of which exist in this environment. A web app can be developed, tested and updated on Linux/Windows, needs no code signing or provisioning, and matches the actual constraints of the target device: iOS 9 Safari is old but fully capable of a carefully written ES5/flexbox UI. Standalone mode with `apple-mobile-web-app-capable`, a custom home-screen icon and a translucent status-bar treatment removes most browser chrome. Because the page is served over the LAN, updates are immediate.

**Rejected:**
- *Native iOS app / IPA* — impossible without macOS/Xcode here; installing/updating it would require the same SSH pipeline anyway.
- *Electron/desktop wrapper* — irrelevant on the iPad.
- *On-device-only HTML file* — no shared LAN server, no archive API proxying, no SSH installs.

**Trade-offs:** the server must be reachable on the LAN, and the app is not usable away from home without a reachable server.

> **Partially superseded by D23 (v0.2.0):** the web app remains supported and is still served at `/`, but RetroStore is now also shipped as a native, installable IPA (UIKit / Objective-C) built on Linux without Xcode. The “no macOS/Xcode” constraint was solved by a Linux cross-build toolchain rather than by giving up on a native app.

---

## D2 — Classic ES5 + XMLHttpRequest, enforced by an AST validator

**Decision:** `static/app.js` is written by hand in strict ES5: only `var`/`function`, `XMLHttpRequest`, ES5 array/string methods, no `fetch`, Promises, arrow functions, template literals, `let`/`const`, classes, destructuring, spread or modern DOM helpers (`classList`, `dataset`, `closest`, `includes`, `Object.assign`, `Array.from`, …). The test suite parses the file with `esprima` and rejects ES6+ node types, non-`var` declarations, shorthand methods/properties, forbidden global identifiers and forbidden member names; raw token checks cover backticks, `=>`, `?.`, `??`, `...`, `**`, etc. The validator itself is self-tested against modern snippets.

**Why:** Safari 9 lacks `fetch`, Promises and many convenience APIs. A build/transpile step would still leave polyfill and DOM-API gaps and would make debugging on the device harder. Hand-written ES5 has no toolchain, loads instantly on an A5 CPU and is directly inspectable. XMLHttpRequest polling is simple, works through iOS 9 quirks, and uses far fewer connections/features than EventSource/WebSockets.

**Rejected:**
- *Babel/TypeScript transpilation with polyfills* — extra Node toolchain, larger bundle, still does not polyfill DOM APIs, and risks accidentally emitting unsupported helpers.
- *Modern JS without checks* — likely to break silently on the target browser.
- *Server-rendered multi-page app* — more full-page loads over old Safari, harder to keep live progress/state, and no clear benefit for a small catalogue UI. Static ES5 SPA with hash routing gives instant view switches and works well in standalone mode.
- *SSE / WebSocket progress* — iOS 9 EventSource has known quirks and reconnect behaviour is hard to control; 1.1 s XHR polling is robust and cheap on a LAN.

---

## D3 — Flexbox CSS without grid, gap or custom properties; all assets local

**Decision:** Hand-written `style.css` uses prefixed + unprefixed flexbox, percentage/flex-basis columns, margins/negative gutters, system fonts, locally generated PNGs and no CSS grid, flex `gap`, CSS variables, `@import`, web fonts, CDNs or external URLs.

**Why:** iOS 9 Safari predates CSS Grid, flex `gap` and custom properties. Hosting fonts/CDN assets fails on old TLS/CA stores and breaks offline use. Keeping images local also avoids mixed-content and CORS issues. The visual language — midnight ink, warm paper, orange/mint accents, chunky borders and hard shadows, pixel-art logo and icons — is deliberately specific rather than a generic Bootstrap-like look.

**Rejected:**
- *Bootstrap / Tailwind / UI kit* — modern versions assume unsupported CSS; old Bootstrap looks generic and adds weight.
- *CSS Grid with float fallback* — extra complexity and risk; flexbox handles two breakpoints easily.
- *Remote fonts/icons* — TLS/CA and offline problems.

---

## D4 — Backend in Python: FastAPI + uvicorn + httpx + Pydantic

**Decision:** FastAPI for the HTTP API, uvicorn as server, httpx for async provider requests and streaming downloads, Pydantic v2 for models and validation. A `create_app()` factory injects settings, registry, device manager and HTTP transport for tests.

**Why:** Provider fan-out is I/O-bound; `async` httpx makes concurrent aggregate search and metadata fetching straightforward. Pydantic gives one schema shared by API responses, providers and jobs. FastAPI dependency injection keeps the test suite fast and hermetic (no monkeypatching of global clients). The stack runs on Linux and Windows with wheels only.

**Rejected:**
- *Flask + requests* — synchronous fan-out needs threads; no built-in schema/validation; more boilerplate.
- *Django* — heavy for a single-user LAN tool; ORM/admin not needed.
- *Node/Express* — would split the project across two runtimes and make it easier to accidentally ship modern JS; Python is already required for Paramiko.
- *SQLAlchemy/ORM* — two tiny tables do not justify an ORM; stdlib `sqlite3` is transparent and cacheable.

---

## D5 — Pin Paramiko 3.5.1 and cryptography 44.0.3 for legacy SSH

**Decision:** `requirements.txt` pins `paramiko==3.5.1` and `cryptography==44.0.3`, and the SSH backend uses a custom `transport_factory` to move `ssh-rsa`, SHA-1 Kex (`diffie-hellman-group14-sha1`, `diffie-hellman-group1-sha1`, `diffie-hellman-group-exchange-sha1`), CBC ciphers (`aes128-cbc`, `3des-cbc`) and `hmac-sha1` to the front of the negotiation lists.

**Why:** iOS 9's OpenSSH only offers legacy algorithms: `ssh-rsa` host keys, SHA-1 key exchange, CBC ciphers and `hmac-sha1`. Paramiko 4+/5+ removed `ssh-rsa`, and cryptography 45+ removed TripleDES, which Paramiko 3.5 needs for `3des-cbc`. Those pins are therefore a functional requirement, not nostalgia. `aes128-ctr` and modern algorithms stay available as fallbacks. Password auth is used, so `PubkeyAcceptedAlgorithms` is not strictly needed, but `_preferred_pubkeys` is also reordered for completeness.

**Rejected:**
- *Modern Paramiko* — fails to negotiate with old Dropbear/OpenSSH due to missing `ssh-rsa`/SHA-1.
- *Subprocess `ssh`* — depends on the host's OpenSSH version and config, quoting/output parsing differs across Windows/Linux, harder to cancel/observe cleanly.
- *pymobiledevice3 / usbmuxd* — requires USB and a different deployment model; the task is LAN SSH, and the user already has OpenSSH on the device.
- *libssh2/binary wheels* — less portable than Paramiko for this use.

---

## D6 — Provider abstraction + registry, with three providers

**Decision:** A small `Provider` ABC normalises results to `AppRecord`; `ProviderRegistry` holds enabled providers in configured order. Ship:
1. **Demo** — bundled and offline;
2. **Legacy Store** — primary real provider using its public emulator endpoint;
3. **Internet Archive** — secondary real provider using public `advancedsearch` + `metadata`.

**Why:** Different archives expose very different data and compatibility information. A common schema lets the API, UI and job pipeline ignore those differences. Legacy Store is uniquely valuable because its API already analyses binaries and returns the single best compatible copy, matching the target devices; Internet Archive adds breadth; Demo makes the store usable offline and makes tests deterministic.

**Rejected:**
- *Scraping apple.com / the dead App Store* — no public API, content is not legitimately available, login-walled/unauthorised sources are off-limits.
- *Calling archive APIs directly from the iPad* — old Safari TLS/CA support is unreliable, CORS is not guaranteed, and compatibility checking/downloads need a server anyway.
- *One hard-coded provider* — brittle and misses offline/demo needs.
- *Fetching all legacy iOS archive sources at any cost* — only documented, public endpoints were used; rate limits and cache expectations were respected.

---

## D7 — Compatibility rule: `armv7` present AND minimum iOS ≤ 9.3.5

**Decision:** A package is “Compatible iOS 9 (32-bit)” only if its executable contains an `armv7` slice and `MinimumOSVersion ≤ 9.3.5`. `armv6`-only, `arm64`-only and higher-min-iOS packages are refused. The rule is applied both to archive metadata (Legacy Store) and to the actual binary inspected after download; the binary inspection is authoritative for every job.

**Why:** The target devices are 32-bit armv7 machines on iOS 9.3.5. Treating every “32-bit” label or provider claim as truth is unsafe; archives can contain encrypted, mislabeled or newer packages. Refusing an incompatible IPA *before* transferring it to the device avoids confusing `ipainstaller` failures.

**Rejected:**
- *Trusting provider flags only* — encryption/arm64 mislabels would reach the device.
- *Accepting armv6-only packages* — outside the stated rule and unreliable on iOS 9; explicitly not certified.
- *Checking on the device* — no reliable tooling guaranteed there; the server has the bytes.

---

## D8 — Inspect IPAs on the server, in pure Python, before install

**Decision:** `ipa.py` reads the ZIP in place: `Info.plist` with `plistlib`, Mach-O/FAT headers from a 64 KiB read of the executable, icon candidates selected by pixel dimensions, optional `testzip()` CRC validation. No extraction to disk, no execution.

**Why:** The server downloads the package anyway. Pure Python works on Linux and Windows with no native tools, is fast (only a few small reads unless CRC verification is on), and is fully testable with synthetic archives. Extracting icons server-side lets the UI show real icons over local HTTP and avoids old-Safari TLS issues.

**Rejected:**
- *External tools (`unzip`, `lipo`, `otool`, `plutil`)* — not portably installed, harder to sandbox/test.
- *Trusting filename/size only* — cannot detect arm64 or corruption.
- *Inspecting on the iPad* — no guaranteed tooling; would waste transfer time.
- *Pillow for icons* — unnecessary; a tiny pure-stdlib PNG dimension parser and icon handling are enough.

---

## D9 — Download on the server, then push over SSH/SFTP; mock device by default

**Decision:** `JobManager` downloads/streams the IPA into a local cache with progress, verifies and inspects it, then `DeviceManager` pushes it to `/var/mobile/Documents` with SFTP and runs `ipainstaller`; if `ipainstaller` is missing, the result is `transferred` and the file stays for Filza. The default device backend is an in-process mock.

**Why:** The iPad cannot reliably download modern HTTPS archives itself, and server-side download enables caching, dedupe, size/CRC checks, inspection and a clean progress/cancel UX. AppSync Unified + `ipainstaller` is the known jailbreak install path; the Filza fallback makes the tool useful even without `ipainstaller`. A mock default keeps first-run demos and CI safe; switching to SSH is explicit in the device panel.

**Rejected:**
- *`itms-services://` OTA manifest install* — requires the device to fetch the IPA over HTTPS (TLS/CA issues), gives no inspection/progress/cancel control, and Legacy Store manifests are outside our install pipeline.
- *On-device Safari download* — same TLS problem, no queue, no verification.
- *USB/AFC install* — contradicts the LAN/SSH goal and ties the setup to USB forwarding.
- *Requiring a real device on first run* — poor demo/testing experience and risky.
- *`ipainstaller` via `system()` on the device without checking* — failures would be opaque; we capture exit status/output and keep the file for manual recovery.

---

## D10 — SQLite for metadata cache and jobs

**Decision:** One stdlib SQLite database in `data/retrostore.db`: `kv_cache` with absolute expiry timestamps and `jobs` with JSON payloads. Short-lived connections + WAL.

**Why:** No extra service; transactional; TTL logic is trivial; job history survives restarts (with recovery of interrupted jobs); media files stay on disk with hashed names. The cache is naturally inspectable and easy to clear (`/api/cache/clear`, delete `data/cache`).

**Rejected:**
- *JSON files* — manual locking/atomicity problems across API threads and the worker.
- *In-memory only* — loses cache and job history at every restart.
- *Redis/memcached* — an external daemon for a single-user LAN tool.

**Trade-offs:** no cross-process sharing; run one uvicorn worker process.

---

## D11 — Media proxy + disk cache instead of hotlinking archive images

**Decision:** Every icon and screenshot URL exposed by the API points back to our server (`/api/apps/{provider}/{id}/icon`, `/screenshot/{i}`). The backend fetches remote images and caches bytes in `data/cache/{icons,screenshots}`; extracted IPA icons take priority; failures return a local placeholder.

**Why:** iOS 9's trust store and TLS stack often reject modern certificate chains/ciphers used by archive CDNs. The device only talks to our LAN server over HTTP. Caching keeps repeat browsing fast, avoids hammering archives, and allows IA icons to appear after a package has been inspected. Centralising the proxy also prevents arbitrary remote URLs from being fetched by clients.

**Rejected:**
- *Direct remote `<img src>`* — breaks on old TLS, offline demos, mixed content, and is slower.
- *Embedding images as data URIs in JSON* — bloats responses and defeats browser caching.
- *No proxy, text-only cards* — much worse UX.

---

## D12 — Internet Archive: unknown compatibility is handled honestly

**Decision:** IA entries carry `compatible: null` with a clear note. When the “Compatibles iOS 9 (32-bit)” filter is active, IA is skipped in aggregate search with an on-screen note; the compatibility filter option “Toutes compatibilités” (or selecting IA alone) exposes it. IA downloads go through the same binary inspection gate as every other provider.

**Why:** Checking compatibility would require downloading every candidate IPA during search, which is slow, bandwidth-heavy and impolite. Pretending heuristic filename values are certified compatibility would be misleading. The UI explains exactly what is known and what will be verified after download.

**Rejected:**
- *Download every IA IPA during search* — unacceptable cost/latency.
- *Treat filename `iOSx.y` as certified* — no architecture proof.
- *Hiding IA entirely* — loses a real, useful archive provider.

Also: for empty queries IA lists curated items (`legacyiosapparchive`, `misc-32-bit-ios-ipas`) without needing fragile search terms; keyword queries use `advancedsearch` restricted to `collection:(ipaarchive)` and a 100 KB–4 GB item-size window to avoid trying to parse gigantic multi-app items during search. Tokens are sanitised and quoted to avoid Solr injection.

---

## D13 — Legacy Store: local pagination over its capped emulator endpoint

**Decision:** Use `/api/emulator/apps` with `device=iPad2,5`, `os=9.3.5`, `limit=50` (plus `q`), cache the raw response for 15 min and paginate the ≤50 items locally. Details are enriched from `/api/v1/copies/{ipa_id}`, `/api/v1/apps/{app_store_id}` and `/screenshots` with long TTLs.

**Why:** That endpoint is purpose-built for old devices and returns binary-derived compatibility, architectures, installability and one best copy per app. It has no cursor and caps at 50, so true server-side pagination is impossible. Local pagination keeps the UI consistent and honest (the note tells users to refine the query for more results). The live service accepts `iPad2,5`/`iPod5,1` even though its published OpenAPI enum only lists three older models; this was verified live and the defaults are configurable.

**Rejected:**
- *Search `/api/v1/apps` then fetch every app detail to compute compatibility* — many more requests, rate-limit heavy, slower, and duplicates binary analysis the emulator endpoint already provides.
- *No pagination* — poor UX with 50 items.
- *Scraping the website HTML* — API is documented and cleaner.

---

## D14 — Job queue: one sequential worker, threaded, with polling

**Decision:** `ThreadPoolExecutor(max_workers=1)` (configurable via `RETROSTORE_JOB_WORKERS`) with blocking httpx streaming and Paramiko; jobs persisted as JSON in SQLite; UI polls `/api/jobs` every ~1.1 s while anything is active.

**Why:** SSH/SFTP transfer and install are blocking operations; keeping them in a dedicated worker avoids blocking FastAPI's event loop and prevents two jobs from racing on the same device. Sequential jobs give deterministic progress and simple cancellation semantics. `max_workers=1` is configurable for future parallelism. Polling is trivial and reliable in Safari 9.

**Rejected:**
- *Async downloads + async Paramiko* — Paramiko is blocking; wrapping it adds threads anyway.
- *Parallel installs* — corrupts progress/device state; risky.
- *Celery/RQ* — broker/extra daemon overkill.
- *Background jobs only in memory* — loses state at restart.

---

## D15 — Device settings in memory; password never persisted

**Decision:** Device config lives in `DeviceManager` memory, initialised from env/CLI. `PUT /api/device/config` updates it; empty/omitted password keeps the previous one. API responses only expose `has_password`. Nothing device-secret is written to SQLite/logs.

**Why:** A password is only needed while the server is running; persisting it in SQLite on a LAN tool would add risk with little benefit. The UI can re-enter it; env vars cover unattended setups. The default `alpine` is public knowledge, and the docs recommend changing it on the device.

**Rejected:**
- *Store plaintext password in SQLite* — avoidable secret at rest.
- *OS keyring* — headless WSL/Windows portability issues.
- *Return password to pre-fill the form* — increases exposure for no UX gain; the password field stays blank with “laisser vide pour conserver”.

---

## D16 — Demo provider with synthetic packages and procedural art

**Decision:** Bundle 12 fictional apps and generate icons/screenshots/logo with a dependency-free PNG/pixel-art module (`pngtools.py`). Demo “IPAs” are tiny synthetic ZIPs with an `Info.plist`, fake Mach-O header and generated PNG icon, built on demand by `synthetic.py`.

**Why:** The store must look and work immediately offline in tests/demos, and the install pipeline needs a downloadable package without distributing copyrighted software. Synthetic packages exercise the real inspector, job pipeline and mock installer end-to-end. Generated art avoids licensing issues and Pillow. The repository stays small (~300 KB static).

**Rejected:**
- *Commit real freeware IPAs* — copyright/security risk and large binaries.
- *Placeholder grey boxes* — poor demo; the generated pixel art makes the catalog look intentional.
- *Download demo packages* — would fail offline.
- *Pillow at runtime* — extra binary dependency for simple pixel drawing.

---

## D17 — Defaults: bind `0.0.0.0`, mock device, 2 GiB download cap

**Decision:** The server listens on `0.0.0.0:8000`; default device backend is `mock`; downloads over 2 GiB (`RETROSTORE_MAX_DOWNLOAD_MB`) are rejected before/while streaming; CRC verification is on by default.

**Why:** Binding all interfaces is required for LAN access from the iPad. Mock-by-default makes first launch safe and functional; real SSH is one panel switch away. A size cap protects the host disk from unexpectedly huge archive items; 2 GiB covers large period games. CRC tests the whole archive cheaply enough with `verify_crc` configurable.

**Rejected:**
- *Bind 127.0.0.1* — unreachable from the iPad without extra proxy; contrary to the goal.
- *SSH by default* — first-run failures for anyone without a configured device.
- *Unlimited downloads* — risk of disk exhaustion.

---

## D18 — Two launchers: WSL shell + native Windows PowerShell; admin LAN helper

**Decision:** `scripts/serve_wsl.sh` bootstraps `.venv` + runtime deps and binds `0.0.0.0`. `scripts/serve_windows.ps1` bootstraps a separate `.venv-win` and runs natively (prints LAN IPs). `scripts/lan_setup.ps1` (admin) configures either WSL2 `netsh portproxy` + firewall, or with `-Native` only the firewall rule for native Windows.

**Why:** The repo contains a Linux `.venv`, unusable from Windows Python. Supporting both launchers lets WSL users reuse `.venv`, while Windows-native avoids WSL2 NAT/portproxy entirely (and was verified on the LAN IP on this machine). The admin helper is optional for WSL2 NAT and explicit about requiring elevation. Scripts are UTF-8 with BOM so Windows PowerShell 5.1 displays French accents correctly.

**Rejected:**
- *Only WSL* — consistent with existing tooling here, but native Windows is a simpler LAN path for many users.
- *Only Windows* — loses the existing `.venv`/WSL dev workflow and the Linux CI parity.
- *Auto-elevating or silently editing firewall rules* — surprising and requires UAC; we print instructions and ship a separate opt-in admin script.

---

## D19 — Tests-first, mocked providers, opt-in live tests

**Decision:** The default suite never touches the network or real IPAs. Archive HTTP is mocked with `httpx.MockTransport`; SSH is tested with a fake `SSHClient` plus a real Paramiko `Transport` over `socket.socketpair()` to assert the legacy algorithm ordering; jobs use Demo/synthetic packages. Live tests are marked `live` and skipped unless `RETROSTORE_LIVE_TESTS=1`.

**Why:** Deterministic, fast offline tests are essential for contributors and CI; live endpoints can change or rate-limit. The socketpair test proves the actual pinned Paramiko accepts our legacy options without needing an SSH server. Live tests give an explicit, repeatable way to re-verify the real APIs.

**Rejected:**
- *Recording large HTTP fixtures* — brittle and large; small handcrafted JSON fixtures cover the parsing.
- *Network tests in CI* — flaky and impolite to public archives.

---

## D20 — French UI, English documentation (with French quick notes)

**Decision:** All user-facing UI, API errors, status labels and job messages are in French. Code identifiers and developer documentation are in English, with French terms quoted where they appear on screen.

**Why:** The user (and target audience) is French; clear French error messages (“Authentification SSH refusée…”, “Transféré — ouvrez Filza…”) make failures actionable on a small screen. English docs/code keep the repository consistent with typical open-source conventions and the existing codebase.

**Rejected:** English UI (less natural for the user), French-only code/docs (mixed-language identifiers or excludes contributors).

---

## D21 — Job/device error model and cleanup rules

**Decision:** Failures are explicit states with stable `error_code` values and French messages; cancelled/failed downloads remove partial files; successful installs and cancelled uploads remove the remote IPA; failed `ipainstaller` runs keep the remote IPA for Filza and mention its path; a device error leaves the downloaded IPA in the local cache (useful for retry and icon extraction).

**Why:** On old hardware, clear recovery paths matter more than abstract purity. Keeping a failed-install IPA on the device means the user can finish via Filza; keeping the verified cache file makes “Relancer” instant. Removing `.part` files prevents disk leaks.

**Rejected:** Deleting everything on any failure (loses manual recovery / forces re-download); leaving partial files (disk clutter, confusing cache hits).

---

## D22 — Known trade-off: offline cache has no automatic eviction

**Decision:** Downloaded IPA packages persist in `data/cache/ipas` for cache hits and retries; there is no LRU eviction in 0.1.0.

**Why:** The main use case is a handful of small period games, and re-downloading 30–100 MB over archive links is slow. Manual cleanup (`rm -rf data/cache/ipas`) is documented.

**Rejected:** Automatic eviction (risk of deleting a package needed for retry, more settings) — a candidate for a future version with a disk budget.

---

## D23 — Native installable IPA companion app, in Objective-C + UIKit, alongside the web app

**Decision:** Keep the FastAPI backend and the ES5 web UI exactly as they are, and add a second client: a native iOS app (“RetroStore”, bundle id `com.frarthur.retrostore`, deployment target iOS 9.0, `armv7` only) written in Objective-C with ARC and programmatic UIKit (no storyboards, xibs or Swift). It talks to the same LAN HTTP API (`/api/health`, `/api/providers`, `/api/search`, `/api/apps/…`, `/api/install`, `/api/jobs…`, `/api/device/…`) and is packaged as `dist/RetroStore-<version>.ipa`.

**Why:** v0.1 answered the “retro App Store on iOS 9” need with a home-screen web app, but the user actually wanted **an IPA they can install on the device** like an app from the App Store. A native app gives a real home-screen presence, native navigation, native text fields/keyboard and scroll physics on A5 hardware, and no dependency on Safari 9 layout quirks. Keeping the web UI costs nothing (the backend is unchanged) and preserves a desktop browser fallback.

Objective-C + UIKit was chosen over Swift because every iOS 9-era runtime detail is directly available in the 9.3 SDK headers, no Swift runtime libraries need to be embedded (Swift 5+ toolchains no longer target iOS 9/armv7 well or at all), and a 19-file Objective-C app links to a ~430 KB Mach-O with only UIKit/Foundation/CoreGraphics/libobjc/libSystem. Programmatic views avoid the nib/storyboard compiler (`ibtool`), which is not available in a Linux clang + ld64 toolchain, and make the whole UI reviewable as source. The default server URL (`http://192.168.1.28:8000`, the docs' LAN example) is editable and persisted in `NSUserDefaults`; the first launch opens the server setup screen; unreachable servers show a French error state with “Réessayer” and “Réglages du serveur”.

**Rejected:**
- *WKWebView / UIWebView wrapper around the existing web UI* — still needs a native shell, icons, signing and the same toolchain, but adds a second web engine to debug on iOS 9, breaks the “real app” feel, and offers nothing over the Safari home-screen version already shipped in v0.1. The user explicitly asked for an installable app, not a browser container.
- *Building on-device (Theos/clang on the jailbroken iPad)* — slow and fragile on A5 hardware, needs an SDK and toolchain installed on the device, and cannot be validated reproducibly; the build machine is the PC anyway.
- *Requiring macOS + Xcode* — no macOS exists in this environment; the build must be reproducible on Linux/WSL and in CI. Xcode would still need a developer certificate or ad-hoc signing for AppSync devices.
- *Swift* — Swift toolchains that support iOS 9 are old and unmaintained, Swift runtime embedding bloats the IPA, and `ibtool`-free programmatic UI is equally easy in Objective-C.
- *React Native / Flutter / Capacitor* — no viable iOS 9 + armv7 support, large runtimes, and a JavaScript bridge for an app that is mostly native lists and forms.
- *Shared C/C++ core with the Python backend* — the API contract is small and stable (JSON over HTTP); duplicating a thin client is simpler than a cross-language core.

**Trade-offs:** two clients to keep in sync with the API (guarded by `tests/test_ios_app.py` string/contract checks and the existing API tests); the native app still needs the LAN server, like the web app.

---

## D24 — Linux cross-build: clang + cctools-port ld64 + TAPI + ldid against theos iPhoneOS9.3.sdk

**Decision:** Build the IPA on Linux/WSL without Xcode:

- **Compiler:** Ubuntu `clang` 21 (`-target armv7-apple-ios9.0 -isysroot iPhoneOS9.3.sdk -fobjc-arc -fblocks -O2 -Wall -Wextra`).
- **Linker:** Apple’s `ld64` ported by [cctools-port](https://github.com/tpoechtrager/cctools-port) (cctools 1035.1.102 / ld64 957.1), built once into `/opt/ios-toolchain` together with [apple-libtapi](https://github.com/tpoechtrager/apple-libtapi) 1100.0.11 (needed to read the SDK’s `.tbd` stubs) and `swift-corelibs-libdispatch` (ld64 parallelism).
- **Pseudo-signing:** [Procursus ldid](https://github.com/ProcursusTeam/ldid) v2.1.5 (`ldid -S`), an ad-hoc signature accepted by AppSync Unified on the target devices.
- **SDK:** `theos/sdks` `iPhoneOS9.3.sdk`. Two gaps in its text stubs are patched idempotently by `scripts/ios_patch_sdk_tbd.py`: `Foundation.tbd` omits iOS 7–9 Objective-C classes such as `NSURLSession`, `NSURLSessionConfiguration`, `NSMutableURLRequest`, `NSHTTPURLResponse` (added to `objc-classes`), and `libSystem.B.tbd` re-exports `liblaunch.dylib` whose stub is missing (empty stub created).
- **Packaging:** `Payload/RetroStore.app` is zipped into `dist/RetroStore-<version>.ipa`; `scripts/verify_ios_ipa.py` validates the plist, icons/launch images, Mach-O (32-bit armv7 `MH_EXECUTE` + PIE, `LC_VERSION_MIN_IPHONEOS 9.0`, cryptid 0, linked dylibs, embedded CodeDirectory) and ZIP layout.
- Everything is scripted: `scripts/setup_ios_toolchain.sh` (one-time, root) and `scripts/build_ios.sh` / `ios/Makefile` (per build).

**Why:** LLD’s Mach-O linker (`ld64.lld`) **cannot link armv7**: [LLVM D150544](https://reviews.llvm.org/D150544) removed the partially supported 32-bit ARM backend in LLVM 17. Ubuntu 26.04 ships lld 17–21 (all reject `-arch armv7`); an older Ubuntu 22.04 lld 14 accepts the architecture flag but fails on real relocation records (`VANILLA relocation must be extern…`). Apple’s ld64 from cctools-port is the only maintained Linux-hosted Mach-O linker with working armv7 support, and it understands the TAPI `.tbd` files after building libtapi. ldid ad-hoc signing is the standard jailbreak distribution path: the target devices run AppSync Unified 116.0 and `ipainstaller` 3.4.1, which install fakesigned/unsigned IPAs without an Apple developer certificate.

**Rejected:**
- *Theos as the build system* — Theos still relies on the same clang + ld64 + ldid pieces on Linux; it adds a dependency and hides flags, while a ~90-line Makefile is transparent and enough for one app.
- *ld64.lld from a newer LLVM* — armv7 support was removed; lld 14 is incomplete (relocation errors).
- *osxcross / macOS SDK* — heavier, requires Apple SDK redistribution questions, and its ld64 is the same cctools-port code.
- *No ldid (unsigned binary)* — AppSync Unified can install unsigned IPAs, but `ldid -S` is cheap, conventional for jailbreak tooling and lets the verifier assert an embedded CodeDirectory; without it the binary looks less like a regular app to some tools.
- *Building on GitHub Actions macOS runners* — possible in principle, but local reproducibility matters and free runners have no signing identity; our Linux build runs anywhere.

**Trade-offs:** the toolchain build takes ~10–15 minutes once (mostly libtapi and libdispatch); `ld64` prints harmless “built for iOS, but linking in .tbd file … built for iOS Simulator” warnings caused by the multi-platform stubs, which the Makefile filters. The SDK patch is required for any app using `NSURLSession` with this SDK and is documented in the setup script.

---

## D25 — Native client architecture: shared API, app-wide job poller, privacy-preserving device form

**Decision:** The app is a three-tab `UITabBarController` (Boutique, File, Appareil):

- **RSAPIClient** is the single `NSURLSession` JSON client. One request core builds URLs via `RSURLBuilder` (RFC 3986 percent-encoding, ordered query pairs matching the web UI: `q`, `provider`, `page`, `per_page`, `compatible`), maps `NSURLErrorDomain` codes and `{"detail": …}` bodies to French `NSError` messages, and returns typed models (`RSModels`) with defensive parsing (null-tolerant, number/string coercion).
- **RSJobMonitor** polls `GET /api/jobs?limit=60` app-wide (1.1 s while any job is active, 5 s idle, 6 s after an error, paused when the app is not active) and posts `RSJobsDidChangeNotification`; the tab bar badge and the File list both derive from it. The detail screen additionally polls `/api/jobs/{job_id}` every 1.1 s while its own job is active so progress keeps updating in place.
- **First launch / server settings:** `RSSettings` stores only the normalised server URL in `NSUserDefaults` (default `http://192.168.1.28:8000`). First launch presents the settings screen modally; “Tester la connexion” calls `GET /api/health` against the *typed* URL (not the saved one) and reports version, providers and device backend. The Store and Device tabs show an explicit “Serveur injoignable” state with “Réessayer” and “Réglages du serveur”.
- **Store:** `UISearchBar`, horizontally scrolling provider chips (Tous / Démo / Legacy Store / Internet Archive), a `UISwitch` “Compatibles iOS 9 (32-bit)” (on by default), paginated `per_page=12` search with infinite scroll plus a “Charger la suite” footer, a table header for result counts/notes/provider errors (so Internet Archive’s “ignored while compat filter active” note is shown exactly as on the web), and icon loading through `RSImageLoader` (NSCache 24 MB/160 images, in-flight dedupe, cleared on server change) against the backend’s icon proxy.
- **Detail:** mirrors the web logic for installability (compatible / incompatible / unknown / non-installable), posts `{provider, app_id}` to `/api/install`, then shows the job card (status tag, progress bar, message, error, inspection summary, Filza instructions on `transferred`, install target on `completed`, cancel/retry/file buttons). Metadata, description, horizontal screenshots and the optional source link (opened in Safari) follow the same schema defaults as the web UI.
- **Device:** status card rebuilt from `GET /api/device/status?refresh=1` (label, backend, message, architecture, iOS version, jailbreak, Cydia, Filza, ipainstaller, AppSync, free space, Documents writable, notes) and the mock/SSH form (`GET/PUT /api/device/config`, `POST /api/device/test`) with the same French validation messages as the web UI. The password field is write-only: left blank it is omitted from the payload (server keeps the previous one), it is never stored in `NSUserDefaults`, never logged (`NSLog` is not used anywhere) and never displayed back.
- **Look & feel:** original RetroStore palette (`#12172B` ink, `#FF6B3D` orange, `#2FBF9F` mint, paper `#F4ECD8`), Avenir Next + Menlo, bordered cards, pixel-art app icons/launch images/tab icons generated procedurally by `scripts/generate_ios_assets.py` from `retrostore.pngtools` (no third-party artwork), programmatic Auto Layout with `UIStackView` (iOS 9+), self-sizing table cells, keyboard-aware forms.
- **URL scheme:** uses the backend’s proxied media URLs (`/api/apps/{provider}/{id}/icon`, `/screenshot/{i}`) so the iOS 9 device never talks TLS to archives.

**Rejected:**
- *Offline cache / Core Data sync* — the backend already caches metadata and media; a local mirror adds complexity without solving the main use case (device must reach the server to install anyway).
- *Native SSH/SFTP client on the device* — iOS 9 lacks a usable SSH stack without bundling one, and installing an app over itself is fragile; the server-side Paramiko pipeline stays authoritative.
- *Background job polling with `NSURLSession` background sessions* — unnecessary: transfers must stay in the foreground per D17/manual checklist.
- *WebView for the device/settings screens* — native forms give proper keyboard types, secure password entry and validation.

---

## D26 — v0.2.0 release process: IPA as a GitHub release asset, version lockstep, hermetic tests

**Decision:** Bump every version marker to `0.2.0` (`pyproject.toml`, `retrostore/__init__.py`, `retrostore/util.py` user agent, web asset query strings/footer, `ios/RetroStore/Info.plist`, the native client’s user agent), add `tests/test_ios_app.py` (version consistency, Info.plist contract, icon/launch image dimensions, crafted Mach-O fixtures for the IPA verifier, synthetic IPA validation, French UI string coverage, no-logging/no-password-persistence checks, build-script wiring, SDK patch idempotence), and publish `dist/RetroStore-0.2.0.ipa` as a GitHub Release asset on tag `v0.2.0`.

**Why:** Users need a downloadable IPA without cloning or installing a toolchain. Build outputs must not live in git (`dist/`, `*.ipa`, `ios/build/` are gitignored), so the release asset is the distribution channel. Lockstep version markers keep the health endpoint, web footer and native bundle version aligned, and the test suite enforces it.

**Rejected:**
- *Committing the IPA* — binary in git history, stale artefacts, and the repo already ignores `*.ipa`.
- *A separate release branch/tag for the app* — one product, one version; the backend and both clients ship together.
- *Building the IPA in CI only* — CI has no iOS toolchain; the verifier tests run on Linux without the toolchain, and the build is a single scripted command.

**Trade-offs:** the machine that cuts a release needs the one-time toolchain from D24; the IPA is unsigned for App Store distribution by design (AppSync Unified target).
