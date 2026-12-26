#!/usr/bin/env bash
# Lance RetroStore depuis WSL (recommandé si vous avez déjà le .venv Linux du dépôt).
# Écoute sur 0.0.0.0:8000 pour être accessible depuis le réseau local.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

HOST="${RETROSTORE_HOST:-0.0.0.0}"
PORT="${RETROSTORE_PORT:-8000}"
SKIP_INSTALL="${RETROSTORE_SKIP_INSTALL:-0}"
PASSTHROUGH=()

usage() {
  cat <<'EOF'
Usage : scripts/serve_wsl.sh [options] [options RetroStore...]

Lance RetroStore dans WSL sur http://0.0.0.0:8000 (API + interface).
Crée automatiquement .venv et installe requirements.txt si nécessaire.

Options du lanceur :
  --host <adresse>        Adresse d'écoute (défaut : 0.0.0.0 pour le LAN)
  --port <port>           Port d'écoute (défaut : 8000)
  --no-install            Ne pas tenter d'installer/mettre à jour les dépendances
  -h, --help              Affiche cette aide

Options transmises à « python -m retrostore serve » :
  --device-backend <mock|ssh>   Appareil par défaut (mock = simulé, ssh = réel)
  --device-host <ip>            IP de l'iPad / iPod (mode ssh)
  --device-user <utilisateur>   Utilisateur SSH (défaut : root)
  --device-password <motdepasse> Mot de passe SSH (défaut : alpine)
  --providers <liste>           Fournisseurs, ex. demo,legacystore,internetarchive
  --data-dir <chemin>           Dossier de données (cache SQLite, IPA, icônes)
  --mock-mode <success|transfer|offline|auth>  Scénario de l'appareil simulé
  --log-level <niveau>          debug, info, warning, error

Exemples :
  scripts/serve_wsl.sh
  scripts/serve_wsl.sh --port 8080 --mock-mode transfer
  scripts/serve_wsl.sh --device-backend ssh --device-host 192.168.1.50

Depuis l'iPad, ouvrez http://<IP-LAN-DU-PC>:8000 dans Safari puis
Partage > Sur l'écran d'accueil. En WSL2 NAT, exécutez une fois en administrateur :
  powershell -ExecutionPolicy Bypass -File scripts/lan_setup.ps1
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      [[ $# -ge 2 ]] || { echo "Erreur : --host attend une valeur." >&2; exit 2; }
      HOST="$2"; shift 2 ;;
    --host=*) HOST="${1#*=}"; shift ;;
    --port)
      [[ $# -ge 2 ]] || { echo "Erreur : --port attend une valeur." >&2; exit 2; }
      PORT="$2"; shift 2 ;;
    --port=*) PORT="${1#*=}"; shift ;;
    --no-install) SKIP_INSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) PASSTHROUGH+=("$1"); shift ;;
  esac
done

PYTHON_BOOTSTRAP="${RETROSTORE_PYTHON:-python3}"
if [[ ! -x "$ROOT_DIR/.venv/bin/python" ]]; then
  echo "[RetroStore] Création de l'environnement virtuel .venv…"
  "$PYTHON_BOOTSTRAP" -m venv "$ROOT_DIR/.venv"
fi

DEPS_MARKER="$ROOT_DIR/.venv/.retrostore-deps"
if [[ "$SKIP_INSTALL" != "1" ]]; then
  if [[ ! -f "$DEPS_MARKER" || "$ROOT_DIR/requirements.txt" -nt "$DEPS_MARKER" ]]; then
    echo "[RetroStore] Installation des dépendances (requirements.txt)…"
    "$ROOT_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -q -r "$ROOT_DIR/requirements.txt"
    touch "$DEPS_MARKER"
  fi
fi

echo "RetroStore — démarrage sur http://${HOST}:${PORT}"
echo "  Local (PC/WSL) : http://127.0.0.1:${PORT}"
if [[ "$HOST" == "0.0.0.0" ]]; then
  WSL_IPS="$(hostname -I 2>/dev/null || true)"
  if [[ -n "$WSL_IPS" ]]; then
    echo "  IP WSL         : ${WSL_IPS%% *} (interne ; l'iPad doit utiliser l'IP LAN de Windows)"
  fi
  echo "  iPad / iPod    : http://<IP-LAN-DU-PC>:${PORT}  (Safari > Partager > Sur l'écran d'accueil)"
  echo "  WSL2 NAT       : exécutez une fois en admin : powershell -ExecutionPolicy Bypass -File scripts/lan_setup.ps1"
  echo "  Plus simple    : scripts/serve_windows.ps1 (serveur natif Windows, sans portproxy)"
fi

exec "$ROOT_DIR/.venv/bin/python" -m retrostore serve --host "$HOST" --port "$PORT" "${PASSTHROUGH[@]}"
