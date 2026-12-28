"""Calls the method that solves a problem, inside the judge's container, and prints the result."""

from __future__ import annotations

import json
import os
import runpy
import sys

# The site that these problems come from allows deep recursion too.
RECURSION = 100_000


def main() -> None:
    given = [json.loads(line) for line in sys.stdin.read().split("\n") if line.strip()]
    answer = os.fdopen(os.dup(sys.stdout.fileno()), "w")
    # What the program prints is not its answer, so it goes where errors go.
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.setrecursionlimit(RECURSION)
    solution = runpy.run_path("solution.py")["Solution"]()
    json.dump(getattr(solution, sys.argv[1])(*given), answer)
    answer.close()


if __name__ == "__main__":
    main()
