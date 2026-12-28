"""Adding many members at once, from a file that someone saved from a spreadsheet."""

import csv
import io
from dataclasses import dataclass

from billing import accounts, members
from billing.context import Context
from billing.errors import Invalid
from billing.members import Role

MOST_ROWS = 1000


@dataclass(frozen=True)
class Outcome:
    added: int
    known_already: int
    # The number of the line in the file, and what is wrong with it.
    problems: tuple[tuple[int, str], ...]


def add_members(ctx: Context, account_id: int, text: str, actor: str) -> Outcome:
    """Add everyone with a good address, and say which lines were left out and why."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if "email" not in {(name or "").strip().lower() for name in reader.fieldnames or ()}:
        raise Invalid("The first line must name the columns, and one of them must be `email`.")
    known = {member.email for member in members.of_account(ctx, account_id)}
    added, repeated, problems = 0, 0, []
    for count, row in enumerate(reader, start=1):
        if count > MOST_ROWS:
            raise Invalid(f"A file has at most {MOST_ROWS} people.")
        cells = {(name or "").strip().lower(): value for name, value in row.items()}
        try:
            email = accounts.check_email(str(cells["email"] or ""))
            role = _role(cells.get("role"))
        except Invalid as error:
            problems.append((reader.line_num, str(error)))
            continue
        if email in known:
            repeated += 1
            continue
        members.invite(ctx, account_id, email, role, actor)
        known.add(email)
        added += 1
    return Outcome(added, repeated, tuple(problems))


def _role(text: object) -> Role:
    name = str(text or Role.MEMBER).strip().lower()
    if name not in set(Role):
        raise Invalid(f"There is no role called {name!r}.")
    return Role(name)
