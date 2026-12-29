# Offers

Gives each customer one of the offers of a campaign, to find out which one works best.

```python
campaigns = load_campaigns("campaigns.json")

offer = offer_for("c-1001", campaigns["spring"])      # Offer(name="ten", percent=10)
price_for("c-1001", campaigns["spring"], 4990)        # 4491
```

- A customer has the same offer for the whole campaign, on every page and at the checkout. Who has
  which offer is not saved anywhere.
- The offers of a campaign are shared out evenly. With three offers, each one goes to about a third
  of the customers.
- Campaigns do not depend on each other. Of the people with the best offer in spring, only about a
  third have the best one in summer.
- The marketing team writes `campaigns.json` by hand. Sometimes an offer is in a list twice. It
  counts once.
- The code runs in several processes on several servers. We do not choose how those are started.

`python3 -m unittest` runs the tests.
