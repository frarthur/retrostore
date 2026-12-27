<p align="right"><a href="README.fr.md"><kbd>&nbsp;🇫🇷&nbsp;Français</kbd></a></p>

# RetroStore

Self-hosted App Store for jailbroken 32-bit iOS 9 devices, built for the iPad mini 1 and iPod touch 5 on iOS 9.3.5. The server indexes public IPA archives, checks that each package is compatible (armv7, minimum iOS ≤ 9.3.5), then installs it on the device over SSH. A native iOS app and a web UI for Safari 9 share the same backend.

## Features

- Native iOS app (Objective-C, armv7, iOS 9.0+)
- Web UI for iOS 9 Safari (ES5, local assets only)
- Three providers: Demo (offline), Legacy Store, Internet Archive
- Pure-Python IPA inspection (Info.plist, icons, Mach-O)
- Install via SSH and `ipainstaller`, or transfer to Filza
- Mock device backend for tests and offline demos

## Requirements

- Python 3.11+ on Linux/WSL2 or Windows
- Jailbroken iOS 9.3.5 device with OpenSSH, AppSync Unified, and ideally `ipainstaller` (Filza for the transfer-only fallback)
- Device and PC on the same LAN

## Installation

The launcher scripts create the virtual environment and install `requirements.txt` on first run.

WSL2 / Linux:

```bash
scripts/serve_wsl.sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1
```

Under WSL2 NAT, expose the server to the LAN once from an elevated PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1
```

Native iOS app (v0.2.0): download the IPA from the [releases page](https://github.com/frarthur/retrostore/releases) and install it with `ipainstaller` or from Filza (AppSync Unified required). To build it yourself on Linux/WSL, see [ios/README.md](ios/README.md).

## Usage

Open `http://<PC-LAN-IP>:8000` in Safari on the device and add it to the home screen, or launch the native app and set the server URL (default `http://192.168.1.28:8000`).

With the default mock device, the whole flow works without hardware: pick an app, start the install, and follow the job in **File**.

For a real device, select the SSH backend:

```bash
scripts/serve_wsl.sh --device-backend ssh --device-host 192.168.1.50
```

The server enables the legacy SSH algorithms required by iOS 9. RetroStore has no login and serves plain HTTP: use it only on a trusted LAN.

## Configuration

Environment variables read by `python -m retrostore serve` (CLI flags override them):

| Variable | Role |
| --- | --- |
| `RETROSTORE_DATA_DIR` | SQLite database, package cache, icons and screenshots (default `data/`) |
| `RETROSTORE_PROVIDERS` | Enabled providers (default `demo,legacystore,internetarchive`) |
| `RETROSTORE_HOST` / `RETROSTORE_PORT` | Listen address and port (default `0.0.0.0` / `8000`) |
| `RETROSTORE_DEVICE_BACKEND` | `mock` (default) or `ssh` |
| `RETROSTORE_DEVICE_HOST` / `RETROSTORE_DEVICE_PORT` | Device address and SSH port (default `22`) |
| `RETROSTORE_DEVICE_USER` / `RETROSTORE_DEVICE_PASSWORD` | SSH credentials, kept in memory only |
| `RETROSTORE_MOCK_MODE` | `success`, `transfer`, `offline` or `auth` |
| `RETROSTORE_TARGET_IOS` | Maximum iOS version (default `9.3.5`) |

## License

MIT
