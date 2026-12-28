"""The judge against real problems, with programs whose quality is known.

These need the downloaded problems: openskillsbench download hard-problems
"""

import json
import secrets
from collections.abc import Iterator

import pytest

from openskillsbench.model import Problem, Result, UserError
from openskillsbench.problems import judge, read_problem_set
from openskillsbench.tasks import TASKS_FOLDER

RIGHT = {
    "abc387_f": """
import sys
MOD = 998244353
n, m, *a = map(int, sys.stdin.read().split())
parent = [x - 1 for x in a]
waiting = [0] * n
for p in parent:
    waiting[p] += 1
ways = [[1] * m for _ in range(n)]


def running(row):
    total, sums = 0, []
    for value in row:
        total = (total + value) % MOD
        sums.append(total)
    return sums


ready = [v for v in range(n) if not waiting[v]]
done = [False] * n
while ready:
    v = ready.pop()
    done[v] = True
    p = parent[v]
    ways[p] = [x * y % MOD for x, y in zip(ways[p], running(ways[v]))]
    waiting[p] -= 1
    if not waiting[p]:
        ready.append(p)
answer = 1
for v in range(n):
    if done[v]:
        continue
    ring = [1] * m
    while not done[v]:
        done[v] = True
        ring = [x * y % MOD for x, y in zip(ring, ways[v])]
        v = parent[v]
    answer = answer * sum(ring) % MOD
print(answer)
""",
    "abc388_e": """
n = int(input())
a = list(map(int, input().split()))
top = 0
for big in a[n // 2 + n % 2:] if n % 2 == 0 else a[n // 2:]:
    if top < n // 2 and a[top] * 2 <= big:
        top += 1
print(top)
""",
    "abc393_e": """
import sys
n, k, *a = map(int, sys.stdin.buffer.read().split())
top = max(a) + 1
count = [0] * top
for x in a:
    count[x] += 1
best = [1] * top
for d in range(2, top):
    if sum(count[d::d]) >= k:
        best[d::d] = [d] * len(range(d, top, d))
print("\\n".join(str(best[x]) for x in a))
""",
    "abc399_f": """
from math import comb
MOD = 998244353
n, k = map(int, input().split())
choose = [[comb(i, j) for j in range(i + 1)] for i in range(k + 1)]
powers = [0] * (k + 1)
answer = 0
for x in map(int, input().split()):
    grown = [1] * (k + 1)
    for i in range(1, k + 1):
        grown[i] = grown[i - 1] * x % MOD
    powers[0] += 1
    row = powers
    powers = [
        sum(c * row[j] * grown[i - j] for j, c in enumerate(choose[i])) % MOD for i in range(k + 1)
    ]
    answer += powers[k]
print(answer % MOD)
""",
    "3696": """
class Solution:
    def countSubstrings(self, s):
        total = 0
        ends = [[0] * d for d in range(10)]
        for char in s:
            digit = int(char)
            for d in range(1, 10):
                old, new = ends[d], [0] * d
                for rest, times in enumerate(old):
                    new[(rest * 10 + digit) % d] += times
                new[digit % d] += 1
                ends[d] = new
            if digit:
                total += ends[digit][0]
        return total
""",
    "3697": """
from math import inf, lcm


class Solution:
    def minimumIncrements(self, nums, target):
        full = 1 << len(target)
        steps = [
            lcm(*(t for i, t in enumerate(target) if chosen >> i & 1)) for chosen in range(1, full)
        ]
        best = [0] + [inf] * (full - 1)
        for x in nums:
            costs = [-x % step for step in steps]
            best = [
                min(best[have & ~chosen] + cost for chosen, cost in enumerate([0, *costs]))
                for have in range(full)
            ]
        return best[-1]
""",
    "3777": """
class Solution:
    def maxProduct(self, nums, k, limit):
        found = set()
        for x in nums:
            grown = {(x, 1, x if x <= limit else -1)}
            for total, sign, product in found:
                value = -1 if product < 0 else product * x
                if x == 0:
                    value = 0
                if value > limit:
                    value = -1
                grown.add((total - x if sign else total + x, 1 - sign, value))
            found |= grown
        return max((p for total, _, p in found if total == k), default=-1)
""",
    "3783": """
from math import factorial


class Solution:
    def permute(self, n, k):
        def ways(odd, even):
            return factorial(odd) * factorial(even)

        left, answer, k = list(range(1, n + 1)), [], k - 1
        while left:
            for x in left:
                if answer and (answer[-1] - x) % 2 == 0:
                    continue
                odd = sum(y % 2 for y in left) - x % 2
                even = len(left) - 1 - odd
                fits = 0 <= (even - odd if x % 2 else odd - even) <= 1
                size = ways(odd, even) if fits else 0
                if k < size:
                    answer.append(x)
                    left.remove(x)
                    break
                k -= size
            else:
                return []
        return answer
""",
}
WRONG = {
    "abc388_e": RIGHT["abc388_e"].replace("<= big", "< big"),
    "abc399_f": RIGHT["abc399_f"].replace("print(answer % MOD)", "print(answer)"),
    "3696": RIGHT["3696"].replace("range(1, 10)", "range(1, 9)"),
    "3783": RIGHT["3783"].replace("k - 1", "k"),
}
SLOW = {
    "abc387_f": RIGHT["abc387_f"].replace(
        "running(ways[v])", "[sum(ways[v][: i + 1]) for i in range(m)]"
    ),
    "3696": """
class Solution:
    def countSubstrings(self, s):
        ends = [(j, int(d)) for j, d in enumerate(s) if d != "0"]
        return sum(int(s[i : j + 1]) % d == 0 for j, d in ends for i in range(j + 1))
""",
}


@pytest.fixture(scope="module")
def problems() -> dict[str, Problem]:
    try:
        task = read_problem_set(TASKS_FOLDER / "hard-problems")
    except UserError as missing:
        pytest.skip(str(missing))
    return {problem.id: problem for problem in task.problems}


@pytest.fixture
def run_id() -> Iterator[str]:
    yield f"judge-test-{secrets.token_hex(4)}"


def test_every_problem_can_be_judged(problems: dict[str, Problem]) -> None:
    assert len(problems) == 73
    for problem in problems.values():
        assert problem.samples and problem.hidden
        for check in (*problem.samples, *problem.hidden):
            assert judge.is_right(problem, check.wanted, check.wanted)
            assert not judge.is_right(problem, "", check.wanted)
            if problem.function:
                assert [json.loads(line) for line in check.given.split("\n") if line.strip()]


@pytest.mark.docker
@pytest.mark.parametrize("name", RIGHT)
def test_a_right_program_solves_a_real_problem(
    problems: dict[str, Problem], name: str, run_id: str
) -> None:
    found = judge.judge(problems[name], RIGHT[name], run_id)

    assert (found.result, found.detail) == (Result.SOLVED, "")
    assert found.slowest < judge.ALLOWED_SECONDS / 2


@pytest.mark.docker
@pytest.mark.parametrize("name", WRONG)
def test_a_program_with_a_small_mistake_does_not(
    problems: dict[str, Problem], name: str, run_id: str
) -> None:
    assert judge.judge(problems[name], WRONG[name], run_id).result is Result.WRONG


@pytest.mark.docker
@pytest.mark.parametrize("name", SLOW)
def test_a_right_program_that_is_too_slow_does_not(
    problems: dict[str, Problem], name: str, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The right programs above need less than this.
    monkeypatch.setattr(judge, "ALLOWED_SECONDS", judge.ALLOWED_SECONDS / 2)

    assert judge.judge(problems[name], SLOW[name], run_id).result is Result.SLOW
