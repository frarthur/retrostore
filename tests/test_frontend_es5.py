"""Frontend compatibility checks: strict ES5 JS, Safari 9 CSS/HTML rules, local assets."""

from __future__ import annotations

import json
import re
from pathlib import Path

import esprima
import pytest

from retrostore.config import DEFAULT_STATIC_DIR
from retrostore.pngtools import png_dimensions

STATIC = Path(DEFAULT_STATIC_DIR)
JS_PATH = STATIC / "app.js"
CSS_PATH = STATIC / "style.css"
HTML_PATH = STATIC / "index.html"
MANIFEST_PATH = STATIC / "manifest.webmanifest"

ES6_PLUS_NODE_TYPES = {
    "ArrowFunctionExpression",
    "TemplateLiteral",
    "TaggedTemplateExpression",
    "ClassDeclaration",
    "ClassExpression",
    "ClassBody",
    "MethodDefinition",
    "ForOfStatement",
    "SpreadElement",
    "RestElement",
    "AssignmentPattern",
    "YieldExpression",
    "AwaitExpression",
    "ImportDeclaration",
    "ExportNamedDeclaration",
    "ExportDefaultDeclaration",
    "ExportAllDeclaration",
    "ImportExpression",
    "MetaProperty",
    "Super",
    "ChainExpression",
    "PropertyDefinition",
    "StaticBlock",
    "ObjectPattern",
    "ArrayPattern",
}

FORBIDDEN_GLOBALS = {
    "fetch",
    "Promise",
    "Symbol",
    "WeakMap",
    "WeakSet",
    "Map",
    "Set",
    "Proxy",
    "Reflect",
    "URLSearchParams",
    "URL",
    "Intl",
    "globalThis",
    "BigInt",
    "AbortController",
    "Headers",
    "Request",
    "Response",
    "queueMicrotask",
    "structuredClone",
    "IntersectionObserver",
    "MutationObserver",
    "ResizeObserver",
}

FORBIDDEN_MEMBERS = {
    "classList",
    "dataset",
    "closest",
    "matches",
    "append",
    "prepend",
    "replaceChildren",
    "replaceWith",
    "toggleAttribute",
    "startsWith",
    "endsWith",
    "includes",
    "padStart",
    "padEnd",
    "repeat",
    "codePointAt",
    "fromCodePoint",
    "flat",
    "flatMap",
    "find",
    "findIndex",
    "findLast",
    "at",
    "replaceAll",
    "matchAll",
    "trimStart",
    "trimEnd",
    "assign",
    "entries",
    "getOwnPropertySymbols",
    "setPrototypeOf",
    "allSettled",
    "finally",
    "asyncIterator",
    "keys",
    "values",
    "from",
    "of",
    "is",
}


def walk(node, violations, context="Program"):
    """Recursively inspect an esprima AST dictionary."""
    if isinstance(node, list):
        for item in node:
            walk(item, violations, context)
        return
    if not isinstance(node, dict):
        return
    node_type = node.get("type")
    if node_type in ES6_PLUS_NODE_TYPES:
        violations.append(f"{context}: ES6+ node {node_type}")
    if node_type == "VariableDeclaration" and node.get("kind") != "var":
        violations.append(f"{context}: variable declaration kind={node.get('kind')!r} (only var is allowed)")
    if node_type in ("FunctionDeclaration", "FunctionExpression") and node.get("async"):
        violations.append(f"{context}: async function")
    if node_type in ("FunctionDeclaration", "FunctionExpression") and node.get("generator"):
        violations.append(f"{context}: generator function")
    if node_type == "Property":
        if node.get("shorthand"):
            violations.append(f"{context}: shorthand property")
        if node.get("method"):
            violations.append(f"{context}: method shorthand")
        if node.get("computed"):
            violations.append(f"{context}: computed property key")
    if node_type == "Identifier" and node.get("name") in FORBIDDEN_GLOBALS:
        violations.append(f"{context}: forbidden global identifier {node.get('name')!r}")
    if node_type == "MemberExpression":
        prop = node.get("property")
        if isinstance(prop, dict) and not node.get("computed") and prop.get("name") in FORBIDDEN_MEMBERS:
            violations.append(f"{context}: forbidden member .{prop.get('name')}")
    if node_type == "CallExpression":
        callee = node.get("callee")
        if isinstance(callee, dict) and callee.get("type") == "Identifier" and callee.get("name") in ("eval",):
            violations.append(f"{context}: eval is not allowed")
    for key, value in node.items():
        if key in ("type", "raw", "loc", "range"):
            continue
        walk(value, violations, f"{context}.{key}")


def strip_js_comments(code: str) -> str:
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    code = re.sub(r"(?m)(?<!:)//[^\n]*$", "", code)
    return code


def test_javascript_parses_as_es5_script():
    code = JS_PATH.read_text(encoding="utf-8")
    tree = esprima.parseScript(code, {"tolerant": False}).toDict()
    assert tree["type"] == "Program"
    assert tree["sourceType"] == "script"
    violations: list[str] = []
    walk(tree, violations)
    assert violations == [], "ES5 violations found:\n" + "\n".join(violations[:40])
    # Sanity: the whole IIFE was parsed and it is a substantial script.
    assert len(tree["body"]) == 1
    iife = tree["body"][0]
    assert iife["type"] == "ExpressionStatement"
    assert iife["expression"]["type"] == "CallExpression"
    assert iife["expression"]["callee"]["type"] == "FunctionExpression"
    assert len(iife["expression"]["callee"]["body"]["body"]) > 40
    assert code.count("function") > 80
    assert "XMLHttpRequest" in code
    assert "fetch(" not in strip_js_comments(code)


def test_javascript_has_no_modern_syntax_tokens_or_missing_apis():
    code = JS_PATH.read_text(encoding="utf-8")
    stripped = strip_js_comments(code)
    for token, label in (
        ("`", "template literal backtick"),
        ("=>", "arrow function"),
        ("${", "template interpolation"),
        ("?.", "optional chaining"),
        ("??", "nullish coalescing"),
        ("...", "spread/rest syntax"),
        ("**", "exponentiation operator"),
    ):
        assert token not in stripped, f"forbidden token for iOS 9: {label} ({token})"
    for pattern, label in (
        (r"\blet\s+[A-Za-z_$]", "let declaration"),
        (r"\bconst\s+[A-Za-z_$]", "const declaration"),
        (r"\bclass\s+[A-Za-z_$]", "class declaration"),
        (r"\basync\b", "async keyword"),
        (r"\bawait\b", "await keyword"),
        (r"\bimport\s", "import statement"),
        (r"\bexport\s", "export statement"),
    ):
        assert re.search(pattern, stripped) is None, f"forbidden ES6+ token: {label}"
    # APIs that must be used instead of their modern replacements.
    assert ".open(" in stripped and ".send(" in stripped and "JSON.parse" in stripped
    assert "addEventListener" in stripped
    # No external network calls or CDN references in the JS.
    assert "http://" not in stripped and "https://" not in stripped
    assert "//cdn" not in stripped


def test_es5_validator_actually_catches_modern_syntax():
    """Self-test of the validator itself with a few ES6 snippets."""
    modern_samples = [
        "var f = function() { return (x) => x + 1; };",
        "let x = 1;",
        "const y = 2;",
        "var s = `hello`;",
        "var o = { a, b };",
        "var o = { m() { return 1; } };",
        "class Foo {}",
        "async function f() { await g(); }",
        "var {a} = obj;",
        "for (var x of list) {}",
        "var f = (...args) => args;",
    ]
    caught = 0
    for sample in modern_samples:
        try:
            tree = esprima.parseScript(sample).toDict()
        except Exception:
            caught += 1
            continue
        violations: list[str] = []
        walk(tree, violations)
        if violations:
            caught += 1
    assert caught == len(modern_samples)
    # A classic ES5 snippet passes.
    tree = esprima.parseScript("var f = function (x) { return x + 1; }; f(1);").toDict()
    violations: list[str] = []
    walk(tree, violations)
    assert violations == []


def strip_css_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_css_is_safari9_friendly_without_grid_gap_or_custom_properties():
    css = strip_css_comments(CSS_PATH.read_text(encoding="utf-8"))
    lower = css.lower()
    assert re.search(r"display\s*:\s*(?:-webkit-)?grid\b", lower) is None, "CSS grid is not supported by iOS 9 Safari"
    assert re.search(r"grid-template|grid-area|grid-column|grid-row", lower) is None
    assert re.search(r"(?<![-\w])gap\s*:", lower) is None, "flex gap is not supported by iOS 9 Safari"
    assert re.search(r"row-gap\s*:|column-gap\s*:", lower) is None
    assert "var(--" not in lower, "CSS custom properties are not supported by iOS 9 Safari"
    assert "@import" not in lower
    assert "@font-face" not in lower
    assert "http://" not in lower and "https://" not in lower
    assert "url(" not in lower or "data:" not in lower
    # Flexbox is present and prefixed for Safari 9.
    assert lower.count("display: -webkit-flex") >= 20
    assert lower.count("display: flex") >= 20
    assert "-webkit-flex-wrap" in lower and "-webkit-align-items" in lower and "-webkit-justify-content" in lower
    # Responsive breakpoints for iPad mini (768) and iPod touch (320).
    assert "@media (min-width: 700px)" in css
    assert "@media (min-width: 560px)" in css
    assert "@media (max-width: 420px)" in css
    # 200/300-style text-size-adjust for iOS orientation changes.
    assert "-webkit-text-size-adjust: 100%" in css
    # Local-only assets, no CDN or external URLs.
    assert "cdn." not in lower
    assert "//" not in lower


def test_html_ios9_standalone_meta_and_local_assets():
    html = HTML_PATH.read_text(encoding="utf-8")
    assert '<html lang="fr">' in html
    assert '<meta charset="utf-8">' in html
    assert 'name="viewport"' in html
    assert 'name="apple-mobile-web-app-capable" content="yes"' in html
    assert 'name="apple-mobile-web-app-status-bar-style" content="black-translucent"' in html
    assert 'name="apple-mobile-web-app-title" content="RetroStore"' in html
    assert 'rel="apple-touch-icon"' in html
    assert 'rel="manifest"' in html
    assert 'rel="icon"' in html
    assert 'name="theme-color"' in html
    assert "RetroStore" in html
    assert "Rechercher" in html
    assert "File d'installation" in html
    assert "apple-touch-startup-image" not in html  # not required; no external image
    assert "http://" not in html and "https://" not in html
    assert "cdn." not in html.lower()
    # Every local asset link resolves to a real file.
    refs = re.findall(r'(?:href|src)="(/static/[^"#?]+)(?:\?[^"]*)?"', html)
    assert len(refs) >= 8
    for ref in refs:
        relative = ref[len("/static/") :]
        assert (STATIC / relative).is_file(), f"missing local asset: {ref}"
    for required in (
        "img/apple-touch-icon.png",
        "img/apple-touch-icon-152.png",
        "img/apple-touch-icon-120.png",
        "img/apple-touch-icon-76.png",
        "img/apple-touch-icon-57.png",
        "img/favicon.png",
        "img/icon-192.png",
        "manifest.webmanifest",
        "style.css",
        "app.js",
    ):
        assert (STATIC / required).is_file(), f"missing {required}"
    # No inline event handlers or remote scripts (ES5 logic lives in app.js).
    assert re.search(r"<script[^>]+src=\"(?!\/static\/)", html) is None
    assert "onclick=" not in html


def test_manifest_and_icons():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    assert manifest["lang"] == "fr"
    assert manifest["short_name"] == "RetroStore"
    for icon in manifest["icons"]:
        assert icon["src"].startswith("/static/")
        path = STATIC / icon["src"][len("/static/") :]
        assert path.is_file()
        assert png_dimensions(path.read_bytes()) == tuple(int(n) for n in icon["sizes"].split("x"))


@pytest.mark.parametrize(
    "name,expected",
    [
        ("apple-touch-icon.png", (180, 180)),
        ("apple-touch-icon-152.png", (152, 152)),
        ("apple-touch-icon-120.png", (120, 120)),
        ("apple-touch-icon-76.png", (76, 76)),
        ("apple-touch-icon-57.png", (57, 57)),
        ("favicon.png", (57, 57)),
        ("placeholder.png", (192, 192)),
        ("icon-192.png", (192, 192)),
        ("icon-512.png", (512, 512)),
    ],
)
def test_generated_image_dimensions(name, expected):
    data = (STATIC / "img" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert png_dimensions(data) == expected


def test_demo_assets_are_complete():
    specs = json.loads((Path(__file__).resolve().parent.parent / "retrostore" / "demo_apps.json").read_text(encoding="utf-8"))["apps"]
    assert len(specs) == 12
    slugs = [spec["slug"] for spec in specs]
    assert len(set(slugs)) == len(slugs)
    for slug in slugs:
        icon = STATIC / "demo" / "icons" / f"{slug}.png"
        assert icon.is_file()
        assert png_dimensions(icon.read_bytes()) == (192, 192)
        for index in (1, 2):
            screen = STATIC / "demo" / "screens" / f"{slug}-{index}.png"
            assert screen.is_file()
            assert png_dimensions(screen.read_bytes()) == (320, 568)
    # Only generated assets live there.
    assert len(list((STATIC / "demo" / "icons").glob("*.png"))) == 12
    assert len(list((STATIC / "demo" / "screens").glob("*.png"))) == 24


def test_frontend_asset_sizes_are_reasonable():
    # Local assets, no huge bundles; keeps page load quick on old hardware.
    assert JS_PATH.stat().st_size < 150_000
    assert CSS_PATH.stat().st_size < 80_000
    assert sum(p.stat().st_size for p in STATIC.rglob("*") if p.is_file()) < 2_000_000
