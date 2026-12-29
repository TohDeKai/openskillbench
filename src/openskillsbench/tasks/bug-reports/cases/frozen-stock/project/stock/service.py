from collections import Counter

from stock.journal import Line
from stock.shelf import Shelf


class NotEnough(Exception):
    """There are fewer pieces than someone wants to move."""


class UnknownWarehouse(Exception):
    pass


class StockService:
    def __init__(self, warehouses, journal):
        self._shelves = {name: Shelf(name) for name in warehouses}
        self._journal = journal

    def receive(self, warehouse, item, pieces):
        """Goods came in."""
        _check(pieces)
        shelf = self._shelf(warehouse)
        with shelf.lock:
            self._change(shelf, item, pieces)

    def move(self, item, source, target, pieces):
        _check(pieces)
        out_of, into = self._shelf(source), self._shelf(target)
        with out_of.lock:
            there = out_of.pieces(item)
            if there < pieces:
                raise NotEnough(f"{source} has {there} of {item}, not {pieces}.")
            self._change(out_of, item, -pieces)
            with into.lock:
                self._change(into, item, pieces)

    def count(self, warehouse, item):
        shelf = self._shelf(warehouse)
        with shelf.lock:
            return shelf.pieces(item)

    def counts(self):
        """What is in every warehouse at one moment."""
        shelves = list(self._shelves.values())
        for shelf in shelves:
            shelf.lock.acquire()
        try:
            return {shelf.warehouse: shelf.all() for shelf in shelves}
        finally:
            for shelf in shelves:
                shelf.lock.release()

    def totals(self):
        """How many pieces of each item there are, in all warehouses together."""
        total = Counter()
        for pieces in self.counts().values():
            total.update(pieces)
        return dict(total)

    def _change(self, shelf, item, pieces):
        shelf.change(item, pieces)
        self._journal.write(Line(item, shelf.warehouse, pieces))

    def _shelf(self, warehouse):
        if warehouse not in self._shelves:
            raise UnknownWarehouse(f"There is no warehouse {warehouse}.")
        return self._shelves[warehouse]


def _check(pieces):
    if pieces <= 0:
        raise ValueError("The number of pieces must be above zero.")
