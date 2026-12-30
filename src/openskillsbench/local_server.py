"""A small web server that only this computer can reach, and only a page that it made itself.

Other web pages in the same browser can send requests to this computer too. So every address holds
a secret, and a form is accepted only when the browser says that it comes from here.
"""

from __future__ import annotations

import re
import secrets
import sys
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs

from openskillsbench.look import LOOK_COOKIE

HOST = "127.0.0.1"
CHOSEN_LOOK = re.compile(rf"(?:^|; ){LOOK_COOKIE}=(light|dark)(?:;|$)")


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that hangs up early is no problem worth a message. Everything else is."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


class LocalHandler(BaseHTTPRequestHandler):
    token: str
    server: LocalServer

    def log_message(self, format: str, *args: object) -> None:
        """The addresses hold a secret, so they are not printed."""

    @property
    def port(self) -> int:
        return int(self.server.server_address[1])

    def is_for_us(self) -> bool:
        """Another web address that was made to point at this computer names itself here."""
        return self.headers.get("host") == f"{HOST}:{self.port}"

    def is_from_us(self) -> bool:
        return self.is_for_us() and self.headers.get("origin") == f"http://{HOST}:{self.port}"

    def is_ours(self, token: str) -> bool:
        return secrets.compare_digest(token.encode(), self.token.encode())

    @property
    def look(self) -> str:
        """Light or dark, if that was chosen. Every port of this computer gets the same cookies."""
        found = CHOSEN_LOOK.search(self.headers.get("cookie", ""))
        return found[1] if found else ""

    def read_form(self, most_bytes: int) -> dict[str, list[str]] | None:
        length = self.headers.get("content-length", "")
        if not length.isdigit() or int(length) > most_bytes:
            return None
        body = self.rfile.read(int(length)).decode("ascii", "replace")
        return parse_qs(body, keep_blank_values=True)

    def send_page(
        self, page: str, nonce: str, more_rules: Mapping[str, str], status: int = 200
    ) -> None:
        """Send a page whose only script and style are the ones that carry the nonce."""
        rules = {
            "default-src": "'none'",
            "img-src": "'self' data:",
            "font-src": "data:",
            "style-src": f"'nonce-{nonce}'",
            "script-src": f"'nonce-{nonce}'",
            "form-action": "'self'",
            "base-uri": "'none'",
            "frame-ancestors": "'none'",
            **more_rules,
        }
        # A form is accepted only if the browser says that it comes from here, so let it say that.
        more = {
            "Content-Security-Policy": "; ".join(f"{name} {it}" for name, it in rules.items()),
            "Referrer-Policy": "same-origin",
        }
        self.send(status, "text/html; charset=utf-8", page.encode("utf-8", "replace"), more)

    def go_to(self, address: str) -> None:
        self.send(303, "text/plain", b"", {"Location": address})

    def not_found(self) -> None:
        self.send(404, "text/plain", b"Not found.")

    def send(
        self, status: int, kind: str, body: bytes, more: Mapping[str, str] | None = None
    ) -> None:
        self.send_response(status)
        fixed = {
            "Content-Type": kind,
            "Content-Length": str(len(body)),
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        }
        for name, value in {**fixed, **(more or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)
