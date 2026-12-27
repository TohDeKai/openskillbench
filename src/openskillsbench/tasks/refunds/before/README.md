# Shop order service

Takes orders for a small online shop, charges the customer, and tracks stock.
Python 3.11 or later, standard library only.

```
python3 -m unittest
```

## How it works

- `shop/app.py` turns requests into calls to the functions in `shop/orders.py`.
- Amounts are whole cents and all times are UTC, unless a field says otherwise.
- Money moves first. If the payment provider refuses, the call stops there and
  the shop's records stay exactly as they were.
- Records are never deleted. A cancelled order stays in the store, marked as
  cancelled.
- One worker handles one request at a time, so the store needs no locks.

## Requests

| Route | Body | Who |
| --- | --- | --- |
| `POST /orders` | `customer`, `items`, `delivery`, `discount_percent` | anyone on staff |
| `POST /orders/ship` | `order_id` | anyone on staff |
| `POST /orders/cancel` | `order_id` | support or higher |

`items` maps a product code to a quantity, such as `{"mug": 2}`.

## Reports

`monthly_revenue` adds up the orders placed in a month, without the cancelled
ones.
