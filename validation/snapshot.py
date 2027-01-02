"""Content snapshot of a directory, to prove that a test left its inputs alone."""

from __future__ import annotations

from pathlib import Path

from dataset import sha256


class SnapshotError(ValueError):
    """The directory cannot be described completely and safely."""


def snapshot(root: Path) -> dict[str, str]:
    return {p.name: sha256(p) for p in sorted(root.iterdir())}
