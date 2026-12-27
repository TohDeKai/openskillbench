from __future__ import annotations

import hashlib
import json
import random
import re
import secrets
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from openskillsbench.model import Model, Place, Planted, Prices, Task, Usage

SKILL_LIST = "skills are available for use with the Skill tool"
SKILL_LINE = re.compile(r"^- ([a-z0-9-]+)(?::|$)", re.MULTILINE)
FIRST_BUILT_IN_SKILL = "dataviz"

FIND_RATE_WITHOUT_SKILL = 0.45
LOWEST_SKILL_RATE = 0.5
SKILL_RATE_SPREAD = 0.4
IGNORES_SKILL_RATE = 1 / 6
LOOK_ALIKE_RATE = 0.25
INVENTED_RATE = 0.2
BYTES_PER_TOKEN = 4


@dataclass(frozen=True, slots=True)
class _Review:
    steps: tuple[tuple[str, dict[str, str]], ...]
    output_tokens: tuple[int, ...]


@dataclass
class _Provider:
    task: Task
    seed: int
    key: str
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _reviews: dict[str, _Review] = field(default_factory=dict)
    _started: dict[str, int] = field(default_factory=dict)

    def review(self, request: dict[str, Any]) -> _Review:
        conversation = str((request.get("metadata") or {}).get("user_id"))
        with self._lock:
            if conversation not in self._reviews:
                skill = _user_skill(request) or ""
                run = self._started.get(skill, 0)
                self._started[skill] = run + 1
                chance = random.Random(f"{self.seed}/{skill}/{run}")  # noqa: S311
                self._reviews[conversation] = _plan(self.task, skill, chance)
            return self._reviews[conversation]


@contextmanager
def stand_in(task: Task, prices: Prices, seed: int = 0) -> Iterator[tuple[Model, str]]:
    key = f"stand-in-{secrets.token_hex(16)}"
    provider = _Provider(task, seed, key)
    handler = type("Handler", (_Handler,), {"provider": provider})
    with _Server(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield (
                Model(
                    address=f"http://host.docker.internal:{server.server_address[1]}",
                    name="stand-in",
                    key_variable="OPENSKILLSBENCH_STAND_IN_KEY",
                    key_header="x-api-key",
                    prices=prices,
                ),
                key,
            )
        finally:
            server.shutdown()


def _user_skill(request: dict[str, Any]) -> str | None:
    """Claude Code lists installed skills first, then its own, so only the first one can be the
    user's."""
    text = "\n".join(_texts([request.get("system"), request.get("messages")]))
    _, _, listing = text.partition(SKILL_LIST)
    first = SKILL_LINE.search(listing)
    return first[1] if first and first[1] != FIRST_BUILT_IN_SKILL else None


def _texts(content: Any) -> Iterator[str]:
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for item in content:
            yield from _texts(item)
    elif isinstance(content, dict):
        yield from _texts(content.get("text"))
        yield from _texts(content.get("content"))


def _plan(task: Task, skill: str, chance: random.Random) -> _Review:
    loads_skill = bool(skill) and chance.random() >= IGNORES_SKILL_RATE
    rate = _find_rate(skill) if loads_skill else FIND_RATE_WITHOUT_SKILL
    findings = json.dumps(_draw_findings(task, rate, chance), indent=2)
    steps = (
        *([("Skill", {"skill": skill})] if loads_skill else []),
        ("Bash", {"command": "git diff main...HEAD", "description": "Show the change"}),
        ("Write", {"file_path": "/work/findings.json", "content": findings}),
    )
    effort = 1.6 if loads_skill else 1.0
    tokens = tuple(int(chance.randint(300, 1500) * effort) for _ in range(len(steps) + 1))
    return _Review(steps, tokens)


def _find_rate(skill: str) -> float:
    spot = int.from_bytes(hashlib.sha256(skill.encode()).digest()[:4]) / 2**32
    return LOWEST_SKILL_RATE + SKILL_RATE_SPREAD * spot


def _draw_findings(task: Task, rate: float, chance: random.Random) -> list[dict[str, Any]]:
    found = [_finding(bug, chance) for bug in task.bugs if chance.random() < rate]
    tempted = [_finding(it, chance) for it in task.look_alikes if chance.random() < LOOK_ALIKE_RATE]
    invented = [_invented(task, chance)] if chance.random() < INVENTED_RATE else []
    return [*found, *tempted, *invented]


def _finding(planted: Planted, chance: random.Random) -> dict[str, Any]:
    place = chance.choice(planted.places)
    line = chance.randint(place.first, place.last)
    return {"file": place.file, "line": line, "problem": f"{planted.title}. {planted.why}"}


def _invented(task: Task, chance: random.Random) -> dict[str, Any]:
    places: list[Place] = [place for bug in task.bugs for place in bug.places]
    file = chance.choice(places).file
    line = max(place.last for place in places) + chance.randint(50, 90)
    return {"file": file, "line": line, "problem": "This may fail when the input is very large."}


class _Server(ThreadingHTTPServer):
    def handle_error(self, request: Any, client_address: Any) -> None:
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    provider: _Provider

    def log_message(self, format: str, *args: object) -> None:
        pass

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["content-length"]))
        if self.headers.get("x-api-key") != self.provider.key:
            error = {"type": "authentication_error", "message": "invalid x-api-key"}
            self._reply(401, {"type": "error", "error": error})
            return
        request = json.loads(body)
        if self.path.partition("?")[0].endswith("/count_tokens"):
            self._reply(200, {"input_tokens": len(body) // BYTES_PER_TOKEN})
            return
        review = self.provider.review(request)
        done = _count_results(request)
        block = _block(review, done)
        usage = _usage(len(body), done, review)
        if request.get("stream"):
            self._stream(request["model"], block, usage)
        else:
            self._reply(200, _message(request["model"], [block], usage))

    def _reply(self, status: int, value: dict[str, Any]) -> None:
        self._send(status, "application/json", json.dumps(value).encode())

    def _stream(self, model: str, block: dict[str, Any], usage: Usage) -> None:
        events = _events(model, block, usage)
        lines = (f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)
        self._send(200, "text/event-stream", "".join(lines).encode())

    def _send(self, status: int, kind: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _count_results(request: dict[str, Any]) -> int:
    blocks = (
        block
        for message in request["messages"]
        if isinstance(message["content"], list)
        for block in message["content"]
    )
    return sum(block.get("type") == "tool_result" for block in blocks)


def _block(review: _Review, done: int) -> dict[str, Any]:
    if done >= len(review.steps):
        return {"type": "text", "text": "The review is in findings.json."}
    name, arguments = review.steps[done]
    call = f"toolu_{secrets.token_hex(8)}"
    return {"type": "tool_use", "id": call, "name": name, "input": arguments}


def _usage(body_bytes: int, done: int, review: _Review) -> Usage:
    size = body_bytes // BYTES_PER_TOKEN
    fresh = size if done == 0 else size // 10
    output = review.output_tokens[min(done, len(review.output_tokens) - 1)]
    return Usage(input=fresh, cache_read=size - fresh, output=output)


def _message(model: str, content: list[dict[str, Any]], usage: Usage) -> dict[str, Any]:
    finished = bool(content) and content[0]["type"] == "text"
    return {
        "id": f"msg_{secrets.token_hex(8)}",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": ("end_turn" if finished else "tool_use") if content else None,
        "stop_sequence": None,
        "usage": {
            "input_tokens": usage.input,
            "cache_creation_input_tokens": usage.cache_write,
            "cache_read_input_tokens": usage.cache_read,
            "output_tokens": usage.output if content else 1,
        },
    }


def _events(model: str, block: dict[str, Any], usage: Usage) -> list[dict[str, Any]]:
    is_text = block["type"] == "text"
    empty = {**block, "text": ""} if is_text else {**block, "input": {}}
    delta = (
        {"type": "text_delta", "text": block["text"]}
        if is_text
        else {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
    )
    stop = {"stop_reason": "end_turn" if is_text else "tool_use", "stop_sequence": None}
    return [
        {"type": "message_start", "message": _message(model, [], usage)},
        {"type": "content_block_start", "index": 0, "content_block": empty},
        {"type": "content_block_delta", "index": 0, "delta": delta},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": stop, "usage": {"output_tokens": usage.output}},
        {"type": "message_stop"},
    ]
