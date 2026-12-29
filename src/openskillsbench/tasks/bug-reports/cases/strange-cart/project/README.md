# Shopping cart

Keeps what people put into the cart of our shop.

```python
shop = CartService(SavedCarts(), prices={"lamp": 4990, "chair": 8900})

shop.add("session-1", "lamp", 2)
shop.items("session-1")          # {"lamp": 2}
shop.summary("session-1")        # Summary(pieces=2, cents=9980)
shop.log_in("session-1", "ana")
shop.remove("session-1", "lamp")
shop.check_out("session-1")      # what was bought, and the cart is empty
shop.log_out("session-1")
```

A session is one browser on one device. It stays the same when somebody logs in or out.

- Without logging in you are a guest, and the cart belongs to the session.
- When a guest logs in, the things in the guest’s cart are added to the cart of the account.
- The cart of an account is kept for good. It is the same on every device where the account is
  logged in, also at the same time.
- After somebody logs out, the next guest in that browser starts with an empty cart.
- “Switch account” in the menu logs in as somebody else, without logging out first. Nobody gets
  anything from the cart of another account.
- The website shows the summary at the top of every page, right next to the cart. The two always
  belong together.

`python3 -m unittest` runs the tests.
