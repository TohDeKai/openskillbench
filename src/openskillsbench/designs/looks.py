"""Opens a finished page in a sealed container, checks it, and saves the pictures to judge."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import subprocess
from contextlib import suppress
from dataclasses import asdict, fields
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer
from typing import Any

from openskillsbench.docker import attach, docker, pack, pipe, remove_labelled
from openskillsbench.model import Look, UserError
from openskillsbench.runs import write_file
from openskillsbench.sandbox import BROWSER, HARDENING, REVIEW_LABEL, RUN_LABEL, ensure_image

PICTURES = ("laptop", "phone", "small")
LOOK_SECONDS = 90.0
MAX_REPORT_BYTES = 100 * 1024 * 1024
READY = b"ready\n"
MISSING = Look(shown=False)
LOOKER = hashlib.sha256(
    b"".join((BROWSER / name).read_bytes() for name in ("browser.mjs", "look.mjs", "fonts.css"))
).hexdigest()


def look_at(attempt: Path, run_id: str, key: str | None = None) -> Look:
    """Look at the page saved in this folder, or give what the same checks found before."""
    page = attempt / "index.txt"
    text = page.read_text("utf-8") if page.exists() else ""
    if not text.strip():
        return MISSING
    if saved := _saved(attempt):
        return saved
    report = _report(_open(text, run_id))
    look = MISSING if report is None else _look(report)
    if report is not None:
        for name in PICTURES:
            write_file(attempt / f"{name}.webp", report["pictures"][name], key)
    data = json.dumps({"looker": LOOKER, **asdict(look)}, indent=2) + "\n"
    write_file(attempt / "look.json", data.encode(), key)
    return look


def _saved(attempt: Path) -> Look | None:
    try:
        data = json.loads((attempt / "look.json").read_bytes())
        look = _look(data)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    pictures = all((attempt / f"{name}.webp").exists() for name in PICTURES)
    return look if data.get("looker") == LOOKER and (pictures or not look.shown) else None


def _look(data: dict[str, Any]) -> Look:
    return Look(**{"shown": True, **{f.name: data[f.name] for f in fields(Look) if f.name in data}})


def _open(page: str, run_id: str) -> bytes:
    name = f"openskillsbench-{run_id}-look-{secrets.token_hex(4)}"
    try:
        docker(
            *("create", "--name", name, *HARDENING, "--network", "none", "--log-driver", "none"),
            *("--label", f"{RUN_LABEL}={run_id}", "--label", f"{REVIEW_LABEL}={name}"),
            *("--user", "looker", ensure_image(browser=True)),
            *("node", "/opt/look/look.mjs", "/page/index.html"),
            goal="create the page checker",
        )
        with TemporaryDirectory(prefix="openskillsbench-") as folder:
            Path(folder).chmod(0o755)
            (Path(folder) / "index.html").write_text(page, "utf-8", "replace")
            files = pack(Path(folder), "page")
        docker("cp", "-", f"{name}:/", stdin=files, goal="copy in the page")
        with attach("start", "--attach", name, stderr=subprocess.DEVNULL) as process:
            alarm = Timer(LOOK_SECONDS, process.kill)
            alarm.start()
            try:
                if pipe(process.stdout).readline(MAX_REPORT_BYTES) != READY:
                    raise UserError("The page checker did not start. Run the same command again.")
                return pipe(process.stdout).readline(MAX_REPORT_BYTES)
            finally:
                alarm.cancel()
                process.kill()
    finally:
        with suppress(UserError):
            remove_labelled(f"{REVIEW_LABEL}={name}")


def _report(line: bytes) -> dict[str, Any] | None:
    """Take only what has the right form, because the page was open next to what wrote this."""
    try:
        data = json.loads(line)
        kinds = {"sideways": bool, "faint": int, "errors": int, "outside": int}
        if any(type(data[name]) is not kind for name, kind in kinds.items()):
            return None
        pictures = {it: base64.b64decode(data["pictures"][it], validate=True) for it in PICTURES}
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    if not all(picture[:4] == b"RIFF" for picture in pictures.values()):
        return None
    return {**{name: data[name] for name in kinds}, "pictures": pictures}
