import unittest

from cart import CartService, SavedCarts, Summary

PRICES = {"lamp": 4990, "chair": 8900, "table": 24900}


class CartCheck(unittest.TestCase):
    def setUp(self):
        self.shop = CartService(SavedCarts(), PRICES)

    def assert_cart(self, session, **items):
        self.assertEqual(self.shop.items(session), items)
        cents = sum(PRICES[item] * pieces for item, pieces in items.items())
        summary = Summary(sum(items.values()), cents)
        self.assertEqual(self.shop.summary(session), summary, "The summary says something else.")

    def ana_was_here(self, session="tablet"):
        """Ana chooses a lamp as a guest, logs in for the first time, and adds a chair."""
        self.shop.add(session, "lamp")
        self.shop.log_in(session, "ana")
        self.shop.add(session, "chair")

    def test_the_next_guest_starts_with_an_empty_cart(self):
        """After somebody logs out, the next guest sees an empty cart."""
        self.ana_was_here()
        self.shop.log_out("tablet")

        self.assert_cart("tablet")

    def test_logging_in_after_somebody_else(self):
        """Somebody who logs in after another person gets nothing from that cart."""
        self.ana_was_here()
        self.shop.log_out("tablet")
        self.shop.log_in("tablet", "rui")
        self.assert_cart("tablet")

        self.shop.add("tablet", "table")
        self.assert_cart("tablet", table=1)
        self.shop.log_in("phone", "ana")
        self.assert_cart("phone", lamp=1, chair=1)

    def test_switching_accounts(self):
        """Switching from one account to the other and back mixes nothing."""
        self.ana_was_here()
        self.shop.log_in("tablet", "rui")
        self.assert_cart("tablet")
        self.shop.add("tablet", "table", 2)

        self.shop.log_in("tablet", "ana")
        self.assert_cart("tablet", lamp=1, chair=1)
        self.shop.log_in("tablet", "rui")
        self.assert_cart("tablet", table=2)

    def test_logging_in_again(self):
        """Somebody who logs in again finds the same cart, and nothing in it twice."""
        self.ana_was_here()
        self.shop.log_in("tablet", "ana")
        self.assert_cart("tablet", lamp=1, chair=1)

        self.shop.log_out("tablet")
        self.shop.log_in("tablet", "ana")
        self.assert_cart("tablet", lamp=1, chair=1)

    def test_the_cart_of_an_account_stays(self):
        """What the next guest does changes nothing in the cart of the account."""
        self.ana_was_here()
        self.shop.log_out("tablet")
        self.shop.add("tablet", "table")
        self.assert_cart("tablet", table=1)
        self.shop.remove("tablet", "lamp")

        self.shop.log_in("phone", "ana")
        self.assert_cart("phone", lamp=1, chair=1)

    def test_what_a_guest_chose(self):
        """What a guest chose goes into the account at login, once."""
        self.ana_was_here()
        self.shop.log_out("tablet")
        self.shop.add("tablet", "lamp", 2)
        self.shop.log_in("tablet", "ana")

        self.assert_cart("tablet", lamp=3, chair=1)
        self.shop.log_in("tablet", "rui")
        self.assert_cart("tablet")

    def test_two_devices(self):
        """Two devices with the same account show the same cart and summary."""
        self.ana_was_here()
        self.shop.log_in("phone", "ana")
        self.assert_cart("phone", lamp=1, chair=1)
        self.assert_cart("tablet", lamp=1, chair=1)

        self.shop.add("phone", "table")
        self.shop.remove("phone", "lamp")
        self.assert_cart("tablet", chair=1, table=1)
        self.shop.check_out("tablet")
        self.assert_cart("phone")

    def test_nothing_comes_back_after_buying(self):
        """What was bought does not come back into the cart."""
        self.ana_was_here()
        self.assertEqual(self.shop.check_out("tablet"), {"lamp": 1, "chair": 1})
        self.shop.log_out("tablet")
        self.assert_cart("tablet")
        self.shop.log_in("tablet", "ana")

        self.assert_cart("tablet")
