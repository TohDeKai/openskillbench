"""This file is copied into a container, so it imports only the Python 3.11 standard library.

DeepSeek documents that it may raise `max_tokens` for Claude Code requests, so one call can cost
more than was set aside for it.
"""

from __future__ import annotations

import json
import os
import re
import socketserver
import sys
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException, HTTPResponse, HTTPSConnection
from http.server import BaseHTTPRequestHandler
from typing import Any
from urllib.parse import urlsplit

MESSAGES = "/v1/messages"
COUNT_TOKENS = "/v1/messages/count_tokens"
QUERY = re.compile(r"[\w.=&%-]*")

MAX_BODY_BYTES = 32 * 1024 * 1024
MAX_ERROR_TEXT = 300
MAX_NAME = 200
CHUNK = 64 * 1024
PROVIDER_TIMEOUT_SECONDS = 600
BYTES_PER_TOKEN = 2
# Providers charge a picture by its size on screen, far below what its bytes would come to as text.
TOKENS_PER_PICTURE = 5_000
NO_REPLY = 502
CUT_OFF = 499
BROKEN = (OSError, ValueError, HTTPException)

# An unknown field is refused, because some send the call to another model, price or server:
# fallbacks, speed, service_tier, container, mcp_servers, thread.
ALLOWED_FIELDS = frozenset(
    "cache_control context_management max_tokens messages metadata model output_config "
    "stop_sequences stream system temperature thinking tool_choice tools top_k top_p".split()
)

USAGE_FIELDS = {
    "input_tokens": "input",
    "cache_creation_input_tokens": "cache_write",
    "cache_read_input_tokens": "cache_read",
    "output_tokens": "output",
}

Counts = Mapping[str, int]
NOT_CHARGED: Counts = {}
CHARGE_UNKNOWN = None


class Refusal(Exception):
    """The request asks for something the proxy never forwards."""


@dataclass(frozen=True)
class Config:
    address: str
    model: str
    key: str = field(repr=False)
    key_header: str
    prices: Mapping[str, float]
    budget_usd: float
    listen: str
    port: int
    skill_marker: str
    # The model's template takes a system message only as the first one.
    system_only_first: bool

    def has_skill(self, body: bytes) -> bool:
        in_json = json.dumps(self.skill_marker)[1:-1].encode()
        return bool(in_json) and in_json in body

    def cost(self, usage: Counts) -> float:
        return sum(count * self.prices[kind] for kind, count in usage.items()) / 1_000_000

    def worst_case(self, body_bytes: int, max_tokens: int, pictures: Sequence[int] = ()) -> float:
        dearest = max(self.prices[kind] for kind in ("input", "cache_write", "cache_read"))
        as_text = (body_bytes - sum(pictures)) / BYTES_PER_TOKEN
        tokens_in = as_text + len(pictures) * TOKENS_PER_PICTURE
        return (tokens_in * dearest + max_tokens * self.prices["output"]) / 1_000_000


def check_request(body: bytes, *, is_message: bool) -> dict[str, Any]:
    try:
        request = json.loads(body)
    except (ValueError, RecursionError):
        raise Refusal("the request is not valid JSON") from None
    if not isinstance(request, dict):
        raise Refusal("the request is not a JSON object")
    if unknown := sorted(set(request) - ALLOWED_FIELDS):
        raise Refusal(f"the field {unknown[0][:60]!r} is not allowed")
    tools = request.get("tools") or []
    if not isinstance(tools, list):
        raise Refusal("tools is not a list")
    for tool in tools:
        _refuse_provider_tool(tool)
    _refuse_reaching_out([request.get("system"), request.get("messages")])
    max_tokens = request.get("max_tokens")
    if is_message and (type(max_tokens) is not int or max_tokens < 1):
        raise Refusal("max_tokens must be a whole number above zero")
    return request


# In the words of Anthropic's API, because Claude Code goes by them. After a shorter text it tried
# other things first, and from then on sent every tool in full: 80 KB for each call, not 52.
LATE_SYSTEM = (
    'Unexpected role "system". The Messages API accepts a top-level `system` parameter, not '
    '"system" as an input message role.'
)


def refuse_late_system_messages(messages: object) -> None:
    """Claude Code answers this by sending the text in the user's messages, from then on.

    A model server on this computer would fail with a 500 instead, which only makes it try again.
    See "Automatic retry" on https://code.claude.com/docs/en/llm-gateway-protocol.
    """
    for number, message in enumerate(messages if isinstance(messages, list) else ()):
        if isinstance(message, dict) and message.get("role") == "system":
            raise Refusal(f"messages.{number}: {LATE_SYSTEM}")


def _refuse_provider_tool(tool: object) -> None:
    kind = tool.get("type", "custom") if isinstance(tool, dict) else None
    if kind != "custom":
        raise Refusal("tools that run at the provider are not allowed")


def _refuse_reaching_out(content: object) -> None:
    waiting = [content]
    while waiting:
        value = waiting.pop()
        if isinstance(value, list):
            waiting.extend(value)
        elif isinstance(value, dict):
            if value.get("type") == "url":
                raise Refusal("links for the provider to fetch are not allowed")
            if "definition" in value:
                _refuse_provider_tool(value["definition"])
            waiting.extend(inner for key, inner in value.items() if key != "input")


def picture_sizes(content: object) -> list[int]:
    """How many bytes of the request each picture in it takes."""
    sizes, waiting = [], [content]
    while waiting:
        value = waiting.pop()
        if isinstance(value, list):
            waiting.extend(value)
        elif isinstance(value, dict):
            source = value.get("source")
            if value.get("type") == "image" and isinstance(source, dict):
                if source.get("type") == "base64" and isinstance(source.get("data"), str):
                    sizes.append(len(source["data"].encode()))
            else:
                waiting.append(value.get("content"))
    return sizes


@dataclass(frozen=True)
class Opened:
    asked_for: str
    has_skill: bool
    worst_case: float


class Ledger:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._lock = threading.RLock()
        self._spent = 0.0
        self._running: dict[int, Opened] = {}
        self._opened = 0

    def open(self, call: Opened) -> int | None:
        with self._lock:
            set_aside = sum(running.worst_case for running in self._running.values())
            if self._spent + set_aside + call.worst_case > self._config.budget_usd:
                emit({"event": "limit"})
                return None
            self._opened += 1
            self._running[self._opened] = call
            return self._opened

    def settle(self, call: int | None, status: int, usage: Counts | None, error: str = "") -> None:
        with self._lock:
            if call is None or call not in self._running:
                return
            opened = self._running.pop(call)
            cost = opened.worst_case if usage is CHARGE_UNKNOWN else self._config.cost(usage)
            self._spent += cost
            counts = {kind: (usage or {}).get(kind, 0) for kind in USAGE_FIELDS.values()}
            said = {"asked_for": opened.asked_for, "status": status, "error": error}
            paid = {"usage": counts, "cost_usd": cost, "has_skill": opened.has_skill}
            emit({"event": "call", **said, **paid})

    def charge_running_calls_and_stay_locked(self) -> None:
        if self._lock.acquire(timeout=2):
            for call in list(self._running):
                self.settle(call, CUT_OFF, CHARGE_UNKNOWN)


def emit(event: Mapping[str, object]) -> None:
    try:
        sys.stdout.write(json.dumps(event) + "\n")
        sys.stdout.flush()
    except OSError:
        pass


class Meter:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._has_final_count = False
        self._partial = b""
        self.ended = False

    @property
    def usage(self) -> Counts | None:
        return self._counts if self._has_final_count and "input" in self._counts else None

    def feed(self, chunk: bytes) -> None:
        *lines, self._partial = (self._partial + chunk).split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                self._read(parse_object(line[len(b"data:") :]))

    def _read(self, event: Mapping[str, Any]) -> None:
        kind = event.get("type")
        if kind == "message_start":
            message = event.get("message")
            self._counts.update(read_usage(message if isinstance(message, dict) else {}))
        elif kind == "message_delta":
            counts = read_usage(event)
            self._counts.update(counts)
            self._has_final_count = self._has_final_count or "output" in counts
        elif kind == "message_stop":
            self.ended = True


def parse_object(text: bytes) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


def read_usage(holder: Mapping[str, Any]) -> dict[str, int]:
    usage = holder.get("usage")
    if not isinstance(usage, dict):
        return {}
    return {
        name: usage[given]
        for given, name in USAGE_FIELDS.items()
        if type(usage.get(given)) is int and usage[given] >= 0
    }


def error_text(body: bytes) -> str:
    error = parse_object(body).get("error")
    message = error.get("message") if isinstance(error, dict) else error
    text = message if isinstance(message, str) else body.decode("utf-8", "replace")
    return " ".join(text.split())[:MAX_ERROR_TEXT]


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, config: Config) -> None:
        super().__init__((config.listen, config.port), Handler)
        self.config = config
        self.ledger = Ledger(config)

    def handle_error(self, request: object, client_address: object) -> None:
        print(f"A request failed: {sys.exc_info()[0]}", file=sys.stderr, flush=True)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    server: Server

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _not_found(self) -> None:
        self._refuse(404, "not_found_error", "only the Messages API is available here")

    do_GET = do_HEAD = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _not_found

    def do_POST(self) -> None:
        path, _, query = self.path.partition("?")
        if path not in (MESSAGES, COUNT_TOKENS) or not QUERY.fullmatch(query):
            return self._not_found()
        config, ledger, call = self.server.config, self.server.ledger, None
        try:
            body = self._read_body()
            request = check_request(body, is_message=path == MESSAGES)
            if config.system_only_first:
                refuse_late_system_messages(request.get("messages"))
        except Refusal as refusal:
            return self._refuse(400, "invalid_request_error", str(refusal))
        if path == MESSAGES:
            asked_for = str(request.get("model"))[:MAX_NAME]
            pictures = picture_sizes(request.get("messages"))
            worst_case = config.worst_case(len(body), request["max_tokens"], pictures)
            call = ledger.open(Opened(asked_for, config.has_skill(body), worst_case))
            if call is None:
                return self._refuse(403, "permission_error", "the spending limit is reached")
        connection = connect(config.address)
        try:
            payload = json.dumps({**request, "model": config.model}).encode()
            self._forward(connection, payload, call)
        except ConnectionError:
            self.close_connection = True
        finally:
            connection.close()
            ledger.settle(call, CUT_OFF, CHARGE_UNKNOWN)

    def _read_body(self) -> bytes:
        length = self.headers.get("content-length", "")
        if not length.isascii() or not length.isdigit() or int(length) > MAX_BODY_BYTES:
            raise Refusal("the request has no usable content-length")
        return self.rfile.read(int(length))

    def _forward(self, connection: HTTPConnection, payload: bytes, call: int | None) -> None:
        path = urlsplit(self.server.config.address).path.rstrip("/") + self.path
        try:
            connection.connect()
        except OSError as error:
            return self._provider_failed(
                call, NOT_CHARGED, f"The provider cannot be reached: {error}."
            )
        try:
            connection.request("POST", path, payload, self._provider_headers())
            reply = connection.getresponse()
            kind = reply.headers.get("content-type", "application/json")
            is_stream = reply.status == 200 and "event-stream" in kind
            body = b"" if is_stream else reply.read(MAX_BODY_BYTES)
        except BROKEN:
            return self._provider_failed(
                call, CHARGE_UNKNOWN, "The provider did not finish its reply."
            )
        if is_stream:
            self._relay_stream(reply, call)
        else:
            self._relay_whole(reply, body, kind, call)

    def _provider_failed(self, call: int | None, usage: Counts | None, problem: str) -> None:
        self.server.ledger.settle(call, NO_REPLY, usage, problem)
        self._refuse(NO_REPLY, "api_error", problem)

    def _provider_headers(self) -> dict[str, str]:
        config = self.server.config
        passed = ("anthropic-version", "anthropic-beta")
        is_bearer = config.key_header == "bearer"
        key = {"authorization": f"Bearer {config.key}"} if is_bearer else {"x-api-key": config.key}
        return {
            **{"content-type": "application/json", "accept-encoding": "identity"},
            **{name: self.headers[name] for name in passed if self.headers[name]},
            **{"user-agent": "openskillsbench", **key},
        }

    def _relay_stream(self, reply: HTTPResponse, call: int | None) -> None:
        meter, ledger = Meter(), self.server.ledger
        self.send_response(reply.status)
        self.send_header("content-type", "text/event-stream")
        self.send_header("transfer-encoding", "chunked")
        self.end_headers()
        chunk = b"start"
        while chunk:
            try:
                chunk = reply.read1(CHUNK)
            except BROKEN:
                ledger.settle(
                    call, reply.status, CHARGE_UNKNOWN, "The provider did not finish its reply."
                )
                self.close_connection = True
                return
            meter.feed(chunk)
            agent_is_about_to_see_the_end = meter.ended or not chunk
            if agent_is_about_to_see_the_end:
                ledger.settle(call, reply.status, meter.usage)
            self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))

    def _relay_whole(self, reply: HTTPResponse, body: bytes, kind: str, call: int | None) -> None:
        body = body.replace(self.server.config.key.encode(), b"[key removed]")
        usage: Counts | None
        if 200 <= reply.status < 300:
            counts, problem = read_usage(parse_object(body)), ""
            usage = counts if {"input", "output"} <= counts.keys() else CHARGE_UNKNOWN
        else:
            usage, problem = (
                NOT_CHARGED,
                f"The provider answered {reply.status}: {error_text(body)}",
            )
        self.server.ledger.settle(call, reply.status, usage, problem)
        headers = {"content-type": kind}
        if retry_after := reply.headers.get("retry-after"):
            headers["retry-after"] = retry_after
        # Claude Code retries a 401 for minutes, but only the user can fix the key. A 403 ends it.
        self._send(403 if reply.status == 401 else reply.status, body, headers)

    def _refuse(self, status: int, kind: str, message: str) -> None:
        error = {"type": kind, "message": f"openskillsbench: {message}"}
        body = json.dumps({"type": "error", "error": error}).encode()
        self.close_connection = True
        self._send(status, body, {"content-type": "application/json", "connection": "close"})

    def _send(self, status: int, body: bytes, headers: Mapping[str, str]) -> None:
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def connect(address: str) -> HTTPConnection:
    parts = urlsplit(address)
    kind = HTTPSConnection if parts.scheme == "https" else HTTPConnection
    return kind(parts.hostname or "", parts.port, timeout=PROVIDER_TIMEOUT_SECONDS)


def main() -> None:
    server = Server(Config(**json.loads(sys.stdin.buffer.readline())))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    emit({"event": "ready", "port": server.server_address[1]})
    while os.read(0, CHUNK):
        pass
    server.ledger.charge_running_calls_and_stay_locked()
    os._exit(0)


if __name__ == "__main__":
    main()
