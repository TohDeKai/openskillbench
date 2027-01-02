# The openskillsbench package

This package compares two skills and no skill on one task: a code review, a set of reported bugs to fix, a set of programming problems, or a set of web pages to design. The [main README](../../README.md) shows how to run it. [DESIGN.md](DESIGN.md) explains why it is built this way.

## Files

| File | What it does |
| --- | --- |
| `cli.py` | The `app`, `compare`, `judge`, `report` and `download` commands |
| `compare.py` | The steps of a comparison, without printing or asking. The command line and the app both use it |
| `local_server.py` | What every page served on this computer needs to keep other web pages out, and the choice of light or dark |
| `settings.py` | Reads and checks the settings file |
| `skills.py` | Checks a skill folder and takes its fingerprint |
| `sandbox.py`, `docker.py`, `Dockerfile` | Run one review, one try at a bug or a problem, or one page in a sealed container |
| `alone.py` | What every agent is told about working without a person, and the one reply it can get |
| `proxy.py` | Holds the API key, forwards model calls, counts the cost and enforces the spending limit |
| `standin.py` | The free made-up model |
| `tasks/` | One folder for each task. In a review task, `answers.json` lists the bugs that can be planted. `bug-reports` has one folder for each bug, described below. `hard-problems` only says where its problems come from and which ones are left out. `heroes` and `pages` have one file for each brief |
| `repository.py` | Makes the small Git repository that the agent works in |
| `scoring.py` | Matches findings to planted bugs by file and line |
| `verdicts.py` | Picks the judge that belongs to a try at a problem or a bug |
| `runs.py` | The run folder. It plans, saves and continues a comparison |
| `results.py`, `page.py`, `results.css` | What all kinds of results share: costs, sentences, and the parts of the page |
| `number_table.py` | The table with the numbers of each setup, and the badges and bars that compare them with no skill |
| `look.py`, `look.css`, `fonts/`, `logo.svg`, `icon.svg` | The look of every page in light and dark, with the logo and two typefaces. They come from [the brand kit](../../brand/README.md). [The design document](../../DESIGN.md) explains it |
| `summary.py`, `report.py` | The numbers and the results page for reviews. `report.py` also writes the files for every kind |
| `model.py` | The data types that the other files share |

In `fixes/`:

| File | What it does |
| --- | --- |
| `__init__.py` | Reads the reported bugs and sets one up for the agent |
| `changes.py` | Finds what the agent changed in the project, and saves it as text |
| `judge.py`, `run_checks.py` | Run the hidden checks on the changed project, in a container of its own |
| `page.py` | What the results page says about bugs. The numbers and the rest of the page come from `problems/` |

In `problems/`:

| File | What it does |
| --- | --- |
| `__init__.py` | Reads the problems and sets one up for the agent |
| `source.py` | Downloads the file of problems and checks that it is the right one |
| `judge.py`, `run_tests.py`, `call.py` | Run a program on the tests in a container of its own, and compare its answers outside it |
| `summary.py`, `page.py` | The numbers and the results page for problems |
| `made_up.py` | The programs that the stand-in model writes |

In `designs/`:

| File | What it does |
| --- | --- |
| `__init__.py` | Reads the briefs and sets one up for the agent |
| `browser/` | The browser that is added to the sandbox: the `screenshot` command for the agent, the checks in `look.mjs`, and the list of fonts |
| `looks.py` | Opens a finished page in a container of its own, takes its pictures and saves what the checks found |
| `choices.py` | The blind rounds, their random order and the saved choices |
| `judging.py`, `judging_page.py` | The page on this computer where you choose |
| `live.py` | The rules for a page that is opened live, and the live pages that the results page links to |
| `summary.py`, `page.py` | The numbers and the results page for designs |
| `made_up.py` | The pages that the stand-in model writes |

In `app/`:

| File | What it does |
| --- | --- |
| `server.py` | The addresses of the app |
| `session.py` | What the app knows while it is open: the typed keys, the checked comparison and the one that runs |
| `comparison.py`, `ranking.py` | Run a comparison, or the ranking of designs, in the background |
| `library.py` | Finds the installed skills, the past runs, and what a model got wrong or nearly all right without a skill |
| `fit.py` | Guesses from its words which kinds of task a skill is made for |
| `form.py` | Turns the form into settings, and settings into the form. Knows which tasks are too easy for DeepSeek Flash |
| `form_page.py`, `ready_page.py`, `run_pages.py` | The pages: the form, the cost, and the runs |
| `lanes.py` | Shows how many tries each setup has, and how many are done |
| `layout.py`, `style.py` | What the pages share, and what the app adds to the look |
| `skill_picker.js` | Turns the two skill fields into dropdowns that you can search, with the skills that fit the task first, and says when a chosen one does not seem to fit |
| `summary.js` | Says beside the form what is chosen so far |
| `setup_form.js` | Says in the heading of each folded part of the form what is in it, and ticks several parts at once |

## Add a reported bug

Each bug is a folder in `tasks/bug-reports/cases/`, and a line in `task.json` with its kind and its cause.

| Path | What it holds |
| --- | --- |
| `project/` | What the agent gets, with the bug in it. `report.md` says what people saw, and never why. `README.md` says how everything has to work |
| `checks.py` | The hidden checks. The first line of each one says what must be true, and the results page shows it |
| `fixes/right.patch` | A fix that passes every check. A second one, such as `right-other.patch`, shows that the checks do not ask for one way only |
| `fixes/wrong-*.patch` | Fixes that look right and are not. At least one check must refuse each of them |

`tests/test_bug_reports.py` proves every bug in the real container: the project as it was reported fails, every right fix passes, and every wrong one is refused.

## Checks

```bash
uv run pytest -n 6
```

The tests marked `docker` start real containers with the real Claude Code, and use only the stand-in model. Leave them out with `-m "not docker"`. `tests/test_safety.py` must pass before any paid run. `tests/test_real_problems.py` judges programs with known results, and is skipped until the problems are downloaded.

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

GitHub runs these three and the tests without Docker on every pull request ([ci.yml](../../.github/workflows/ci.yml)). It does not run the tests marked `docker`, so run those yourself.
