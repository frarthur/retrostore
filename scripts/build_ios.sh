#!/usr/bin/env bash
# Build the native RetroStore iOS IPA (armv7, iOS 9.0) on Linux/WSL without macOS/Xcode.
#
#   scripts/build_ios.sh
#
# Environment:
#   IOS_SDK_PATH   path to iPhoneOS9.3.sdk (default: ~/theos/sdks/iPhoneOS9.3.sdk).
#                  Downloaded automatically from theos/sdks when missing.
#   TOOLCHAIN_DIR  cctools-port prefix (default: /opt/ios-toolchain); build it once with
#                  sudo bash scripts/setup_ios_toolchain.sh
#
# Output: ios/build/Payload/RetroStore.app and dist/RetroStore-<version>.ipa
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${IOS_SDK_PATH:-$HOME/theos/sdks/iPhoneOS9.3.sdk}"
SDK_URL="https://github.com/theos/sdks/releases/download/master-146e41f/iPhoneOS9.3.sdk.tar.xz"
TOOLCHAIN_DIR="${TOOLCHAIN_DIR:-/opt/ios-toolchain}"
export TOOLCHAIN_DIR

# 1. SDK (download on first use).
if [ ! -d "$SDK" ]; then
  echo "== SDK introuvable ($SDK) : téléchargement de iPhoneOS9.3.sdk…"
  mkdir -p "$(dirname "$SDK")"
  tmp="$(mktemp -d)"
  curl -L --fail --silent --show-error -o "$tmp/sdk.tar.xz" "$SDK_URL"
  tar -xJf "$tmp/sdk.tar.xz" -C "$(dirname "$SDK")"
  rm -rf "$tmp"
fi

# 2. theos SDK TBD stubs are missing NSURLSession* and liblaunch: patch idempotently.
python3 "$ROOT/scripts/ios_patch_sdk_tbd.py" "$SDK" --quiet || {
  echo "Impossible de patcher le SDK (droits d'écriture requis) : $SDK" >&2
  exit 1
}

# 3. Toolchain checks with actionable messages.
missing=0
for tool in clang python3 zip; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Outil manquant : $tool" >&2; missing=1; }
done
[ -x "$TOOLCHAIN_DIR/bin/arm-apple-darwin11-ld" ] || { echo "ld64 introuvable : $TOOLCHAIN_DIR/bin/arm-apple-darwin11-ld" >&2; missing=1; }
command -v ldid >/dev/null 2>&1 || [ -x /usr/local/bin/ldid ] || { echo "ldid introuvable" >&2; missing=1; }
if [ "$missing" -ne 0 ]; then
  echo "Installe la chaîne d'outils une fois avec :  sudo bash scripts/setup_ios_toolchain.sh" >&2
  exit 1
fi

# 4. Compile, link, pseudo-sign, package and validate.
make -C "$ROOT/ios" verify IOS_SDK_PATH="$SDK" TOOLCHAIN_DIR="$TOOLCHAIN_DIR"

VERSION="$(python3 -c "import plistlib; print(plistlib.load(open('$ROOT/ios/RetroStore/Info.plist','rb'))['CFBundleShortVersionString'])")"
IPA="$ROOT/dist/RetroStore-$VERSION.ipa"
echo "IPA : $IPA ($(wc -c < "$IPA") octets)"
