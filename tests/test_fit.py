"""The guess of which kinds of task a skill is made for, from its name and description."""

import pytest

from openskillsbench.app.fit import kinds_of, words_of
from openskillsbench.tasks import Kind


@pytest.mark.parametrize(
    ("name", "description", "kinds"),
    [
        ("frontend-design", "Distinctive visual design for new UI.", {Kind.DESIGNS}),
        ("impeccable", "Polish websites, landing pages and dashboards.", {Kind.DESIGNS}),
        ("ecc-code-review", "Reviews uncommitted changes before a commit.", {Kind.BUGS}),
        ("review-agent", "Reviews a pull request.", {Kind.BUGS}),
        ("debugging", "Find the root cause of a failing test.", {Kind.FIXES}),
        ("tdd-workflow", "Write tests first, for every new feature.", {Kind.PROBLEMS}),
        ("python-patterns", "Pythonic idioms.", {Kind.PROBLEMS}),
        ("security-review", "Finds vulnerabilities and bugs.", {Kind.BUGS, Kind.FIXES}),
    ],
)
def test_a_skill_fits_the_kinds_of_task_its_words_are_about(
    name: str, description: str, kinds: set[Kind]
) -> None:
    assert kinds_of(name, description) == kinds


@pytest.mark.parametrize(
    ("name", "description"),
    [
        # "Design" alone is not enough: this designs the tools of an agent.
        ("agent-harness-construction", "Design and optimize AI agent action spaces."),
        ("api-design", "REST API design patterns."),
        ("caveman", "Ultra-compressed talk. Use when the user asks for fewer tokens."),
        # A word inside another word does not count.
        ("guide", "A guided tour of the building, with a fixture for each suite."),
        ("empty", ""),
    ],
)
def test_a_skill_with_none_of_those_words_fits_no_kind(name: str, description: str) -> None:
    assert kinds_of(name, description) == frozenset()


def test_the_name_counts_as_much_as_the_description_and_case_does_not_matter() -> None:
    assert kinds_of("ui-to-vue", "") == {Kind.DESIGNS}
    assert kinds_of("helper", "A DEBUGGER for C++.") == {Kind.FIXES, Kind.PROBLEMS}


def test_the_page_gets_the_kinds_in_a_fixed_order() -> None:
    assert words_of({Kind.DESIGNS, Kind.BUGS}) == "bugs designs"
    assert words_of(()) == ""
