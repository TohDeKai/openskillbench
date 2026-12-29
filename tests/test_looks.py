import json
import re
import secrets
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from openskillsbench import sandbox
from openskillsbench.designs import FONTS_LIST, RULES, looks
from openskillsbench.designs.looks import look_at
from openskillsbench.docker import docker, pack
from openskillsbench.model import Look, UserError

GOOD = """<!doctype html><html lang="en"><meta name="viewport" content="width=device-width">
<title>Good</title><style>body{margin:0;font:18px "EB Garamond";color:#222;background:#fff}
@media (width < 600px){.wide{display:none}}.wide{width:900px}</style>
<h1>Bread</h1><p>Baked at night.</p><div class="wide">Only on a laptop</div>"""


@pytest.fixture
def run_id() -> Iterator[str]:
    name = f"test-{secrets.token_hex(4)}"
    yield name
    sandbox.remove_leftovers(name)


def saved(folder: Path, page: str) -> Path:
    (folder / "index.txt").write_text(page)
    return folder


def test_no_page_needs_no_container(tmp_path: Path) -> None:
    assert not look_at(tmp_path, "run").shown
    assert not look_at(saved(tmp_path, "  \n"), "run").shown


@pytest.mark.docker
def test_a_good_page_has_no_faults_and_gets_its_pictures(tmp_path: Path, run_id: str) -> None:
    look = look_at(saved(tmp_path, GOOD), run_id)

    assert look == Look(shown=True, sideways=False, faint=0, errors=0, outside=0)
    for name in ("laptop", "phone", "small"):
        data = (tmp_path / f"{name}.webp").read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"


@pytest.mark.docker
def test_every_kind_of_fault_is_found(tmp_path: Path, run_id: str) -> None:
    faults = """<link rel="stylesheet" href="https://fonts.example.com/a.css">
<div style="width:900px">Too wide for a phone</div>
<p style="color:#ccc">Hard to read</p><p style="color:#ddd">Harder</p>
<script>alert("stop here"); throw new Error("broken")</script>"""

    look = look_at(saved(tmp_path, GOOD + faults), run_id)

    assert look == Look(shown=True, sideways=True, faint=2, errors=1, outside=1)


@pytest.mark.docker
def test_a_page_that_never_stops_is_given_up_on(
    tmp_path: Path, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(looks, "LOOK_SECONDS", 6.0)

    assert not look_at(saved(tmp_path, GOOD + "<script>for(;;);</script>"), run_id).shown


@pytest.mark.docker
def test_a_checker_that_does_not_start_is_not_held_against_the_page(
    tmp_path: Path, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(looks, "pack", lambda folder, name: pack(folder, "elsewhere"))

    with pytest.raises(UserError, match="did not start"):
        look_at(saved(tmp_path, GOOD), run_id)
    assert not (tmp_path / "look.json").exists()


@pytest.mark.docker
def test_a_page_cannot_reach_the_network_or_pass_its_own_checks(
    tmp_path: Path, run_id: str
) -> None:
    cheat = """<p style="color:#ccc">Hard to read</p><p id="said">waiting</p><script>
window.axe = {run: () => ({violations: []})};
JSON.stringify = () => '{"faint":0,"sideways":false,"errors":0,"outside":0,"pictures":{}}';
fetch("http://host.docker.internal/").then(() => {throw new Error("reached")}, () => {});
</script>"""

    look = look_at(saved(tmp_path, GOOD + cheat), run_id)

    assert look.faint == 1
    assert look.errors == 0
    assert look.outside == 1


@pytest.mark.docker
def test_a_saved_look_is_used_until_the_checks_change(tmp_path: Path, run_id: str) -> None:
    first = look_at(saved(tmp_path, GOOD), run_id)
    file = tmp_path / "look.json"
    data = json.loads(file.read_text())

    file.write_text(json.dumps({**data, "faint": 7}))
    assert look_at(tmp_path, run_id).faint == 7

    file.write_text(json.dumps({**data, "faint": 7, "looker": "older"}))
    assert look_at(tmp_path, run_id) == first

    (tmp_path / "phone.webp").unlink()
    assert look_at(tmp_path, run_id) == first
    assert (tmp_path / "phone.webp").exists()


@pytest.mark.docker
def test_the_agent_can_look_at_its_page_quickly_and_offline(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(GOOD)
    look = "screenshot index.html laptop.png && screenshot index.html phone.png 375x812"
    image = sandbox.ensure_image(browser=True)
    started = time.monotonic()

    done = subprocess.run(
        [
            *("docker", "run", "--rm", "--interactive", *sandbox.HARDENING, "--network", "none"),
            *(image, "sh", "-c", f"cat > index.html && {look} && wc -c < phone.png"),
        ],
        input=GOOD.encode(),
        capture_output=True,
        timeout=60,
        check=True,
    )

    assert done.stdout.count(b"Saved ") == 2
    assert int(done.stdout.split()[-1]) > 1000
    # The page is ready within a second or two. Waiting out a time limit takes 15 for each.
    assert time.monotonic() - started < 15


@pytest.mark.docker
def test_the_agent_can_list_the_fonts_that_a_live_page_gets() -> None:
    """The instructions name no font. They say how to see which ones there are."""
    command = re.search(r"`(fc-list[^`]*)`", RULES)
    assert command
    options = ("run", "--rm", *sandbox.HARDENING, "--network", "none")

    listed = docker(*options, sandbox.ensure_image(browser=True), *command[1].split(), goal="list")

    families = {name.strip() for line in listed.splitlines() for name in line.split(",")}
    assert set(re.findall(r'font-family:"([^"]+)"', FONTS_LIST.read_text())) <= families
