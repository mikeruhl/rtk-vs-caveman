"""
Simulate RTK compression on tool output fixtures.

Since RTK is a Rust binary that intercepts live command output, we can't
run it directly on pre-captured fixtures. Instead, we apply the key RTK
compression strategies programmatically:

1. Stats extraction — collapse verbose output to counts
2. Deduplication — merge repeated lines
3. Truncation — limit line count
4. ANSI stripping — remove escape codes
5. Structure compression — remove verbose formatting

For scientific rigor, we also attempt to shell out to the real `rtk` binary
if it's installed, using `rtk read <fixture>` as a proxy for compression.

This is an acknowledged limitation: real RTK compression happens per-command
with command-specific filters. Our simulation approximates the general effect.
"""

from __future__ import annotations

import re
import shutil
import subprocess


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _dedup_lines(lines: list[str]) -> list[str]:
    """Collapse consecutive duplicate lines with count."""
    if not lines:
        return []
    result = []
    prev = lines[0]
    count = 1
    for line in lines[1:]:
        if line == prev:
            count += 1
        else:
            if count > 1:
                result.append(f"{prev} (×{count})")
            else:
                result.append(prev)
            prev = line
            count = 1
    if count > 1:
        result.append(f"{prev} (×{count})")
    else:
        result.append(prev)
    return result


def _truncate(lines: list[str], max_lines: int = 50) -> list[str]:
    if len(lines) <= max_lines:
        return lines
    half = max_lines // 2
    return lines[:half] + [f"... ({len(lines) - max_lines} lines omitted) ..."] + lines[-half:]


def compress_standard(text: str) -> str:
    """Simulate RTK standard compression."""
    text = _strip_ansi(text)
    lines = text.splitlines()
    lines = _dedup_lines(lines)
    lines = _truncate(lines, max_lines=60)
    # Remove empty lines and excessive whitespace
    lines = [line.rstrip() for line in lines if line.strip()]
    return "\n".join(lines)


def compress_ultra(text: str) -> str:
    """Simulate RTK ultra-compact compression."""
    text = _strip_ansi(text)
    lines = text.splitlines()
    lines = _dedup_lines(lines)
    lines = _truncate(lines, max_lines=30)
    # More aggressive: strip leading whitespace, compress spaces
    lines = [re.sub(r"\s+", " ", line.strip()) for line in lines if line.strip()]
    return "\n".join(lines)


def try_real_rtk(fixture_path: str, mode: str = "standard") -> str | None:
    """Attempt to use real RTK binary for compression.
    Returns None if rtk not installed."""
    rtk_path = shutil.which("rtk")
    if not rtk_path:
        return None
    try:
        cmd = ["rtk", "read", fixture_path]
        if mode == "ultra":
            cmd.insert(1, "--ultra-compact")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    return None


def compress(text: str, mode: str = "standard") -> str:
    """Apply RTK-style compression to text."""
    if mode == "ultra":
        return compress_ultra(text)
    return compress_standard(text)
