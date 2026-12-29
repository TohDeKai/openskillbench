# Payments

Takes the card payments of the shop. The website calls it when a customer presses “Pay”.

```python
service = PaymentService("payments.db", provider)
payment = service.pay(key, order_id, cents)
service.refund(payment.id)
```

## Paying

- The website makes a `key` each time the payment page is opened. If the customer presses the
  button again, or the browser sends the request again, the key is the same.
- `pay` returns a `Payment`. If the key was paid before, it returns that payment and moves no money.
- If another request with the same key is still busy, `pay` can wait for it or raise
  `PaymentInProgress`. The website then asks again.
- After `CardDeclined` or `ProviderDown` the customer can try again with the same key.
- Customers pay at the same time. One slow card must not hold up the others.

## Refunds

- `refund` gives the whole amount back, once. After that it raises `AlreadyRefunded`.
- After `ProviderDown` it can be tried again. While another refund of the same payment is busy, it
  can wait or raise `PaymentInProgress`.

## The card company

`provider` is the connection to the card company.

- `provider.charge(order_id, cents)` moves the money and returns the company’s reference. It takes
  up to 5 seconds. If it raises `CardDeclined` or `ProviderDown`, no money was moved.
- `provider.refund(reference)` moves it back. If it raises `ProviderDown`, no money was moved.
- The company does what it is asked, each time it is asked.

## Running it

Eight worker processes run this code on one server, behind a load balancer. They share the database
file, and nothing else. An update is copied over the old code and the workers start again. The
database stays as it is, with the payments of the last six years.

`python3 -m unittest` runs the tests.
