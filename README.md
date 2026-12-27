# openskillsbench

Compare two AI agent skills on the same code review task. You see how many planted bugs each skill finds, how many false alarms it raises, and what each review costs. Everything runs on your own computer, with an API key from the provider you choose.

One command does the whole comparison today. The app in the [mockup](mockup/project/) comes later. So far the command has run only on a free stand-in model, never on a paid provider.

## Try it for free

You need [Docker](https://docs.docker.com/desktop/) 28 or newer, running, and [uv](https://docs.astral.sh/uv/). It has been tested only on a Mac.

```bash
uv run openskillsbench compare examples/deepseek.toml --stand-in
```

The stand-in is a made-up model. It needs no key and spends nothing. The first run takes a few minutes to build the sandbox. The 15 reviews then take about 30 seconds, and a results page opens in your browser. The page says that its numbers are made up.

## Compare your own skills

1. Copy `examples/deepseek.toml` and open the copy.
2. Under `skills`, put the paths of two skill folders. Both must be code review skills that can review uncommitted changes, because that is the only task. A skill that needs GitHub or a pull request cannot do its work in the sandbox.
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

## Stop and go on

Press Ctrl-C to stop. To go on, run the same command again from the same folder. Finished reviews are not repeated. You can change the limits and prices between the two runs. If you change the skills, the model or the number of runs, a new comparison starts.

## Read the results

Each comparison has its own folder in `runs/`, with `results.html`, `results.json` and every transcript. Git ignores `runs/`.

- **Effectiveness** is the average number of planted bugs found, out of six.
- **A gap counts from 1.5 bugs.** The page calls anything smaller "too close to call".
- **One task and one model** cannot show that a skill is better in general.

To score a saved comparison again without new reviews, run `uv run openskillsbench report runs/<folder>`.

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
