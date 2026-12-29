import json
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Offer:
    name: str
    percent: int


@dataclass(frozen=True)
class Campaign:
    name: str
    until: date
    offers: tuple[Offer, ...]


def load_campaigns(path):
    with open(path, encoding="utf-8") as file:
        found = json.load(file)
    return {name: _campaign(name, about) for name, about in found.items()}


def _campaign(name, about):
    # A set, because the same offer can be in the list twice.
    offers = {Offer(it["name"], it["percent"]) for it in about["offers"]}
    if not offers:
        raise ValueError(f"The campaign {name} has no offers.")
    return Campaign(name, date.fromisoformat(about["until"]), tuple(offers))
