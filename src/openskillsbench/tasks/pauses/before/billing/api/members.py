from typing import Any

from billing import members, people_files
from billing.api import views
from billing.api.request import Request
from billing.context import Context
from billing.errors import Invalid
from billing.members import Role


def list_all(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return [views.member(found) for found in members.of_account(ctx, account_id)]


def invite(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    role = request.text("role", default=Role.MEMBER)
    if role not in set(Role):
        raise Invalid(f"There is no role called {role!r}.")
    return views.member(
        members.invite(ctx, account_id, request.text("email"), Role(role), request.caller.name)
    )


def add_from_file(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return vars(
        people_files.add_members(ctx, account_id, request.text("file"), request.caller.name)
    )


def give_seat(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return views.member(
        members.give_seat(ctx, account_id, request.ids["member"], request.caller.name)
    )


def take_seat(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return views.member(
        members.take_seat(ctx, account_id, request.ids["member"], request.caller.name)
    )


def remove(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    members.remove(ctx, account_id, request.ids["member"], request.caller.name)
    return {}
