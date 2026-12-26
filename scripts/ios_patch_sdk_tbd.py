#!/usr/bin/env python3
"""Patch the theos iPhoneOS9.3.sdk text stubs (TBD) so RetroStore can link.

The ``theos/sdks`` iPhoneOS9.3.sdk ships text ``.tbd`` stubs instead of binaries and
has two gaps that break linking apps using NSURLSession:

1. ``Foundation.tbd`` omits several Objective-C classes that do exist in the real
   iOS 9.3.5 Foundation (``NSURLSession`` and friends, ``NSMutableURLRequest``,
   ``NSHTTPURLResponse``…) — they are added to its ``objc-classes`` list.
2. ``libSystem.B.tbd`` re-exports ``/usr/lib/system/liblaunch.dylib`` whose stub is
   missing — an empty stub is created so ld64 can resolve every re-export path.

Only declarations are added, and only for symbols that really ship on iOS 9.3.5.
The script is idempotent and safe to run on every build.
"""

from __future__ import annotations

import os
import re
import sys

EXTRA_FOUNDATION_CLASSES = [
    "_NSURLSession",
    "_NSURLSessionConfiguration",
    "_NSURLSessionTask",
    "_NSURLSessionDataTask",
    "_NSURLSessionUploadTask",
    "_NSURLSessionDownloadTask",
    "_NSURLSessionStreamTask",
    "_NSURLRequest",
    "_NSMutableURLRequest",
    "_NSURLResponse",
    "_NSHTTPURLResponse",
    "_NSURLCache",
    "_NSHTTPCookie",
    "_NSHTTPCookieStorage",
    "_NSURLCredential",
    "_NSURLProtectionSpace",
    "_NSURLConnection",
    "_NSURLProtocol",
]

ARCHS = "armv7, armv7s, arm64, i386, x86_64"


def patch_foundation(sdk: str, quiet: bool = False) -> list[str]:
    path = os.path.join(sdk, "System/Library/Frameworks/Foundation.framework/Foundation.tbd")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    start = text.find("objc-classes:")
    if start < 0:
        raise SystemExit("Foundation.tbd: objc-classes section not found")
    end = text.find("]", start)
    if end < 0:
        raise SystemExit("Foundation.tbd: unterminated objc-classes section")
    existing = set(re.findall(r"_[A-Za-z0-9_]+", text[start:end]))
    missing = [name for name in EXTRA_FOUNDATION_CLASSES if name not in existing]
    if not missing:
        if not quiet:
            print("Foundation.tbd: already patched")
        return []
    indent = "\n                          "
    wrapped = ""
    line = ""
    for name in missing:
        piece = ", " + name
        if line and len(line) + len(piece) > 96:
            wrapped += indent + line
            line = piece
        else:
            line += piece
    wrapped += line
    new_text = text[:end] + wrapped + text[end:]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new_text)
    if not quiet:
        print("Foundation.tbd: added", ", ".join(missing))
    return missing


def add_liblaunch(sdk: str, quiet: bool = False) -> bool:
    stub = os.path.join(sdk, "usr/lib/system/liblaunch.tbd")
    if os.path.exists(stub):
        if not quiet:
            print("liblaunch.tbd: already present")
        return False
    os.makedirs(os.path.dirname(stub), exist_ok=True)
    content = (
        "--- !tapi-tbd-v1\n"
        f"archs:                 [ {ARCHS} ]\n"
        "platform:              ios\n"
        "install-name:          /usr/lib/system/liblaunch.dylib\n"
        "current-version:       1\n"
        "compatibility-version: 1\n"
        "exports:\n"
        f"  - archs:              [ {ARCHS} ]\n"
        "    symbols:            [ ]\n"
        "...\n"
    )
    with open(stub, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    if not quiet:
        print("liblaunch.tbd: created empty stub")
    return True


def patch_sdk(sdk: str, quiet: bool = False) -> None:
    if not os.path.isdir(sdk):
        raise SystemExit(f"SDK not found: {sdk}")
    patch_foundation(sdk, quiet=quiet)
    add_liblaunch(sdk, quiet=quiet)


def main() -> int:
    quiet = "--quiet" in sys.argv[1:]
    args = [arg for arg in sys.argv[1:] if arg != "--quiet"]
    if not args:
        default = os.path.expanduser("~/theos/sdks/iPhoneOS9.3.sdk")
        print(f"usage: {sys.argv[0]} /path/to/iPhoneOS9.3.sdk (default: {default})")
        args = [default]
    patch_sdk(args[0], quiet=quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
