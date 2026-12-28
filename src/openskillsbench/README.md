# The openskillsbench package

This package compares two skills and no skill on one task: a code review, or a set of programming problems. The [main README](../../README.md) shows how to run it. [DESIGN.md](DESIGN.md) explains why it is built this way.

## Files

| File | What it does |
| --- | --- |
| `cli.py` | The `compare`, `report` and `download` commands |
| `settings.py` | Reads and checks the settings file |
| `skills.py` | Checks a skill folder and takes its fingerprint |
| `sandbox.py`, `docker.py`, `Dockerfile` | Run one review, or one try at a problem, in a sealed container |
| `proxy.py` | Holds the API key, forwards model calls, counts the cost and enforces the spending limit |
| `standin.py` | The free made-up model |
| `tasks/` | One folder for each task. In a review task, `answers.json` lists the bugs that can be planted. `hard-problems` only says where its problems come from and which ones are left out |
| `repository.py` | Makes the small Git repository that the agent works in |
| `scoring.py` | Matches findings to planted bugs by file and line |
| `runs.py` | The run folder. It plans, saves and continues a comparison |
| `results.py`, `page.py` | What both kinds of results share: costs, sentences and the look of the page |
| `summary.py`, `report.py` | The numbers and the results page for reviews. `report.py` also writes the files for both kinds |
| `model.py` | The data types that the other files share |

In `problems/`:

| File | What it does |
| --- | --- |
| `__init__.py` | Reads the problems and sets one up for the agent |
| `source.py` | Downloads the file of problems and checks that it is the right one |
| `judge.py`, `run_tests.py`, `call.py` | Run a program on the tests in a container of its own, and compare its answers outside it |
| `summary.py`, `page.py` | The numbers and the results page for problems |
| `made_up.py` | The programs that the stand-in model writes |

## Checks

```bash
uv run pytest -n 6
```

The tests marked `docker` start real containers with the real Claude Code, and use only the stand-in model. Leave them out with `-m "not docker"`. `tests/test_safety.py` must pass before any paid run. `tests/test_real_problems.py` judges programs with known results, and is skipped until the problems are downloaded.

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
