from billing.errors import Invalid
from billing.money import portion

# In basis points. Regions outside these pay no tax to us.
RATES = {
    "DE": 1900,
    "ES": 2100,
    "FR": 2000,
    "GB": 2000,
    "JP": 1000,
    "NZ": 1500,
    "PT": 2300,
}
UNTAXED = frozenset({"US", "CA", "SG", "CH"})


def check_region(region: str) -> str:
    if region not in RATES and region not in UNTAXED:
        raise Invalid(f"We do not sell in {region!r} yet.")
    return region


def on(amount: int, region: str) -> int:
    return portion(amount, RATES.get(region, 0))
