"""The addresses of the app. Each one shows a page or asks the session to do something."""

from __future__ import annotations

import json
import secrets
import threading
import traceback
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs

from openskillsbench.app.form import FormError, Values, first
from openskillsbench.app.form_page import form_page
from openskillsbench.app.layout import Frame, alert, document, text
from openskillsbench.app.library import PastRun
from openskillsbench.app.ready_page import ready_page
from openskillsbench.app.run_pages import now_page, runs_page, state_of
from openskillsbench.app.session import Session
from openskillsbench.local_server import HOST, LocalHandler, LocalServer
from openskillsbench.model import UserError

MAX_FORM_BYTES = 100_000
ASKS_ITSELF = {"connect-src": "'self'"}


@contextmanager
def open_app(root: Path, home: Path, show: Callable[[str], bool]) -> Iterator[str]:
    """Serve the app until this ends, and give its address. `show` opens a page in a browser."""
    session = Session(root, home, show)
    parts = {"session": session, "token": secrets.token_urlsafe(16)}
    with LocalServer((HOST, 0), type("Handler", (_Handler,), parts)) as server:
        address = f"http://{HOST}:{server.server_address[1]}/{parts['token']}/"
        session.back = f"{address}runs"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield address
        finally:
            session.close()
            server.shutdown()


class _Handler(LocalHandler):
    session: Session

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        if not self.is_for_us():
            return self.not_found()
        match path.split("/"):
            case ["", token, *rest] if self.is_ours(token):
                self._careful(lambda: self._show(rest, parse_qs(query)))
            case _:
                self.not_found()

    def do_POST(self) -> None:
        if not self.is_from_us():
            return self.not_found()
        match self.path.split("/"):
            case ["", token, *rest] if self.is_ours(token):
                form = self.read_form(MAX_FORM_BYTES)
                if form is None:
                    return self.not_found()
                self._careful(lambda: self._do(rest, form))
            case _:
                self.not_found()

    def _careful(self, answer: Callable[[], None]) -> None:
        """Say what is wrong on a page, instead of closing the connection."""
        try:
            answer()
        except UserError as error:
            self._problem(409, str(error))
        except ConnectionError:
            raise
        except Exception:
            traceback.print_exc()
            self._problem(500, "This is a fault in openskillsbench. The terminal shows more.")

    def _show(self, rest: list[str], query: Values) -> None:
        session = self.session
        match rest:
            case [""]:
                self._form(first(query, "from"))
            case ["check"] if ready := session.ready:
                self._page(ready_page, ready.plan, ready.id, is_busy=session.is_busy)
            case ["now"] if session.current:
                self._page(now_page, session.current)
            case ["now", "state"] if current := session.current:
                state = {"phase": current.phase, **state_of(current)}
                self.send(200, "application/json", json.dumps(state).encode())
            case ["check" | "now"]:
                self.go_to(self._home)
            case ["runs"]:
                self._runs()
            case ["runs", run_id, "rank"] if past := session.find(run_id):
                self.go_to(session.rank(past))
            case _:
                self.not_found()

    def _do(self, rest: list[str], form: Values) -> None:
        session = self.session
        match rest:
            case ["check"]:
                self._check(form)
            case ["start"]:
                session.start(first(form, "plan"))
                self.go_to(f"{self._home}now")
            case ["stop"]:
                session.stop()
                self.go_to(f"{self._home}now")
            case ["go-on"]:
                self._go_on(form)
            case ["runs", run_id, "open"] if past := session.find(run_id):
                self._open(past)
            case _:
                self.not_found()

    @property
    def _home(self) -> str:
        return f"/{self.token}/"

    def _check(self, form: Values) -> None:
        try:
            self.session.check(form)
        except FormError as error:
            return self._form("", error.errors)
        self.go_to(f"{self._home}check")

    def _go_on(self, form: Values) -> None:
        try:
            self.session.go_on(form)
        except FormError as error:
            return self._page(now_page, self.session.current, error.errors, status=422)
        self.go_to(f"{self._home}now")

    def _form(self, run_id: str, errors: Mapping[str, str] | None = None) -> None:
        session = self.session
        past = session.past()
        offer = session.offer(past)
        values = session.values_for(offer, past, run_id)
        status = 422 if errors else 200
        self._page(form_page, offer, values, session.key_source, errors, status=status)

    def _runs(self, note: str = "") -> None:
        session = self.session

        def standing(past: PastRun) -> str:
            if session.is_running(past):
                return "running"
            return "writing" if session.is_writing(past) else ""

        self._page(runs_page, session.past(), str(session.root.resolve()), standing, note)

    def _open(self, past: PastRun) -> None:
        page, is_shown = self.session.open_results(past)
        heading = "The results are open in your browser" if is_shown else "No browser opened"
        self._runs(alert(heading, f"They are the file {page.resolve()}"))

    def _problem(self, status: int, said: str) -> None:
        body = f"""<div class="in list"><h1>That did not work</h1>
<p class="lead" role="alert">{text(said)}</p></div>"""
        self._page(document, "That did not work", body, status=status)

    def _page(
        self, make: Callable[..., str], *given: object, status: int = 200, **more: object
    ) -> None:
        nonce = secrets.token_urlsafe(16)
        frame = Frame(self._home, nonce, is_running=self.session.is_busy, look=self.look)
        self.send_page(make(frame, *given, **more), nonce, ASKS_ITSELF, status)
