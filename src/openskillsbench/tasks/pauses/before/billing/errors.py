"""Problems that are the caller's to solve. The API turns each into a status code."""


class BillingError(Exception):
    status = 400


class Invalid(BillingError):
    """The request does not make sense as it is."""


class CardDeclined(BillingError):
    status = 402


class Forbidden(BillingError):
    status = 403


class NotFound(BillingError):
    status = 404


class Conflict(BillingError):
    """The request makes sense, but not for something in this state."""

    status = 409
