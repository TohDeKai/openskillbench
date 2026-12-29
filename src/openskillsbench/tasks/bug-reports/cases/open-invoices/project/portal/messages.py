from dataclasses import dataclass, field


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    token: str | None = None
    query: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)
    body: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Response:
    status: int
    body: object = None


NOT_FOUND = Response(404, {"error": "There is nothing here."})
NOT_LOGGED_IN = Response(401, {"error": "Please log in."})
