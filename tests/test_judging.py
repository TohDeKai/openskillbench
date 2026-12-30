import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import pytest
from design_files import FINE, PICTURE, finish, small_set

from openskillsbench import runs
from openskillsbench.designs import judging, live
from openskillsbench.designs.choices import load_choices, make_rounds
from openskillsbench.model import Look


class Browser:
    def __init__(self, address: str) -> None:
        parts = urlsplit(address)
        assert parts.hostname == "127.0.0.1"
        self.port = int(parts.port or 0)
        self.start = parts.path

    def ask(
        self, path: str, method: str = "GET", body: str = "", **headers: str
    ) -> tuple[int, dict[str, str], bytes]:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=10)
        sent = {"Host": f"127.0.0.1:{self.port}", "Origin": f"http://127.0.0.1:{self.port}"}
        connection.request(method, path, body, {**sent, **headers})
        reply = connection.getresponse()
        return reply.status, dict(reply.getheaders()), reply.read()

    def live(self, path: str) -> tuple[int, dict[str, str], bytes]:
        return self.ask(path, Host=f"localhost:{self.port}")

    def choose(self, number: int, *places: int) -> str:
        form = urlencode({f"place-{at}": place for at, place in enumerate(places)})
        status, headers, _ = self.ask(f"{self.start}{number}", "POST", form)
        assert status == 303
        return headers["Location"].removeprefix(self.start)


@pytest.fixture(autouse=True)
def fonts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(live, "copy_fonts", lambda to: (to / "Karla-Bold.otf").write_bytes(b"font"))


@contextmanager
def judged(run: runs.Run, size: int = 2) -> Iterator[Browser]:
    addresses: list[str] = []
    ready = threading.Event()

    def show(address: str) -> None:
        addresses.append(address)
        ready.set()

    thread = threading.Thread(target=judging.serve, args=(run, small_set(size), show), daemon=True)
    thread.start()
    assert ready.wait(10)
    browser = Browser(addresses[0])
    yield browser
    if load_choices(run).is_revealed:
        thread.join(10)
        assert not thread.is_alive()


def test_choosing_saves_the_place_of_each_setup_and_ends_with_the_reveal(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set())
    rounds = make_rounds(run, small_set())

    with judged(run) as browser:
        assert browser.ask(browser.start)[1]["Location"] == f"{browser.start}1"
        assert browser.ask(f"{browser.start}end")[0] == 404
        assert browser.choose(1, 2, 1, 3) == "2"
        assert not load_choices(run).is_revealed
        assert browser.choose(2, 1, 1, 2) == "end"
        assert browser.choose(1, 3, 1, 2) == "end"
        assert b"Show who made what" in browser.ask(f"{browser.start}end")[2]
        assert browser.ask(f"{browser.start}end", "POST")[0] == 200

    saved = load_choices(run)
    assert saved.is_revealed
    first, second = ([entry.setup for entry in it.entries] for it in rounds)
    assert saved.rounds[rounds[0].id] == {first[0]: 3, first[1]: 1, first[2]: 2}
    assert saved.rounds[rounds[1].id] == {second[0]: 1, second[1]: 1, second[2]: 2}


def test_the_browser_may_say_where_a_choice_comes_from_but_not_to_a_live_page(
    tmp_path: Path,
) -> None:
    with judged(finish(tmp_path, small_set())) as browser:
        _, headers, body = browser.ask(f"{browser.start}1")
        address = re.findall(r'data-url="([^"]+)"', body.decode())[0]
        live = browser.live(urlsplit(address).path)[1]

    # With "no-referrer", a browser sends "Origin: null" with the form, and that is refused.
    assert headers["Referrer-Policy"] == "same-origin"
    assert live["Referrer-Policy"] == "no-referrer"


def test_what_is_chosen_is_kept_when_the_window_is_closed(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set())
    with judged(run) as browser:
        browser.choose(1, 2, 1, 3)

    with judged(run) as browser:
        assert browser.ask(browser.start)[1]["Location"] == f"{browser.start}2"
        page = browser.ask(f"{browser.start}1")[2].decode()

    assert re.findall(r'name="(place-\d)" value="(\d)" required checked', page) == [
        ("place-0", "2"),
        ("place-1", "1"),
        ("place-2", "3"),
    ]


def test_nothing_the_browser_gets_says_who_made_a_page(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set())

    with judged(run) as browser:
        _, headers, body = browser.ask(f"{browser.start}1")
        picture = browser.ask(f"{browser.start}1/0/laptop")

    page = body.decode().replace("openskillsbench", "")
    assert picture[0] == 200 and picture[2] == PICTURE
    for hint in ("careful", "quick", "no skill", "skill", "-none-", "-a-", "$", run.id):
        assert hint not in page.lower()
        assert hint not in str(headers).lower()
        assert hint not in str(picture[1]).lower()
    assert "thing &lt;" in page
    assert page.count("Try it live") == 3


def test_the_choices_open_in_the_colours_that_were_chosen_in_the_app(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set())

    with judged(run) as browser:
        address = f"{browser.start}1"
        dark = browser.ask(address, Cookie="openskillsbench-look=dark")[2].decode()
        other = browser.ask(address, Cookie='openskillsbench-look="onload')[2].decode()

    assert '<html lang="en" data-look="dark">' in dark
    assert '<html lang="en">' in other


def test_a_live_page_is_kept_apart_from_the_choices(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set())

    with judged(run) as browser:
        page = browser.ask(f"{browser.start}1")[2].decode()
        address = re.findall(r'data-url="([^"]+)"', page)[0]
        assert address.startswith(f"http://localhost:{browser.port}/live/")
        path = urlsplit(address).path
        status, headers, body = browser.live(path)

        assert status == 200
        assert body.startswith(b'<!DOCTYPE html><link rel="stylesheet" href="/fonts/fonts.css">')
        rules = headers["Content-Security-Policy"]
        assert "default-src 'none'" in rules and "form-action 'none'" in rules
        assert "connect-src" not in rules and "allow-top-navigation" not in rules
        assert browser.start.strip("/") not in body.decode() + address
        # Each address serves only its own half.
        assert browser.ask(path)[0] == 404
        assert browser.live(f"{browser.start}1")[0] == 404
        assert browser.live("/fonts/Karla-Bold.otf")[2] == b"font"
        assert browser.live("/fonts/../run.json")[0] == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"Origin": "null"},
        {"Origin": "http://localhost:1"},
        {"Host": "evil.example"},
        {"path": "/wrong-token/1"},
    ],
)
def test_only_the_page_itself_can_choose(tmp_path: Path, changes: dict[str, str]) -> None:
    run = finish(tmp_path, small_set())
    form = "place-0=1&place-1=2&place-2=3"

    with judged(run) as browser:
        path = changes.pop("path", f"{browser.start}1")
        assert browser.ask(path, "POST", form, **changes)[0] == 404

    assert not load_choices(run).rounds


@pytest.mark.parametrize("form", ["", "place-0=1", "place-0=x&place-1=1&place-2=1", "place-0=9"])
def test_a_choice_that_is_not_whole_is_asked_again(tmp_path: Path, form: str) -> None:
    run = finish(tmp_path, small_set())

    with judged(run) as browser:
        status, headers, _ = browser.ask(f"{browser.start}1", "POST", form)

    assert status == 303 and headers["Location"].endswith("/1")
    assert not load_choices(run).rounds


def test_a_page_that_cannot_be_shown_has_nothing_to_choose(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set(), look_of=lambda it: Look(False) if it.setup == "a" else FINE)

    with judged(run) as browser:
        page = browser.ask(f"{browser.start}1")[2].decode()

    assert page.count("comes last by itself") == 1
    assert page.count('type="radio" name="place-') == 4


def test_without_two_pages_to_compare_there_is_nothing_to_ask(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set(), look_of=lambda it: Look(False))

    judging.serve(run, small_set(), lambda address: pytest.fail("it asked"))

    assert load_choices(run).is_revealed
