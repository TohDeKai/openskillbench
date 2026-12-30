import json
import select
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).parent.parent / "src" / "openskillsbench" / "proxy.py"
KEY = "sk-the-real-key-0123456789"
SKILL_MARKER = "Base directory for this skill: /skills/careful\n"
PRICES = {"input": 1.0, "cache_write": 2.0, "cache_read": 0.1, "output": 10.0}
MESSAGE: dict[str, Any] = {
    "model": "claude-opus",
    "max_tokens": 1000,
    "messages": [{"role": "user", "content": "hello"}],
}
START = {"message": {"usage": {"input_tokens": 100, "output_tokens": 1}}}


def sse(kind: str, **data: object) -> bytes:
    return f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n".encode()


WHOLE_STREAM = (
    sse("message_start", **START)
    + sse("message_delta", usage={"output_tokens": 7})
    + sse("message_delta", usage={"output_tokens": 20, "cache_read_input_tokens": 1000})
    + sse("message_stop")
)
STREAM_COST = (100 * 1.0 + 1000 * 0.1 + 20 * 10.0) / 1_000_000


@dataclass
class Reply:
    status: int = 200
    body: bytes = WHOLE_STREAM
    headers: dict[str, str] = field(default_factory=lambda: {"content-type": "text/event-stream"})
    then: Callable[[], object] = lambda: None
    rest: bytes = b""


JSON = {"content-type": "application/json"}


class Provider:
    def __init__(self) -> None:
        self.reply = Reply()
        self.seen: list[tuple[str, dict[str, str], dict[str, Any]]] = []
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                headers = {name.lower(): value for name, value in self.headers.items()}
                provider.seen.append((self.path, headers, body))
                reply = provider.reply
                self.send_response(reply.status)
                for name, value in reply.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(reply.body)
                reply.then()
                with suppress(ConnectionError):
                    self.wfile.write(reply.rest)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}/anthropic"


class Proxy:
    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self.process = process
        self.port = self.event()["port"]

    def event(self) -> dict[str, Any]:
        assert self.process.stdout
        ready, _, _ = select.select([self.process.stdout], [], [], 10)
        assert ready, "the proxy sent no event"
        event = json.loads(self.process.stdout.readline())
        assert isinstance(event, dict)
        return event

    def call(self) -> dict[str, Any]:
        event = self.event()
        assert event["event"] == "call"
        return event

    def send(
        self,
        body: object = MESSAGE,
        path: str = "/v1/messages",
        method: str = "POST",
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=20)
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        connection.request(method, path, data, headers or {})
        reply = connection.getresponse()
        sent = {name.lower(): value for name, value in reply.getheaders()}
        return reply.status, sent, reply.read()

    def stop(self) -> list[dict[str, Any]]:
        out, _ = self.process.communicate(timeout=5)
        return [json.loads(line) for line in out.splitlines()]


@contextmanager
def serving() -> Iterator[Provider]:
    provider = Provider()
    with provider.server:
        threading.Thread(target=provider.server.serve_forever, args=(0.01,), daemon=True).start()
        yield provider
        provider.server.shutdown()


@contextmanager
def running(provider: Provider, **changes: object) -> Iterator[Proxy]:
    config = {
        "address": provider.address,
        "model": "deepseek-flash",
        "key": KEY,
        "key_header": "x-api-key",
        "prices": PRICES,
        "budget_usd": 1.0,
        "listen": "127.0.0.1",
        "port": 0,
        "skill_marker": SKILL_MARKER,
        "system_only_first": False,
        **changes,
    }
    pipe = subprocess.PIPE
    command = (sys.executable, "-I", str(SCRIPT))
    with subprocess.Popen(command, stdin=pipe, stdout=pipe, stderr=pipe, bufsize=0) as process:
        assert process.stdin
        process.stdin.write(json.dumps(config).encode() + b"\n")
        process.stdin.flush()
        try:
            yield Proxy(process)
        finally:
            process.kill()
