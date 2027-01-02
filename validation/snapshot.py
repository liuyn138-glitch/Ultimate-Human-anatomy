"""Content snapshot of a directory, to prove that a test left its inputs alone.

snapshot(root) maps every entry below root, named by its relative POSIX path, to
what it is:

    r3/               directory    (so an added or removed empty one is noticed)
    r3/study.json     file <SHA-256 of the content>
    r3/shortcut       link <target as written>

Entries are ordered by path, independent of the file system. Links are recorded
and never followed, so loops are harmless and nothing is read twice; a link whose
target lies outside root is refused, because its content could change unnoticed.
Sockets, pipes and devices are refused without being opened. Times, owners and
permissions are not part of the snapshot.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

from dataset import sha256


class SnapshotError(ValueError):
    """The directory cannot be described completely and safely."""


def snapshot(root: Path) -> dict[str, str]:
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise SnapshotError(f"{root.name} is not a directory")
    inside, found, waiting = root.resolve(), {}, [root]
    while waiting:
        folder = waiting.pop()
        for entry in folder.iterdir():
            name, kind = entry.relative_to(root).as_posix(), entry.lstat().st_mode
            if stat.S_ISLNK(kind):
                target = os.readlink(entry)
                if not Path(os.path.normpath(folder.resolve() / target)).is_relative_to(inside) or not entry.resolve().is_relative_to(inside):
                    raise SnapshotError(f"the link {name} leaves the directory")
                found[name] = f"link {Path(target).as_posix()}"
            elif stat.S_ISDIR(kind):
                found[name + "/"] = "directory"
                waiting.append(entry)
            elif stat.S_ISREG(kind):
                found[name] = f"file {sha256(entry)}"
            else:
                raise SnapshotError(f"{name} is neither a file, a directory nor a link")
    return dict(sorted(found.items()))
