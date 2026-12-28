"""Who did what. Support reads this when a customer asks what happened."""

from dataclasses import dataclass

from billing.context import Context
from billing.db import insert


@dataclass(frozen=True)
class Entry:
    actor: str
    action: str
    detail: str
    done_at: str


def write(ctx: Context, actor: str, action: str, account_id: int, detail: str = "") -> None:
    insert(
        ctx.db,
        "audit",
        actor=actor,
        action=action,
        account_id=account_id,
        detail=detail,
        done_at=ctx.clock.now(),
    )


def read(ctx: Context, account_id: int, limit: int = 50) -> list[Entry]:
    rows = ctx.db.execute(
        "SELECT * FROM audit WHERE account_id = ? ORDER BY id DESC LIMIT ?", (account_id, limit)
    )
    return [Entry(row["actor"], row["action"], row["detail"], row["done_at"]) for row in rows]
