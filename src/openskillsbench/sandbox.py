from __future__ import annotations

import hashlib
import json
import os
import re
import select
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass
from pathlib import Path
from selectors import EVENT_READ, DefaultSelector
from threading import Event
from typing import IO, Any
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from openskillsbench import alone, repository
from openskillsbench.docker import (
    attach,
    docker,
    pack,
    pipe,
    read_file,
    read_folder,
    remove_labelled,
)
from openskillsbench.fixes import changes
from openskillsbench.model import (
    WHOLE_PROJECT,
    Attempt,
    Call,
    OnCall,
    Outcome,
    ReviewRequest,
    Skill,
    Stopped,
    Usage,
    UserError,
)
from openskillsbench.skills import fingerprint

CLAUDE_CODE_VERSION = "2.1.352"
HOME = "/home/node"
SKILLS = ".claude/skills"
RUN_LABEL = "openskillsbench.run"
REVIEW_LABEL = "openskillsbench.review"
OLDEST_DOCKER = 28

MAX_TRANSCRIPT_BYTES = 50 * 1024 * 1024
MAX_ANSWER_BYTES = 1024 * 1024
MAX_PROJECT_BYTES = 16 * 1024 * 1024
MAX_ERROR_BYTES = 64 * 1024
MAX_DETAIL = 300
CHUNK = 64 * 1024
PROXY_PORT = 8080
PROXY_START_SECONDS = 60
PROXY_STOP_SECONDS = 15
BUILD_SECONDS = 1800
STOP_CHECK_SECONDS = 0.5

HARDENING = (
    *("--init", "--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
    *("--pids-limit", "512", "--memory", "4g", "--memory-swap", "4g", "--cpus", "2"),
)
SEALED = ("--internal", "-o", "com.docker.network.bridge.gateway_mode_ipv4=isolated")
MODEL_VARIABLES = (
    "ANTHROPIC_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "ANTHROPIC_DEFAULT_FABLE_MODEL",
    "CLAUDE_CODE_SUBAGENT_MODEL",
)
# Runs Claude Code. If that ends well but leaves the answer as it was, it says the reply in the same
# conversation, once. The answer can be one file or a folder. All of it is in one container, under
# the same limits of time and money. With no turns, the model was never asked, because the skill
# could not be started. A reply would then start the model without the skill.
WORK = """\
answer=$1 prompt=$2 reply=$3 mark=$4 session=$5; shift 5
state() {
  find "$answer" \\( -name .git -o -name __pycache__ \\) -prune -o -type f -exec cksum {} + \\
    2>/dev/null | sort
}
before=$(state)
said=$(mktemp)
claude -p "$prompt" --session-id "$session" "$@" | tee "$said" || exit
[ "$before" = "$(state)" ] || exit 0
grep -q '"num_turns":0,' "$said" && exit 0
echo "$mark"
exec claude -p "$reply" --resume "$session" "$@"
"""
HERE = Path(__file__).parent
BROWSER = HERE / "designs" / "browser"


def check_docker() -> None:
    if shutil.which("docker") is None:
        raise UserError("Docker is not installed. Install Docker Desktop, start it, and try again.")
    try:
        version = docker("version", "--format", "{{.Server.Version}}", goal="answer")
    except UserError as error:
        raise UserError("Docker is not running. Start it and try again.") from error
    major = re.match(r"\d+", version)
    if major is None or int(major[0]) < OLDEST_DOCKER:
        raise UserError(
            f"Docker {version.strip()} is too old to seal the container. "
            f"Update to Docker {OLDEST_DOCKER} or newer."
        )


def ensure_image(*, browser: bool = False) -> str:
    recipe = (HERE / "Dockerfile").read_bytes()
    version = f"CLAUDE_CODE_VERSION={CLAUDE_CODE_VERSION}"
    base = _build(f"openskillsbench:{CLAUDE_CODE_VERSION}", recipe, version)
    if not browser:
        return _image_id(base)
    # The second image adds a browser to the first, for tasks where the agent makes a page.
    parts = pack(BROWSER, ".")
    names = sorted(path for path in BROWSER.iterdir() if path.is_file())
    facts = base.encode() + b"".join(path.read_bytes() for path in names)
    return _image_id(_build("openskillsbench-browser:1", parts, f"BASE={base}", facts))


def _build(name: str, recipe: bytes, argument: str, facts: bytes | None = None) -> str:
    tag = f"{name}-{hashlib.sha256(facts or recipe).hexdigest()[:12]}"
    if not docker("image", "ls", "--quiet", tag, goal="list images"):
        build = ("build", "--quiet", "--tag", tag, "--build-arg", argument, "-")
        docker(*build, stdin=recipe, goal="build the image", seconds=BUILD_SECONDS)
    return tag


def _image_id(tag: str) -> str:
    return docker("image", "inspect", "--format", "{{.Id}}", tag, goal="find the image")


def run_review(request: ReviewRequest, on_call: OnCall, stop: Event | None = None) -> Attempt:
    """Run one try. Once `stop` is set, by another thread, it ends with `Stopped`."""
    if stop and stop.is_set():
        raise Stopped
    return _run(request, on_call, _claude_command(request), stop)


def remove_leftovers(run_id: str) -> None:
    left = remove_labelled(f"{RUN_LABEL}={run_id}")
    if left:
        raise UserError(f"Docker could not remove these, so remove them by hand: {' '.join(left)}")


def _claude_command(request: ReviewRequest) -> tuple[str, ...]:
    # Left to choose, a model may never load the skill, and then the skill is not what is measured.
    prompt = f"/{request.skill.name} {request.prompt}" if request.skill else request.prompt
    words = (request.answer_file, prompt, alone.reply(request.answer_file), alone.MARK)
    return (
        *("bash", "-o", "pipefail", "-c", WORK, "bash", *words, str(uuid4())),
        *("--output-format", "stream-json", "--verbose"),
        *("--permission-mode", "bypassPermissions"),
        *("--disallowedTools", "WebSearch", "WebFetch"),
    )


def _run(
    request: ReviewRequest, on_call: OnCall, command: Sequence[str], stop: Event | None = None
) -> Attempt:
    if not re.fullmatch(r"[!-~]+", request.key):
        raise UserError(
            f"The key in {request.model.key_variable} is empty, or holds a space, a line break or "
            "a character no key has. Set it again."
        )
    review = f"{request.run_id}-{request.review_id}"
    network, proxy, agent = (f"openskillsbench-{review}{part}" for part in ("", "-proxy", "-agent"))
    labels = (
        *("--label", f"{RUN_LABEL}={request.run_id}"),
        *("--label", f"{REVIEW_LABEL}={review}"),
    )
    common = (*labels, *HARDENING, "--network", network)
    image = ensure_image(browser=request.needs_browser)
    try:
        docker("network", "create", *labels, *SEALED, network, goal="create a network")
        _create_proxy(("--name", proxy, *common), proxy, image)
        _create_agent(("--name", agent, *common), agent, image, request, command)
        with _running_proxy(proxy, request, on_call) as events:
            ending = _follow(agent, events, request.minutes, stop)
        if ending.exit_code is None:
            docker("stop", "-t", "0", agent, goal="stop the container")
        outcome, detail = _judge(ending, events, request)
        answer = _answer(agent, request)
        told = alone.was_told(ending.transcript)
        return Attempt(outcome, ending.seconds, ending.transcript, answer, detail, told)
    finally:
        with suppress(UserError):
            remove_labelled(f"{REVIEW_LABEL}={review}")


def _answer(container: str, request: ReviewRequest) -> str | None:
    if request.answer_file != WHOLE_PROJECT:
        return read_file(container, f"/work/{request.answer_file}", MAX_ANSWER_BYTES)
    limits = {"largest": MAX_ANSWER_BYTES, "limit": MAX_PROJECT_BYTES}
    after = read_folder(container, "/work", repository.is_kept, **limits)
    return changes.to_text(changes.find(repository.read_tree(request.workspace), after))


def _create_proxy(options: Sequence[str], container: str, image: str) -> None:
    docker(
        *("create", "--interactive", *options, "--network-alias", "proxy"),
        *("--add-host", "host.docker.internal:host-gateway"),
        *("--log-driver", "json-file", "--log-opt", "max-size=10m"),
        *(image, "python3", "-I", "/proxy.py"),
        goal="create the key proxy",
    )
    docker("network", "connect", "bridge", container, goal="connect the key proxy")
    script = pack(HERE / "proxy.py", "proxy.py")
    docker("cp", "-", f"{container}:/", stdin=script, goal="copy in the key proxy")


def _create_agent(
    options: Sequence[str],
    container: str,
    image: str,
    request: ReviewRequest,
    command: Sequence[str],
) -> None:
    environment = {
        "ANTHROPIC_BASE_URL": f"http://proxy:{PROXY_PORT}",
        "ANTHROPIC_AUTH_TOKEN": "the-real-key-is-not-in-this-container",
        "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        **dict.fromkeys(MODEL_VARIABLES, request.model.name),
    }
    if request.model.thinking:
        # Unlike the --effort flag, this also counts over what a skill asks for.
        environment["CLAUDE_CODE_EFFORT_LEVEL"] = request.model.thinking
    if request.model.context:
        # Claude Code takes a name it does not know for a model with room for a million tokens. It
        # would not shorten the conversation before the model refuses it.
        environment["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = str(request.model.context)
    docker(
        *("create", *options, "--log-driver", "none"),
        *(part for name, value in environment.items() for part in ("--env", f"{name}={value}")),
        *(image, *command),
        goal="create the container",
    )
    files = pack(request.workspace, ".")
    docker("cp", "-", f"{container}:/work", stdin=files, goal="copy in the task")
    if request.skill:
        _copy_skill(request.skill, container)


def _copy_skill(skill: Skill, container: str) -> None:
    if fingerprint(skill.folder) != skill.fingerprint:
        raise UserError(f"The skill {skill.name} changed after it was checked. Start again.")
    files = pack(skill.folder, f"{SKILLS}/{skill.name}")
    docker("cp", "-", f"{container}:{HOME}", stdin=files, goal="copy in the skill")


@dataclass(frozen=True, slots=True)
class _Ending:
    seconds: float
    transcript: bytes
    errors: bytes
    exit_code: int | None
    stopped: tuple[Outcome, str] | None


class _Output:
    def __init__(self, stream: IO[bytes] | None, limit: int) -> None:
        self._stream = pipe(stream)
        self._limit = limit
        self.kept = bytearray()
        self.overflowed = False
        self.ended = False

    def fileno(self) -> int:
        return self._stream.fileno()

    def read(self) -> None:
        data = os.read(self.fileno(), CHUNK)
        room = self._limit - len(self.kept)
        self.kept += data[:room]
        self.overflowed = self.overflowed or len(data) > room
        self.ended = not data


class _KeyProxy:
    def __init__(self, events: IO[bytes] | None, on_call: OnCall) -> None:
        self._events = pipe(events)
        self._on_call = on_call
        self._partial = b""
        self.ready = False
        self.was_asked = False
        self.hit_limit = False
        self.last_failure = ""
        self.ended = False

    def fileno(self) -> int:
        return self._events.fileno()

    def read(self) -> None:
        data = os.read(self.fileno(), CHUNK)
        self.ended = not data
        *lines, self._partial = (self._partial + data).split(b"\n")
        for line in lines:
            self._handle(json.loads(line))

    def read_until(self, done: Callable[[], bool], seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while not done() and not self.ended:
            left = max(0.0, deadline - time.monotonic())
            if not select.select([self], [], [], left)[0]:
                return
            self.read()

    def _handle(self, event: dict[str, Any]) -> None:
        match event["event"]:
            case "ready":
                self.ready = True
            case "limit":
                self.hit_limit = True
            case "call":
                self.was_asked = True
                self.last_failure = event["error"]
                call = Call(
                    asked_for=event["asked_for"],
                    status=event["status"],
                    usage=Usage(**event["usage"]),
                    cost_usd=event["cost_usd"],
                    has_skill=event["has_skill"],
                )
                self._on_call(call)


@contextmanager
def _running_proxy(container: str, request: ReviewRequest, on_call: OnCall) -> Iterator[_KeyProxy]:
    command = ("start", "--attach", "--interactive", container)
    with attach(*command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        stdin, proxy = pipe(process.stdin), _KeyProxy(process.stdout, on_call)
        try:
            with suppress(BrokenPipeError):
                stdin.write(_proxy_config(request))
            proxy.read_until(lambda: proxy.ready, PROXY_START_SECONDS)
            if not proxy.ready:
                state = "{{.State.Status}} {{.State.ExitCode}} {{.State.Error}}"
                raise UserError(
                    "The key proxy did not start. Docker says: "
                    + docker("inspect", "--format", state, container, goal="look at the key proxy")
                )
            yield proxy
        finally:
            stdin.close()
            proxy.read_until(lambda: False, PROXY_STOP_SECONDS)
            process.kill()


def _proxy_config(request: ReviewRequest) -> bytes:
    config = {
        "address": _address_from_a_container(request.model.address),
        "model": request.model.name,
        "key": request.key,
        "key_header": request.model.key_header,
        "prices": asdict(request.model.prices),
        "budget_usd": request.budget_usd,
        "listen": "proxy",
        "port": PROXY_PORT,
        "skill_marker": _skill_marker(request.skill) if request.skill else "",
        "system_only_first": request.model.is_local,
    }
    return json.dumps(config).encode() + b"\n"


def _skill_marker(skill: Skill) -> str:
    """The line that Claude Code puts above a skill's text when it gives the skill to the model."""
    return f"Base directory for this skill: {HOME}/{SKILLS}/{skill.name}\n"


def _address_from_a_container(address: str) -> str:
    parts = urlsplit(address)
    if parts.hostname not in ("localhost", "127.0.0.1"):
        return address
    port = f":{parts.port}" if parts.port else ""
    return urlunsplit(parts._replace(netloc=f"host.docker.internal{port}"))


def _follow(container: str, proxy: _KeyProxy, minutes: float, stop: Event | None = None) -> _Ending:
    started = time.monotonic()
    deadline = started + minutes * 60
    exit_code = stopped = None
    with attach("start", "--attach", container) as process, DefaultSelector() as streams:
        output = _Output(process.stdout, MAX_TRANSCRIPT_BYTES)
        errors = _Output(process.stderr, MAX_ERROR_BYTES)
        for stream in (output, errors, proxy):
            streams.register(stream, EVENT_READ, stream)
        try:
            while not stopped and not (output.ended and errors.ended):
                left = max(0.0, deadline - time.monotonic())
                for key, _ in streams.select(min(left, STOP_CHECK_SECONDS)):
                    key.data.read()
                    if key.data.ended:
                        streams.unregister(key.fileobj)
                if stop and stop.is_set():
                    raise Stopped
                stopped = _reason_to_stop(output, proxy, deadline, minutes)
            if not stopped:
                exit_code = process.wait(max(1.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            stopped = _time_limit(minutes)
        finally:
            process.kill()
    seconds = time.monotonic() - started
    return _Ending(seconds, bytes(output.kept), bytes(errors.kept), exit_code, stopped)


def _reason_to_stop(
    output: _Output, proxy: _KeyProxy, deadline: float, minutes: float
) -> tuple[Outcome, str] | None:
    if time.monotonic() >= deadline:
        return _time_limit(minutes)
    if proxy.ended:
        return Outcome.ERROR, "The key proxy stopped."
    if output.overflowed:
        return Outcome.ERROR, "It wrote far more output than a review needs."
    return None


def _time_limit(minutes: float) -> tuple[Outcome, str]:
    return Outcome.TIME_LIMIT, f"Stopped after {minutes:g} minutes."


def _judge(ending: _Ending, proxy: _KeyProxy, request: ReviewRequest) -> tuple[Outcome, str]:
    if ending.stopped and ending.stopped[0] is Outcome.TIME_LIMIT:
        return Outcome.TIME_LIMIT, f"{ending.stopped[1]} {proxy.last_failure}".strip()
    if proxy.hit_limit:
        limit = f"${request.budget_usd:.2f}"
        return Outcome.SPENDING_LIMIT, f"The next model call could have passed the {limit} limit."
    if ending.stopped:
        return ending.stopped
    result = _result_event(ending.transcript)
    said = str(result.get("result") or "")
    if ending.exit_code == 0 and not result.get("is_error"):
        if proxy.was_asked:
            return Outcome.FINISHED, ""
        said = f"Claude Code never asked the model. {said}"
    detail = (
        proxy.last_failure
        or said
        or ending.errors.decode("utf-8", "replace").strip()
        or f"Claude Code stopped with exit code {ending.exit_code}."
    )
    # The model used up its try. Trying again would cost as much and most likely end the same way.
    is_too_long = result.get("api_error") == "max_output_tokens"
    outcome = Outcome.LENGTH_LIMIT if is_too_long else Outcome.ERROR
    return outcome, " ".join(detail.split())[:MAX_DETAIL]


def _result_event(transcript: bytes) -> dict[str, Any]:
    for line in reversed(transcript.splitlines()):
        if b'"result"' not in line:
            continue
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            return event
    return {}
