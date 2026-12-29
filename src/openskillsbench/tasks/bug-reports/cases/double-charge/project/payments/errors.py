class PaymentError(Exception):
    """Something that the website shows to the customer."""


class CardDeclined(PaymentError):
    pass


class ProviderDown(PaymentError):
    pass


class PaymentInProgress(PaymentError):
    """Another request for the same payment is busy. Ask again in a moment."""


class AlreadyRefunded(PaymentError):
    pass


class UnknownPayment(PaymentError):
    pass
