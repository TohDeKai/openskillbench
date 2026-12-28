"""Notes that support staff leave for each other on an account."""

from dataclasses import dataclass

from billing import accounts
from billing.context import Context
from billing.db import insert
from billing.errors import Invalid

LONGEST = 2000


@dataclass(frozen=True)
class Comment:
    author: str
    text: str
    written_at: str


def add(ctx: Context, account_id: int, author: str, text: str) -> None:
    if not text.strip() or len(text) > LONGEST:
        raise Invalid(f"A comment has 1 to {LONGEST} characters.")
    insert(
        ctx.db,
        "comments",
        account_id=accounts.get(ctx, account_id).id,
        author=author,
        text=text.strip(),
        written_at=ctx.clock.now(),
    )


def read(ctx: Context, account_id: int) -> list[Comment]:
    rows = ctx.db.execute("SELECT * FROM comments WHERE account_id = ? ORDER BY id", (account_id,))
    return [Comment(row["author"], row["text"], row["written_at"]) for row in rows]
