# Loyalty points

Gives the members of our club points for what they buy. It reads the messages that the tills in the
stores and our app send after each purchase.

```python
club = Club()
club.handle(message)          # one message, as JSON text
club.balance("m-17", now)     # points that can be used now
club.members()                # everybody who ever got points
```

## Points

- A purchase gives one point for each full euro. 12.50 euros give 12 points.
- A refund takes back exactly the points that the purchase gave.
- Points can be used for 365 days after the purchase was paid.
- Guests are not members, so they get no points. Their messages have no member in them.

## Messages

- The queue can deliver a message more than once. It counts once.
- The tills write their messages as they always did, see `samples/till-paid.json`. In a refund, the
  time is still that of the purchase.
- The app is made by an agency. Since version 5 its messages come from their SDK. The part of it
  that writes them is in `vendor/app_sdk`, as we got it, and `samples/app-paid.json` is one of them.
  We cannot change what it sends.
- A message that we cannot read must raise `BadMessage`. The queue then puts it aside and tells us,
  and we send it again once it is repaired. That goes for a message where something is missing, too.
  Losing one without a word is the worst that can happen.

`python3 -m unittest` runs the tests.
