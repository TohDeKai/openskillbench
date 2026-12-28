from collections.abc import Mapping
from dataclasses import dataclass

from billing.errors import Invalid


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    months: int
    # For one seat, for one period.
    prices: Mapping[str, int]
    features: tuple[str, ...]
    # Uploads that one seat may make in one period, and the price of 100 more.
    uploads: int
    extra_uploads: Mapping[str, int]
    trial_days: int = 0


_BASIC = ("maps", "photos")
_TEAM = (*_BASIC, "sharing", "offline")
_BUSINESS = (*_TEAM, "api", "sso")

PLANS = {
    plan.code: plan
    for plan in (
        Plan(
            code="solo",
            name="Solo",
            months=1,
            prices={"USD": 1200, "EUR": 1100, "GBP": 1000, "JPY": 1800},
            features=_BASIC,
            uploads=500,
            extra_uploads={"USD": 200, "EUR": 200, "GBP": 150, "JPY": 300},
            trial_days=14,
        ),
        Plan(
            code="team",
            name="Team",
            months=1,
            prices={"USD": 2500, "EUR": 2300, "GBP": 2100, "JPY": 3800},
            features=_TEAM,
            uploads=2000,
            extra_uploads={"USD": 150, "EUR": 150, "GBP": 125, "JPY": 220},
            trial_days=14,
        ),
        Plan(
            code="team-yearly",
            name="Team, yearly",
            months=12,
            prices={"USD": 27000, "EUR": 24000, "GBP": 22800, "JPY": 40800},
            features=_TEAM,
            uploads=24000,
            extra_uploads={"USD": 150, "EUR": 150, "GBP": 125, "JPY": 220},
        ),
        Plan(
            code="business",
            name="Business",
            months=1,
            prices={"USD": 6000, "EUR": 5500, "GBP": 5000, "JPY": 9000},
            features=_BUSINESS,
            uploads=10000,
            extra_uploads={"USD": 100, "EUR": 100, "GBP": 80, "JPY": 150},
        ),
        Plan(
            code="business-yearly",
            name="Business, yearly",
            months=12,
            prices={"USD": 64800, "EUR": 60000, "GBP": 54000, "JPY": 97200},
            features=_BUSINESS,
            uploads=120000,
            extra_uploads={"USD": 100, "EUR": 100, "GBP": 80, "JPY": 150},
        ),
    )
}


def get(code: str) -> Plan:
    if code not in PLANS:
        raise Invalid(f"There is no plan called {code!r}.")
    return PLANS[code]


def monthly(plan: Plan, currency: str) -> int:
    """What one seat comes to in a month."""
    return plan.prices[currency] // plan.months
