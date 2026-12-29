# Customer portal

Here our customers find their invoices.

```python
portal = Portal(records, sessions, outbox)
portal.handle(Request("GET", "/invoices/4711", token="t-ana"))     # Response(status, body)
```

| Request | Answer |
| --- | --- |
| `GET /invoices` | The invoices, by number. |
| `GET /invoices/4711` | One invoice. |
| `GET /invoices/4711/pdf` | The same as a document. |
| `POST /invoices/4711/send` | Sends it to the address in `body["to"]`, and answers 202. |
| `GET /credit-notes/88` | A credit note, which belongs to an invoice. |
| `GET /balance` | What is still to be paid, in cents. |

- Without a valid token the answer is 401.
- A customer company can only get at what belongs to it. For everything else the answer is exactly
  the one for a number that does not exist. Otherwise people could find out which numbers there are.
- Our staff can get at everything. With `?customer=sol` they see the list and the balance of one
  company, without it those of all. From customers, `?customer=` is ignored.
- To help somebody on the phone, staff can look at the portal as a customer sees it. For that they
  send the header `X-View-As: sol`. They then get exactly what that company would get, no more and
  no less. From customers, the header is ignored.

`python3 -m unittest` runs the tests.
