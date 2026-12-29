"""Amounts are whole numbers of the currency's smallest unit, such as cents or yen."""

DECIMALS = {"USD": 2, "EUR": 2, "GBP": 2, "JPY": 0}
SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}

WHOLE = 10_000


def portion(amount: int, basis_points: int) -> int:
    """A part of an amount, rounded half up. 100 basis points are 1 percent."""
    return (amount * basis_points + WHOLE // 2) // WHOLE


def show(amount: int, currency: str) -> str:
    decimals = DECIMALS[currency]
    sign = "-" if amount < 0 else ""
    whole, rest = divmod(abs(amount), 10**decimals)
    digits = f"{whole:,}" + (f".{rest:0{decimals}d}" if decimals else "")
    return f"{sign}{SYMBOLS[currency]}{digits}"


def plain(amount: int, currency: str) -> str:
    """An amount as spreadsheets like it: no symbol and no thousands separator."""
    decimals = DECIMALS[currency]
    sign = "-" if amount < 0 else ""
    whole, rest = divmod(abs(amount), 10**decimals)
    return f"{sign}{whole}" + (f".{rest:0{decimals}d}" if decimals else "")
