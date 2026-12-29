"""Where an invoice is addressed to, for customers whose bookkeeper wants more than a name."""

from dataclasses import dataclass

from billing import accounts, audit
from billing.context import Context
from billing.errors import Invalid

LONGEST_LINE = 80


@dataclass(frozen=True)
class Address:
    company: str
    street: str
    postcode: str
    city: str
    tax_number: str = ""

    def lines(self) -> tuple[str, ...]:
        place = f"{self.postcode} {self.city}".strip()
        number = f"Tax number {self.tax_number}" if self.tax_number else ""
        return tuple(line for line in (self.company, self.street, place, number) if line)


def save(ctx: Context, account_id: int, address: Address, actor: str) -> Address:
    if not address.company or not address.city:
        raise Invalid("An address needs a company and a city at least.")
    if any(len(line) > LONGEST_LINE or "\n" in line for line in address.lines()):
        raise Invalid(f"A line of an address has at most {LONGEST_LINE} characters.")
    ctx.db.execute(
        "INSERT INTO addresses (account_id, company, street, postcode, city, tax_number) "
        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (account_id) DO UPDATE SET "
        "company = excluded.company, street = excluded.street, postcode = excluded.postcode, "
        "city = excluded.city, tax_number = excluded.tax_number",
        (
            accounts.get(ctx, account_id).id,
            address.company,
            address.street,
            address.postcode,
            address.city,
            address.tax_number,
        ),
    )
    audit.write(ctx, actor, "account.address_changed", account_id)
    return address


def of_account(ctx: Context, account_id: int) -> Address | None:
    row = ctx.db.execute(
        "SELECT company, street, postcode, city, tax_number FROM addresses WHERE account_id = ?",
        (account_id,),
    ).fetchone()
    return Address(**dict(row)) if row else None
