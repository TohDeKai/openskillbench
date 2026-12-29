import json
import re
import subprocess
from pathlib import Path

import pytest
from design_files import FINE, finish, small_set
from test_design_page import reveal
from test_runs import KEY

from openskillsbench import sandbox
from openskillsbench.designs import live
from openskillsbench.docker import pack
from openskillsbench.model import Look, UserError
from openskillsbench.report import write_results

LINK = r'<a class="live" href="([^"]+)"'
RESTLESS = """<!DOCTYPE html><html lang="en"><title>Restless</title>
<style>p{font-family:"EB Garamond"}</style><p id="said"></p><a href="#part">Part</a>
<form action="http://127.0.0.1:8099/form" method="post"></form><h2 id="part">Part</h2><script>
const out = "http://127.0.0.1:8099/", said = {};
const attempt = (work) => { try { work(); return "done"; } catch { return "refused"; } };
addEventListener("load", async () => {
  said.saves = attempt(() => { localStorage.setItem("a", "1"); localStorage.getItem("a").at(0); });
  document.querySelector("a").click();
  said.jumps = location.hash;
  said.fonts = (await document.fonts.load('16px "EB Garamond"').catch(() => [])).length;
  said.parent = parent === window ? "none" : attempt(() => { parent.document.title = "taken"; });
  document.getElementById("said").textContent = JSON.stringify(said);
  attempt(() => fetch(`${out}fetch`).catch(() => {}));
  attempt(() => { new Image().src = `${out}image`; });
  attempt(() => navigator.sendBeacon(`${out}beacon`));
  attempt(() => window.open(`${out}window`));
  attempt(() => { if (parent !== window) top.location = `${out}top`; });
  setTimeout(() => attempt(() => document.forms[0].submit()), 1500);
  setTimeout(() => attempt(() => { location = `${out}self`; }), 2000);
});
</script></html>"""


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Stands in for the sandbox, and notes each time the fonts are fetched from it."""
    seen: list[Path] = []

    def copy(to: Path) -> None:
        seen.append(to)
        (to / "fonts.css").write_text("/* fonts */")

    monkeypatch.setattr(live, "copy_fonts", copy)
    return seen


def test_after_the_reveal_every_design_has_a_link_to_the_live_page(
    tmp_path: Path, fetched: list[Path]
) -> None:
    task = small_set()
    run = finish(tmp_path, task)

    page = reveal(run, task, {"none": 3, "a": 1, "b": 2})

    links = re.findall(LINK, page)
    # Each design is shown twice: with its picture, and in the list of every page.
    assert len(links) == 12 and len(set(links)) == 6
    for link in links:
        frame = (run.folder / link).read_text()
        [source] = re.findall(r'<iframe[^>]* src="([^"]+)"', frame)
        shown = (run.folder / link).with_name(source).read_text()
        assert f"<title>{Path(link).stem}</title>" in shown
        assert 'href="../results.html"' in frame
    assert "made with careful" in page and "made with careful" in "".join(
        (run.folder / link).read_text() for link in links
    )
    assert (run.folder / "live/fonts/fonts.css").exists()


def test_before_the_reveal_there_is_no_link_and_no_live_page(
    tmp_path: Path, fetched: list[Path]
) -> None:
    run = finish(tmp_path, small_set())

    page = write_results(run, small_set(), KEY).read_text()

    assert "Open the live page" not in page and "live/" not in page
    assert not (run.folder / "live").exists()
    assert not fetched


def test_a_design_that_cannot_be_shown_has_no_link(tmp_path: Path, fetched: list[Path]) -> None:
    task = small_set()
    run = finish(tmp_path, task, look_of=lambda it: Look(False) if it.setup == "a" else FINE)

    page = reveal(run, task, {"none": 1, "a": 2, "b": 1})

    assert len(set(re.findall(LINK, page))) == 4
    assert not list((run.folder / "live").glob("*-a-*"))


def test_the_fonts_are_fetched_once_for_a_run(tmp_path: Path, fetched: list[Path]) -> None:
    task = small_set()
    run = finish(tmp_path, task)

    first = reveal(run, task, {"none": 1, "a": 1, "b": 1})
    again = write_results(run, task, KEY).read_text()

    assert first == again
    assert len(fetched) == 1


def test_without_docker_the_pages_open_and_the_fonts_come_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_docker(to: Path) -> None:
        raise UserError("Docker could not find the image")

    task = small_set()
    run = finish(tmp_path, task)
    monkeypatch.setattr(live, "copy_fonts", no_docker)

    without = reveal(run, task, {"none": 1, "a": 1, "b": 1})

    assert len(set(re.findall(LINK, without))) == 6
    assert "fonts of this computer" in without
    assert f"uv run openskillsbench report {run.folder}" in without
    assert not (run.folder / "live/fonts").exists()

    monkeypatch.setattr(live, "copy_fonts", lambda to: (to / "fonts.css").touch())
    assert "fonts of this computer" not in write_results(run, task, KEY).read_text()
    assert (run.folder / "live/fonts/fonts.css").exists()


@pytest.mark.parametrize("command", ["false", "true", "no-such-program"])
def test_fonts_that_do_not_arrive_are_a_plain_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    def broken(*arguments: str) -> subprocess.Popen[bytes]:
        return subprocess.Popen([command], stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    monkeypatch.setattr(live, "ensure_image", lambda browser: "image")
    monkeypatch.setattr(live, "attach", broken)

    with pytest.raises(UserError, match="fonts"):
        live.copy_fonts(tmp_path)


def test_the_title_of_a_brief_cannot_become_part_of_the_frame() -> None:
    hostile = live.frame("name", '"><script>alert(1)</script>', "<b>careful</b>")

    assert "<script" not in hostile and "<b>" not in hostile
    assert "allow-top-navigation" not in hostile and "allow-popups" not in hostile


@pytest.mark.docker
def test_a_live_page_works_but_cannot_get_out(tmp_path: Path) -> None:
    task = small_set(1)
    run = finish(tmp_path, task)
    for page in run.folder.glob("reviews/*/attempt-1/index.txt"):
        page.write_text(RESTLESS)
    link = re.findall(LINK, reveal(run, task, {"none": 1, "a": 1, "b": 1}))[0]
    (run.folder / "live/open.html").write_text(RESTLESS)
    (run.folder / "live/probe.mjs").write_text(
        (Path(__file__).parent / "live_probe.mjs").read_text()
    )

    files = f'"$PWD/{link}" "$PWD/live/open.html"'
    command = f"cd $(mktemp -d) && tar -xf - && node live/probe.mjs {files}"
    options = ("run", "--rm", "--interactive", *sandbox.HARDENING, "--network", "none")
    done = subprocess.run(
        ("docker", *options, sandbox.ensure_image(browser=True), "sh", "-c", command),
        input=pack(run.folder / "live", "live"),
        capture_output=True,
        timeout=60,
        check=False,
    )

    assert done.returncode == 0, done.stderr.decode()
    kept_in, free = json.loads(done.stdout)
    # The page works: it saves things, jumps to its own parts and has its fonts.
    assert kept_in["said"] == {"saves": "done", "jumps": "#part", "fonts": 1, "parent": "refused"}
    assert "made with" in kept_in["title"]
    assert kept_in["reached"] == [] and kept_in["opened"] == 0
    # Without the frame and its rules, the same page does get out.
    assert {"fetch", "image", "form"} <= set(free["reached"]) or "self" in free["reached"]
