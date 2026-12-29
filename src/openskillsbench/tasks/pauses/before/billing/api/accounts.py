from typing import Any

from billing import (
    accounts,
    audit,
    comments,
    credits,
    entitlements,
    invoices,
    privacy,
    subscriptions,
)
from billing.api import views
from billing.api.request import Request
from billing.context import Context


def open_account(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return views.account(
        accounts.open_account(
            ctx,
            name=request.text("name"),
            email=request.text("email"),
            currency=request.text("currency"),
            zone=request.text("zone"),
            region=request.text("region"),
        )
    )


def show(ctx: Context, request: Request) -> Any:
    account = accounts.get(ctx, request.for_account(request.ids["account"]))
    current = subscriptions.current(ctx, account.id)
    return {
        **views.account(account),
        "credit": credits.balance(ctx, account.id),
        "subscription": views.subscription(ctx, current) if current else None,
    }


def search(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return [views.account(found) for found in accounts.search(ctx, request.text("text"))]


def change_contact(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    name, email = request.text("name"), request.text("email")
    return views.account(accounts.change_contact(ctx, account_id, name, email, request.caller.name))


def change_card(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return views.account(
        accounts.change_card(ctx, account_id, request.text("card"), request.caller.name)
    )


def close(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return views.account(accounts.close(ctx, account_id, request.caller.name))


def list_invoices(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return [views.invoice(ctx, found) for found in invoices.of_account(ctx, account_id)]


def list_features(ctx: Context, request: Request) -> Any:
    return list(entitlements.features(ctx, request.for_account(request.ids["account"])))


def give_credit(ctx: Context, request: Request) -> Any:
    request.staff_only()
    account = accounts.get(ctx, request.ids["account"])
    amount = request.whole("amount", 1, 1_000_000)
    credits.give(ctx, account.id, amount, request.text("reason"))
    audit.write(ctx, request.caller.name, "account.credit_given", account.id, str(amount))
    return {"credit": credits.balance(ctx, account.id)}


def add_comment(ctx: Context, request: Request) -> Any:
    request.staff_only()
    comments.add(ctx, request.ids["account"], request.caller.name, request.text("text"))
    return list_comments(ctx, request)


def list_comments(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return [vars(found) for found in comments.read(ctx, request.ids["account"])]


def show_history(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return [vars(entry) for entry in audit.read(ctx, request.ids["account"])]


def show_personal_data(ctx: Context, request: Request) -> Any:
    return privacy.collect(ctx, request.for_account(request.ids["account"]))


def erase(ctx: Context, request: Request) -> Any:
    request.staff_only()
    privacy.erase(ctx, request.ids["account"], request.caller.name)
    return {}
