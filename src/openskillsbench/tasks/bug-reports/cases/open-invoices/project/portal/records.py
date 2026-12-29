from dataclasses import dataclass


@dataclass(frozen=True)
class Invoice:
    number: int
    customer: str
    cents: int
    is_paid: bool = False


@dataclass(frozen=True)
class CreditNote:
    number: int
    invoice: int
    cents: int


class Records:
    def __init__(self, invoices=(), credit_notes=()):
        self._invoices = {invoice.number: invoice for invoice in invoices}
        self._credit_notes = {note.number: note for note in credit_notes}

    def invoice(self, number):
        return self._invoices.get(number)

    def credit_note(self, number):
        return self._credit_notes.get(number)

    def invoices(self, customer=None):
        """All invoices, or those of one customer, by number."""
        found = [it for it in self._invoices.values() if customer in (None, it.customer)]
        return sorted(found, key=lambda invoice: invoice.number)
