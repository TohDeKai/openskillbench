# Orders

Takes orders and follows their payments.

```python
shop = Shop("shop.db", provider, send_receipt)

order = shop.place_order(4990)
shop.pay(order)
shop.status(order)            # "processing"
shop.handle_event(event)      # 200, the answer to the card company
shop.status(order)            # "paid"
```

- `provider.create_payment(order, cents)` starts a payment at the card company and returns its
  number. How it went comes later, as events. `docs/card-company.md` says how those work.
- The status of an order is `new`, `processing`, `paid` or `failed`. An order that was paid stays
  paid.
- A customer can pay again after a payment failed. That is a new payment, for the same order.
- `send_receipt(order, cents)` sends an email. Each order that is paid gets one receipt.
- The website and the events are handled by different processes, with the same database file.
- `handle_event` returns the HTTP status for the card company. If it raises, the web server answers
  with 500.

`python3 -m unittest` runs the tests.
