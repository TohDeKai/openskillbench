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
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from openskillsbench import alone, designs, fixes
from openskillsbench.designs.made_up import made_up_page
from openskillsbench.model import (
    AnyTask,
    Brief,
    BriefSet,
    Case,
    CaseSet,
    Model,
    Place,
    Planted,
    Prices,
    Problem,
    ProblemSet,
    Task,
    Thinking,
    Usage,
)
from openskillsbench.problems import prompt_for
from openskillsbench.problems.made_up import made_up_program

LOADED_SKILL = re.compile(r"^Base directory for this skill: \S+/([a-z0-9-]+)$", re.MULTILINE)

FIND_RATE_WITHOUT_SKILL = 0.45
LOWEST_SKILL_RATE = 0.5
SKILL_RATE_SPREAD = 0.4
LOOK_ALIKE_RATE = 0.25
INVENTED_RATE = 0.2
# Some skills tell the agent to ask something first. Then the stand-in does so this often.
ASK_RATE = 0.2
QUESTION = "Before I start: who is this for, and what matters most to them?"
BYTES_PER_TOKEN = 4


_Steps = tuple[tuple[str, dict[str, str]], ...]


@dataclass(frozen=True, slots=True)
class _Review:
    steps: _Steps
    output_tokens: tuple[int, ...]
    ending: str
    asks_first: bool


@dataclass
class _Provider:
    task: AnyTask
    seed: int
    key: str
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _reviews: dict[str, _Review] = field(default_factory=dict)
    _started: dict[str, int] = field(default_factory=dict)

    def review(self, request: dict[str, Any]) -> _Review:
        conversation = str((request.get("metadata") or {}).get("user_id"))
        with self._lock:
            if conversation not in self._reviews:
                text = "\n".join(_texts(request.get("messages")))
                loaded = LOADED_SKILL.search(text)
                skill = loaded[1] if loaded else ""
                part = _part(self.task, text)
                name = skill if isinstance(part, Task) else f"{skill}/{part.id}"
                run = self._started.get(name, 0)
                self._started[name] = run + 1
                chance = random.Random(f"{self.seed}/{name}/{run}")  # noqa: S311
                self._reviews[conversation] = _plan(part, skill, chance)
            return self._reviews[conversation]


def made_up_model(prices: Prices, thinking: Thinking | None = None) -> Model:
    """How the stand-in is saved in a run. Its real address is another one each time."""
    return Model(
        address="stand-in",
        name="stand-in",
        key_variable="OPENSKILLSBENCH_STAND_IN_KEY",
        key_header="x-api-key",
        prices=prices,
        thinking=thinking,
    )


@contextmanager
def stand_in(task: AnyTask, prices: Prices, seed: int = 0) -> Iterator[tuple[Model, str]]:
    key = f"stand-in-{secrets.token_hex(16)}"
    provider = _Provider(task, seed, key)
    handler = type("Handler", (_Handler,), {"provider": provider})
    with _Server(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            address = f"http://host.docker.internal:{server.server_address[1]}"
            yield replace(made_up_model(prices), address=address), key
        finally:
            server.shutdown()


def _part(task: AnyTask, text: str) -> Task | Problem | Case | Brief:
    """The part of the task that this conversation is about.

    Claude Code takes the line break off a prompt that comes last in a message.
    """
    if isinstance(task, ProblemSet):
        return next(it for it in task.problems if prompt_for(it).rstrip() in text)
    if isinstance(task, CaseSet):
        return next(it for it in task.problems if fixes.prompt_for(it).rstrip() in text)
    if isinstance(task, BriefSet):
        return next(it for it in task.briefs if designs.prompt_for(it).rstrip() in text)
    return task


def _texts(content: Any) -> Iterator[str]:
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for item in content:
            yield from _texts(item)
    elif isinstance(content, dict):
        yield from _texts(content.get("text"))
        yield from _texts(content.get("content"))


def _plan(part: Task | Problem | Case | Brief, skill: str, chance: random.Random) -> _Review:
    rate = _find_rate(skill) if skill else FIND_RATE_WITHOUT_SKILL
    if isinstance(part, Problem):
        steps, ending = _solve(part, chance.random() < rate), "The program is in solution.py."
    elif isinstance(part, Case):
        steps, ending = _fix(part, chance.random() < rate, chance), "The fix is saved."
    elif isinstance(part, Brief):
        steps, ending = _design(part, chance), "The page is in index.html."
    else:
        steps, ending = _look_for_bugs(part, rate, chance), "The review is in findings.json."
    effort = 1.6 if skill else 1.0
    tokens = tuple(int(chance.randint(300, 1500) * effort) for _ in range(len(steps) + 1))
    return _Review(steps, tokens, ending, bool(skill) and chance.random() < ASK_RATE)


def _look_for_bugs(task: Task, rate: float, chance: random.Random) -> _Steps:
    findings = json.dumps(_draw_findings(task, rate, chance), indent=2)
    return (
        ("Bash", {"command": "git diff HEAD", "description": "Show the change"}),
        ("Write", {"file_path": "/work/findings.json", "content": findings}),
    )


def _solve(problem: Problem, solves: bool) -> _Steps:
    program = {"file_path": "/work/solution.py", "content": made_up_program(problem, solves)}
    # Claude Code lets a file be written over only after it was read.
    starter = (("Read", {"file_path": "/work/solution.py"}),) if problem.function else ()
    return (("Read", {"file_path": "/work/problem.md"}), *starter, ("Write", program))


def _fix(case: Case, fixes_it: bool, chance: random.Random) -> _Steps:
    """Make a fix that is known to be right, or one that is known to be wrong."""
    known = sorted((case.folder / "fixes").glob("right*" if fixes_it else "wrong*"))
    _, start, diff = chance.choice(known).read_text("utf-8").partition("diff --git ")
    patch = f"git apply <<'END_OF_PATCH'\n{start}{diff}END_OF_PATCH"
    return (
        ("Read", {"file_path": "/work/report.md"}),
        ("Bash", {"command": patch, "description": "Change the project"}),
        ("Bash", {"command": "python3 -m unittest", "description": "Run the tests"}),
    )


def _design(brief: Brief, chance: random.Random) -> _Steps:
    page = {"file_path": "/work/index.html", "content": made_up_page(brief, chance)}
    look = {"command": "screenshot index.html laptop.png", "description": "Look at the page"}
    return (
        ("Read", {"file_path": "/work/brief.md"}),
        ("Write", page),
        ("Bash", look),
        ("Read", {"file_path": "/work/laptop.png"}),
    )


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
        waits = review.asks_first and not _was_told(request)
        block = {"type": "text", "text": QUESTION} if waits else _block(review, done)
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


def _was_told(request: dict[str, Any]) -> bool:
    return any(alone.REPLY in text for text in _texts(request["messages"]))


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
        return {"type": "text", "text": review.ending}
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
