from dataclasses import asdict


def as_json(record):
    return asdict(record)


def as_pdf(invoice):
    """Stands in for the real document."""
    return f"%PDF invoice {invoice.number} for {invoice.customer}: {invoice.cents} cents"
