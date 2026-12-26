#!/usr/bin/env bash
# Installe les dépendances de développement et lance toute la suite pytest dans WSL.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -x .venv/bin/python ]]; then
  echo "[RetroStore] Création de .venv…"
  "${RETROSTORE_PYTHON:-python3}" -m venv .venv
fi

MARKER=".venv/.retrostore-dev-deps"
if [[ ! -f "$MARKER" || requirements-dev.txt -nt "$MARKER" || requirements.txt -nt "$MARKER" ]]; then
  echo "[RetroStore] Installation des dépendances de développement…"
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements-dev.txt
  touch "$MARKER"
fi

exec .venv/bin/python -m pytest "$@"
