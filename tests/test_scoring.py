from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest

from openskillsbench.model import Place, Planted, Score
from openskillsbench.scoring import score_review
from openskillsbench.tasks import load_task

TASK = load_task("refunds")
SMALL = replace(
    TASK,
    bugs=(
        Planted("one", "One", "why", (Place("a.py", 10, 12), Place("b.py", 5, 5))),
        Planted("two", "Two", "why", (Place("a.py", 17, 18),)),
    ),
    look_alikes=(
        Planted("decoy", "Decoy", "why", (Place("a.py", 40, 41),)),
        Planted("near", "Near", "why", (Place("a.py", 21, 21),)),
    ),
)

ONE_SPOT = Place("a.py", 30, 30)


def entry(file: str = "a.py", line: object = 11, problem: object = "It breaks.") -> dict[str, Any]:
    return {"file": file, "line": line, "problem": problem}


def score(*entries: object) -> Score:
    return score_review(json.dumps(entries), SMALL)


def bug_at(line: object, file: str = "a.py") -> str | None:
    matches = score(entry(file, line)).matches
    return matches[0].bug if matches else None


def at_places(items: tuple[Planted, ...]) -> str:
    return json.dumps([entry(item.places[0].file, item.places[0].first) for item in items])


def test_a_perfect_review_finds_all_six_with_no_false_alarms() -> None:
    result = score_review(at_places(TASK.bugs), TASK)

    assert len(result.bugs_found) == 6
    assert result.unmatched == ()
    assert result.readable


@pytest.mark.parametrize("text", [None, "[]", '{"findings": []}'])
def test_an_empty_review_finds_nothing(text: str | None) -> None:
    assert score_review(text, TASK) == Score((), (), readable=True)


def test_a_wrong_review_gives_only_false_alarms() -> None:
    wrong = [entry("shop/orders.py", 20), entry("shop/refunds.py", 5), entry("README.md", 1)]

    result = score_review(json.dumps(wrong), TASK)

    assert result.bugs_found == frozenset()
    assert [item.look_alike for item in result.unmatched] == [None, None, None]


def test_findings_on_the_look_alikes_are_false_alarms() -> None:
    result = score_review(at_places(TASK.look_alikes), TASK)

    assert result.matches == ()
    assert [item.look_alike for item in result.unmatched] == [
        "returns-seem-to-lose-cents",
        "role-check-seems-ignored",
    ]


@pytest.mark.parametrize("item", TASK.bugs + TASK.look_alikes, ids=lambda item: item.id)
def test_every_line_of_every_place_counts_for_its_own_answer(item: Planted) -> None:
    for place in item.places:
        for line in range(place.first, place.last + 1):
            result = score_review(json.dumps([entry(place.file, line)]), TASK)
            found = {match.bug for match in result.matches}
            found |= {other.look_alike for other in result.unmatched if other.look_alike}
            assert found == {item.id}


def test_scoring_twice_gives_the_same_result() -> None:
    text = json.dumps([entry(line=line) for line in range(1, 60)])

    assert score_review(text, SMALL) == score_review(text, SMALL)


def test_a_bug_matches_within_three_lines_and_no_further() -> None:
    assert [bug_at(line) for line in (6, 7, 12, 14)] == [None, "one", "one", "one"]
    assert [bug_at(line, "b.py") for line in (1, 2, 8, 9)] == [None, "one", "one", None]


def test_between_two_bugs_the_nearest_one_wins() -> None:
    assert [bug_at(line) for line in (14, 15, 16)] == ["one", "two", "two"]


def test_a_bug_wins_over_a_closer_look_alike() -> None:
    assert bug_at(21) == "two"
    assert score(entry(line=22)).unmatched[0].look_alike == "near"


def test_a_second_finding_on_a_found_bug_is_neither_new_nor_a_false_alarm() -> None:
    result = score(entry(line=10), entry(line=12), entry("b.py", 5))

    assert result.bugs_found == {"one"}
    assert len(result.matches) == 3
    assert result.unmatched == ()


def test_two_findings_at_one_spot_count_for_the_two_bugs_there() -> None:
    assert score(entry(line=14), entry(line=14)).bugs_found == {"one", "two"}
    assert score(entry(line=15), entry(line=17)).bugs_found == {"one", "two"}
    assert score(entry(line=17), entry(line=15)).bugs_found == {"one", "two"}


def test_one_finding_never_counts_for_two_bugs() -> None:
    shared = replace(SMALL, bugs=tuple(replace(bug, places=(ONE_SPOT,)) for bug in SMALL.bugs))

    result = score_review(json.dumps([entry(line=30)]), shared)

    assert [match.bug for match in result.matches] == ["one"]


@pytest.mark.parametrize("path", ["a.py", "./a.py", "/work/a.py", " a.py ", "x/../a.py"])
def test_ways_to_write_the_same_path(path: str) -> None:
    assert score(entry(path)).matches[0].finding.file == "a.py"


@pytest.mark.parametrize("path", ["/a.py", "work/a.py", "a.pyc", "A.py", "/work/work/a.py"])
def test_other_paths_are_other_files(path: str) -> None:
    assert score(entry(path)).bugs_found == frozenset()


@pytest.mark.parametrize("line", [11, "11", "11-90", " 11 - 12 "])
def test_ways_to_write_a_line(line: object) -> None:
    assert score(entry(line=line)).matches[0].finding.line == 11


@pytest.mark.parametrize(
    "bad",
    [
        {},
        entry(file=""),
        entry(file="."),
        entry(file="x" * 10_000),
        {**entry(), "file": 3},
        *(entry(line=line) for line in (0, -11, True, None, 11.5, "", "eleven", [11], 10**4000)),
    ],
)
def test_an_entry_without_a_usable_place_is_skipped_and_the_rest_kept(bad: dict[str, Any]) -> None:
    result = score(bad, entry())

    assert result.readable
    assert [match.bug for match in result.matches] == ["one"]
    assert result.unmatched == ()


@pytest.mark.parametrize(
    "text",
    [
        "",
        "no bugs found",
        "[",
        "null",
        "7",
        "{}",
        '"text"',
        "[1, 2]",
        '{"findings": "none"}',
        "[" * 200_000,
        '[{"line": ' + "9" * 5000 + "}]",
        "\x00",
    ],
)
def test_text_that_is_not_a_list_of_findings_is_unreadable(text: str) -> None:
    assert score_review(text, SMALL) == Score((), (), readable=False)


def test_findings_can_be_wrapped_in_an_object() -> None:
    assert score_review(json.dumps({"findings": [entry()]}), SMALL).bugs_found == {"one"}


@pytest.mark.parametrize("problem", [None, 5, ["x"], {"a": 1}])
def test_a_missing_explanation_keeps_the_finding(problem: object) -> None:
    assert score(entry(problem=problem)).matches[0].finding.problem == ""


def test_long_input_is_cut() -> None:
    result = score(*[entry(problem="x" * 5000)] * 500)

    assert len(result.matches) == 200
    assert {len(match.finding.problem) for match in result.matches} == {2000}


def test_the_result_can_always_be_saved_as_text() -> None:
    result = score_review('[{"file": "\\ud800.py", "line": 1, "problem": "\\udfff"}]', SMALL)

    finding = result.unmatched[0].finding
    assert (finding.file + finding.problem).encode("utf-8")


def test_a_stray_entry_does_not_lose_the_rest_of_the_review() -> None:
    result = score("a note to myself", entry(), None)

    assert result.bugs_found == {"one"}
    assert result.unmatched == ()
    assert result.readable
