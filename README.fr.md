<p align="right"><a href="README.md"><kbd>&nbsp;🇬🇧&nbsp;English</kbd></a></p>

# RetroStore

App Store auto-hébergé pour appareils iOS 9 32 bits jailbreakés, conçu pour l'iPad mini 1 et l'iPod touch 5 sous iOS 9.3.5. Le serveur indexe des archives publiques d'IPA, vérifie que chaque paquet est compatible (armv7, iOS minimum ≤ 9.3.5), puis l'installe sur l'appareil via SSH. Une application iOS native et une interface web pour Safari 9 partagent le même backend.

## Fonctionnalités

- Application iOS native (Objective-C, armv7, iOS 9.0+)
- Interface web pour Safari 9 (ES5, ressources locales uniquement)
- Trois fournisseurs : Démo (hors ligne), Legacy Store, Internet Archive
- Inspection des IPA en Python pur (Info.plist, icônes, Mach-O)
- Installation via SSH et `ipainstaller`, ou transfert vers Filza
- Appareil simulé pour les tests et les démos hors ligne

## Prérequis

- Python 3.11+ sous Linux/WSL2 ou Windows
- Appareil iOS 9.3.5 jailbreaké avec OpenSSH, AppSync Unified et idéalement `ipainstaller` (Filza pour le transfert seul)
- Appareil et PC sur le même réseau local

## Installation

Les scripts de lancement créent l'environnement virtuel et installent `requirements.txt` au premier démarrage.

WSL2 / Linux :

```bash
scripts/serve_wsl.sh
```

Windows (PowerShell) :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1
```

En WSL2 NAT, exposer le serveur sur le réseau local une fois depuis un PowerShell administrateur :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1
```

Application iOS native (v0.2.0) : téléchargez l'IPA depuis les [releases](https://github.com/frarthur/retrostore/releases) et installez-la avec `ipainstaller` ou depuis Filza (AppSync Unified requis). Pour la compiler vous-même sous Linux/WSL, voir [ios/README.md](ios/README.md).

## Utilisation

Ouvrez `http://<IP-LAN-DU-PC>:8000` dans Safari sur l'appareil et ajoutez la page à l'écran d'accueil, ou lancez l'application native et renseignez l'adresse du serveur (par défaut `http://192.168.1.28:8000`).

Avec l'appareil simulé (par défaut), tout le parcours fonctionne sans matériel : choisissez une app, lancez l'installation et suivez la tâche dans **File**.

Pour un appareil réel, sélectionnez le backend SSH :

```bash
scripts/serve_wsl.sh --device-backend ssh --device-host 192.168.1.50
```

Le serveur active les algorithmes SSH hérités exigés par iOS 9. RetroStore n'a pas d'authentification et sert en HTTP simple : à réserver à un réseau local de confiance.

## Configuration

Variables d'environnement lues par `python -m retrostore serve` (les options CLI ont priorité) :

| Variable | Rôle |
| --- | --- |
| `RETROSTORE_DATA_DIR` | Base SQLite, cache des paquets, icônes et captures (défaut `data/`) |
| `RETROSTORE_PROVIDERS` | Fournisseurs activés (défaut `demo,legacystore,internetarchive`) |
| `RETROSTORE_HOST` / `RETROSTORE_PORT` | Adresse et port d'écoute (défaut `0.0.0.0` / `8000`) |
| `RETROSTORE_DEVICE_BACKEND` | `mock` (défaut) ou `ssh` |
| `RETROSTORE_DEVICE_HOST` / `RETROSTORE_DEVICE_PORT` | Adresse de l'appareil et port SSH (défaut `22`) |
| `RETROSTORE_DEVICE_USER` / `RETROSTORE_DEVICE_PASSWORD` | Identifiants SSH, gardés en mémoire uniquement |
| `RETROSTORE_MOCK_MODE` | `success`, `transfer`, `offline` ou `auth` |
| `RETROSTORE_TARGET_IOS` | Version iOS maximale (défaut `9.3.5`) |

## Licence

MIT
