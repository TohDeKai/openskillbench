import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from openskillsbench import sandbox
from openskillsbench.app import form
from openskillsbench.app.form import DEEPSEEK
from openskillsbench.app.form_page import form_page
from openskillsbench.app.layout import Frame
from openskillsbench.app.library import InstalledSkill, Measured
from openskillsbench.docker import pack
from openskillsbench.tasks import Kind

FIELD, OTHER = "#skill_a", "#skill_b"
NAMES = (
    "<i>slanted</i> (Codex)",
    "careful (Claude Code)",
    "code-review (ecc plugin)",
    *(f"filler-{number:02} (pack plugin)" for number in range(30)),
    "review-agent (Codex)",
    "security-review (ecc plugin)",
)
ABOUT = {
    "careful (Claude Code)": 'Checks <b>twice</b> & "thinks". ' + "It takes its time. " * 5,
    "review-agent (Codex)": "Reviews a change.",
}
WRONG = Measured("bug-reports", "flash", ("old-price", "month-totals"))
REVIEWERS = ("code-review (ecc plugin)", "review-agent (Codex)", "security-review (ecc plugin)")
TO_REFUNDS = ["click", '[value="refunds"]']
USES = {
    "browse": [["click", FIELD], ["click", "review-agent"], ["click", FIELD]],
    "search": [["click", FIELD], ["type", "review"], ["type", " ecc"], ["press", "Enter"]],
    "replace": [["click", OTHER], ["type", "sec"], ["press", "Tab"]],
    "arrows": [
        ["click", FIELD],
        *([["press", "ArrowDown"]] * 20),
        ["press", "Enter"],
        ["press", "Enter"],
    ],
    "around": [["click", FIELD], ["type", "review"], ["press", "ArrowUp"], ["press", "ArrowDown"]],
    "escape": [["click", OTHER], ["type", "sec"], ["press", "Escape"]],
    "nothing": [["click", OTHER], ["type", "zzz"], ["press", "Enter"], ["click", "h1"]],
    "named": [["click", FIELD], ["type", "Security-Review"], ["click", "h1"]],
    "folder": [["click", FIELD], ["type", "~/skills/mine"], ["press", "Enter"]],
    "left folder": [["click", FIELD], ["type", "~/skills/mine"], ["click", "h1"]],
    "emptied": [["click", OTHER], ["press", "Backspace"], ["click", "h1"]],
    "button": [["click", f"{FIELD}+button"], ["click", f"{FIELD}+button"]],
    "tab": [["click", "h1"], ["press", "Tab"]],
    "dark": [["click", "#look-dark"], ["click", FIELD], ["press", "ArrowDown"]],
    "light": [
        ["click", "#look-dark"],
        ["click", "#look-light"],
        ["click", FIELD],
        ["press", "ArrowDown"],
    ],
    "folds": [
        ["click", "h1"],
        ["click", ".choice:has(:checked) .fold summary"],
        ["click", ".tick:has(:checked)"],
        ["click", ".extra summary"],
        ["click", "#per_review"],
        ["type", "1"],
    ],
    "rounds": [
        ["click", '[value="bug-reports"]'],
        ["click", ".choice:has(>.pick :checked) [data-runs]"],
        ["click", ".choice:has(>.pick :checked) .fold summary"],
        ["click", '.choice:has(>.pick :checked) [data-tick=""]'],
        ["click", '.choice:has(>.pick :checked) [data-tick="*"]'],
        ["click", ".choice:has(>.pick :checked) .tick"],
    ],
    "local": [["click", '[value="local"]'], ["click", "#local_name"], ["type", "qwen"]],
    "fit": [["click", "h1"], TO_REFUNDS, ["click", FIELD], ["type", "re"]],
    "fitting": [TO_REFUNDS, ["click", OTHER], ["click", "review-agent"], ["click", "h1"]],
    "folder fits": [TO_REFUNDS, ["click", OTHER], ["type", "~/mine"], ["press", "Enter"]],
}
Seen = dict[str, list[dict[str, Any]]]
GROUNDS = {"light": [0xF8, 0xF7, 0xF4], "dark": [0x03, 0x01, 0x01]}


def contrast(one: list[int], other: list[int]) -> float:
    """How well two colours can be told apart, as WCAG measures it: 1 is not at all, 21 is best."""

    def light(color: list[int]) -> float:
        parts = [c / 255 for c in color]
        red, green, blue = (
            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts
        )
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    dark, bright = sorted((light(one), light(other)))
    return (bright + 0.05) / (dark + 0.05)


def page(skills: tuple[str, ...]) -> str:
    known = [
        InstalledSkill(it, Path("/skills") / it, ABOUT.get(it, ""), _kinds(it)) for it in skills
    ]
    offer = form.make_offer(known, [DEEPSEEK], [WRONG])
    values = {**form.first_values(offer), "skill_b": ["careful (Claude Code)"]}
    return form_page(Frame("/", "abc"), offer, values, lambda model: "")


def _kinds(name: str) -> frozenset[Kind]:
    return frozenset({Kind.BUGS} if name in REVIEWERS else ())


@pytest.fixture(scope="module")
def seen(tmp_path_factory: pytest.TempPathFactory) -> Seen:
    folder = tmp_path_factory.mktemp("form")
    (folder / "form.html").write_text(page(NAMES))
    (folder / "uses.json").write_text(json.dumps(USES))
    (folder / "probe.mjs").write_text((Path(__file__).parent / "form_probe.mjs").read_text())
    use = 'node form/probe.mjs "$PWD/form/form.html" form/uses.json'
    command = f"cd $(mktemp -d) && tar -xf - && {use}"
    options = ("run", "--rm", "--interactive", *sandbox.HARDENING, "--network", "none")
    done = subprocess.run(
        ("docker", *options, sandbox.ensure_image(browser=True), "sh", "-c", command),
        input=pack(folder, "form"),
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode()
    loaded: Seen = json.loads(done.stdout)
    return loaded


@pytest.mark.docker
def test_a_click_shows_every_skill_and_a_second_click_chooses_one(seen: Seen) -> None:
    opened, chosen, again = seen["browse"]
    assert opened["open"] == "skill_a"
    assert len(opened["options"]) == len(NAMES)
    assert opened["options"][1] == "careful Claude Code"
    assert opened["listInView"]
    assert (chosen["open"], chosen["a"]) == (None, "review-agent (Codex)")
    # A filled field still shows everything, at the skill that is chosen.
    assert len(again["options"]) == len(NAMES)
    assert again["chosen"] == again["on"] == "review-agent Codex"
    assert again["inView"]


@pytest.mark.docker
def test_typing_searches_names_and_places(seen: Seen) -> None:
    _, one_word, two_words, chosen = seen["search"]
    assert one_word["options"] == [
        "review-agent Codex",
        "code-review ecc plugin",
        "security-review ecc plugin",
    ]
    assert one_word["said"] == f"3 of {len(NAMES)} skills"
    assert two_words["options"] == ["code-review ecc plugin", "security-review ecc plugin"]
    assert two_words["on"] == "code-review ecc plugin"
    assert (chosen["a"], chosen["open"]) == ("code-review (ecc plugin)", None)
    # Enter chose a skill. It did not send the form.
    assert chosen["sent"] == 0


@pytest.mark.docker
def test_typing_replaces_the_old_skill_and_tab_takes_the_first_match(seen: Seen) -> None:
    _, typed, left = seen["replace"]
    assert typed["options"] == ["security-review ecc plugin"]
    assert left["b"] == "security-review (ecc plugin)"
    assert left["open"] is None and left["focus"] != "skill_b"


@pytest.mark.docker
def test_the_arrow_keys_move_through_the_list_and_keep_it_in_view(seen: Seen) -> None:
    *moves, chosen, sent = seen["arrows"]
    assert moves[1]["on"].startswith("<i>slanted</i>")
    assert moves[-1]["on"] == "filler-16 pack plugin"
    assert all(move["inView"] for move in moves)
    assert (chosen["a"], chosen["sent"]) == ("filler-16 (pack plugin)", 0)
    # With the list closed, Enter sends the form as in any other field.
    assert sent["sent"] == 1

    _, _, up, down = seen["around"]
    assert (up["on"], down["on"]) == ("security-review ecc plugin", "review-agent Codex")


@pytest.mark.docker
def test_leaving_without_a_choice_keeps_the_old_skill(seen: Seen) -> None:
    escaped = seen["escape"][-1]
    assert (escaped["open"], escaped["b"]) == (None, "careful (Claude Code)")
    _, typed, entered, left = seen["nothing"]
    assert typed["options"] == []
    assert "No skill matches" in typed["said"]
    assert entered["sent"] == 0
    assert (left["open"], left["b"]) == (None, "careful (Claude Code)")


@pytest.mark.docker
def test_a_full_name_or_a_folder_counts_without_a_choice(seen: Seen) -> None:
    assert seen["named"][-1]["a"] == "security-review (ecc plugin)"
    _, typed, chosen = seen["folder"]
    assert typed["options"] == ["Use this folder ~/skills/mine"]
    assert (chosen["a"], chosen["sent"]) == ("~/skills/mine", 0)
    assert seen["left folder"][-1]["a"] == "~/skills/mine"
    assert seen["emptied"][-1]["b"] == ""


@pytest.mark.docker
def test_the_arrow_button_opens_and_closes_and_tab_only_visits(seen: Seen) -> None:
    opened, closed = seen["button"]
    assert (opened["open"], opened["focus"]) == ("skill_a", "skill_a")
    assert closed["open"] is None
    visited = seen["tab"][-1]
    assert (visited["open"], visited["focus"]) == (None, "skill_a")


@pytest.mark.docker
def test_the_name_of_a_skill_is_never_read_as_part_of_the_page(seen: Seen) -> None:
    assert seen["browse"][0]["options"][0] == "<i>slanted</i> Codex"
    assert seen["browse"][0]["bold"] == 0


@pytest.mark.docker
def test_a_description_is_one_small_line_below_the_name_if_there_is_one(seen: Seen) -> None:
    opened = seen["browse"][0]
    assert opened["abouts"] == [ABOUT["careful (Claude Code)"].strip(), "Reviews a change."]
    assert opened["aboutsFit"]
    assert opened["bold"] == 0
    # The search is still for names and places, so that it finds what it seems to look for.
    assert seen["search"][1]["abouts"] == ["Reviews a change."]
    assert seen["folder"][1]["abouts"] == []


@pytest.mark.docker
@pytest.mark.parametrize("look", ["light", "dark"])
def test_the_name_stands_out_then_the_description_then_the_place(seen: Seen, look: str) -> None:
    opened = seen[look][-1]
    levels, row = opened["levels"], opened["row"]
    assert opened["ground"] == GROUNDS[look]
    assert len(levels) == 2
    for name, about, place in levels:
        assert name["size"] > about["size"] > place["size"]
        assert name["weight"] > about["weight"] == place["weight"]
        assert place["left"] >= name["right"]
        for quiet in (about, place):
            assert contrast(name["color"], row) > 2 * contrast(quiet["color"], row)
            assert contrast(quiet["color"], row) >= 4.5


@pytest.mark.docker
def test_a_folded_part_says_what_is_in_it_and_keeps_up_with_changes(seen: Seen) -> None:
    briefs, extra = seen["folds"][0]["folds"]
    assert briefs.startswith("3 of 10. Halvorsen Pike, ")
    assert extra == "Repeats: 1. Thinking: Low. Each try: up to $0.50 and 15 minutes."

    briefs, extra = seen["folds"][-1]["folds"]
    assert briefs.startswith("2 of 10. ") and "Halvorsen Pike" not in briefs
    assert "up to $0.50 and" not in extra


@pytest.mark.docker
def test_one_button_sets_up_the_second_round_and_others_tick_all_or_none(seen: Seen) -> None:
    first, second, _, none, every, most = seen["rounds"]
    assert first["folds"][0] == "All 12"
    assert (first["only"], first["runs"]) == (["bug-reports"], "1")

    assert second["folds"][0].startswith("2 of 12. ")
    assert second["folds"][1].startswith("Repeats: 5.")
    assert (second["only"], second["runs"]) == ([], "5")
    assert "2 are ticked, with 5 repeats" in second["set"]
    assert second["sent"] == 0

    assert none["folds"][0] == "None of 12"
    assert every["folds"][0] == "All 12"
    assert most["folds"][0].startswith("11 of 12. ")
    assert most["folds"][0].endswith(", and 6 more")


@pytest.mark.docker
def test_the_panel_says_what_is_chosen_so_far(seen: Seen) -> None:
    skills, task, model = seen["browse"][1]["soFar"]
    assert skills == "review-agent and careful, against no skill"
    assert task == "Heroes, the first screen of a web page"
    assert model == "Free stand-in"

    assert seen["named"][-1]["soFar"][0].startswith("security-review and careful")
    first_round, second_round, *_ = seen["rounds"]
    assert first_round["soFar"][:2] == ["No skill only", "Bugs that people reported"]
    assert second_round["soFar"][0] == "careful, against no skill"
    unnamed, _, named = seen["local"]
    assert (unnamed["soFar"][2], named["soFar"][2]) == ("Not chosen yet", "qwen")


@pytest.mark.docker
def test_the_button_stays_in_reach_while_the_settings_are_open(seen: Seen) -> None:
    assert all(moment["canGoOn"] for moment in seen["folds"])


@pytest.mark.docker
def test_the_skills_that_fit_the_task_come_first_and_the_field_asks_for_one(seen: Seen) -> None:
    before, chosen, opened, typed = seen["fit"]
    design = "By its name and description, this does not look like a design skill."
    assert before["placeholders"] == ["Choose a design skill"] * 2
    assert before["heads"] == []
    # The skill in the second field seems to fit neither task. It says so, with a sign.
    assert before["misfits"][1] == {"said": design, "sign": True, "isDescribed": True}
    assert before["misfits"][0]["said"] == ""

    assert chosen["placeholders"] == ["Choose a code review skill"] * 2
    assert chosen["misfits"][1]["said"] == design.replace("a design", "a code review")
    assert opened["heads"] == [
        ["3 look like code review skills", 3],
        [f"{len(NAMES) - 3} others", len(NAMES) - 3],
    ]
    assert opened["options"][:4] == [
        "code-review ecc plugin",
        "review-agent Codex",
        "security-review ecc plugin",
        "<i>slanted</i> Codex",
    ]
    # What was typed still ranks the skills within each group.
    assert typed["heads"] == [["3 look like code review skills", 3], ["1 other", 1]]
    assert typed["on"] == "review-agent Codex"


@pytest.mark.docker
def test_a_skill_that_fits_or_a_folder_gets_no_hint_and_nothing_is_blocked(seen: Seen) -> None:
    *_, left = seen["fitting"]
    assert left["b"] == "review-agent (Codex)"
    assert left["misfits"][1] == {"said": "", "sign": False, "isDescribed": True}
    folder = seen["folder fits"][-1]
    assert (folder["b"], folder["misfits"][1]["said"]) == ("~/mine", "")
    assert folder["sent"] == 0


def test_what_the_panel_says_needs_the_script_and_is_hidden_without_it() -> None:
    assert '<dl class="facts" hidden>' in page(NAMES)


def test_the_fields_still_suggest_skills_without_the_script() -> None:
    shown = page(NAMES)
    assert shown.count('list="installed"') == 2
    assert '<option value="review-agent (Codex)" data-about="Reviews a change."' in shown
    assert "<i>slanted" not in shown
