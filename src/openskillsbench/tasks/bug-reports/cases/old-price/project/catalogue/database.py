from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    category: str
    cents: int


class Database:
    def __init__(self, products=()):
        self._products = {product.id: product for product in products}

    def get(self, product_id):
        return self._products.get(product_id)

    def in_category(self, category):
        found = [it for it in self._products.values() if it.category == category]
        return sorted(found, key=lambda it: it.name)

    def cheapest(self, count):
        return sorted(self._products.values(), key=lambda it: (it.cents, it.name))[:count]

    def save(self, product):
        self._products[product.id] = product

    def remove(self, product_id):
        self._products.pop(product_id, None)
