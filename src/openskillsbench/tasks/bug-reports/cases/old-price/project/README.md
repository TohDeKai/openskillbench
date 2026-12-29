# Catalogue

Gives the pages of the shop their products, and lets our staff change them.

```python
catalogue = Catalogue(database, Cache())

catalogue.product("oak-table")        # Product(id, name, category, cents), or None
catalogue.category("tables")          # its products, by name
catalogue.cheapest(3)                 # the front page: the cheapest products of all
catalogue.save(product)               # a new product, or a change of an old one
catalogue.remove("oak-table")
catalogue.change_prices("tables", -10)   # ten percent off everything in a category
```

- A change shows on every page at once.
- The database is slow and small. Pages are asked for hundreds of times a second, so each of the
  three questions above goes to the database only the first time, and then again after a change that
  can alter its answer.
- A change must not make other pages slow. After a change of a table, the page of a lamp and the
  category “lamps” still come from the cache. The front page shows products of every category, so it
  can change with any of them.
- `catalogue/database.py` is a stand-in for the real database, with the same methods. While staff
  save something, a few extra questions to the database do no harm.

`python3 -m unittest` runs the tests.
