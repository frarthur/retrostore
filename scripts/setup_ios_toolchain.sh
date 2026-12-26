#!/usr/bin/env bash
# Reproducible Linux/WSL toolchain for building the RetroStore native iOS app (armv7, iOS 9)
# without macOS or Xcode.
#
#   sudo bash scripts/setup_ios_toolchain.sh
#
# What it installs (all open source, pinned where it matters):
#   1. Debian/Ubuntu packages: clang (compile), cmake/make/git/curl/xz/zip, libtapi build deps.
#   2. apple-libtapi 1100.0.11 (TAPI)            -> $TOOLCHAIN_DIR  (reads the SDK's .tbd stubs)
#   3. swift-corelibs-libdispatch (Linux)         -> $TOOLCHAIN_DIR/dispatch  (ld64 parallelism)
#   4. cctools-port (ld64-957.1, supports armv7!) -> $TOOLCHAIN_DIR/bin/arm-apple-darwin11-ld
#        LLD (ld64.lld) cannot be used: LLVM 17+ removed 32-bit ARM Mach-O support.
#   5. Procursus ldid v2.1.5-procursus8           -> /usr/local/bin/ldid (ad-hoc pseudo-signing)
#   6. theos/sdks iPhoneOS9.3.sdk                 -> ~/theos/sdks/iPhoneOS9.3.sdk (+ TBD patch)
#
# The build itself (scripts/build_ios.sh) only needs clang + ld64 + ldid + the SDK.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLCHAIN_DIR="${TOOLCHAIN_DIR:-/opt/ios-toolchain}"
REAL_USER="${SUDO_USER:-$(id -un)}"
REAL_HOME="$(getent passwd "$REAL_USER" | cut -d: -f6)"
SDK_DIR="${IOS_SDK_DIR:-$REAL_HOME/theos/sdks}"
SDK_URL="https://github.com/theos/sdks/releases/download/master-146e41f/iPhoneOS9.3.sdk.tar.xz"
CCTOOLS_COMMIT="5ec5edcfb70adaa1473b83543c13622c8df8b829"   # cctools 1035.1.102 / ld64 957.1
LIBDISPATCH_COMMIT="0c24308df108631e981a640ac47c4dd563689320"
LDID_COMMIT="18255c55405ab1702d8677bf42018eadc76e0b87"       # v2.1.5-procursus8
TAPI_TAG="1100.0.11"
JOBS="$(nproc 2>/dev/null || echo 4)"

if [ "$(id -u)" -ne 0 ]; then
  echo "Ce script installe des paquets système : relance-le avec sudo." >&2
  exit 1
fi

echo "== 1/7 paquets système"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq \
  clang llvm cmake make git curl xz-utils zip unzip python3 file ca-certificates \
  uuid-dev libblocksruntime-dev libbsd-dev pkg-config >/dev/null

mkdir -p "$TOOLCHAIN_DIR" /tmp/ios-toolchain-src

echo "== 2/7 apple-libtapi $TAPI_TAG"
if [ ! -f "$TOOLCHAIN_DIR/lib/libtapi.so" ]; then
  cd /tmp/ios-toolchain-src
  rm -rf apple-libtapi
  git clone --depth 1 -b "$TAPI_TAG" https://github.com/tpoechtrager/apple-libtapi.git
  cd apple-libtapi
  # libstdc++ 13+ no longer transitively includes <cstdint>; CMake 4 needs a policy floor.
  for f in src/llvm/projects/libtapi/include/tapi/PackedVersion32.h src/llvm/projects/libtapi/include/tapi/LinkerInterfaceFile.h; do
    grep -q "#include <cstdint>" "$f" || sed -i '1i #include <cstdint>' "$f"
  done
  CMAKE_POLICY_VERSION_MINIMUM=3.5 INSTALLPREFIX="$TOOLCHAIN_DIR" ./build.sh
  ./install.sh
else
  echo "   déjà installé"
fi

echo "== 3/7 swift-corelibs-libdispatch"
if [ ! -f "$TOOLCHAIN_DIR/dispatch/lib/libdispatch.so" ]; then
  cd /tmp/ios-toolchain-src
  rm -rf swift-corelibs-libdispatch
  git clone https://github.com/swiftlang/swift-corelibs-libdispatch.git
  cd swift-corelibs-libdispatch
  git checkout "$LIBDISPATCH_COMMIT" 2>/dev/null || true
  rm -rf build
  cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
        -DCMAKE_INSTALL_PREFIX="$TOOLCHAIN_DIR/dispatch" -DBUILD_TESTING=OFF -DENABLE_SWIFT=OFF >/dev/null
  cmake --build build -j"$JOBS" >/dev/null
  cmake --install build >/dev/null
else
  echo "   déjà installé"
fi

echo "== 4/7 cctools-port / ld64 (armv7)"
if [ ! -x "$TOOLCHAIN_DIR/bin/arm-apple-darwin11-ld" ]; then
  cd /tmp/ios-toolchain-src
  rm -rf cctools-port
  git init -q cctools-port
  cd cctools-port
  git remote add origin https://github.com/tpoechtrager/cctools-port.git
  git fetch -q --depth 1 origin "$CCTOOLS_COMMIT" && git checkout -q FETCH_HEAD || git pull -q origin master
  cd cctools
  CC=clang CXX=clang++ LDFLAGS="-L$TOOLCHAIN_DIR/dispatch/lib" ./configure \
    --target=arm-apple-darwin11 --prefix="$TOOLCHAIN_DIR" \
    --with-libtapi="$TOOLCHAIN_DIR" --with-libdispatch="$TOOLCHAIN_DIR/dispatch" >/dev/null
  make -j"$JOBS" >/dev/null
  make install >/dev/null
else
  echo "   déjà installé"
fi

echo "== 5/7 ldid"
if ! command -v ldid >/dev/null 2>&1; then
  cd /tmp/ios-toolchain-src
  rm -rf ldid
  git clone https://github.com/ProcursusTeam/ldid.git
  cd ldid
  git checkout "$LDID_COMMIT" 2>/dev/null || true
  make -j"$JOBS" >/dev/null
  install -m 755 ldid /usr/local/bin/ldid
else
  echo "   déjà installé ($(command -v ldid))"
fi

echo "== 6/7 SDK iPhoneOS9.3"
mkdir -p "$SDK_DIR"
if [ ! -d "$SDK_DIR/iPhoneOS9.3.sdk" ]; then
  tmp="$(mktemp -d)"
  curl -L --fail --silent --show-error -o "$tmp/sdk.tar.xz" "$SDK_URL"
  tar -xJf "$tmp/sdk.tar.xz" -C "$SDK_DIR"
  rm -rf "$tmp"
fi
SDK_PATH="$SDK_DIR/iPhoneOS9.3.sdk"

echo "== 7/7 patch TBD du SDK + vérification"
python3 "$ROOT/scripts/ios_patch_sdk_tbd.py" "$SDK_PATH" --quiet
chown -R "$REAL_USER": "$(dirname "$SDK_DIR")" 2>/dev/null || true

LD_LIBRARY_PATH="$TOOLCHAIN_DIR/lib:$TOOLCHAIN_DIR/dispatch/lib" "$TOOLCHAIN_DIR/bin/arm-apple-darwin11-ld" -v 2>&1 | head -3
ldid 2>&1 | head -1 || true
clang --version | head -1 || true
echo
echo "Terminé. Compile l'IPA avec :  scripts/build_ios.sh"
echo "SDK : $SDK_PATH"
