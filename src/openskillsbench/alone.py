"""What every agent is told about working without a person: the same words for every setup.

Some skills tell the agent to ask the user something and wait. Nobody is there to answer, so an
agent that stops without its answer gets one reply, and then has to manage.
"""

from __future__ import annotations

from openskillsbench.model import WHOLE_PROJECT

NOBODY = "Nobody can answer questions, so decide for yourself what is not said here."
REPLY = "Nobody can answer. Decide for yourself what is still open, and finish the work."
# The sandbox writes this line between what the agent did before the reply and after it.
MARK = '{"type": "openskillsbench", "subtype": "told to go on"}'


def with_notice(prompt: str) -> str:
    return f"{prompt.rstrip()}\n\n{NOBODY}\n"


def reply(answer_file: str) -> str:
    is_project = answer_file == WHOLE_PROJECT
    done = "your changes to the project are" if is_project else f"`{answer_file}` is"
    return f"{REPLY} It is done when {done} saved."


def was_told(transcript: bytes) -> bool:
    return MARK.encode() in transcript.splitlines()
