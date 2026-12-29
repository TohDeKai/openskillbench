def offer_for(customer, campaign):
    """The offer of this customer in this campaign."""
    return campaign.offers[_number(customer, campaign.name) % len(campaign.offers)]


def _number(customer, campaign):
    """A number that looks random, but is always the same for a customer in a campaign."""
    return abs(hash((customer, campaign)))
