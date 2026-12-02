"""Build configuration for RTgCalls and the optional RTgCore C++17 extension."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from setuptools import Extension, find_packages, setup
from setuptools.command.build_ext import build_ext


def _build_native_enabled() -> bool:
    flag = os.environ.get("RTGCALLS_NO_NATIVE", "").strip().lower()
    return flag not in {"1", "true", "yes", "on"}


class OptionalBuildExt(build_ext):
    """Build C++ extension when a compiler is available, or fall back cleanly."""

    def build_extension(self, ext: Extension) -> None:
        try:
            super().build_extension(ext)
        except Exception as exc:
            if os.environ.get("RTGCALLS_REQUIRE_NATIVE", "").strip().lower() in {"1", "true", "yes"}:
                raise
            print(
                f"[RTgCalls] WARNING: Failed to build optional native extension {ext.name}: {exc}. "
                "Continuing with pure-Python media engine fallback.",
                file=sys.stderr,
            )


def _get_extensions() -> list[Extension]:
    if not _build_native_enabled():
        return []

    root = Path(__file__).parent.resolve()
    rel_sources = [
        "native/src/ring_buffer.cpp",
        "native/src/audio_processor.cpp",
        "native/src/video_buffer.cpp",
        "native/src/python_bindings.cpp",
    ]
    if not all((root / s).exists() for s in rel_sources):
        return []

    extra_compile_args: list[str]
    if sys.platform == "win32":
        extra_compile_args = ["/std:c++17", "/O2"]
    else:
        extra_compile_args = ["-std=c++17", "-O3", "-fvisibility=hidden"]

    return [
        Extension(
            name="rtgcalls._rtgcore",
            sources=rel_sources,
            include_dirs=["native/include"],
            language="c++",
            extra_compile_args=extra_compile_args,
        )
    ]


setup(
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    ext_modules=_get_extensions(),
    cmdclass={"build_ext": OptionalBuildExt},
    zip_safe=False,
)
