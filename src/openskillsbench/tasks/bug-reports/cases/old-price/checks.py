import unittest
from dataclasses import replace

from catalogue import Cache, Catalogue, Database, Product

OAK = Product("oak-table", "Oak table", "tables", 24000)
PINE = Product("pine-table", "Pine table", "tables", 12000)
LAMP = Product("floor-lamp", "Floor lamp", "lamps", 4990)
CHAIR = Product("garden-chair", "Garden chair", "chairs", 3900)
STOOL = Product("bar-stool", "Bar stool", "chairs", 5900)


class CatalogueCheck(unittest.TestCase):
    def setUp(self):
        check = self
        self.asked = []

        class Counting(Database):
            def get(self, product_id):
                check.asked.append(f"get {product_id}")
                return super().get(product_id)

            def in_category(self, category):
                check.asked.append(f"category {category}")
                return super().in_category(category)

            def cheapest(self, count):
                check.asked.append(f"cheapest {count}")
                return super().cheapest(count)

        self.known = {it.id: it for it in (OAK, PINE, LAMP, CHAIR, STOOL)}
        self.catalogue = Catalogue(Counting(self.known.values()), Cache())
        self.look_at_everything()

    def look_at_everything(self):
        """Every page must show what is true now."""
        for name in ("oak-table", "pine-table", "floor-lamp", "garden-chair", "bar-stool", "desk"):
            self.assertEqual(self.catalogue.product(name), self.known.get(name), name)
        for name in ("tables", "lamps", "chairs", "garden", "desks"):
            right = [it for it in self.known.values() if it.category == name]
            right.sort(key=lambda it: it.name)
            self.assertEqual(list(self.catalogue.category(name)), right, name)
        by_price = sorted(self.known.values(), key=lambda it: (it.cents, it.name))
        for count in (1, 3, 10):
            self.assertEqual(list(self.catalogue.cheapest(count)), by_price[:count], count)

    def save(self, product):
        self.catalogue.save(product)
        self.known[product.id] = product

    def test_a_new_price(self):
        """A new price shows on every page, the front page too."""
        for cents in (18900, 100, 99000):
            self.save(replace(OAK, cents=cents))
            self.look_at_everything()

    def test_another_category(self):
        """A product that moves to another category leaves the old one."""
        self.save(replace(CHAIR, category="garden"))
        self.look_at_everything()
        self.save(replace(CHAIR, category="chairs", name="Folding chair"))
        self.look_at_everything()

    def test_a_product_that_is_removed(self):
        """A product that is removed is gone from every page."""
        self.catalogue.remove("floor-lamp")
        del self.known["floor-lamp"]
        self.look_at_everything()
        self.catalogue.remove("floor-lamp")
        self.look_at_everything()

    def test_a_new_product(self):
        """A new product shows on every page, also after somebody looked for it in vain."""
        self.save(Product("desk", "Desk", "desks", 1500))
        self.look_at_everything()

    def test_new_prices_for_a_category(self):
        """New prices for a whole category show on every page."""
        self.catalogue.change_prices("chairs", 50)
        for product in (CHAIR, STOOL):
            self.known[product.id] = replace(product, cents=round(product.cents * 1.5))
        self.look_at_everything()

    def test_pages_come_from_the_cache(self):
        """Without a change, no page asks the database again."""
        self.asked.clear()
        self.look_at_everything()

        self.assertEqual(self.asked, [])

    def test_other_pages_stay_in_the_cache(self):
        """A change does not make the pages of other products and categories slow."""
        changes = (
            lambda: self.save(replace(OAK, cents=18900)),
            lambda: self.catalogue.change_prices("tables", 20),
            lambda: self.catalogue.remove("oak-table"),
        )
        for change in changes:
            change()
            self.asked.clear()
            self.catalogue.product("floor-lamp")
            self.catalogue.product("garden-chair")
            self.catalogue.category("lamps")
            self.catalogue.category("chairs")
            self.assertEqual(self.asked, [])
