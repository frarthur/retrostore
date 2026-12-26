# RetroStore for iOS — native app sources

Native UIKit client for RetroStore, written in Objective-C (ARC, no storyboards, no xibs, no Swift) for
**32-bit armv7 devices on iOS 9.0+** — the iPad mini 1 (`iPad2,5`, iOS 9.3.5) and iPod touch 5 (`iPod5,1`).

- Bundle id: `com.frarthur.retrostore` · Display name: **RetroStore** · Version: see `RetroStore/Info.plist`
- Deployment target: iOS 9.0 · Architectures: `armv7` only · Cleartext LAN HTTP allowed (`NSAllowsArbitraryLoads`)
- All UI text is French; the API contract matches `retrostore/api.py` + `retrostore/models.py`.

## Layout

```text
ios/
  Makefile                  cross-build: clang (armv7-apple-ios9.0) + ld64 (cctools-port) + ldid + zip
  README.md
  RetroStore/
    Info.plist              bundle id, icon lists, ATS, orientations, launch images (Default*.png)
    main.m                  UIApplicationMain
    RSAppDelegate.*         window, appearance, first-launch server setup, job monitor lifecycle
    RSRootTabBarController.*  Boutique / File / Appareil tabs + active-jobs badge
    RSStoreViewController.*   search bar, provider chips, "Compatibles iOS 9 (32-bit)" toggle, results list
    RSAppCell.*               store row (icon, title, developer, meta, compatibility badge)
    RSAppDetailViewController.*  hero, badges, install button, live job progress, info, description, screenshots
    RSJobsViewController.*    queue/history with cancel and retry
    RSJobCell.*               job card (progress bar, inspection, result, actions)
    RSDeviceViewController.*  device status card + mock/SSH config (test / save)
    RSServerSettingsViewController.*  server URL, "Tester la connexion" (GET /api/health), save
    RSAPIClient.*             NSURLSession JSON client (search, detail, install, jobs, cancel, device)
    RSJobMonitor.*            app-wide /api/jobs poller (1.1 s while active, 5 s idle)
    RSImageLoader.*           async icons/screenshots with NSCache and in-flight dedupe
    RSModels.*                JSON models (AppRecord, Job, DeviceStatus, …) with defensive parsing
    RSFormatter.*             French formatting (bytes, dates, labels, Oui/Non)
    RSSettings.*              server URL persisted in NSUserDefaults (default http://192.168.1.28:8000)
    RSURLBuilder.*            URL normalisation, percent-encoding and query building
    RSTheme.* / RSViews.*     palette, fonts, tags, flow layout, cards, buttons, progress bar, empty states
    Resources/                generated icons, launch images, tab icons, placeholder (33 PNGs)
```

`Resources/*.png` are generated from the original RetroStore pixel-art palette by
`scripts/generate_ios_assets.py` (run from the repo root; commit the regenerated PNGs).

## Build (Linux/WSL, no macOS/Xcode)

One-time toolchain setup (installs apt packages and builds libtapi, libdispatch, cctools-port ld64,
Procursus ldid, downloads the iPhoneOS9.3 SDK and patches its TBD stubs):

```bash
sudo bash scripts/setup_ios_toolchain.sh
```

Then, from the repository root:

```bash
scripts/build_ios.sh            # compile, link, ldid -S, package, verify
# or
make -C ios verify              # same, step by step
```

- SDK: `IOS_SDK_PATH` or `~/theos/sdks/iPhoneOS9.3.sdk` (downloaded automatically by
  `scripts/build_ios.sh` if missing).
- Toolchain prefix: `TOOLCHAIN_DIR` (default `/opt/ios-toolchain`).
- Compile flags: `clang -target armv7-apple-ios9.0 -isysroot $SDK -fobjc-arc -fblocks -O2 -Wall -Wextra -Wno-unused-parameter`.
- Link flags: `ld64 -arch armv7 -platform_version ios 9.0 9.3.5 -syslibroot $SDK … -framework UIKit -framework Foundation -framework CoreGraphics -lobjc -lSystem`.
- Pseudo-signature: `ldid -S Payload/RetroStore.app/RetroStore` (ad-hoc signature, installs with AppSync Unified + `ipainstaller`).
- Output: `ios/build/Payload/RetroStore.app` and `dist/RetroStore-<version>.ipa` (gitignored; released as a GitHub asset only).

See [docs/DECISIONS.md](../docs/DECISIONS.md) (D23–D24) for why LLD cannot be used and why cctools-port ld64 is built,
and [docs/IOS9-TESTING.md](../docs/IOS9-TESTING.md) for the install and test procedure.

## Install on a jailbroken device

```bash
scp -O dist/RetroStore-0.2.0.ipa root@192.168.1.42:/var/mobile/Documents/RetroStore.ipa
ssh -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa \
    -o KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1 \
    -o Ciphers=+aes128-cbc,3des-cbc -o MACs=+hmac-sha1 root@192.168.1.42 \
    'ipainstaller /var/mobile/Documents/RetroStore.ipa && rm -f /var/mobile/Documents/RetroStore.ipa'
```

Requires AppSync Unified (fakesigned/unsigned IPAs) and `ipainstaller` (IPA Installer Console). Launch
**RetroStore**, confirm the server URL (default `http://192.168.1.28:8000`), tap **Tester la connexion**, then
**Enregistrer**.
