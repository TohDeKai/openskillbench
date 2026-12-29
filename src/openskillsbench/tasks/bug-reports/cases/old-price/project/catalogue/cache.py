class Cache:
    """Keeps answers until somebody says that they are old."""

    def __init__(self):
        self._kept = {}

    def get(self, key, ask):
        if key not in self._kept:
            self._kept[key] = ask()
        return self._kept[key]

    def forget(self, key):
        self._kept.pop(key, None)
