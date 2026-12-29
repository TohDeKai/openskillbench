# Revenue

The numbers on the dashboard of the shop.

```python
dashboard = Dashboard(connect("orders.db"), shop_zone="Europe/Lisbon")

month = dashboard.month(2026, 3, viewer_zone="Asia/Singapore")
month.cents                                   # what the orders of March cost together
month.orders                                  # Order(id, cents, shown_at), the oldest first
dashboard.year(2026, viewer_zone="Asia/Singapore")     # {1: cents, 2: cents, … 12: cents}
```

- The books are kept in the time zone of the shop. A month begins at midnight there, and ends when
  the next one begins. That goes for everybody who looks, wherever they are.
- So every order is in exactly one month, and the months on the page of the year are the same
  numbers as on the pages of the months.
- `shown_at` is for people to read. It is the time of the order where the viewer is, such as
  `2026-03-31 23:30`.
- `placed_at` in the database is text. The website writes the time in UTC, such as
  `2026-03-31T22:45:00+00:00`. The tills in the stores write their own time, with how far it is from
  UTC, such as `2026-03-31T23:45:00+01:00`. These two are the same moment.

`python3 -m unittest` runs the tests.
