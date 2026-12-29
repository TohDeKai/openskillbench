from dataclasses import replace


class Catalogue:
    def __init__(self, database, cache):
        self._database = database
        self._cache = cache

    def product(self, product_id):
        return self._cache.get(
            f"product:{product_id}", lambda: self._database.get(product_id)
        )

    def category(self, name):
        return self._cache.get(
            f"category:{name}", lambda: self._database.in_category(name)
        )

    def cheapest(self, count):
        return self._cache.get(f"cheapest:{count}", lambda: self._database.cheapest(count))

    def save(self, product):
        if product.cents <= 0:
            raise ValueError("A product needs a price above zero.")
        self._database.save(product)
        self._cache.forget(f"product:{product.id}")
        self._cache.forget(f"category:{product.category}")

    def remove(self, product_id):
        self._database.remove(product_id)
        self._cache.forget(f"product:{product_id}")

    def change_prices(self, category, percent):
        for product in self._database.in_category(category):
            cents = round(product.cents * (100 + percent) / 100)
            self._database.save(replace(product, cents=cents))
        self._cache.forget(f"category:{category}")
