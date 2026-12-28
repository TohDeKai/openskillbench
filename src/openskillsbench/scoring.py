from __future__ import annotations

import json
import posixpath
import re
from typing import Any

from openskillsbench.model import Finding, Match, Planted, Score, Task, Unmatched

SLACK_LINES = 3
MAX_FINDINGS = 200
MAX_PROBLEM_LENGTH = 2000
MAX_PATH_LENGTH = 500
MAX_LINE = 1_000_000

_LINE = re.compile(r"\s*([0-9]{1,7})\s*(?:[-–]\s*[0-9]{1,7}\s*)?")


def score_review(findings: str | None, task: Task) -> Score:
    if findings is None:
        return Score((), (), readable=True)
    entries = _entries(findings)
    if entries is None:
        return Score((), (), readable=False)

    usable = [finding for entry in entries if (finding := _finding(entry))][:MAX_FINDINGS]
    near = [_near(finding, task.bugs) for finding in usable]
    shared_out = _share_out(near)
    placed = [
        (finding, shared_out.get(index) or (bugs[0] if bugs else None))
        for index, (finding, bugs) in enumerate(zip(usable, near, strict=True))
    ]
    return Score(
        matches=tuple(Match(finding, bug) for finding, bug in placed if bug is not None),
        unmatched=tuple(
            Unmatched(finding, next(iter(_near(finding, task.look_alikes)), None))
            for finding, bug in placed
            if bug is None
        ),
        readable=True,
    )


def _entries(text: str) -> list[dict[str, Any]] | None:
    try:
        content = json.loads(text.removeprefix("\ufeff"))
    except (ValueError, RecursionError):
        return None
    if isinstance(content, dict):
        content = content.get("findings")
    if not isinstance(content, list):
        return None
    entries = [entry for entry in content if isinstance(entry, dict)]
    return entries if entries or not content else None


def _finding(entry: dict[str, Any]) -> Finding | None:
    file, line = _file(entry.get("file")), _line(entry.get("line"))
    if file is None or line is None:
        return None
    problem = entry.get("problem")
    return Finding(
        file, line, _printable(problem)[:MAX_PROBLEM_LENGTH] if isinstance(problem, str) else ""
    )


def _file(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_PATH_LENGTH:
        return None
    path = posixpath.normpath(_printable(value).strip()).removeprefix("/work/")
    return None if path in (".", "/work") else path


def _line(value: object) -> int | None:
    if isinstance(value, str) and (match := _LINE.fullmatch(value)):
        value = int(match[1])
    if type(value) is not int or not 1 <= value <= MAX_LINE:
        return None
    return value


def _printable(text: str) -> str:
    """Replace half characters, which JSON allows but no file can store."""
    return text.encode("utf-8", errors="replace").decode("utf-8")


def _near(finding: Finding, planted: tuple[Planted, ...]) -> list[str]:
    """What the finding could be about, with the nearest first."""
    distances = {
        item.id: min(
            (
                max(place.first - finding.line, finding.line - place.last, 0)
                for place in item.places
                if place.file == finding.file
            ),
            default=SLACK_LINES + 1,
        )
        for item in planted
    }
    near = [name for name, distance in distances.items() if distance <= SLACK_LINES]
    return sorted(near, key=lambda name: distances[name])


def _share_out(near: list[list[str]]) -> dict[int, str]:
    """Give each bug to one finding at most, so that two findings at one spot can be two bugs."""
    holders: dict[str, int] = {}

    def settle(index: int, tried: set[str]) -> bool:
        for bug in near[index]:
            if bug in tried:
                continue
            tried.add(bug)
            if bug not in holders or settle(holders[bug], tried):
                holders[bug] = index
                return True
        return False

    for index in range(len(near)):
        settle(index, set())
    return {index: bug for bug, index in holders.items()}
