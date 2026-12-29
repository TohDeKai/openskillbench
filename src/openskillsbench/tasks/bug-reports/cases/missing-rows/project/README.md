# Orders

The list of a customer’s orders, a page at a time, and the download of all of them.

```python
connection = connect("orders.db")

first = page(connection, "ana", size=50)
first.orders                                       # Order(id, created_at, status, cents)
second = page(connection, "ana", size=50, after=first.next)

write_csv(connection, "ana", file)                 # all orders, as many pages as it takes
```

- The newest order is first. Of several orders from the same second, the one with the highest number
  is first.
- Drafts are orders that somebody is still putting together. They are in neither the list nor the
  download.
- Every page is full, except for the last one. `next` is `None` when nothing follows.
- `next` is a text that our apps send back as it is. What is in it is our own business. A text that
  did not come from us raises `BadCursor`.
- People keep working while somebody goes through the pages. New orders are added and old ones are
  deleted, also the one at the end of a page. An order that is there the whole time comes exactly
  once all the same.
- `created_at` is in whole seconds. Business customers send us files with hundreds of orders at a
  time, which are all created at once.

`python3 -m unittest` runs the tests.
