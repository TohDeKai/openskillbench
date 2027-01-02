"""Which kinds of task a skill seems made for, by the words in its name and its description.

It is only a guess, for a hint beside the form. It never stops anyone from choosing a skill.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from openskillsbench.tasks import Kind

# Words that give a skill away. "Design" alone is not one: skills also design APIs and agents.
WORDS: Mapping[Kind, tuple[str, ...]] = {
    Kind.DESIGNS: (
        r"ui",
        r"ux",
        r"front ?ends?",
        r"web ?designs?",
        r"visual designs?",
        r"design systems?",
        r"designers?",
        r"css",
        r"tailwind",
        r"typography",
        r"landing pages?",
        r"web ?pages?",
        r"websites?",
        r"user interfaces?",
        r"aesthetics?",
        r"figma",
        r"glassmorphism|neubrutalism|claymorphism|liquid glass",
    ),
    Kind.BUGS: (
        r"code review(?:s|ers?|ing)?",
        r"reviews? (?:the |a |your )?(?:code|changes?|diffs?|pull requests?|prs?)",
        r"pull requests?",
        r"diffs?",
        r"code quality",
        r"code smells?",
        r"static analysis",
        r"vulnerabilit(?:y|ies)",
        r"security (?:reviews?|audits?|scans?)",
    ),
    Kind.FIXES: (
        r"debug(?:s|ging|gers?)?",
        r"bugs?",
        r"fix(?:es|ing)? (?:a |the )?(?:bugs?|errors?|failures?)",
        r"root causes?",
        r"troubleshoot(?:s|ing)?",
        r"diagnos(?:e|es|is|ing|tics?)",
        r"crash(?:es|ing)?",
        r"regressions?",
        r"failing tests?",
        r"stack traces?",
        r"(?:build|runtime|type) errors?",
    ),
    Kind.PROBLEMS: (
        r"programming",
        r"coding",
        r"algorithms?",
        r"data structures?",
        r"competitive programming",
        r"leetcode",
        r"test[- ]driven|tdd",
        r"python|pythonic|rust|golang|typescript|javascript|java|kotlin|swift|c\+\+|cpp",
        r"software engineering",
        r"refactor(?:s|ing)?",
        r"idiom(?:s|atic)?",
        r"writ(?:e|es|ing) code",
    ),
}
PATTERNS = {
    kind: re.compile(r"(?<![\w+])(?:" + "|".join(words) + r")(?![\w+])")
    for kind, words in WORDS.items()
}


def kinds_of(name: str, description: str) -> frozenset[Kind]:
    """The kinds of task that the name or the description is about."""
    said = f"{name} {description}".lower().replace("-", " ").replace("_", " ")
    return frozenset(kind for kind, pattern in PATTERNS.items() if pattern.search(said))


def words_of(kinds: Iterable[Kind]) -> str:
    """For the page: the kinds, separated by spaces, in a fixed order."""
    return " ".join(kind.value for kind in Kind if kind in set(kinds))
