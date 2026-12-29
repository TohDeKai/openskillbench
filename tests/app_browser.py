"""A small browser for the app's tests, and a sandbox that starts no container."""

import html
import json
import re
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import pytest

from openskillsbench import sandbox
from openskillsbench.app.server import open_app
from openskillsbench.model import Attempt, Call, Outcome, ReviewRequest, Stopped, Usage, UserError

Form = Mapping[str, str | list[str]]
WAIT_SECONDS = 20.0


@dataclass
class Page:
    status: int
    headers: dict[str, str]
    text: str

    @property
    def words(self) -> str:
        """What a person reads, without the tags."""
        body = re.sub(r"<(style|script)\b.*?</\1>", " ", self.text, flags=re.DOTALL)
        return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())

    def value(self, name: str) -> str:
        found = re.search(rf'<input[^>]*\bname="{name}"[^>]*\bvalue="([^"]*)"', self.text)
        assert found, f"no field {name}"
        return html.unescape(found[1])


class Browser:
    """Follows links to other pages of the app the way a browser does."""

    def __init__(self, address: str) -> None:
        parts = urlsplit(address)
        self.host = f"{parts.hostname}:{parts.port}"
        self.start = parts.path

    def ask(self, method: str, path: str, form: Form | None = None, **headers: str) -> Page:
        connection = HTTPConnection("127.0.0.1", int(self.host.partition(":")[2]), timeout=30)
        sent = {"Host": self.host, "Origin": f"http://{self.host}", **headers}
        body = urlencode(form or {}, doseq=True)
        connection.request(method, path, body if method == "POST" else None, sent)
        reply = connection.getresponse()
        return Page(reply.status, dict(reply.getheaders()), reply.read().decode())

    def get(self, name: str = "") -> Page:
        return self._follow(self.ask("GET", f"{self.start}{name}"))

    def post(self, name: str, /, **form: str | list[str]) -> Page:
        return self._follow(self.ask("POST", f"{self.start}{name}", form))

    def _follow(self, page: Page) -> Page:
        while page.status == 303 and page.headers["Location"].startswith("/"):
            page = self.ask("GET", page.headers["Location"])
        return page

    def state(self) -> dict[str, str]:
        loaded = json.loads(self.get("now/state").text)
        assert isinstance(loaded, dict)
        return loaded

    def wait_for(self, phase: str, seconds: float = WAIT_SECONDS) -> Page:
        wait_until(lambda: self.state()["phase"] == phase, phase, seconds)
        return self.get("now")


def wait_until(is_so: Callable[[], object], what: str, seconds: float = WAIT_SECONDS) -> None:
    deadline = time.monotonic() + seconds
    while not is_so():
        assert time.monotonic() < deadline, f"it never got to: {what}"
        time.sleep(0.02)


@dataclass
class FakeSandbox:
    """Finds no bugs, at a made-up cost. It can wait in the middle of a try, or fail."""

    cost: float = 0.1
    answer: str = "[]"
    fails_with: Exception | None = None
    docker_problem: str = ""
    requests: list[ReviewRequest] = field(default_factory=list)
    go: threading.Event = field(default_factory=threading.Event)
    started: threading.Event = field(default_factory=threading.Event)
    cleaned: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.go.set()

    def check_docker(self) -> None:
        if self.docker_problem:
            raise UserError(self.docker_problem)

    def run_review(
        self,
        request: ReviewRequest,
        on_call: Callable[[Call], None],
        stop: threading.Event | None = None,
    ) -> Attempt:
        self.requests.append(request)
        on_call(Call("flash", 200, Usage(1, 2, 3, 4), self.cost))
        self.started.set()
        while not self.go.wait(0.02):
            if stop and stop.is_set():
                raise Stopped
        if self.fails_with:
            raise self.fails_with
        return Attempt(Outcome.FINISHED, 60.0, b"{}\n", self.answer)


@pytest.fixture
def box(monkeypatch: pytest.MonkeyPatch) -> FakeSandbox:
    fake = FakeSandbox()
    monkeypatch.setattr(sandbox, "check_docker", fake.check_docker)
    monkeypatch.setattr(sandbox, "ensure_image", lambda browser=False: "sha256:1")
    monkeypatch.setattr(sandbox, "run_review", fake.run_review)
    monkeypatch.setattr(sandbox, "remove_leftovers", fake.cleaned.append)
    return fake


@contextmanager
def opened(root: Path, home: Path, shown: list[str] | None = None) -> Iterator[Browser]:
    pages: list[str] = [] if shown is None else shown

    def show(address: str) -> bool:
        pages.append(address)
        return True

    with open_app(root, home, show) as address:
        yield Browser(address)
