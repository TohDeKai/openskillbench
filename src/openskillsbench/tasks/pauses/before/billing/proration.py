from datetime import date

from billing import accounts, plans, tax
from billing.context import Context
from billing.money import portion
from billing.subscriptions import Subscription


def rest_of_period(subscription: Subscription, amount: int, day: date) -> int:
    """The part of an amount for the whole period that is for `day` and the days after it."""
    length = (subscription.period_end - subscription.period_start).days
    left = min(max((subscription.period_end - day).days, 0), length)
    return amount * left // length


def unused(ctx: Context, subscription: Subscription, day: date) -> int:
    """What the customer has paid, with tax, for the days they will not use from `day` on."""
    account = accounts.get(ctx, subscription.account_id)
    price = plans.get(subscription.plan).prices[account.currency] * subscription.seats
    left = rest_of_period(subscription, price - portion(price, subscription.discount), day)
    return left + tax.on(left, account.region)
