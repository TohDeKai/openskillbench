# openskillsbench

Compare two AI agent skills on the same task, against using no skill. The task is reviewing code with planted bugs, fixing bugs that people reported, solving hard programming problems, or designing small web pages. You see how well each skill does and what each try costs. Everything runs on your own computer. The model can come from a provider, with your API key, or run on your computer too.

You can use it in your browser or from the command line. Both do the same, and share the same saved runs.

On DeepSeek Flash, both review tasks are too easy. Without a skill, it finds 5.8 of the 6 bugs in `refunds` and 17.4 of the 18 in `pauses`. The design task has been run with real skills. The bug reports and the programming problems have been tried only with the free stand-in model.

## Try it for free

You need [Docker](https://docs.docker.com/desktop/) 28 or newer, running, and [uv](https://docs.astral.sh/uv/). It has been tested only on a Mac.

```bash
uv run openskillsbench app
```

The app opens in your browser. Choose two skills, keep "Free stand-in", and press "See the cost". The stand-in is a made-up model. It needs no key and spends nothing, and every page says that its numbers are made up. The first comparison takes a few minutes to build the sandbox.

## Use the app

1. **Skills.** Open the list or type to search it. It holds the skills that are installed for Claude Code, the Claude app, Codex and other agents on this computer, each with the start of its description. If you add a skill while the app is open, reload the page. You can also paste a folder.
2. **Task.** Choose one, and for a design task the briefs. [The tasks](#check-first-that-the-task-is-not-too-easy) are listed below.
3. **Model.** DeepSeek is filled in. For another provider, choose "Another model" and copy its address and prices from its documents. It must offer Anthropic's Messages API. For a model of your own, choose "A model on this computer" and see [Use a model on your own computer](#use-a-model-on-your-own-computer).
4. **Limits.** Nothing starts yet. The next page shows a guess of the cost, and you press "Start" there.

While it runs, you can close the page, but not the terminal window. Closing that stops the comparison. "Stop" ends it, and "Go on" does the rest. If a limit is reached, the page asks for a higher one. "My runs" lists every comparison, opens its results, and starts the ranking of designs.

**Your API key** is sent only to the address of its model. The app never saves it, and forgets it when you close the app. If the variable `DEEPSEEK_API_KEY` is set in the terminal, the app uses that one.

**Start it from the Terminal app** for a long comparison. A terminal inside another program closes when that program restarts, and the comparison stops with it. What is finished is saved.

The results open as a file, in a tab of their own. The app answers only this computer, and only at the address it prints. That address changes each time.

## Use the command line

The same comparison can be started from a settings file. This also works for free, with `--stand-in`:

```bash
uv run openskillsbench compare examples/deepseek.toml --stand-in
```

To compare your own skills:

1. Copy `examples/deepseek.toml` and open the copy.
2. Under `skills`, put the paths of two skill folders. For a review task, both must be code review skills that can review uncommitted changes. For the bug reports, choose debugging skills. For the programming problems, choose skills that help with writing code. For the web pages, choose design skills. A skill that needs GitHub or a pull request cannot do its work in the sandbox.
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

## Use a model on your own computer

A model that runs on your computer costs nothing and needs no key. The program that runs it must offer Anthropic's Messages API. These three do:

| Program | How to start the model | Address |
| --- | --- | --- |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | `llama-server -m model.gguf -c 65536 -np 1 --alias my-model` | `http://localhost:8080` |
| [Ollama](https://docs.ollama.com/integrations/claude-code) | `OLLAMA_CONTEXT_LENGTH=65536 ollama serve` | `http://localhost:11434` |
| [LM Studio](https://lmstudio.ai/docs/integrations/claude-code) 0.4.1 or newer | Set the context length when you load the model, then start the server | `http://localhost:1234` |

We have tried only llama.cpp, on a Mac. The other two rows come from their documents.

1. Start the model with a context of at least 64,000 tokens. Ollama starts with 4,000 on a computer with less than 24 GB of video memory, so do not leave this out. With 48,000, Claude Code had to shorten the conversation after every step or two, and then gave up. With 65,536, it does so at about 30,000 tokens, which one review of `refunds` reached. More is better if your memory allows it.
2. In the app, choose "A model on this computer". Type its address, its name and the same context. On the command line, copy `examples/local.toml` and change it:

	```bash
	uv run openskillsbench compare my-settings.toml --no-skill-only
	```

3. Give each try more time than a provider needs, with `minutes` or under "More settings". Qwen3.5-9B on a Mac with an M4 and 24 GB wrote 7 to 8 tokens per second. It finished one of four tries at the bug report `month-totals`, in 8 minutes, and the other three reached a limit of 20 minutes. It had not finished one review of `refunds` after 40 minutes.

Start with `--no-skill-only`, or "Only without a skill" in the app. A small model may find so few bugs, or fail so often, that a skill cannot change the result.

The results show $0 for every setup. Compare the time and the tokens in "The numbers" instead.

**If the program passes the calls on to a paid provider,** as a gateway does, add `[prices]` and the two limits in dollars to your settings. Without them, nothing stops the spending. In the app, use "Another model" for this.

## Check first that the task is not too easy

If the model finds nearly every bug without a skill, no skill can do better, and the comparison tells you nothing. Do only the reviews without a skill first. In the app, tick "Only without a skill" under the task. On the command line:

```bash
uv run openskillsbench compare my-settings.toml --no-skill-only
```

An average of 2 to 4 of the 6 bugs leaves room to see a difference. If you get that, run the same command without `--no-skill-only`. It keeps these reviews and does the rest.

There are six tasks. Name one under `task` in your settings:

| Task | What it holds | State |
| --- | --- | --- |
| `refunds` | 6 bugs | Ready, but too easy for DeepSeek Flash: it found 5.8 of 6 on average in five reviews |
| `pauses` | 18 bugs | Too easy as well: 17.4 of 18 on average in five reviews. It works only with `--no-skill-only`, because a comparison needs six bugs |
| `bug-reports` | 12 small projects, each with a bug that somebody reported | Not measured yet. You choose the ones your model fails, as described below |
| `hard-problems` | 73 programming problems | Not measured yet. You choose the ones your model fails, as described below |
| `heroes` | 10 briefs for one screen each | Nine made on DeepSeek Flash from the earlier briefs, with low thinking, for about $0.11 each. You are the judge, as described below |
| `pages` | 10 briefs for whole web pages and components | Six pages made on DeepSeek Flash from the earlier briefs, for about $0.14 each. A limit cut all of them short |

## Compare debugging skills

The agent gets a small project and a report from somebody who saw that something is wrong, such as "Two customers were charged twice". The report says what people saw, not why. The agent has to find the cause and fix it. Hidden checks then try out the fixed project.

There are two bugs of each kind, chosen because they are hard to see by reading the code:

| Kind | Reports |
| --- | --- |
| Timing | Two customers were charged twice. The scanners freeze |
| Several systems | Order 4127 is still "processing". No points for purchases in the app |
| State | My sister's things are in my cart. The front page shows an old price |
| Environment | The discount is gone at the checkout. No export since Tuesday |
| Logic | We see different numbers for March. The download is not complete |
| Security | A customer saw the invoice of another company. Somebody could still open our salary list |

Each one has an easy fix that looks right and is not. For example, it may stop what was reported and leave the same fault in another place.

1. In the app, choose "Bugs that people reported". "Only without a skill" is already ticked, so the first round shows which bugs your model fails. In a settings file, set `task = "bug-reports"` and `runs = 1`, and add `--no-skill-only` to the command.
2. Open the results. They name the bugs that were not fixed.
3. Go back to the form and press "Compare skills on these". It ticks only those bugs, sets 5 repeats and unticks "Only without a skill". In a settings file, copy the line that starts with `problems =`, set `runs = 5` and leave `--no-skill-only` out.

**What it may cost.** Nobody has measured it. The app's guess for DeepSeek Flash is $0.20 to $1 for the first round, and $1.40 to $7.30 for 6 bugs with 5 repeats.

**How many bugs to use.** We simulated a skill that raises the share of fixed bugs from 30% to 70%. With 6 bugs and 5 repeats, which is 90 tries, it was noticed about 7 times in 10. With 3 repeats, it was about 4 in 10. If your model fails only two or three bugs, only a very large difference would show.

**What the result means.** These projects are small, with a few files each. In a large one, finding the right place is a bigger part of the work.

## Compare skills on hard programming problems

The agent writes a Python program for each problem. A judge then runs the program on tests that the agent never saw. The problems come from programming contests, through [LiveCodeBench](https://github.com/LiveCodeBench/LiveCodeBench).

1. Download the problems once. The file is 134 MB, comes from Hugging Face and is kept in `~/.cache/openskillsbench`. The problems are not in this repository, because their licence is unclear.

	```bash
	uv run openskillsbench download hard-problems
	```

2. **First round: which problems are hard for your model?** In the app, choose two skills that help with writing code, "Hard programming problems" and your model. Leave the rest as it is. All 73 problems and "Only without a skill" are already ticked.
3. Open the results. They name the problems your model got wrong.
4. **Second round: do the skills help with those?** Go back to the form and press "Compare skills on these". It ticks only the problems your model got wrong, sets 3 repeats and unticks "Only without a skill". You can still change which ones are ticked under "Problems".

The button appears only after a first round with a real model. What the free stand-in gets wrong is made up.

On the command line, set `task = "hard-problems"` and `runs = 1` in your settings, and start the first round:

```bash
uv run openskillsbench compare my-settings.toml --no-skill-only
```

The results page shows a line that starts with `problems =`. Copy it into your settings, above `[model]`. Then set `runs = 3` and start again without `--no-skill-only`.

**What it may cost.** Nobody has measured it. The app's guess for DeepSeek Flash is $1 to $5.50 for the first round, and $3 to $17 for 25 problems with 3 repeats. It stops at your spending limit.

The problems are tried in a mixed order. If the spending limit stops the first round early, the ones that are done are still a fair sample. `openskillsbench report` makes the page from them.

**How many problems to use.** We simulated 20 problems with 3 runs, which is 180 tries. A skill that raises the share solved from 40% to 70% was noticed about 8 times in 10. From 40% to 60%, it was about 4 times in 10. With 40 problems, that second number is 8 in 10.

## Compare design skills

The agent designs one page for each brief. You then rank the pages without knowing who made them. There are two tasks for this:

- **`heroes`** asks for the first screen only: a name, a few facts, a button and whatever the agent makes of them. Start here. It is the cheaper one, but not by much so far.
- **`pages`** asks for six whole landing pages and four components, such as a price table. It also shows how a skill handles a long page or a working form.

The briefs are for very different businesses: a real estate firm, a todo app, a passport office, a shop for running shoes, a clinic and more. Each one says who the page is for, what it has to say and how it should look. The style is described in words, such as "plain, official and easy to trust". No font is named, so that choice is up to the agent.

1. In your settings, set `task = "heroes"` and name two design skills. For a cheap first look, set `runs = 1` and add this line above `[model]`:

	```toml
	briefs = ["real-estate", "todo-app", "passport-office"]
	```

	That makes 9 pages. Leave the line out and set `runs = 3` for all 90.

2. Start it with `uv run openskillsbench compare my-settings.toml`. The first time, this adds a browser to the sandbox, which takes about 1 GB more disk space. The agent uses it to look at its own page.
3. When all pages are made, the command prints the next one:

	```bash
	uv run openskillsbench judge runs/<folder>
	```

	It opens a page on your computer. Each round shows three pages for one brief, in random order and without names. Give each a place. Two pages can share one. You can stop at any time and go on later.

4. After the last round, choose "Show who made what". Your choices are then final, and the results page shows the makers, the costs and all the pages.

	Under each picture is the link "Open the live page". It opens the real page, which you can click through and try at phone width. It cannot reach the internet. To add these links to a run that you ranked earlier, type `uv run openskillsbench report runs/<folder>`.

**How many rounds to judge.** Fewer than 7 can never give a clear answer. If you prefer one skill in 80% of the rounds, 30 rounds show it 87% of the time, and 15 rounds only 40%.

**What the result means.** It is your taste, on these briefs, with this model. Someone else may choose differently. A computer also checks each page for sideways scrolling on a phone, text that is hard to read and scripts that fail. Those checks are listed on their own and do not change the answer.

**What the agent has to work with.** It has no internet, so there are no photos from outside, no web fonts and no React. It writes HTML, CSS and JavaScript in one file. It can use the fonts in the sandbox, and is told how to list them. A model that cannot read images still makes a page, but it cannot look at it.

## Spend less

**Let the model think less.** On the first real design run, about 60% of the money went on thinking, most of it before the first line was written. Add this line under `[model]`:

```toml
thinking = "low"
```

The levels are `low`, `medium`, `high`, `xhigh` and `max`. Without the line, Claude Code decides, and it asked DeepSeek for `high`. DeepSeek knows only three: it treats `medium` and `xhigh` as `high`. Every setup gets the same level, even if a skill asks for another. A result with low thinking says little about how the skills do with high thinking, so do not mix the two. If you change the line, a new comparison starts.

**Run it outside DeepSeek's busy hours.** From 9:00 to 12:00 and from 14:00 to 18:00 on weekdays, Beijing time, DeepSeek charges twice as much. The example settings hold the higher prices, so at other times you pay about half of what the tool shows.

## Stop and go on

In the app, press "Stop", and "Go on" when you want the rest. On the command line, press Ctrl-C to stop. To go on, run the same command again from the same folder. What is finished is not repeated. You can change the limits and prices between the two runs. If you change the skills, the model or the number of runs, a new comparison starts.

## When a skill asks you something

Nobody is there to answer while the agent works. Every setup is told so at the start, in the same words. Some skills tell the agent to ask anyway and wait. If it stops before its answer is saved, it is told once more that nobody can answer, and to finish. What follows counts in its cost, its time and its limits.

The results page shows how often each setup had to be told, in the row "had to be told to go on". A skill that works by asking you things may do better in real work than it does here.

## Read the results

Each comparison has its own folder in `runs/`, with `results.html`, `results.json`, every transcript and a copy of the parts of its task that it used. Git ignores `runs/`.

- **Effectiveness** is the average number of planted bugs found, out of six. For a task that is being measured, it is out of all its bugs. For bug reports and programming problems, it is the number fixed or solved, out of all tries. For web pages, it is the number of rounds in which you put a setup first.
- **In a review, a gap between bugs counts from 1.5.** The page calls anything smaller "too close to call".
- **A gap between fixed bugs, solved problems or your choices counts** if chance alone would give one as big less than 1 time in 60.
- **One task and one model** cannot show that a skill is better in general.

In "The numbers" on the results page, a badge beside each number compares the skill with no skill, such as "9% cheaper". Green is better and red is worse. The coloured end of the bar below it shows the same difference. With few repeats, a small difference can be luck.

Every page comes in light and dark. It follows your computer until you use the switch at the top. The app remembers your choice; a results page does not.

To score a saved comparison again for free, run `uv run openskillsbench report runs/<folder>`. This now works after the task is edited too, such as when a brief is renamed, because each comparison keeps its own copy of the task. While the task still gives the model the same, its newest answers and checks are used. A comparison whose task changed cannot go on, but you can still rebuild its results and rank its pages. Programming problems are not copied, so their download must still be on this computer.

The copy does not help a comparison saved before there were copies, or after a change to the instructions that openskillsbench itself gives the model. Then the old results page stays as it was.

## Where things are

| Path | What it is |
| --- | --- |
| [src/openskillsbench/](src/openskillsbench/README.md) | The code, with a guide to each file |
| [docs/roadmap.md](docs/roadmap.md) | Phases and tasks, from the first comparison to public results |
| [docs/prd-v0.2.md](docs/prd-v0.2.md) | Product requirements, draft v0.2 (working title: SkillBench) |
| [PRODUCT.md](PRODUCT.md) | Who the app is for and what must stay true |
| [DESIGN.md](DESIGN.md) | Colours, type and rules for how the app looks |
| [brand/](brand/README.md) | The logo, its colours and letters, and how to use them |
| [docs/design-review.md](docs/design-review.md) | Design review of the mockup, with what has been fixed |
| [docs/pilot-plan.md](docs/pilot-plan.md) | Earlier 18-review pilot, replaced by the roadmap. Never run |
| [mockup/project/](mockup/project/) | Source of the clickable mockup |

## About the mockup

`Main.dc.html` holds every screen. The other `.dc.html` files open it at a particular state, and `canvas.json` sets the layout. The files are exported from a Claude Design canvas and need its `support.js` runtime, which is not included, so they don't run when opened directly in a browser. The skills, star counts and scores in them are made up.

The PRD and the pilot plan are Markdown exports. The architecture diagram in the PRD was flattened to text.
