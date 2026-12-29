# Stock

Knows how many pieces of each item are in each warehouse. The people in the warehouses use it all
day, on their handheld scanners.

```python
journal = Journal(save)
service = StockService(["Porto", "Lisbon", "Faro"], journal)

service.receive("Porto", "lamp", 10)
service.move("lamp", "Porto", "Lisbon", 3)
service.count("Porto", "lamp")   # 7
service.totals()                 # {"lamp": 10}
month_report(service, journal)   # Report(lines=..., counts=...)
```

## Rules

- Every scanner has a thread of its own, so all of this happens at the same time. A request may wait
  a moment for others. It never fails, or has to be sent again, because others are busy.
- A move happens as a whole or not at all. If there are not enough pieces, it raises `NotEnough`
  and nothing changes.
- A piece is always in exactly one warehouse. `totals` never misses pieces that are being moved, and
  never counts them twice.
- Moving something to the warehouse where it already is changes no count. People do this by mistake.
- The journal gets a `Line` for each change of a count, so a move writes two. It calls `save(line)`
  for each one, which writes it to a disk and can be slow.
- The month report is for the accountant and has to be exact: its counts are what you get when you
  add up its lines.

`python3 -m unittest` runs the tests.
