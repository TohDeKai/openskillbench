from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

from openskillsbench.model import Skill, UserError

NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_NAME = 64
MAX_DESCRIPTION = 1024
EXECUTABLE = 0o111


def check_skill(folder: Path) -> Skill:
    folder = folder.resolve()
    if not folder.is_dir():
        raise UserError(f"There is no skill folder at {folder}.")
    try:
        fields = _front_matter(folder / "SKILL.md")
        _check_loadable(fields)
        return Skill(_name(fields), folder, fingerprint(folder))
    except UserError as error:
        raise UserError(f"The skill at {folder} cannot be used. {error}") from None
    except OSError as error:
        raise UserError(f"The skill at {folder} cannot be read: {error.strerror}.") from None


def description_of(folder: Path) -> str:
    """What the skill says about itself, in one line. Empty if that cannot be read."""
    try:
        description = _front_matter(folder / "SKILL.md").get("description")
    except (UserError, OSError):
        return ""  # The skill can still be chosen, and is then told apart by `check_skill`.
    return " ".join(description.split()) if isinstance(description, str) else ""


def fingerprint(folder: Path) -> str:
    total = hashlib.sha256()
    for kind, path, content in sorted(_contents(folder)):
        for part in (kind, path, content):
            total.update(len(part).to_bytes(8))
            total.update(part)
    return total.hexdigest()


def _contents(folder: Path) -> Iterator[tuple[bytes, bytes, bytes]]:
    for path in folder.rglob("*"):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink():
            yield b"link", name.encode(), str(path.readlink()).encode()
        elif path.is_file():
            kind = b"program" if path.stat().st_mode & EXECUTABLE else b"file"
            yield kind, name.encode(), path.read_bytes()
        elif not path.is_dir():
            raise UserError(f"{name} is not a file, a folder or a link.")


def _front_matter(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise UserError("It has no SKILL.md file.")
    try:
        lines = path.read_text(encoding="utf-8").split("\n")
    except UnicodeDecodeError:
        raise UserError("SKILL.md is not UTF-8 text.") from None
    if not lines or lines[0].rstrip() != "---":
        raise UserError("SKILL.md must start with front matter: a --- line, name, description.")
    end = next((number for number, line in enumerate(lines[1:], 1) if line.rstrip() == "---"), None)
    if end is None:
        raise UserError("The front matter in SKILL.md has no closing --- line.")
    try:
        fields = yaml.safe_load("\n".join(lines[1:end]))
    except (yaml.YAMLError, ValueError, RecursionError):
        raise UserError("The front matter in SKILL.md is not valid YAML.") from None
    if not isinstance(fields, dict):
        raise UserError("The front matter in SKILL.md must hold name and description.")
    return fields


def _name(fields: dict[str, Any]) -> str:
    name = fields.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name) or len(name) > MAX_NAME:
        raise UserError(
            f"name in SKILL.md must be 1 to {MAX_NAME} lowercase letters, digits and single "
            "hyphens, with no hyphen at either end."
        )
    return name


def _check_loadable(fields: dict[str, Any]) -> None:
    description = fields.get("description")
    if not isinstance(description, str) or not description.strip():
        raise UserError("description in SKILL.md is missing or is not text.")
    if len(description) > MAX_DESCRIPTION:
        raise UserError(
            f"description in SKILL.md is {len(description)} characters. "
            f"The most allowed is {MAX_DESCRIPTION}."
        )
    if str(fields.get("user-invocable", True)).lower() == "false":
        raise UserError(
            "user-invocable in SKILL.md is off, so Claude Code would refuse to start the skill by "
            "its name, which is how each review starts. Take that line out of a copy and use that."
        )
