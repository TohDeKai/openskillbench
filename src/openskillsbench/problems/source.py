"""The file that problems come from. Each user downloads it, so it is not in this repository."""

from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from openskillsbench import to_type
from openskillsbench.model import UserError

DOWNLOAD_SECONDS = 60


@dataclass(frozen=True, slots=True)
class Source:
    name: str
    address: str
    sha256: str
    bytes: int

    @property
    def megabytes(self) -> str:
        return f"{self.bytes / 1_000_000:.0f} MB"

    @property
    def file(self) -> Path:
        cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
        return Path(cache) / "openskillsbench" / f"{self.sha256[:16]}.jsonl"


def read_source(source: Source, task_id: str) -> bytes:
    try:
        data = source.file.read_bytes()
    except FileNotFoundError:
        raise UserError(
            f"The problems are not on this computer yet. Get them with this command "
            f"({source.megabytes}, free):\n  {to_type('download', task_id)}"
        ) from None
    except OSError as error:
        raise UserError(f"{source.file} cannot be read: {error.strerror}.") from error
    if hashlib.sha256(data).hexdigest() != source.sha256:
        raise UserError(
            f"{source.file} is not the file this task was made for. Delete it, then run:\n"
            f"  {to_type('download', task_id)}"
        )
    return data


def download(source: Source) -> Path:
    """Fetch the file, and keep it only if it is exactly the one this task was made for."""
    if not source.address.startswith("https://"):
        raise UserError(f"{source.address} must start with https://.")
    target = source.file
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(f".{os.getpid()}.part")
    try:
        with (
            urlopen(source.address, timeout=DOWNLOAD_SECONDS) as reply,  # noqa: S310
            partial.open("wb") as file,
        ):
            shutil.copyfileobj(reply, file)
        with partial.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if digest != source.sha256:
            raise UserError(
                f"The file at {source.address} is not the one this task was made for, so it was "
                "not kept."
            )
        partial.replace(target)
    except (URLError, TimeoutError, ConnectionError, HTTPException) as error:
        raise UserError(f"The download from {source.address} failed: {error}.") from error
    except OSError as error:
        raise UserError(f"{target} cannot be saved: {error.strerror}.") from error
    finally:
        partial.unlink(missing_ok=True)
    return target
