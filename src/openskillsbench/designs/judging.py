"""Serves the blind choices on this computer: three pages for one brief, without their makers.

The pages were made by a model, so they are not trusted. They are shown as pictures, or live in a
frame from another address (`localhost` instead of `127.0.0.1`). The browser then keeps them away
from the choices, and their own rules keep them from sending anything anywhere.
"""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from openskillsbench.designs import FONTS_LIST, live
from openskillsbench.designs.choices import (
    Choices,
    Round,
    decided,
    load_choices,
    make_rounds,
    rank,
    save_choices,
)
from openskillsbench.designs.judging_page import SIDES, end_page, goodbye_page, round_page
from openskillsbench.local_server import HOST, LocalHandler, LocalServer
from openskillsbench.model import BriefSet, SetupId
from openskillsbench.runs import Run

LIVE_HOST = "localhost"
MAX_FORM_BYTES = 10_000
FONT_KINDS = {".css": "text/css", ".otf": "font/otf", ".ttf": "font/ttf"}


@dataclass
class Judging:
    """The rounds of one run and what was chosen so far."""

    run: Run
    rounds: tuple[Round, ...]
    choices: Choices
    # Where the app is, if it asked for this. The pages then lead back to it.
    back: str = ""
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        self.asked = tuple(it for it in self.rounds if it.needs_a_choice)
        folders = [entry.folder for it in self.asked for entry in it.shown]
        self.live_ids = {folder: secrets.token_urlsafe(16) for folder in folders}
        self.live = {name: folder / "index.txt" for folder, name in self.live_ids.items()}

    @property
    def is_complete(self) -> bool:
        return all(it.id in self.choices.rounds for it in self.asked)

    def next_open(self) -> int:
        """The first round without a choice, or one past the last round."""
        open_ones = (n for n, it in enumerate(self.asked) if it.id not in self.choices.rounds)
        return next(open_ones, len(self.asked))

    def choose(self, number: int, places: Mapping[int, int]) -> None:
        """Save the place given to each page, by its position on the screen."""
        one = self.asked[number]
        given: dict[SetupId, int] = {}
        for position, entry in enumerate(one.entries):
            if entry.look.shown:
                place = places[position]
                if not 1 <= place <= len(one.entries):
                    raise ValueError("there is no such place")
                given[entry.setup] = place
        with self._lock:
            chosen = {**self.choices.rounds, one.id: rank(one.entries, given)}
            self.choices = replace(self.choices, rounds=chosen)
            save_choices(self.run, self.choices)

    def reveal(self) -> None:
        with self._lock:
            everything = decided(self.rounds, self.choices)
            self.choices = Choices(everything, is_revealed=True)
            save_choices(self.run, self.choices)


def serve(
    run: Run,
    task: BriefSet,
    show: Callable[[str], None],
    *,
    back: str = "",
    stop: threading.Event | None = None,
) -> None:
    """Let the user choose, until they ask who made what, or until `stop` is set."""
    judging = Judging(run, make_rounds(run, task), load_choices(run), back)
    if not judging.asked:
        judging.reveal()
        return
    with TemporaryDirectory(prefix="openskillsbench-") as folder:
        live.copy_fonts(Path(folder))
        parts = {"judging": judging, "token": judging.token, "fonts": Path(folder)}
        with LocalServer((HOST, 0), type("Handler", (_Handler,), parts)) as server:
            if stop:
                threading.Thread(target=_close, args=(server, stop), daemon=True).start()
            show(f"http://{HOST}:{server.server_address[1]}/{judging.token}/")
            server.serve_forever()


def _close(server: LocalServer, stop: threading.Event) -> None:
    stop.wait()
    server.shutdown()


class _Handler(LocalHandler):
    judging: Judging
    fonts: Path

    def do_GET(self) -> None:
        if self.headers.get("host") == f"{LIVE_HOST}:{self.port}":
            return self._live(self.path.partition("?")[0])
        if not self.is_for_us():
            return self.not_found()
        match self.path.split("/"):
            case ["", token, ""] if self.is_ours(token):
                self._go_to(self.judging.next_open())
            case ["", token, "end"] if self.is_ours(token) and self.judging.is_complete:
                self._page(end_page, self.judging)
            case ["", token, number] if self.is_ours(token) and (one := self._round(number)):
                self._page(round_page, self.judging, one - 1, f"http://{LIVE_HOST}:{self.port}")
            case ["", token, number, position, picture] if self.is_ours(token):
                self._picture(number, position, picture)
            case _:
                self.not_found()

    def do_POST(self) -> None:
        if not self.is_from_us():
            return self.not_found()
        match self.path.split("/"):
            case ["", token, "end"] if self.is_ours(token) and self.judging.is_complete:
                self.judging.reveal()
                self._page(goodbye_page, self.judging)
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            case ["", token, number] if self.is_ours(token) and (one := self._round(number)):
                self._choose(one - 1)
            case _:
                self.not_found()

    def _round(self, number: str) -> int | None:
        is_one = number.isascii() and number.isdigit() and 0 < int(number)
        return int(number) if is_one and int(number) <= len(self.judging.asked) else None

    def _choose(self, number: int) -> None:
        form = self.read_form(MAX_FORM_BYTES)
        if form is None:
            return self.not_found()
        try:
            sides = range(len(SIDES))
            places = {n: int(form[f"place-{n}"][0]) for n in sides if f"place-{n}" in form}
            self.judging.choose(number, places)
        except (KeyError, ValueError):
            return self._go_to(number)
        self._go_to(self.judging.next_open())

    def _go_to(self, number: int) -> None:
        name = "end" if number >= len(self.judging.asked) else str(number + 1)
        self.go_to(f"/{self.judging.token}/{name}")

    def _picture(self, number: str, position: str, picture: str) -> None:
        one = self._round(number)
        if not one or position not in ("0", "1", "2") or picture not in ("laptop", "phone"):
            return self.not_found()
        entry = self.judging.asked[one - 1].entries[int(position)]
        if not entry.look.shown:
            return self.not_found()
        self.send(200, "image/webp", (entry.folder / f"{picture}.webp").read_bytes())

    def _page(self, make: Callable[..., str], *given: object) -> None:
        nonce = secrets.token_urlsafe(16)
        live_pages = {"frame-src": f"http://{LIVE_HOST}:{self.port}"}
        self.send_page(make(*given, nonce=nonce, look=self.look), nonce, live_pages)

    def _live(self, path: str) -> None:
        match path.split("/"):
            case ["", "live", name, ""] if name in self.judging.live:
                page = self.judging.live[name].read_text("utf-8", "replace")
                fonts = f'<link rel="stylesheet" href="/fonts/{FONTS_LIST.name}">'
                body = live.put_first(page, fonts).encode("utf-8", "replace")
                self.send(200, "text/html; charset=utf-8", body, self._live_rules())
            case ["", "fonts", name] if name == FONTS_LIST.name or f'"{name}"' in _fonts_list():
                kind = FONT_KINDS[Path(name).suffix]
                self.send(200, kind, (self.fonts / name).read_bytes())
            case _:
                self.not_found()

    def _live_rules(self) -> dict[str, str]:
        here = f"http://{LIVE_HOST}:{self.port}/fonts/"
        rules = (
            f"sandbox {live.SANDBOX}; {live.rules(here)}; frame-ancestors http://{HOST}:{self.port}"
        )
        return {"Content-Security-Policy": rules}


def _fonts_list() -> str:
    return FONTS_LIST.read_text("utf-8")
