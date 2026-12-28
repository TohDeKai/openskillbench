# openskillsbench

Compare two AI agent skills on the same task, against using no skill. The task is either reviewing code with planted bugs or solving hard programming problems. You see how well each skill does and what each try costs. Everything runs on your own computer, with an API key from the provider you choose.

One command does the whole comparison today. The app in the [mockup](mockup/project/) comes later. So far it has done 13 paid reviews, on DeepSeek. They showed that both review tasks are too easy for that model. Without a skill, it finds 5.8 of the 6 bugs in `refunds` and 17.4 of the 18 in `pauses`. The programming problems have been tried only with the free stand-in model.

## Try it for free

You need [Docker](https://docs.docker.com/desktop/) 28 or newer, running, and [uv](https://docs.astral.sh/uv/). It has been tested only on a Mac.

```bash
uv run openskillsbench compare examples/deepseek.toml --stand-in
```

The stand-in is a made-up model. It needs no key and spends nothing. The first run takes a few minutes to build the sandbox. The 15 reviews then take about 30 seconds, and a results page opens in your browser. The page says that its numbers are made up.

## Compare your own skills

1. Copy `examples/deepseek.toml` and open the copy.
2. Under `skills`, put the paths of two skill folders. For a review task, both must be code review skills that can review uncommitted changes. For the programming problems, choose skills that help with writing code. A skill that needs GitHub or a pull request cannot do its work in the sandbox.
3. Check the provider's address, the model name, the prices and the limits.
4. Put your API key in the environment variable that the file names. This command keeps the key out of your shell history:

	```bash
	read -rs DEEPSEEK_API_KEY && export DEEPSEEK_API_KEY
	```

5. Start the comparison:

	```bash
	uv run openskillsbench compare my-settings.toml
	```

The command shows a guess of the cost and asks before it spends anything. Any provider works if it offers Anthropic's Messages API.

Each skill is started by its name, as if you had typed `/skill-name` in Claude Code. So the result shows what the skill does once it is in use. It does not show whether Claude Code would choose the skill by itself.

## Check first that the task is not too easy

If the model finds nearly every bug without a skill, no skill can do better, and the comparison tells you nothing. Do only the reviews without a skill first:

```bash
uv run openskillsbench compare my-settings.toml --no-skill-only
```

An average of 2 to 4 of the 6 bugs leaves room to see a difference. If you get that, run the same command without `--no-skill-only`. It keeps these reviews and does the rest.

There are three tasks. Name one under `task` in your settings:

| Task | What it holds | State |
| --- | --- | --- |
| `refunds` | 6 bugs | Ready, but too easy for DeepSeek Flash: it found 5.8 of 6 on average in five reviews |
| `pauses` | 18 bugs | Too easy as well: 17.4 of 18 on average in five reviews. It works only with `--no-skill-only`, because a comparison needs six bugs |
| `hard-problems` | 73 programming problems | Not measured yet. You choose the ones your model fails, as described below |

## Compare skills on hard programming problems

The agent writes a Python program for each problem. A judge then runs the program on tests that the agent never saw. The problems come from programming contests, through [LiveCodeBench](https://github.com/LiveCodeBench/LiveCodeBench).

1. Download the problems once. The file is 134 MB, comes from Hugging Face and is kept in `~/.cache/openskillsbench`. The problems are not in this repository, because their licence is unclear.

	```bash
	uv run openskillsbench download hard-problems
	```

2. In your settings, set `task = "hard-problems"` and `runs = 1`, and name two skills that help with writing code.
3. Try every problem once without a skill:

	```bash
	uv run openskillsbench compare my-settings.toml --no-skill-only
	```

4. The results page shows a line that starts with `problems =` and lists the ones your model failed. Copy it into your settings, above `[model]`.
5. Set `runs = 3` and start again without `--no-skill-only`. This starts a new comparison, so the first round decides only which problems are used.

The problems are tried in a mixed order. If the spending limit stops the first round early, the ones that are done are still a fair sample. `openskillsbench report` makes the page from them.

**How many problems to use.** We simulated 20 problems with 3 runs, which is 180 tries. A skill that raises the share solved from 40% to 70% was noticed about 8 times in 10. From 40% to 60%, it was about 4 times in 10. With 40 problems, that second number is 8 in 10.

## Stop and go on

Press Ctrl-C to stop. To go on, run the same command again from the same folder. What is finished is not repeated. You can change the limits and prices between the two runs. If you change the skills, the model or the number of runs, a new comparison starts.

## Read the results

Each comparison has its own folder in `runs/`, with `results.html`, `results.json` and every transcript. Git ignores `runs/`.

- **Effectiveness** is the average number of planted bugs found, out of six. For a task that is being measured, it is out of all its bugs. For programming problems, it is the number solved, out of all tries.
- **A gap between bugs counts from 1.5.** The page calls anything smaller "too close to call".
- **A gap between solved problems counts** if chance alone would give one as big less than 1 time in 60.
- **One task and one model** cannot show that a skill is better in general.

To score a saved comparison again for free, run `uv run openskillsbench report runs/<folder>`. This works only while the task and its instructions are the same. After a change to those, the old results page stays as it was.

## Where things are

| Path | What it is |
| --- | --- |
| [src/openskillsbench/](src/openskillsbench/README.md) | The code, with a guide to each file |
| [docs/roadmap.md](docs/roadmap.md) | Phases and tasks, from this command to public results |
| [docs/prd-v0.2.md](docs/prd-v0.2.md) | Product requirements, draft v0.2 (working title: SkillBench) |
| [PRODUCT.md](PRODUCT.md) | Who the app is for and what must stay true |
| [DESIGN.md](DESIGN.md) | Colours, type and rules for how the app looks |
| [docs/design-review.md](docs/design-review.md) | Design review of the mockup, with what has been fixed |
| [docs/pilot-plan.md](docs/pilot-plan.md) | Earlier 18-review pilot, replaced by the roadmap. Never run |
| [mockup/project/](mockup/project/) | Source of the clickable mockup |

## About the mockup

`Main.dc.html` holds every screen. The other `.dc.html` files open it at a particular state, and `canvas.json` sets the layout. The files are exported from a Claude Design canvas and need its `support.js` runtime, which is not included, so they don't run when opened directly in a browser. The skills, star counts and scores in them are made up.

The PRD and the pilot plan are Markdown exports. The architecture diagram in the PRD was flattened to text.
