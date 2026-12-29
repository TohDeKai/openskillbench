from typing import Any

from billing import addresses, documents, invoices
from billing.addresses import Address
from billing.api.request import Request
from billing.context import Context


def show_invoice(ctx: Context, request: Request) -> Any:
    invoice = invoices.get(ctx, request.ids["invoice"])
    request.for_account(invoice.account_id)
    return documents.render(ctx, invoice)


def save_address(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    address = Address(
        company=request.text("company"),
        street=request.text("street", default=""),
        postcode=request.text("postcode", default=""),
        city=request.text("city"),
        tax_number=request.text("tax_number", default=""),
    )
    return vars(addresses.save(ctx, account_id, address, request.caller.name))


def show_address(ctx: Context, request: Request) -> Any:
    found = addresses.of_account(ctx, request.for_account(request.ids["account"]))
    return vars(found) if found else None
