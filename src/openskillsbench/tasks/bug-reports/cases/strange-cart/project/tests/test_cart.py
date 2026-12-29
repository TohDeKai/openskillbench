import unittest

from cart import CartService, SavedCarts, Summary

PRICES = {"lamp": 4990, "chair": 8900}


class CartTest(unittest.TestCase):
    def setUp(self):
        self.shop = CartService(SavedCarts(), PRICES)

    def test_adding_and_removing(self):
        self.shop.add("s1", "lamp", 2)
        self.shop.add("s1", "chair")
        self.shop.remove("s1", "lamp")

        self.assertEqual(self.shop.items("s1"), {"chair": 1})

    def test_the_summary_follows_the_cart(self):
        self.shop.add("s1", "lamp", 2)
        self.assertEqual(self.shop.summary("s1"), Summary(2, 9980))

        self.shop.add("s1", "chair")
        self.assertEqual(self.shop.summary("s1"), Summary(3, 18880))

    def test_what_a_guest_chose_goes_into_the_account(self):
        self.shop.log_in("s1", "ana")
        self.shop.add("s1", "chair")
        self.shop.add("s2", "lamp")
        self.shop.log_in("s2", "ana")

        self.assertEqual(self.shop.items("s2"), {"chair": 1, "lamp": 1})

    def test_the_cart_of_an_account_is_kept(self):
        self.shop.log_in("s1", "ana")
        self.shop.add("s1", "chair")
        self.shop.log_out("s1")

        self.shop.log_in("s2", "ana")
        self.assertEqual(self.shop.items("s2"), {"chair": 1})

    def test_two_guests_have_their_own_carts(self):
        self.shop.add("s1", "lamp")

        self.assertEqual(self.shop.items("s2"), {})

    def test_checking_out_empties_the_cart(self):
        self.shop.add("s1", "lamp")

        self.assertEqual(self.shop.check_out("s1"), {"lamp": 1})
        self.assertEqual(self.shop.items("s1"), {})


if __name__ == "__main__":
    unittest.main()
