# Events

*From the documentation of the card company, version 2026-04.*

We send an event to your address whenever something happens to a payment.

```json
{"id": "evt_81", "type": "payment.succeeded", "payment": "pay_52", "created": 1774951200}
```

| Type | What it means |
| --- | --- |
| `payment.processing` | The bank of the customer is looking at the payment. |
| `payment.succeeded` | The money is yours. This is final. |
| `payment.failed` | No money was moved. This is final. |

- We send events as soon as something happens, from several of our data centres.
- Each event is sent at least once. The same event can come twice, with the same `id`.
- We do not promise an order. `created` has whole seconds only.
- Answer with 200 when you have dealt with an event. After any other answer we send it again, in 1
  minute, 5 minutes, 30 minutes, and then every hour for 3 days.
- Some of the banks answer in a few milliseconds.
