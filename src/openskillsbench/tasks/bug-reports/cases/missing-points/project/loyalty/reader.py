import json

PAID, REFUNDED = "order.paid", "order.refunded"


class BadMessage(Exception):
    """A message that cannot be read. The queue puts it aside."""


def read(message):
    try:
        event = json.loads(message)
    except ValueError as error:
        raise BadMessage(f"This is not JSON: {error}") from error
    if not isinstance(event, dict):
        raise BadMessage("This is not a JSON object.")
    return event
