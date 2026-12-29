"""The text that says where the next page begins."""

import base64
import json


class BadCursor(ValueError):
    pass


def write_cursor(created_at):
    return base64.urlsafe_b64encode(json.dumps(created_at).encode()).decode()


def read_cursor(text):
    try:
        found = json.loads(base64.urlsafe_b64decode(text.encode()))
    except ValueError as error:
        raise BadCursor(f"This is not one of our cursors: {text!r}") from error
    if type(found) is not int:
        raise BadCursor(f"This is not one of our cursors: {text!r}")
    return found
