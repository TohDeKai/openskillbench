import os
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from openskillsbench.model import UserError
from openskillsbench.skills import check_skill

EXAMPLES = Path(__file__).parent.parent / "examples" / "skills"
GOOD = "---\nname: my-skill\ndescription: Reviews code.\nlicense: MIT\n---\nBody.\n"


def write(folder: Path, text: str = GOOD) -> Path:
    folder.mkdir()
    (folder / "SKILL.md").write_text(text)
    (folder / "scripts").mkdir()
    (folder / "scripts" / "run.sh").write_text("echo hello\n")
    return folder


def test_a_good_skill_is_accepted_under_the_name_in_its_front_matter(tmp_path: Path) -> None:
    folder = write(tmp_path / "any-folder-name")

    skill = check_skill(folder)

    assert (skill.name, skill.folder) == ("my-skill", folder.resolve())


def test_windows_line_ends_are_fine(tmp_path: Path) -> None:
    folder = write(tmp_path / "skill")
    (folder / "SKILL.md").write_bytes(GOOD.replace("\n", "\r\n").encode())

    assert check_skill(folder).name == "my-skill"


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("Just text.\n", "front matter"),
        ("---\nname: my-skill\n", "closing"),
        ("---\nname: [\n---\n", "YAML"),
        ("---\nname: a\ndescription: b\nmade: 2024-13-45\n---\n", "YAML"),
        ("---\n- a list\n---\n", "front matter"),
        ("---\ndescription: Reviews code.\n---\n", "name"),
        ("---\nname: My-Skill\ndescription: b\n---\n", "name"),
        ("---\nname: my--skill\ndescription: b\n---\n", "name"),
        ("---\nname: -skill\ndescription: b\n---\n", "name"),
        ("---\nname: ../up\ndescription: b\n---\n", "name"),
        ("---\nname: 12\ndescription: b\n---\n", "name"),
        (f"---\nname: {'a' * 65}\ndescription: b\n---\n", "name"),
        ("---\nname: my-skill\n---\n", "description"),
        ("---\nname: my-skill\ndescription: ' '\n---\n", "description"),
        (f"---\nname: my-skill\ndescription: {'d' * 1025}\n---\n", "description"),
        ("---\nname: a\ndescription: b\nuser-invocable: false\n---\n", "user-invocable"),
        ("---\nname: a\ndescription: b\nuser-invocable: 'False'\n---\n", "user-invocable"),
    ],
)
def test_a_skill_that_cannot_work_is_refused_by_field(tmp_path: Path, text: str, says: str) -> None:
    folder = write(tmp_path / "skill", text)

    with pytest.raises(UserError) as error:
        check_skill(folder)

    assert says in str(error.value)


def test_the_longest_allowed_name_and_description_are_accepted(tmp_path: Path) -> None:
    text = f"---\nname: {'a' * 64}\ndescription: {'d' * 1024}\n---\n"
    assert check_skill(write(tmp_path / "skill", text)).name == "a" * 64


@pytest.mark.parametrize("line", ["user-invocable: true", "disable-model-invocation: true"])
def test_a_skill_that_can_be_started_by_name_is_accepted(tmp_path: Path, line: str) -> None:
    text = f"---\nname: a\ndescription: b\n{line}\n---\n"
    assert check_skill(write(tmp_path / "skill", text)).name == "a"


def test_a_missing_folder_and_a_folder_without_skill_md_are_refused(tmp_path: Path) -> None:
    with pytest.raises(UserError, match="no skill folder"):
        check_skill(tmp_path / "missing")
    with pytest.raises(UserError, match=r"no SKILL\.md"):
        check_skill(tmp_path)


def test_skill_md_that_is_not_text_is_refused(tmp_path: Path) -> None:
    folder = write(tmp_path / "skill")
    (folder / "SKILL.md").write_bytes(b"---\nname: \xff\xfe\n---\n")

    with pytest.raises(UserError, match="UTF-8"):
        check_skill(folder)


def test_skill_md_that_is_a_link_is_refused(tmp_path: Path) -> None:
    folder = write(tmp_path / "skill")
    (folder / "SKILL.md").rename(tmp_path / "elsewhere.md")
    (folder / "SKILL.md").symlink_to(tmp_path / "elsewhere.md")

    with pytest.raises(UserError, match=r"no SKILL\.md"):
        check_skill(folder)


def test_a_copy_has_the_same_fingerprint(tmp_path: Path) -> None:
    folder = write(tmp_path / "skill")
    (folder / "link").symlink_to("scripts/run.sh")

    shutil.copytree(folder, tmp_path / "copy", symlinks=True)

    assert check_skill(tmp_path / "copy").fingerprint == check_skill(folder).fingerprint


@pytest.mark.parametrize(
    "change",
    [
        lambda folder: (folder / "scripts/run.sh").write_text("echo changed\n"),
        lambda folder: (folder / "scripts/run.sh").rename(folder / "scripts/go.sh"),
        lambda folder: (folder / "scripts/run.sh").chmod(0o755),
        lambda folder: (folder / "scripts/run.sh").unlink(),
        lambda folder: (folder / "extra.txt").write_text(""),
        lambda folder: (folder / "link").symlink_to("scripts"),
    ],
    ids=["bytes", "name", "executable bit", "removed", "added", "link added"],
)
def test_any_change_changes_the_fingerprint(tmp_path: Path, change: Callable[[Path], None]) -> None:
    folder = write(tmp_path / "skill")
    before = check_skill(folder).fingerprint

    change(folder)

    assert check_skill(folder).fingerprint != before


def test_a_link_counts_by_its_target_text_and_is_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("one")
    folder = write(tmp_path / "skill")
    (folder / "link").symlink_to(outside)
    before = check_skill(folder).fingerprint

    (outside / "secret.txt").write_text("two")
    assert check_skill(folder).fingerprint == before

    (folder / "link").unlink()
    (folder / "link").symlink_to(tmp_path / "other")
    assert check_skill(folder).fingerprint != before


def test_a_pipe_in_the_folder_is_refused_instead_of_hanging(tmp_path: Path) -> None:
    folder = write(tmp_path / "skill")
    os.mkfifo(folder / "pipe")

    with pytest.raises(UserError, match="pipe"):
        check_skill(folder)


@pytest.mark.parametrize("name", ["careful-review", "quick-review"])
def test_the_example_skills_are_valid(name: str) -> None:
    assert check_skill(EXAMPLES / name).name == name
