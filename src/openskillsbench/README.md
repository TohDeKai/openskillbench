# The openskillsbench package

This package compares two skills and no skill on one code review task. The [main README](../../README.md) shows how to run it. [DESIGN.md](DESIGN.md) explains why it is built this way.

## Files

| File | What it does |
| --- | --- |
| `cli.py` | The `compare` and `report` commands |
| `settings.py` | Reads and checks the settings file |
| `skills.py` | Checks a skill folder and takes its fingerprint |
| `sandbox.py`, `docker.py`, `Dockerfile` | Run one review in a sealed container |
| `proxy.py` | Holds the API key, forwards model calls, counts the cost and enforces the spending limit |
| `standin.py` | The free made-up model |
| `tasks/` | The review task. `refunds/answers.json` lists the planted bugs |
| `scoring.py` | Matches findings to planted bugs by file and line |
| `runs.py` | The run folder. It plans, saves and continues a comparison |
| `summary.py`, `report.py` | Turn saved reviews into numbers, sentences and the results page |
| `model.py` | The data types that the other files share |

## Checks

```bash
uv run pytest -n 6
```

The tests marked `docker` start real containers with the real Claude Code, and use only the stand-in model. Leave them out with `-m "not docker"`. `tests/test_safety.py` must pass before any paid run.

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
