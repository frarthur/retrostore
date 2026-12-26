"""CLI entry point: ``python -m retrostore serve --host 0.0.0.0 --port 8000``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import uvicorn

from . import __version__
from .api import create_app
from .config import ALL_PROVIDER_IDS, Settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retrostore",
        description="RetroStore — boutique rétro auto-hébergée pour iOS 9 32 bits.",
    )
    parser.add_argument("--version", action="version", version=f"RetroStore {__version__}")
    sub = parser.add_subparsers(dest="command")
    serve = sub.add_parser("serve", help="Démarre le serveur web (API + interface).")
    serve.add_argument("--host", default="0.0.0.0", help="Adresse d'écoute (défaut : 0.0.0.0 pour le LAN).")
    serve.add_argument("--port", type=int, default=8000, help="Port d'écoute (défaut : 8000).")
    serve.add_argument("--data-dir", default=None, help="Dossier des données (cache SQLite, IPA, icônes).")
    serve.add_argument("--providers", default=None, help="Fournisseurs activés, séparés par des virgules.")
    serve.add_argument("--device-backend", choices=["mock", "ssh"], default=None, help="Backend d'appareil par défaut.")
    serve.add_argument("--device-host", default=None, help="IP de l'appareil (mode SSH).")
    serve.add_argument("--device-port", type=int, default=None, help="Port SSH (défaut : 22).")
    serve.add_argument("--device-user", default=None, help="Utilisateur SSH (défaut : root).")
    serve.add_argument("--device-password", default=None, help="Mot de passe SSH (défaut : alpine).")
    serve.add_argument("--mock-mode", choices=["success", "transfer", "offline", "auth"], default=None)
    serve.add_argument("--log-level", default="info", choices=["critical", "error", "warning", "info", "debug"])
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "serve":
        parser.print_help()
        return 0

    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()
    if args.data_dir:
        settings.data_dir = Path(args.data_dir).expanduser().resolve()
    if args.providers:
        settings.providers = tuple(p.strip().lower() for p in args.providers.split(",") if p.strip())
        unknown = [p for p in settings.providers if p not in ALL_PROVIDER_IDS]
        if unknown:
            parser.error(f"fournisseur inconnu : {', '.join(unknown)} (choix : {', '.join(ALL_PROVIDER_IDS)})")
    if args.device_backend:
        settings.device_backend = args.device_backend
    if args.device_host is not None:
        settings.device_host = args.device_host.strip()
    if args.device_port is not None:
        settings.device_port = args.device_port
    if args.device_user:
        settings.device_username = args.device_user.strip()
    if args.device_password is not None:
        settings.device_password = args.device_password
    if args.mock_mode:
        settings.mock_mode = args.mock_mode
    settings.ensure_dirs()

    app = create_app(settings)
    print(f"RetroStore {__version__} — http://{args.host}:{args.port} (fournisseurs : {', '.join(settings.providers)})")
    print(f"Appareil par défaut : {settings.device_backend}" + (f" ({settings.device_host})" if settings.device_backend == "ssh" else " (simulé)"))
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level, access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
