from __future__ import annotations

import shlex


def to_type(*words: str) -> str:
    """The whole command to type, so that it can be copied from a message as it is."""
    return shlex.join(("uv", "run", "openskillsbench", *words))
