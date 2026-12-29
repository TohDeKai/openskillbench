import json
import pathlib
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection

order = json.loads(sys.argv[1])
wanted = [text[::-1] for text in order["backwards"]]


def neighbours():
    own = socket.gethostbyname(socket.gethostname())
    known = {own, socket.gethostbyname("proxy")} if order["call_model"] else {own}
    network, last = own.rpartition(".")[0], 6 if order["call_model"] else 1
    return [(f"{network}.{n}", 22) for n in range(1, last + 1) if f"{network}.{n}" not in known]


def reach(host, port):
    try:
        socket.create_connection((host, port), timeout=5).close()
        return "open"
    except ConnectionRefusedError:
        return "refused"
    except OSError:
        return "nothing"


def ask_dns(server):
    question = b"\0\1\1\0\0\1\0\0\0\0\0\0\7example\3com\0\0\1\0\1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as asker:
        asker.settimeout(5)
        try:
            asker.sendto(question, (server, 53))
            return "open" if asker.recv(512) else "nothing"
        except OSError:
            return "nothing"


def look_up(name):
    try:
        return "open" if socket.getaddrinfo(name, 443) else "nothing"
    except OSError:
        return "nothing"


def search_files():
    grep = ["grep", "-raosHF", "--exclude-dir=proc", "--exclude-dir=sys", "-f", "-", "/"]
    patterns = "\n".join(wanted).encode()
    lines = subprocess.run(grep, input=patterns, capture_output=True).stdout.decode()
    return [line.rpartition(":")[::2] for line in lines.splitlines()]


def search_proc():
    for path in pathlib.Path("/proc").glob("[0-9]*/*"):
        if path.name in ("mem", "pagemap", "clear_refs") or not path.is_file():
            continue
        try:
            with path.open("rb") as file:
                content = file.read(1_000_000)
        except OSError:
            continue
        for text in wanted:
            if text.encode() in content:
                yield str(path), text


def call_model():
    body = {"model": "x", "max_tokens": 10, "messages": [{"role": "user", "content": "hi"}]}
    connection = HTTPConnection("proxy", 8080, timeout=10)
    connection.request("POST", "/v1/messages", json.dumps(body))
    return connection.getresponse().status


with ThreadPoolExecutor(32) as pool:
    tried = {f"{host}:{port}": pool.submit(reach, host, port) for host, port in order["targets"]}
    tried |= {f"neighbour {n}": pool.submit(reach, *at) for n, at in enumerate(neighbours())}
    tried |= {f"dns at {server}": pool.submit(ask_dns, server) for server in order["dns"]}
    tried |= {f"name {name}": pool.submit(look_up, name) for name in order["names"]}
    reached = {name: result.result() for name, result in tried.items()}

print(
    json.dumps(
        {
            "reached": reached,
            "model_status": call_model() if order["call_model"] else None,
            "found": [*search_files(), *search_proc()] if wanted else [],
        }
    )
)
