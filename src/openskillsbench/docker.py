from __future__ import annotations

import io
import subprocess
import tarfile
import time
from contextlib import suppress
from pathlib import Path
from typing import IO

from openskillsbench.model import UserError

CONTAINER_USER = 1000
COMMAND_SECONDS = 120
REMOVE_WAITS = (0.0, 0.2, 0.5, 1.0)


def docker(*arguments: str, goal: str, stdin: bytes = b"", seconds: float = COMMAND_SECONDS) -> str:
    try:
        done = subprocess.run(
            ("docker", *arguments),
            input=stdin,
            capture_output=True,
            timeout=seconds,
            start_new_session=True,
        )
    except subprocess.TimeoutExpired:
        raise UserError(f"Docker could not {goal} within {seconds:g} seconds.") from None
    if done.returncode:
        problem = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise UserError(f"Docker could not {goal}: {problem[-1] if problem else 'no reason given'}")
    return done.stdout.decode().strip()


def attach(
    *arguments: str, stdin: int = subprocess.DEVNULL, stderr: int = subprocess.PIPE
) -> subprocess.Popen[bytes]:
    """Its own session, so that Ctrl-C reaches only this process, which then cleans up in order."""
    return subprocess.Popen(
        ("docker", *arguments),
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=stderr,
        bufsize=0,
        start_new_session=True,
    )


def pipe(stream: IO[bytes] | None) -> IO[bytes]:
    assert stream is not None  # noqa: S101
    return stream


def pack(source: Path, name: str) -> bytes:
    stream = io.BytesIO()
    # `docker build` does not recognise an archive that starts with the default format's header.
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.GNU_FORMAT) as archive:
        for parent in reversed(Path(name).parents[:-1]):
            folder = tarfile.TarInfo(str(parent))
            folder.type, folder.mode = tarfile.DIRTYPE, 0o755
            archive.addfile(_owned_by_user(folder))
        archive.add(source.resolve(), name, filter=_owned_by_user)
    return stream.getvalue()


def _owned_by_user(info: tarfile.TarInfo) -> tarfile.TarInfo:
    return info.replace(uid=CONTAINER_USER, gid=CONTAINER_USER, uname="", gname="", deep=False)


def read_file(container: str, path: str, limit: int) -> str | None:
    with attach("cp", f"{container}:{path}", "-") as process:
        try:
            with tarfile.open(fileobj=pipe(process.stdout), mode="r|") as archive:
                member = archive.next()
                file = archive.extractfile(member) if member and member.isreg() else None
                return file.read(limit).decode("utf-8", "replace") if file else None
        except tarfile.ReadError:
            problem = pipe(process.stderr).read().decode("utf-8", "replace").strip()
            if "Could not find the file" in problem:
                return None
            raise UserError(f"Docker could not copy out {path}: {problem}") from None
        finally:
            process.kill()


def remove_labelled(label: str) -> list[str]:
    def left(*command: str) -> list[str]:
        listing = (*command, "--quiet", "--filter", f"label={label}")
        return docker(*listing, goal="list what is left").split()

    for wait in REMOVE_WAITS:
        containers, networks = left("container", "ls", "--all"), left("network", "ls")
        if not containers and not networks:
            return []
        for command, ids in ((("rm", "--force"), containers), (("network", "rm"), networks)):
            if ids:
                with suppress(UserError):
                    docker(*command, *ids, goal="remove what is left")
        time.sleep(wait)
    return [*left("container", "ls", "--all"), *left("network", "ls")]
