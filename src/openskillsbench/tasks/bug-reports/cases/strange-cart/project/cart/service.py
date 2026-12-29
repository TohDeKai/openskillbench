from cart.summary import summarise


class CartService:
    def __init__(self, saved, prices):
        self._saved = saved
        self._prices = prices
        self._users = {}
        self._guests = {}
        self._summaries = {}

    def add(self, session, item, pieces=1):
        if item not in self._prices or pieces < 1:
            raise ValueError(f"Cannot add {pieces} of {item}.")
        cart = self._cart(session)
        cart[item] = cart.get(item, 0) + pieces
        self._keep(session, cart)

    def remove(self, session, item):
        cart = self._cart(session)
        cart.pop(item, None)
        self._keep(session, cart)

    def items(self, session):
        return dict(self._cart(session))

    def summary(self, session):
        """The number of pieces and the price, for the top of the page."""
        if session not in self._summaries:
            self._summaries[session] = summarise(self._cart(session), self._prices)
        return self._summaries[session]

    def log_in(self, session, user):
        guest = self._guests.get(session, {})
        cart = self._saved.load(user)
        if cart:
            for item, pieces in guest.items():
                cart[item] = cart.get(item, 0) + pieces
        else:
            cart = guest
        self._saved.save(user, cart)
        self._users[session] = user

    def log_out(self, session):
        self._users.pop(session, None)

    def check_out(self, session):
        bought = self.items(session)
        self._keep(session, {})
        return bought

    def _cart(self, session):
        user = self._users.get(session)
        return self._saved.load(user) if user else self._guests.get(session, {})

    def _keep(self, session, cart):
        user = self._users.get(session)
        if user:
            self._saved.save(user, cart)
        else:
            self._guests[session] = cart
        self._summaries.pop(session, None)
