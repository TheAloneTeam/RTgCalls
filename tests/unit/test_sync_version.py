from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_sync_version() -> Any:
    script_path = REPO_ROOT / "scripts" / "sync_version.py"
    spec = importlib.util.spec_from_file_location("sync_version", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["sync_version"] = module
    spec.loader.exec_module(module)
    return module


_SYNC_MOD = _load_sync_version()
sync_main = _SYNC_MOD.main
parse_semver = _SYNC_MOD.parse_semver

SYNCED_FILES = [
    "VERSION",
    "pyproject.toml",
    "src/rtgcalls/version.py",
    "native/include/rtgcore/version.h",
    "CMakeLists.txt",
    "native/CMakeLists.txt",
    "bindings/nodejs/package.json",
    "bindings/rust/Cargo.toml",
    "bindings/csharp/RTgCalls.csproj",
    "bindings/dart/pubspec.yaml",
    "bindings/ruby/rtgcalls.gemspec",
    "bindings/php/composer.json",
    "bindings/r/DESCRIPTION",
    "bindings/julia/Project.toml",
    "CITATION.cff",
    "website/index.html",
]


class TestSyncVersion(unittest.TestCase):
    def test_parse_semver_valid_and_invalid(self) -> None:
        v = parse_semver("0.1.0")
        self.assertEqual((v.major, v.minor, v.patch, v.core), (0, 1, 0, "0.1.0"))
        v_pre = parse_semver("0.1.0-rc.1+build.42")
        self.assertEqual(v_pre.raw, "0.1.0-rc.1+build.42")
        self.assertEqual(v_pre.core, "0.1.0")

        for bad in ["", "0.1", "v0.1.0", "01.0.0", "0.1.0.0", "latest"]:
            with self.assertRaises(ValueError):
                parse_semver(bad)

    def test_repo_version_check_passes(self) -> None:
        rc = sync_main(["--check", "--root", str(REPO_ROOT)])
        self.assertEqual(rc, 0)

    def test_check_and_write_roundtrip_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in SYNCED_FILES:
                src = REPO_ROOT / rel
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

            current_version = (root / "VERSION").read_text(encoding="utf-8").strip()

            # Introduce drift in two files while keeping VERSION unchanged
            pkg_json = root / "bindings" / "nodejs" / "package.json"
            pkg_json.write_text(
                pkg_json.read_text(encoding="utf-8").replace(f'"{current_version}"', '"0.0.9"'),
                encoding="utf-8",
            )
            csproj = root / "bindings" / "csharp" / "RTgCalls.csproj"
            csproj.write_text(
                csproj.read_text(encoding="utf-8").replace(
                    f"<Version>{current_version}</Version>", "<Version>0.0.9</Version>"
                ),
                encoding="utf-8",
            )

            self.assertEqual(sync_main(["--check", "--root", str(root)]), 1)
            self.assertEqual(sync_main(["--write", "--root", str(root)]), 0)
            self.assertEqual(sync_main(["--check", "--root", str(root)]), 0)
            # Idempotent second write
            self.assertEqual(sync_main(["--write", "--root", str(root)]), 0)
            self.assertEqual((root / "VERSION").read_text(encoding="utf-8").strip(), current_version)
            self.assertIn(f'"{current_version}"', pkg_json.read_text(encoding="utf-8"))
            self.assertIn(f"<Version>{current_version}</Version>", csproj.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
