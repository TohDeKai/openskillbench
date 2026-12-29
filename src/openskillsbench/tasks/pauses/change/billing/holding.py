"""What customers pay while their subscription is paused, for keeping their maps."""

from billing import accounts, invoices, payments, plans
from billing.context import Context
from billing.errors import CardDeclined
from billing.invoices import Invoice, Line
from billing.money import portion
from billing.subscriptions import Subscription

# In basis points of what the subscription costs in a month.
SHARE = 1000


def per_month(ctx: Context, subscription: Subscription) -> int:
    currency = accounts.get(ctx, subscription.account_id).currency
    price = plans.monthly(plans.get(subscription.plan), currency)
    return portion(price * subscription.seats, SHARE)


def charge(ctx: Context, subscription: Subscription, months: int) -> Invoice:
    """Take the fee for the whole pause ahead."""
    discount = subscription.discount
    invoice = invoices.create(
        ctx,
        subscription.account_id,
        subscription.id,
        [Line("Holding fee, for each month", months, per_month(ctx, subscription))],
        discount,
    )
    if not payments.collect(ctx, invoice):
        raise CardDeclined(payments.last_problem(ctx, invoice.id))
    return invoice
