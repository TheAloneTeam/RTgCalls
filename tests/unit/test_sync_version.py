from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.sync_version import main as sync_main  # noqa: E402
from scripts.sync_version import parse_semver  # noqa: E402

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

            # Introduce drift in two files while keeping VERSION at 0.1.0
            pkg_json = root / "bindings" / "nodejs" / "package.json"
            pkg_json.write_text(
                pkg_json.read_text(encoding="utf-8").replace('"0.1.0"', '"0.0.9"'),
                encoding="utf-8",
            )
            csproj = root / "bindings" / "csharp" / "RTgCalls.csproj"
            csproj.write_text(
                csproj.read_text(encoding="utf-8").replace(
                    "<Version>0.1.0</Version>", "<Version>0.0.9</Version>"
                ),
                encoding="utf-8",
            )

            self.assertEqual(sync_main(["--check", "--root", str(root)]), 1)
            self.assertEqual(sync_main(["--write", "--root", str(root)]), 0)
            self.assertEqual(sync_main(["--check", "--root", str(root)]), 0)
            # Idempotent second write
            self.assertEqual(sync_main(["--write", "--root", str(root)]), 0)
            self.assertEqual((root / "VERSION").read_text(encoding="utf-8").strip(), "0.1.0")
            self.assertIn('"0.1.0"', pkg_json.read_text(encoding="utf-8"))
            self.assertIn("<Version>0.1.0</Version>", csproj.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
