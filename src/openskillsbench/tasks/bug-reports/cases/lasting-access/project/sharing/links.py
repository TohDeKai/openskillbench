import secrets
from dataclasses import dataclass

SECONDS = 60 * 60


class NoAccess(Exception):
    """This person may not open this document."""


class LinkEnded(Exception):
    """This link does not work, or not any more."""


@dataclass(frozen=True)
class Link:
    document: str
    person: str
    ends_at: float


class Links:
    def __init__(self, clock):
        self._clock = clock
        self._links = {}

    def make(self, document, person):
        text = secrets.token_urlsafe()
        self._links[text] = Link(document, person, self._clock() + SECONDS)
        return text

    def find(self, text):
        link = self._links.get(text)
        if link is None or self._clock() >= link.ends_at:
            raise LinkEnded("This link does not work any more.")
        return link
