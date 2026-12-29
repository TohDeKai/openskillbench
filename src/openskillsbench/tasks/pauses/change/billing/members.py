"""The people in an account, and which of them have a seat."""

import sqlite3
from dataclasses import dataclass
from enum import StrEnum

from billing import accounts, audit, notices, subscriptions
from billing.context import Context
from billing.db import insert, update
from billing.errors import Conflict, NotFound
from billing.states import Status


class Role(StrEnum):
    OWNER = "owner"
    MEMBER = "member"


@dataclass(frozen=True)
class Member:
    id: int
    account_id: int
    email: str
    role: Role
    has_seat: bool


def _read(row: sqlite3.Row) -> Member:
    return Member(
        id=row["id"],
        account_id=row["account_id"],
        email=row["email"],
        role=Role(row["role"]),
        has_seat=bool(row["has_seat"]),
    )


def invite(ctx: Context, account_id: int, email: str, role: Role, actor: str) -> Member:
    address = accounts.check_email(email)
    if any(member.email == address for member in of_account(ctx, account_id)):
        raise Conflict(f"{address} is in this account already.")
    member_id = insert(ctx.db, "members", account_id=account_id, email=address, role=role)
    audit.write(ctx, actor, "member.invited", account_id, address)
    return get(ctx, account_id, member_id)


def get(ctx: Context, account_id: int, member_id: int) -> Member:
    row = ctx.db.execute(
        "SELECT * FROM members WHERE id = ? AND account_id = ?", (member_id, account_id)
    ).fetchone()
    if row is None:
        raise NotFound(f"There is no member {member_id} in this account.")
    return _read(row)


def of_account(ctx: Context, account_id: int) -> list[Member]:
    rows = ctx.db.execute(
        "SELECT * FROM members WHERE account_id = ? ORDER BY email", (account_id,)
    )
    return [_read(row) for row in rows]


def seats_used(ctx: Context, account_id: int) -> int:
    return sum(member.has_seat for member in of_account(ctx, account_id))


def give_seat(ctx: Context, account_id: int, member_id: int, actor: str) -> Member:
    member = get(ctx, account_id, member_id)
    if member.has_seat:
        return member
    subscription = subscriptions.current(ctx, account_id)
    if subscription is None:
        raise Conflict("This account has no subscription.")
    if subscription.status is Status.PAUSED:
        raise Conflict("Start the subscription again before giving out seats.")
    if seats_used(ctx, account_id) >= subscription.seats:
        raise Conflict("Every seat is in use. Add one first.")
    if subscription.next_seats and seats_used(ctx, account_id) >= subscription.next_seats:
        raise Conflict("This seat goes away at the next renewal. Keep it first.")
    update(ctx.db, "members", member.id, has_seat=True)
    notices.queue(
        ctx,
        account_id,
        "seat_given",
        f"seat-{member.id}-{ctx.clock.now():%Y%m%d%H%M%S}",
        account=accounts.get(ctx, account_id).name,
    )
    audit.write(ctx, actor, "member.seat_given", account_id, member.email)
    return get(ctx, account_id, member_id)


def take_seat(ctx: Context, account_id: int, member_id: int, actor: str) -> Member:
    member = get(ctx, account_id, member_id)
    update(ctx.db, "members", member.id, has_seat=False)
    audit.write(ctx, actor, "member.seat_taken", account_id, member.email)
    return get(ctx, account_id, member_id)


def remove(ctx: Context, account_id: int, member_id: int, actor: str) -> None:
    member = get(ctx, account_id, member_id)
    owners = [other for other in of_account(ctx, account_id) if other.role is Role.OWNER]
    if member.role is Role.OWNER and len(owners) == 1:
        raise Conflict("An account needs an owner. Make someone else one first.")
    ctx.db.execute("DELETE FROM members WHERE id = ?", (member.id,))
    audit.write(ctx, actor, "member.removed", account_id, member.email)


def take_all_seats(ctx: Context, account_id: int) -> None:
    ctx.db.execute("UPDATE members SET has_seat = 0 WHERE account_id = ?", (account_id,))
