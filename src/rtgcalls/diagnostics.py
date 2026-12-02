"""Sanitized runtime diagnostics for RTgCalls."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rtgcalls.capabilities import Capabilities, get_capabilities
from rtgcalls.client import RTgCalls


def _read_rss_mib() -> float | None:
    """Read resident set size in MiB on Linux without external dependencies."""
    statm = Path("/proc/self/statm")
    if not statm.is_file():
        return None
    try:
        parts = statm.read_text(encoding="utf-8").split()
        pages = int(parts[1])
        return round((pages * 4096) / (1024 * 1024), 2)
    except Exception:
        return None


@dataclass(frozen=True)
class DiagnosticsSnapshot:
    """Non-sensitive diagnostic snapshot for an RTgCalls instance."""

    capabilities: Capabilities
    started: bool
    engine_backend: str
    active_calls: tuple[int, ...]
    call_stats: dict[int, dict[str, Any]]
    process_rss_mib: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "capabilities": asdict(self.capabilities),
            "started": self.started,
            "engine_backend": self.engine_backend,
            "active_calls": list(self.active_calls),
            "call_stats": self.call_stats,
            "process_rss_mib": self.process_rss_mib,
        }


def collect_diagnostics(calls: RTgCalls) -> DiagnosticsSnapshot:
    """Collect a sanitized diagnostics snapshot (contains no secrets or session data)."""
    caps = get_capabilities(
        ffmpeg_path=calls.config.ffmpeg_path,
        ffprobe_path=calls.config.ffprobe_path,
    )
    active = calls.active_calls
    stats = {cid: calls.get_stats(cid) for cid in active}
    return DiagnosticsSnapshot(
        capabilities=caps,
        started=calls.is_started,
        engine_backend=calls.engine_backend,
        active_calls=active,
        call_stats=stats,
        process_rss_mib=_read_rss_mib(),
    )
