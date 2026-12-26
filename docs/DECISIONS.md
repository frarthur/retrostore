# Design decisions

Each section records a decision, the reasoning, and alternatives that were rejected. The guiding constraints were: **iOS 9.3.5 Safari compatibility**, **no macOS/Xcode**, **offline usability**, **testability**, and a **small maintainable stack**.

---

## D1 — Web app added to the home screen instead of a native IPA

**Decision:** Ship RetroStore as a self-hosted FastAPI web app whose UI runs full-screen in iOS 9 standalone mode after “Add to Home Screen”.

**Why:** Building a native IPA needs macOS, Xcode and an iOS 9-era SDK, none of which exist in this environment. A web app can be developed, tested and updated on Linux/Windows, needs no code signing or provisioning, and matches the actual constraints of the target device: iOS 9 Safari is old but fully capable of a carefully written ES5/flexbox UI. Standalone mode with `apple-mobile-web-app-capable`, a custom home-screen icon and a translucent status-bar treatment removes most browser chrome. Because the page is served over the LAN, updates are immediate.

**Rejected:**
- *Native iOS app / IPA* — impossible without macOS/Xcode here; installing/updating it would require the same SSH pipeline anyway.
- *Electron/desktop wrapper* — irrelevant on the iPad.
- *On-device-only HTML file* — no shared LAN server, no archive API proxying, no SSH installs.

**Trade-offs:** the server must be reachable on the LAN, and the app is not usable away from home without a reachable server.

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
