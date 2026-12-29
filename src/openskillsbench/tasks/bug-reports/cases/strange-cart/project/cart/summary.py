from dataclasses import dataclass


@dataclass(frozen=True)
class Summary:
    pieces: int
    cents: int


def summarise(cart, prices):
    return Summary(
        pieces=sum(cart.values()),
        cents=sum(prices[item] * pieces for item, pieces in cart.items()),
    )
