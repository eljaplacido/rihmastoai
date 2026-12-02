"""Many files of one commit read with one git process (FR-PRF1).

Reading a repository's files one ``git show`` at a time started up to three hundred processes for one console
view (about 12 seconds on Windows). ``show_many`` asks ``git cat-file --batch`` for every file at once: it reads,
never writes the repository, never fetches and never asks for a credential.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

TIMEOUT = 60
_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "GCM_INTERACTIVE": "never", "GIT_OPTIONAL_LOCKS": "0",
        "GIT_CONFIG_NOSYSTEM": "1"}


def _parse(out: bytes, rels: list[str], max_bytes: int) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    at = 0
    for rel in rels:
        end = out.find(b"\n", at)
        if end < 0:
            break
        header = out[at:end].split()
        at = end + 1
        if len(header) != 3 or header[1] == b"missing":
            continue
        size = int(header[2])
        body = out[at:at + size]
        at += size + 1
        if header[1] == b"blob" and size <= max_bytes:
            found[rel] = body
    return found


def show_many(repo: Path, rev: str, rels: list[str], max_bytes: int = 1 << 20) -> dict[str, str]:
    """Each file's text at ``rev`` (a file missing there, not a file or over ``max_bytes`` is left out)."""
    return {rel: body.decode("utf-8", "replace") for rel, body in blobs(repo, rev, rels, max_bytes).items()}


def blobs(repo: Path, rev: str, rels: list[str], max_bytes: int = 1 << 24) -> dict[str, bytes]:
    """Each file's bytes at ``rev``, as ``show_many``."""
    rels = [r for r in rels if r and "\n" not in r]
    if not rels:
        return {}
    ask = "".join(f"{rev}:{r}\n" for r in rels).encode("utf-8")
    try:
        proc = subprocess.run(["git", "-c", "core.quotepath=false", "cat-file", "--batch"], cwd=repo, input=ask,
                              capture_output=True, timeout=TIMEOUT, check=False, env={**os.environ, **_ENV})
    except (OSError, subprocess.SubprocessError):
        return {}
    return _parse(proc.stdout, rels, max_bytes) if proc.returncode == 0 else {}


__all__ = ["blobs", "show_many"]
