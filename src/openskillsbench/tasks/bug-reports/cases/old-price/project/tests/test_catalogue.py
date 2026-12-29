import unittest
from dataclasses import replace

from catalogue import Cache, Catalogue, Database, Product

OAK = Product("oak-table", "Oak table", "tables", 24000)
PINE = Product("pine-table", "Pine table", "tables", 12000)
LAMP = Product("floor-lamp", "Floor lamp", "lamps", 4990)


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        self.catalogue = Catalogue(Database([OAK, PINE, LAMP]), Cache())

    def test_the_pages(self):
        self.assertEqual(self.catalogue.product("oak-table"), OAK)
        self.assertEqual(self.catalogue.category("tables"), [OAK, PINE])
        self.assertEqual(self.catalogue.cheapest(2), [LAMP, PINE])
        self.assertIsNone(self.catalogue.product("desk"))

    def test_a_new_price_shows_on_the_page_of_the_product_and_in_its_category(self):
        self.catalogue.product("oak-table")
        self.catalogue.category("tables")

        cheaper = replace(OAK, cents=18900)
        self.catalogue.save(cheaper)

        self.assertEqual(self.catalogue.product("oak-table"), cheaper)
        self.assertEqual(self.catalogue.category("tables"), [cheaper, PINE])

    def test_a_product_that_is_removed(self):
        self.catalogue.product("oak-table")
        self.catalogue.remove("oak-table")

        self.assertIsNone(self.catalogue.product("oak-table"))

    def test_ten_percent_off(self):
        self.catalogue.change_prices("tables", -10)

        self.assertEqual([it.cents for it in self.catalogue.category("tables")], [21600, 10800])

    def test_a_price_must_be_above_zero(self):
        with self.assertRaises(ValueError):
            self.catalogue.save(replace(OAK, cents=0))


if __name__ == "__main__":
    unittest.main()
