class SavedCarts:
    """The carts of all accounts."""

    def __init__(self):
        self._carts = {}

    def load(self, user):
        return self._carts.get(user, {})

    def save(self, user, cart):
        self._carts[user] = cart
