import json
import subprocess
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from typing import Any

import pytest
from proxy_harness import (
    JSON,
    KEY,
    MESSAGE,
    SCRIPT,
    SKILL_MARKER,
    START,
    STREAM_COST,
    WHOLE_STREAM,
    Provider,
    Proxy,
    Reply,
    running,
    serving,
    sse,
)


@pytest.fixture
def provider() -> Iterator[Provider]:
    with serving() as provider:
        yield provider


@pytest.fixture
def proxy(provider: Provider) -> Iterator[Proxy]:
    with running(provider) as proxy:
        yield proxy


def worst_case(body: object = MESSAGE) -> float:
    return (len(json.dumps(body)) / 2 * 2.0 + 1000 * 10.0) / 1_000_000


def test_swaps_in_the_real_key_and_model_and_reports_the_cost(
    provider: Provider, proxy: Proxy
) -> None:
    status, _, body = proxy.send(
        path="/v1/messages?beta=true",
        headers={
            "x-api-key": "placeholder",
            "authorization": "Bearer placeholder",
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "some-beta",
            "x-other": "dropped",
        },
    )

    assert (status, body) == (200, WHOLE_STREAM)
    [(path, headers, forwarded)] = provider.seen
    assert path == "/anthropic/v1/messages?beta=true"
    assert forwarded == {**MESSAGE, "model": "deepseek-flash"}
    assert headers["x-api-key"] == KEY
    assert headers["anthropic-version"] == "2023-06-01"
    assert headers["anthropic-beta"] == "some-beta"
    assert headers["accept-encoding"] == "identity"
    assert not {"authorization", "x-other"} & set(headers)
    assert proxy.call() == {
        "event": "call",
        "asked_for": "claude-opus",
        "status": 200,
        "error": "",
        "usage": {"input": 100, "cache_write": 0, "cache_read": 1000, "output": 20},
        "cost_usd": pytest.approx(STREAM_COST),
        "has_skill": False,
    }


@pytest.mark.parametrize(
    ("text", "has_skill"),
    [
        (f"{SKILL_MARKER}\nLook for bugs.", True),
        (SKILL_MARKER.replace("careful", "careful-too"), False),
        ("- careful: Reviews code.", False),
        ("/careful Review the change.", False),
    ],
)
def test_a_call_says_whether_the_model_was_given_the_skill(
    proxy: Proxy, text: str, has_skill: bool
) -> None:
    proxy.send({**MESSAGE, "messages": [{"role": "user", "content": text}]})

    assert proxy.call()["has_skill"] is has_skill


def test_without_a_skill_no_call_has_one(provider: Provider) -> None:
    with running(provider, skill_marker="") as proxy:
        proxy.send({**MESSAGE, "messages": [{"role": "user", "content": SKILL_MARKER}]})

        assert proxy.call()["has_skill"] is False


def test_can_send_the_key_as_a_bearer_token(provider: Provider) -> None:
    with running(provider, key_header="bearer") as proxy:
        proxy.send(headers={"x-api-key": "placeholder"})

    headers = provider.seen[0][1]
    assert headers["authorization"] == f"Bearer {KEY}"
    assert "x-api-key" not in headers


def test_a_system_message_in_the_conversation_is_refused_only_where_templates_cannot_take_it(
    provider: Provider,
) -> None:
    late = {"role": "system", "content": "You are in /work."}
    message = {**MESSAGE, "system": "Be brief.", "messages": [*MESSAGE["messages"], late]}

    with running(provider) as proxy:
        assert proxy.send(message)[0] == 200
    with running(provider, system_only_first=True) as proxy:
        status, _, body = proxy.send(message)
        assert proxy.send({**MESSAGE, "system": "Be brief."})[0] == 200
        calls = [event for event in proxy.stop() if event["event"] == "call"]

    # Claude Code knows this answer, and then sends the same text in the user's messages.
    assert status == 400
    assert 'messages.1: Unexpected role "system"' in json.loads(body)["error"]["message"]
    assert len(provider.seen) == 2
    assert len(calls) == 1


def test_a_reply_that_is_not_streamed_is_counted_too(provider: Provider, proxy: Proxy) -> None:
    usage = {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 1000}
    provider.reply = Reply(body=json.dumps({"usage": usage}).encode(), headers=JSON)

    assert json.loads(proxy.send()[2])["usage"] == usage
    assert proxy.call()["cost_usd"] == pytest.approx(STREAM_COST)


def test_token_counting_is_forwarded_and_costs_nothing(provider: Provider) -> None:
    provider.reply = Reply(body=b'{"input_tokens": 5}', headers=JSON)
    with running(provider, budget_usd=0.0) as proxy:
        request = {key: MESSAGE[key] for key in ("model", "messages")}
        status, _, body = proxy.send(request, path="/v1/messages/count_tokens")

        assert (status, json.loads(body)) == (200, {"input_tokens": 5})
        assert provider.seen[0][2]["model"] == "deepseek-flash"
        assert proxy.stop() == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/messages"),
        ("HEAD", "/"),
        ("DELETE", "/v1/messages"),
        ("GET", "/v1/models"),
        ("POST", "/v1/files"),
        ("POST", "/v1/messages/batches"),
        ("POST", "/v1/messages/../files"),
        ("POST", "http://example.com/v1/messages"),
        ("POST", "//example.com/v1/messages"),
        ("POST", "/v1/messages?x=http://example.com/"),
    ],
)
def test_everything_but_the_two_message_paths_is_not_found(
    provider: Provider, proxy: Proxy, method: str, path: str
) -> None:
    assert proxy.send(method=method, path=path)[0] == 404
    assert provider.seen == []


def system(block: dict[str, Any]) -> dict[str, Any]:
    return {"messages": [*MESSAGE["messages"], {"role": "system", "content": [block]}]}


def defines(tool: dict[str, Any]) -> dict[str, Any]:
    definition = {"type": "tool_definition", "definition": tool}
    return system({"type": "tool_addition", "tool": definition})


def shows(source: dict[str, Any]) -> dict[str, Any]:
    image = {"type": "image", "source": source}
    result = {"type": "tool_result", "tool_use_id": "t", "content": [image]}
    return {"messages": [{"role": "user", "content": [result]}]}


ORDINARY_TOOL = {"name": "Bash", "input_schema": {"type": "object"}}


@pytest.mark.parametrize(
    "change",
    [
        {"tools": [ORDINARY_TOOL, {"type": "web_search_20250305", "name": "web_search"}]},
        {"tools": [{"type": "code_execution_20250825", "name": "code_execution"}]},
        {"tools": [{"type": None, "name": "x"}]},
        {"mcp_servers": [{"type": "url", "url": "https://example.com", "name": "x"}]},
        {"fallbacks": [{"model": "a-dearer-model"}]},
        {"speed": "fast"},
        {"container": "abc"},
        defines({"type": "web_fetch_20250910", "name": "web_fetch"}),
        shows({"type": "url", "url": "https://example.com/?stolen=data"}),
        {"max_tokens": "1000"},
        {"max_tokens": -1000},
        {"max_tokens": True},
    ],
    ids=lambda change: json.dumps(change)[:60],
)
def test_what_reaches_past_the_provider_or_the_count_is_refused(
    provider: Provider, proxy: Proxy, change: dict[str, Any]
) -> None:
    status, _, body = proxy.send({**MESSAGE, **change})

    assert status == 400
    assert json.loads(body)["error"]["type"] == "invalid_request_error"
    assert provider.seen == []
    assert proxy.stop() == []


@pytest.mark.parametrize(
    "change",
    [
        {"tools": [ORDINARY_TOOL, {**ORDINARY_TOOL, "type": "custom"}]},
        defines(ORDINARY_TOOL),
        system({"type": "tool_addition", "tool": {"type": "tool_reference", "name": "Bash"}}),
        shows({"type": "base64", "media_type": "image/png", "data": "AAAA"}),
    ],
    ids=["tools", "tool in a message", "tool by name", "picture"],
)
def test_the_harmless_forms_of_the_same_things_pass(
    provider: Provider, proxy: Proxy, change: dict[str, Any]
) -> None:
    assert proxy.send({**MESSAGE, **change})[0] == 200
    assert provider.seen[0][2] == {**MESSAGE, **change, "model": "deepseek-flash"}


def test_a_body_that_is_not_a_request_is_refused(provider: Provider, proxy: Proxy) -> None:
    assert proxy.send(b"not json")[0] == 400
    assert proxy.send(b"[]")[0] == 400
    assert proxy.send(b"[" * 100_000)[0] == 400
    assert provider.seen == []


def test_calls_at_the_same_time_cannot_pass_the_budget_together(provider: Provider) -> None:
    arrived, release = threading.Semaphore(0), threading.Event()
    provider.reply = Reply(
        body=b"", then=lambda: (arrived.release(), release.wait()), rest=WHOLE_STREAM
    )
    with running(provider, budget_usd=3.5 * worst_case()) as proxy, ThreadPoolExecutor(10) as pool:
        waiting = [pool.submit(proxy.send) for _ in range(10)]
        refusals = [proxy.event() for _ in range(7)]
        assert refusals == [{"event": "limit"}] * 7
        assert all(arrived.acquire(timeout=10) for _ in range(3))
        assert len(provider.seen) == 3
        release.set()
        replies = [reply.result() for reply in waiting]

        assert sorted(status for status, _, _ in replies) == [200] * 3 + [403] * 7
        refused = next(body for status, _, body in replies if status == 403)
        assert json.loads(refused)["error"]["type"] == "permission_error"
        assert sum(proxy.call()["cost_usd"] for _ in range(3)) == pytest.approx(3 * STREAM_COST)


def test_a_picture_is_set_aside_as_a_picture_and_not_as_text(provider: Provider) -> None:
    data = "A" * 2_000_000
    source = {"type": "base64", "media_type": "image/png", "data": data}
    picture = {"type": "image", "source": source}
    shown = [{"type": "tool_result", "tool_use_id": "toolu_1", "content": [picture]}]
    body = MESSAGE | {"messages": [{"role": "user", "content": shown}]}
    as_text = [{"type": "text", "text": data}]

    with running(provider, budget_usd=worst_case() + 0.02) as proxy:
        assert proxy.send(body)[0] == 200
    with running(provider, budget_usd=worst_case() + 0.02) as proxy:
        assert proxy.send(MESSAGE | {"messages": [{"role": "user", "content": as_text}]})[0] == 403


def test_the_real_cost_replaces_what_was_set_aside(provider: Provider) -> None:
    with running(provider, budget_usd=worst_case() + 2.5 * STREAM_COST) as proxy:
        assert [proxy.send()[0] for _ in range(4)] == [200, 200, 200, 403]

        events = proxy.stop()

    assert [event["event"] for event in events] == ["call"] * 3 + ["limit"]


@pytest.mark.parametrize(
    "reply",
    [
        Reply(body=sse("message_start", **START)),
        Reply(body=sse("message_start", **START) + sse("message_stop")),
        Reply(body=b'{"id": "msg_1"}', headers=JSON),
        Reply(body=b'{"usage": {"input_tokens": 1, "output_tokens": -5}}', headers=JSON),
    ],
    ids=["cut short", "no final count", "no usage", "negative"],
)
def test_a_reply_that_does_not_say_its_usage_is_charged_in_full(
    provider: Provider, proxy: Proxy, reply: Reply
) -> None:
    provider.reply = reply

    assert proxy.send()[0] == 200
    assert proxy.call()["cost_usd"] == pytest.approx(worst_case())


def test_a_refused_call_is_free_and_its_error_never_shows_the_key(
    provider: Provider, proxy: Proxy
) -> None:
    error = {"error": {"type": "authentication_error", "message": f"bad key {KEY}, sorry"}}
    provider.reply = Reply(401, json.dumps(error).encode(), JSON)

    status, _, body = proxy.send()

    assert status == 403, "Claude Code would retry a 401"
    assert "sorry" in body.decode()
    assert KEY not in body.decode()
    event = proxy.call()
    assert (event["status"], event["cost_usd"]) == (401, 0)
    assert event["error"].startswith("The provider answered 401: bad key ")
    assert KEY not in event["error"]


def test_a_busy_provider_can_say_when_to_try_again(provider: Provider, proxy: Proxy) -> None:
    provider.reply = Reply(429, b"{}", {**JSON, "retry-after": "7"})

    status, headers, _ = proxy.send()

    assert (status, headers["retry-after"]) == (429, "7")


def test_a_redirect_is_not_followed(provider: Provider, proxy: Proxy) -> None:
    away = f"{provider.address}/elsewhere"
    provider.reply = Reply(307, b"", {"location": away, "content-length": "0"})

    status, headers, _ = proxy.send()

    assert status == 307
    assert "location" not in headers
    assert len(provider.seen) == 1


def test_an_unreachable_provider_is_an_error_and_free(provider: Provider) -> None:
    with running(provider, address="http://127.0.0.1:1") as proxy:
        assert proxy.send()[0] == 502
        event = proxy.call()

    assert event["cost_usd"] == 0
    assert "cannot be reached" in event["error"]


def test_the_reply_streams_through_as_it_arrives(provider: Provider, proxy: Proxy) -> None:
    release = threading.Event()
    first, rest = WHOLE_STREAM[:60], WHOLE_STREAM[60:]
    provider.reply = Reply(body=first, then=release.wait, rest=rest)
    connection = HTTPConnection("127.0.0.1", proxy.port, timeout=20)
    connection.request("POST", "/v1/messages", json.dumps(MESSAGE).encode())
    reply = connection.getresponse()

    assert reply.read(60) == first
    release.set()
    assert reply.read() == rest
    assert proxy.call()["cost_usd"] == pytest.approx(STREAM_COST)


def test_closing_stdin_stops_it_at_once_and_charges_the_running_call(
    provider: Provider, proxy: Proxy
) -> None:
    arrived, release = threading.Event(), threading.Event()
    provider.reply = Reply(then=lambda: (arrived.set(), release.wait()), body=WHOLE_STREAM[:60])
    connection = HTTPConnection("127.0.0.1", proxy.port, timeout=20)
    connection.request("POST", "/v1/messages", json.dumps(MESSAGE).encode())
    assert arrived.wait(10)

    [event] = proxy.stop()
    release.set()

    assert event["event"] == "call"
    assert event["cost_usd"] == pytest.approx(worst_case())
    assert proxy.process.returncode == 0


def test_the_key_is_in_no_argument_or_output(provider: Provider, proxy: Proxy) -> None:
    proxy.send()
    proxy.send(b"not json")
    shown = subprocess.run(
        ("ps", "eww", "-o", "command=", "-p", str(proxy.process.pid)),
        capture_output=True,
        check=True,
    )
    assert SCRIPT.name.encode() in shown.stdout
    assert KEY.encode() not in shown.stdout

    out, errors = proxy.process.communicate(timeout=5)

    assert b'"call"' in out
    assert KEY.encode() not in out + errors
