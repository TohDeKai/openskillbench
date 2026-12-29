"""A small made-up task with bugs, so that tests do not depend on the real ones."""

import json
from pathlib import Path

ADDS = "def add(a, b):\n    return a + b\n"
CHECKS = '''\
import unittest


class Sums(unittest.TestCase):
    def test_two_numbers(self):
        """Two numbers are added.

        More about it."""
        from shop.sums import add
        self.assertEqual(add(40, 2), 42)

    def test_text(self):
        """Text is refused."""
        from shop.sums import add
        with self.assertRaises(TypeError):
            add(1, "2")
'''
OWN_TESTS = """\
import unittest
from shop.sums import add


class Zero(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(add(1, 0), 1)
"""
PATCH = """\
{about}

diff --git a/shop/sums.py b/shop/sums.py
--- a/shop/sums.py
+++ b/shop/sums.py
@@ -1,2 +1,2 @@
 def add(a, b):
-    return a - b
+    return {now}
"""
FILES = {
    "project/README.md": "`shop.sums.add(a, b)` adds two numbers.\n",
    "project/report.md": "# The sum is wrong\n\nI see 38.\n",
    "project/shop/__init__.py": "",
    "project/shop/sums.py": ADDS.replace("+", "-"),
    "project/tests/__init__.py": "",
    "project/tests/test_sums.py": OWN_TESTS,
    "checks.py": CHECKS,
    "fixes/right.patch": PATCH.format(about="It adds now.", now="a + b"),
    "fixes/wrong-sign.patch": PATCH.format(about="It only looks better.", now="abs(a - b)"),
}


def make_task(folder: Path, *names: str) -> Path:
    """Bugs with these names. All of them are the same bug."""
    cases = [
        {"id": name, "group": "Logic", "cause": "It took one from the other."} for name in names
    ]
    for name in names:
        for file, text in FILES.items():
            path = folder / "cases" / name / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    (folder / "task.json").write_text(json.dumps({"title": "Bugs in a shop", "cases": cases}))
    return folder
