#!/usr/bin/env python3
"""Synchronize RTgCalls package and metadata versions from the authoritative VERSION file.

This script NEVER increments versions automatically and NEVER modifies RTGCORE_ABI_VERSION.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)


@dataclass(frozen=True)
class SemVer:
    raw: str
    major: int
    minor: int
    patch: int
    core: str


@dataclass(frozen=True)
class SyncResult:
    path: Path
    changed: bool
    previous: str | None
    updated: str | None


def parse_semver(raw: str) -> SemVer:
    value = raw.strip()
    match = SEMVER_RE.fullmatch(value)
    if not match:
        raise ValueError(
            f"Invalid semantic version {value!r}; expected MAJOR.MINOR.PATCH[-prerelease][+build]."
        )
    major = int(match.group("major"))
    minor = int(match.group("minor"))
    patch = int(match.group("patch"))
    return SemVer(
        raw=value,
        major=major,
        minor=minor,
        patch=patch,
        core=f"{major}.{minor}.{patch}",
    )


def read_authoritative_version(root: Path) -> SemVer:
    version_file = root / "VERSION"
    if not version_file.is_file():
        raise FileNotFoundError(f"Authoritative VERSION file not found at {version_file}")
    return parse_semver(version_file.read_text(encoding="utf-8"))


def _replace_exact_once(
    text: str,
    pattern: re.Pattern[str],
    replacement: str,
    *,
    path: Path,
    label: str,
) -> tuple[str, bool]:
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly 1 match for {label} in {path}, found {len(matches)}."
        )
    updated = pattern.sub(replacement, text, count=1)
    return updated, updated != text


def _sync_json_version(path: Path, version: SemVer, *, write: bool) -> SyncResult:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if "version" not in data or not isinstance(data["version"], str):
        raise ValueError(f"Missing string 'version' key in {path}")
    prev = data["version"]
    if prev == version.raw:
        return SyncResult(path=path, changed=False, previous=prev, updated=version.raw)
    pattern = re.compile(r'("version"\s*:\s*)"([^"]+)"')
    updated_text, changed = _replace_exact_once(
        raw, pattern, rf'\g<1>"{version.raw}"', path=path, label="JSON version"
    )
    if write and changed:
        path.write_text(updated_text, encoding="utf-8")
    return SyncResult(path=path, changed=changed, previous=prev, updated=version.raw)


def _sync_regex_target(
    path: Path,
    pattern: re.Pattern[str],
    replacement: str,
    *,
    label: str,
    target_value: str,
    write: bool,
) -> SyncResult:
    raw = path.read_text(encoding="utf-8")
    matches = list(pattern.finditer(raw))
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly 1 match for {label} in {path}, found {len(matches)}."
        )
    prev = matches[0].group(2) if matches[0].lastindex and matches[0].lastindex >= 2 else matches[0].group(0)
    updated_text = pattern.sub(replacement, raw, count=1)
    changed = updated_text != raw
    if write and changed:
        path.write_text(updated_text, encoding="utf-8")
    return SyncResult(path=path, changed=changed, previous=prev, updated=target_value)


def sync_all(root: Path, *, write: bool) -> tuple[SemVer, list[SyncResult]]:
    ver = read_authoritative_version(root)
    results: list[SyncResult] = []

    # 1. pyproject.toml ([project] version)
    results.append(
        _sync_regex_target(
            root / "pyproject.toml",
            re.compile(r'(?m)^(\s*version\s*=\s*)"([^"]+)"'),
            rf'\g<1>"{ver.raw}"',
            label="pyproject.toml project.version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 2. src/rtgcalls/version.py (__version__ and VERSION_INFO)
    ver_py = root / "src" / "rtgcalls" / "version.py"
    raw_py = ver_py.read_text(encoding="utf-8")
    updated_py, c1 = _replace_exact_once(
        raw_py,
        re.compile(r'(?m)^(__version__\s*=\s*)"([^"]+)"'),
        rf'\g<1>"{ver.raw}"',
        path=ver_py,
        label="__version__",
    )
    updated_py, c2 = _replace_exact_once(
        updated_py,
        re.compile(r"(?m)^(VERSION_INFO:\s*tuple\[int,\s*int,\s*int\]\s*=\s*)\(([^)]+)\)"),
        rf"\g<1>({ver.major}, {ver.minor}, {ver.patch})",
        path=ver_py,
        label="VERSION_INFO",
    )
    if write and (c1 or c2):
        ver_py.write_text(updated_py, encoding="utf-8")
    results.append(
        SyncResult(
            path=ver_py,
            changed=(c1 or c2),
            previous=None if not (c1 or c2) else "out-of-sync",
            updated=ver.raw,
        )
    )

    # 3. Native version header
    results.append(
        _sync_regex_target(
            root / "native" / "include" / "rtgcore" / "version.h",
            re.compile(r'(?m)^(#define\s+RTGCORE_VERSION\s+)"([^"]+)"'),
            rf'\g<1>"{ver.raw}"',
            label="RTGCORE_VERSION",
            target_value=ver.raw,
            write=write,
        )
    )

    # 4. CMakeLists.txt (root and native - CMake project VERSION uses numeric X.Y.Z)
    cmake_lang_re = r"(\s+LANGUAGES\s+(?:C\s+)?CXX)"
    results.append(
        _sync_regex_target(
            root / "CMakeLists.txt",
            re.compile(r"(project\(\s*RTgCallsRoot\s+VERSION\s+)([0-9]+\.[0-9]+\.[0-9]+)" + cmake_lang_re),
            rf"\g<1>{ver.core}\g<3>",
            label="CMakeLists.txt RTgCallsRoot VERSION",
            target_value=ver.core,
            write=write,
        )
    )
    results.append(
        _sync_regex_target(
            root / "native" / "CMakeLists.txt",
            re.compile(r"(project\(\s*RTgCore\s+VERSION\s+)([0-9]+\.[0-9]+\.[0-9]+)" + cmake_lang_re),
            rf"\g<1>{ver.core}\g<3>",
            label="native/CMakeLists.txt RTgCore VERSION",
            target_value=ver.core,
            write=write,
        )
    )

    # 5. Node.js package.json
    results.append(_sync_json_version(root / "bindings" / "nodejs" / "package.json", ver, write=write))

    # 6. Rust Cargo.toml
    results.append(
        _sync_regex_target(
            root / "bindings" / "rust" / "Cargo.toml",
            re.compile(r'(?m)^(version\s*=\s*)"([^"]+)"'),
            rf'\g<1>"{ver.raw}"',
            label="Cargo.toml version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 7. C# RTgCalls.csproj
    results.append(
        _sync_regex_target(
            root / "bindings" / "csharp" / "RTgCalls.csproj",
            re.compile(r"(<Version>)([^<]+)(</Version>)"),
            rf"\g<1>{ver.raw}\g<3>",
            label="RTgCalls.csproj Version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 8. Dart pubspec.yaml
    results.append(
        _sync_regex_target(
            root / "bindings" / "dart" / "pubspec.yaml",
            re.compile(r"(?m)^(version:\s*)([^\s#]+)"),
            rf"\g<1>{ver.raw}",
            label="pubspec.yaml version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 9. Ruby gemspec
    results.append(
        _sync_regex_target(
            root / "bindings" / "ruby" / "rtgcalls.gemspec",
            re.compile(r'(?m)^(\s*spec\.version\s*=\s*)"([^"]+)"'),
            rf'\g<1>"{ver.raw}"',
            label="rtgcalls.gemspec spec.version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 10. PHP composer.json
    results.append(_sync_json_version(root / "bindings" / "php" / "composer.json", ver, write=write))

    # 11. R DESCRIPTION
    results.append(
        _sync_regex_target(
            root / "bindings" / "r" / "DESCRIPTION",
            re.compile(r"(?m)^(Version:\s*)([^\s]+)"),
            rf"\g<1>{ver.raw}",
            label="DESCRIPTION Version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 12. Julia Project.toml
    results.append(
        _sync_regex_target(
            root / "bindings" / "julia" / "Project.toml",
            re.compile(r'(?m)^(version\s*=\s*)"([^"]+)"'),
            rf'\g<1>"{ver.raw}"',
            label="Project.toml version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 13. CITATION.cff
    results.append(
        _sync_regex_target(
            root / "CITATION.cff",
            re.compile(r'(?m)^(version:\s*)"([^"]+)"'),
            rf'\g<1>"{ver.raw}"',
            label="CITATION.cff version",
            target_value=ver.raw,
            write=write,
        )
    )

    # 14. Website version pill
    results.append(
        _sync_regex_target(
            root / "website" / "index.html",
            re.compile(r'(<span class="version-pill">v)([^<]+)(</span>)'),
            rf"\g<1>{ver.raw}\g<3>",
            label="website/index.html version-pill",
            target_value=ver.raw,
            write=write,
        )
    )

    return ver, results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Synchronize RTgCalls version metadata from VERSION without auto-incrementing."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Verify all metadata matches VERSION.")
    mode.add_argument("--write", action="store_true", help="Update all configured metadata to match VERSION.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory.",
    )
    args = parser.parse_args(argv)

    try:
        ver, results = sync_all(args.root.resolve(), write=args.write)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    changed = [r for r in results if r.changed]
    print(f"Authoritative VERSION: {ver.raw} ({len(results)} targets checked)")
    for res in changed:
        rel = res.path.relative_to(args.root.resolve())
        action = "UPDATED" if args.write else "OUT_OF_SYNC"
        print(f"  [{action}] {rel} -> {res.updated}")

    if args.check and changed:
        print(
            f"Version check failed: {len(changed)} file(s) out of sync with VERSION={ver.raw}.",
            file=sys.stderr,
        )
        return 1

    print("All configured version metadata is synchronized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
