from offers.choice import offer_for


def price_for(customer, campaign, cents):
    """The price of something for this customer, in cents."""
    percent = offer_for(customer, campaign).percent
    return cents - round(cents * percent / 100)
