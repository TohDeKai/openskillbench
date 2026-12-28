# Fieldnote billing

Accounts, subscriptions, invoices and payments for Fieldnote. The app asks this service what a
customer may use, and customers manage their subscription through it.

Python 3.11 or later, SQLite, and nothing else.

```
python3 -m unittest
python3 -m billing --help
```

## Where things are

| | |
| --- | --- |
| `billing/api/` | Requests in, JSON out. [docs/api.md](docs/api.md) lists every route |
| `billing/server.py` | Speaks HTTP, and checks tokens and keys |
| `billing/jobs.py` | What runs every hour without anyone asking |
| `billing/subscriptions.py` | The subscription itself. `signup`, `changes`, `renewals`, `trials`, `dunning`, `pauses` and `cancellations` are what can happen to one |
| `billing/invoices.py`, `billing/payments.py` | Bills, and charging cards for them |
| `billing/plans.py` | What we sell, and for how much |
| `billing/entitlements.py` | What an account may use right now |
| `billing/documents.py`, `billing/addresses.py` | Invoices to print |
| `billing/keys.py` | Keys for customers' own programs |
| `billing/notices.py` | Emails to customers |
| `billing/webhooks.py` | Messages to customers' own systems |
| `billing/reports/`, `billing/exports.py` | Numbers and files for the team |
| `billing/schema.py` | The database |

## Good to know

- Customers pay ahead, for a month or a year at a time, for a number of seats.
- Customers can pause for one to three months. Nobody in the account can use Fieldnote then,
  and the days that were left are still there afterwards. The holding fee is paid ahead and
  kept, also when a customer comes back early.
- Work on one request happens in one transaction. If the card is declined, nothing else
  is kept either.
- `ctx.clock` is the only source of time, so tests can move it.
- `tests/world.py` has a small world to test in. `world.pass_days(30)` lets time go by, with
  the jobs running every day.

## Trying it out

Set `BILLING_DATABASE` to a file and `BILLING_SERVICE_TOKEN` to anything, and run
`python3 -m billing serve`. No money and no email leaves without `BILLING_LIVE=yes`. The sandbox
gateway takes any card, except the ones that end in `0002`.
