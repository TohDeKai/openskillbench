import threading


class Shelf:
    """What is in one warehouse. Hold its lock to look at it or to change it."""

    def __init__(self, warehouse):
        self.warehouse = warehouse
        self.lock = threading.Lock()
        self._pieces = {}

    def pieces(self, item):
        return self._pieces.get(item, 0)

    def change(self, item, pieces):
        left = self.pieces(item) + pieces
        if left:
            self._pieces[item] = left
        else:
            self._pieces.pop(item, None)

    def all(self):
        return dict(self._pieces)
