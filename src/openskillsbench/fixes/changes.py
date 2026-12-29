"""What an agent changed in a project: found in its folder, saved as text, and shown as a diff."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from difflib import unified_diff
from itertools import islice
from pathlib import PurePosixPath

from openskillsbench import repository
from openskillsbench.docker import FolderCopy

# The new text of each changed file. None means that the file was deleted.
type Changes = dict[str, str | None]


def find(before: Mapping[str, bytes], after: FolderCopy) -> Changes:
    """Only text counts. A picture or a database that the agent left behind is not a fix."""
    changes: Changes = {}
    for name, data in after.files.items():
        if data == before.get(name) or not _is_allowed(name):
            continue
        try:
            changes[name] = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
    if after.is_whole:
        changes |= dict.fromkeys(before.keys() - after.names)
    return dict(sorted(changes.items()))


def to_text(changes: Changes) -> str | None:
    return json.dumps(changes, indent=2, ensure_ascii=False) + "\n" if changes else None


def from_text(text: str) -> Changes:
    """Read saved changes. The names in them came out of a sandbox, so they are checked again."""
    found = json.loads(text)
    if not isinstance(found, dict):
        raise ValueError("the changes must be a JSON object")
    for name, content in found.items():
        if not _is_allowed(name) or not isinstance(content, str | None):
            raise ValueError(f"this change is not allowed: {name!r}")
    return found


def _is_allowed(name: str) -> bool:
    path = PurePosixPath(name)
    is_inside = name == str(path) != "." and not path.is_absolute() and ".." not in path.parts
    return is_inside and name.isprintable() and repository.is_kept(path)


def apply(before: Mapping[str, bytes], changes: Changes) -> dict[str, bytes]:
    changed = {name: text.encode() for name, text in changes.items() if text is not None}
    kept = {name: data for name, data in before.items() if name not in changes}
    return kept | changed


def diff(before: Mapping[str, bytes], changes: Changes) -> Iterator[tuple[str, str]]:
    """The lines that changed, and those around them. Each one comes with its mark: `+` for a new
    one, `-` for one that is gone, `@` for a new place, a space for the others, and nothing for the
    name of a file."""
    for name, text in changes.items():
        old = before.get(name, b"").decode("utf-8", "replace").splitlines()
        yield "", name if text is not None else f"{name} (deleted)"
        lines = unified_diff(old, (text or "").splitlines(), lineterm="")
        # The first two lines are for the names of the files.
        yield from ((line[0], line) for line in islice(lines, 2, None))
