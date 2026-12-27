import json
import socket
import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from openskillsbench import sandbox

PROBE = (Path(__file__).parent / "container_probe.py").read_text()


def docker(*arguments: str) -> str:
    done = subprocess.run(("docker", *arguments), capture_output=True, text=True, check=True)
    return done.stdout + done.stderr


def left_behind(run_id: str) -> list[str]:
    label = ("--quiet", "--filter", f"label=openskillsbench.run={run_id}")
    return (docker("ps", "--all", *label) + docker("network", "ls", *label)).split()


def lan_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as finder:
        finder.connect(("192.0.2.1", 9))  # Picks a network card. Nothing is sent.
        return str(finder.getsockname()[0])


def look_around(
    targets: Sequence[tuple[str, int]],
    dns: Sequence[str] = (),
    names: Sequence[str] = (),
    search: Sequence[str] = (),
    call_model: bool = False,
) -> tuple[str, ...]:
    backwards = [text[::-1] for text in search]
    order = dict(targets=targets, dns=dns, names=names, backwards=backwards, call_model=call_model)
    return "python3", "-I", "-c", PROBE, json.dumps(order)


def reached_from_default_network(run_id: str, command: Sequence[str]) -> dict[str, str]:
    network = ("--network", "bridge", "--add-host", "host.docker.internal:host-gateway")
    label = ("--rm", "--label", f"openskillsbench.run={run_id}")
    result = json.loads(docker("run", *label, *network, sandbox.ensure_image(), *command))
    reached: dict[str, str] = result["reached"]
    return reached


def wait_for(condition: Callable[[], bool], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False
