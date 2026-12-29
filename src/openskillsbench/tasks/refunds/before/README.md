# Shop order service

Takes orders for a small online shop, charges the customer, and keeps the stock
and the books. Python 3.11 or later, standard library only.

```
python3 -m unittest
```

## How it works

- `shop/app.py` turns requests into calls to the functions in `shop/orders.py`.
- `shop/store.py` holds everything the shop keeps. Each part has a file of its
  own, and the rules for a part are written in its file.
- Amounts are whole cents. Times are kept in UTC.
- Money moves first. Nothing is recorded until the payment provider has said
  yes. When a request fails, staff send the same request again.
- Records are never deleted. A cancelled order stays in the store, marked as
  cancelled.
- One worker handles one request at a time, so the store needs no locks.

## Requests

| Route | Body | Who |
| --- | --- | --- |
| `POST /orders` | `customer`, `items`, `delivery`, `coupon` | anyone on staff |
| `POST /orders/ship` | `order_id` | anyone on staff |
| `POST /orders/cancel` | `order_id` | support or higher |
| `GET /orders/slip` | `order_id` | anyone on staff |
| `GET /stock/reorder` | `keep` | anyone on staff |

`items` maps a product code to a quantity, such as `{"mug": 2}`. `coupon` can be
left out.

## Reports

- `monthly_revenue` adds up the books for a month: what came in, less what went
  back out.
- `best_sellers` lists the products that sold most.
