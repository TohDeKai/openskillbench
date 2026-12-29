# SkillBench PRD v0.2

Dec 22, 2026 · Kai · Updated Dec 27, 2026 to start with a smaller MVP

SkillBench is a simple app, run on the user’s own computer, that shows which public agent skill, if any, is worth installing for a given job. A user picks a type of task and the skills to compare, such as five code review skills. SkillBench runs them all, plus a no-skill baseline, on the same tasks in the real agent, with whichever model the user has an API key for, and reports accuracy, effectiveness, cost and time.

## Decisions to confirm

Rows 13 to 15 are Kai’s direction. Every other row is a proposal until Kai confirms it. The rest of this document assumes the proposals hold.

| # | Decision | Proposal | Why |
| --- | --- | --- | --- |
| 1 | Positioning | Open, user-run comparison of rival skills, with job-specific tasks and metrics | Head-to-head comparison alone is no longer new; depth in one job, in the real agent, is still open |
| 2 | Name | Choose a new public name before the first release; SkillBench is a working title | A GitHub search finds 84 repositories with “skillbench” in the name, and the PyPI and npm names are taken |
| 3 | Skill format | Agent Skills specification only | One open format with a reference validator |
| 4 | First agent | Claude Code, then Codex to prove the adapter design | Both run headless and support skills |
| 5 | Execution method | The real agent CLI, never skill text pasted into an API call | Pasting skips discovery, which is where a skill can fail to load at all |
| 6 | Execution layer | A small runner of our own on Docker for the MVP; choose between it and Harbor before writing more tasks | The MVP needs little of Harbor, whose network lock is unproven on a Mac. Harbor documents isolated runs, separate scoring and pinned skills, under Apache-2.0; Skillarena has no container sandbox |
| 7 | First task pack | Code review only, 20 tasks | Missed bugs and false alarms can be counted, and depth in one area gives a usable verdict |
| 8 | Benchmark contributions | Curated at launch, open by pull request after the first pack is stable | Weak tasks would damage trust early |
| 9 | Result verification | A user’s own results are marked self-saved; only results the maintainers re-ran are marked verified and enter the gallery | A submitted report cannot prove that a run happened |
| 10 | Skill storage | Store the commit and a content hash, not the contents | Avoids redistributing work under unknown licences |
| 11 | LLM judge | One pinned judge, reported separately from the pass rate | Judge scores drift and can favour related models |
| 12 | Licence | Apache-2.0 for the engine and tasks | Matches Harbor and SkillsBench, so work can be shared |
| 13 | Interface | A locally hosted web app with saved results and a gallery of verified ones; the CLI runs the same engine | Kai’s direction on 22 December 2026: a simpler experience than SkillzBench |
| 14 | Models | Any model the user has an API key for, if the agent can reach its provider; one model per experiment | Kai’s direction on 25 December 2026: the app is model agnostic |
| 15 | MVP | Two skills compared on one task, showing how effective each is and what it costs | Kai’s direction on 27 December 2026. The [roadmap](roadmap.md) sets out the phases and tasks |

## Problem and positioning

A developer choosing between several public skills for the same job has no neutral evidence about which one works. Skills can also make things worse: in the first version of the SkillsBench paper, curated skills lowered the pass rate on [16 of 84 tasks](https://arxiv.org/html/2602.12670v1).

### What already exists

| Project | What it does | What it leaves open |
| --- | --- | --- |
| [SkillzBench](https://skillzbench.com/) (closest product) | Publishes measured results for 502 public skills, with [head-to-head pages](https://skillzbench.com/versus) for 64 of them | Uses its [own minimal agent with three tools](https://skillzbench.com/methodology), not Claude Code or Codex. Its pages show no code review category, cost results, open source harness or way to run your own comparison |
| [Skillarena](https://github.com/caioagiani/skillarena) (closest tool) | MIT-licensed CLI that runs several skills against a baseline in Claude Code, OpenCode or Codex, with pass rate, cost and custom tasks | No container sandbox, so skills run directly on the computer; 13 general coding tasks, none for code review; no public leaderboard yet; 0 stars when checked |
| [Skillmark](https://skillmark.sh/) | CLI and public leaderboard with accuracy, tokens and cost | Lists 5 skills; does not say whether they share tasks |
| [SkillsBench](https://arxiv.org/abs/2602.12670) | Academic benchmark of whether skills help: 87 tasks, 18 model and agent setups, average pass rate up from 33.9% to 50.5% | Skills are curated for its own tasks, so rival public skills are not ranked |
| [NVIDIA SkillEvaluator](https://docs.nvidia.com/skills/skillevaluator/tier3-live-evaluation.md) | Tests one skill with and without it, on tasks its author supplies | Private authoring tool, not a comparison |
| [ReviewBench](https://github.blog/ai-and-ml/reviewbench-an-open-benchmark-for-ai-code-review/) | Scores code review agents on 219 public pull requests | Compares whole agents, not skills; its tasks could seed our first pack if the licence allows |

### Our claim

Anyone can choose rival skills and a type of task, run them in the agent and on the model they really use, and get metrics that suit that job. The task packs and metrics are the product; the runner is not new. Contributing a code review pack to Skillarena is an alternative to a separate project, but only once it can run skills in a sandbox.

## Users

| User | Job to be done | Served in |
| --- | --- | --- |
| Skill user (primary) | Decide which skill to install, or whether to install none | Version 1 |
| Skill author | Show that a skill works, and see where it fails | Version 1 |
| Researcher | Reuse the tasks and raw results | After version 1 |

## Scope

Version 1 is a local web app on top of the benchmark engine, with one task pack and one verified comparison in its gallery. A public website follows once there are enough verified results to browse.

| Version 1 | Next | Later or never |
| --- | --- | --- |
| Import skills from a folder or public GitHub repository | Public results site built from a results repository | Hosted runs and sponsored credits |
| Claude Code adapter | Codex adapter | Other agents, by contribution |
| API keys from Anthropic, DeepSeek or any provider with an address in Anthropic’s API format | Providers that only offer OpenAI’s format, through the Codex adapter | Signing in with a subscription, such as Claude Pro |
| Code review pack, 20 tasks | Second pack, frontend | Community task packs |
| Compare one or more skills with a baseline | Community result submissions, unranked | Rankings per pack, agent and model |
| Local web app, saved results, verified gallery, and JSON and Markdown reports | LLM judge for visual quality | Paid tiers, skill editing, automatic skill discovery |

The algorithm category is dropped. Advent of Code asks people [not to copy its puzzle text or inputs](https://adventofcode.com/about) into repositories, and classic graph or dynamic programming exercises leave capable models little room to improve.

## Core concepts

| Concept | Definition | Must record |
| --- | --- | --- |
| Skill | A folder with a `SKILL.md` that follows the [Agent Skills specification](https://agentskills.io/specification.md) | Source, commit, content hash, licence, declared compatibility |
| Task | A prompt, a starting workspace and automatic checks | ID, version, required checks, time limit |
| Task pack | A versioned set of tasks for one job, such as code review | Version, task list, which skills are eligible |
| Model connection | The provider address, model, key and prices an experiment uses | Address, model name and prices, never the key |
| Arm | One setup being compared: the baseline or a named skill | Skill hash, or none |
| Trial | One run of one task in one arm | Transcript, output, checks, tokens, cost, duration, whether the skill activated |
| Experiment | All trials for a set of arms on one pack, agent and model | Manifest, seed, trial list, results |

A skill is only compared on a pack that matches its stated purpose. A code review skill scored on frontend tasks says nothing about the skill.

## Evaluation methodology

### What is compared

1. **Baseline:** the agent gets the task with no skill installed.
2. **Skill available:** the skill is installed and the agent decides whether to use it. This is the headline result, because it is what a user gets after installing.
3. **Skill forced:** the prompt invokes the skill by name. This diagnostic runs only when activation is below 80%, to separate “never loaded” from “loaded but did not help”.

Prompts never name or hint at a skill in the first two arms. Model, agent version, tools, limits and starting files are identical, and trials from all arms are shuffled together so provider changes affect them equally. Agent CLIs may not expose temperature, so it is recorded when available rather than required.

An experiment uses one model for everything, including background calls and sub-agents. Comparing skills on two models takes two experiments, and their results are never pooled.

### How a trial is scored

- A trial passes when every required check passes. The pass rate is the headline metric.
- Each pack’s own criteria are also reported one by one.
- Running out of time, tokens or budget counts as a fail. Infrastructure errors, such as an API outage, are excluded, rerun and counted in the report.
- Visual quality comes from an LLM judge, is shown separately and never changes the pass rate.

### Metrics for the code review pack

Each task is a code change with known, planted defects, or a clean change with none. The agent writes its findings to a file, and the checks match them to the known defects by file and line.

| What users ask | Metric |
| --- | --- |
| Is it accurate? | Precision: the share of findings that match a real defect |
| Is it effective? | Recall: the share of known defects found, also split by severity |
| Does it cry wolf? | Findings raised on clean changes |
| What does it cost? | Tokens and estimated spend per review |
| How long does it take? | Minutes per review |

A trial passes when it finds every serious defect and stays within the task’s limit on false findings. Unmatched findings from the MVP are read by a person, because some may be real defects nobody planted.

### How the result is stated

The headline is the difference in pass rate, in percentage points, with a 95% interval from a bootstrap that resamples tasks. Relative improvement is dropped: it is undefined when the baseline is zero, and makes a move from 2% to 4% read as “100% better”.

| Interval for the difference | Verdict |
| --- | --- |
| Entirely above zero | Better than baseline |
| Entirely below zero | Worse than baseline |
| Includes zero | No clear difference, shown with the interval |

Cost sits beside quality as added cost per trial and cost per passed task. The ratio of quality gained to cost added is dropped, because it breaks when a skill saves money or changes cost by almost nothing.

### How many runs are needed

Five tasks with three repetitions cannot support a verdict. The table comes from a simulation of this method, not from real agent runs.

| Design | Trials for baseline plus one skill | Detects a 10-point gain | Detects a 17-point gain | Detects a 30-point gain | False alarms |
| --- | --- | --- | --- | --- | --- |
| 5 tasks × 3 runs | 30 | 17% | 25% | 50% | 13% |
| 20 tasks × 3 runs | 120 | 24% | 52% | 92% | 7% |
| 20 tasks × 5 runs | 200 | 36% | 69% | 99% | 7% |
| 50 tasks × 5 runs | 500 | 66% | 98% | 100% | 6% |

A gain of 17 points is close to the [16.6-point average in SkillsBench](https://arxiv.org/abs/2602.12670), and its software engineering tasks gained [11.6 points](https://arxiv.org/pdf/2602.12670). Even a standard run will often miss an effect that size, so many honest results will read “no clear difference”.

The CLI therefore has two modes. **Quick** (5 tasks × 3 runs) helps authors debug and prints no verdict. **Standard** (20 tasks × 5 runs) prints a verdict and is the minimum for publishing. Each extra skill adds 100 trials, because all skills share one baseline.

The simulation used pass or fail tasks with widely varied difficulty, an effect that varied by 10 points between tasks, and 1,500 simulated experiments per cell. Rerun it with real variance once five tasks have been run.

### Keeping the comparison fair

- Every task has a reference solution that passes and a known bad solution that fails.
- Tasks the baseline always passes or always fails in trial runs are fixed or replaced.
- A pack can be too easy for one model and too hard for another. The report says when the baseline passed or failed every task, because skills then have little room to show a difference.
- Skills are scanned for task names, test details or solutions before a published run.
- Skills are also compared with each other, using the same interval method. A pair whose interval includes zero is shown as tied, and the report says how many skills were compared.
- Tasks in an open repository cannot stay secret. Maintainers keep a small private set and use it only to verify ranked results.

### LLM judge

The judge sees outputs without arm labels or skill names, in random order, against a versioned rubric. It stays out of published reports until it agrees with human raters on at least 80% of 50 sample pairs.

## Functional requirements

IDs FR-001 to FR-026 match version 0.1. “Changed” and “New” mark what differs from it.

### Version 1

| ID | Requirement | Done when | Change |
| --- | --- | --- | --- |
| FR-001 | Import a skill from a local folder | The folder is copied unmodified and its hash recorded | Kept |
| FR-002 | Import a skill from a public GitHub URL or subfolder | A branch URL is resolved to a commit before any run | Kept |
| FR-003 | Validate against the Agent Skills specification | An invalid skill fails before any model call, naming the field at fault | Changed |
| FR-004 | Pin skill versions | The same commit always gives the same hash | Kept |
| FR-005 | Use the user’s own API key, from any supported provider | The key appears in no sandbox, log, transcript or report | Changed |
| FR-006 | Run agents through adapters | Engine code outside the adapter never names an agent | Kept |
| FR-007 | Hold everything but the skill constant | The manifests of two arms differ only in the skill fields | Kept |
| FR-008, FR-009 | Run baseline and skill arms | One command runs every arm, shuffled | Changed |
| FR-010 | Repeat trials | Quick uses 3 runs and standard uses 5; both can be raised | Changed |
| FR-011 | Isolate every trial | Each trial starts in a new container with an empty home folder | Changed |
| FR-012 | Limit time, turns and spend | A trial that hits a limit stops and is scored as a fail | Changed |
| FR-013 | Score with automatic checks | Rerunning checks on a saved output gives the same score | Changed |
| FR-015 | Report each criterion | The report lists every check per trial | Kept |
| FR-016 | Compare with the baseline | The report gives the difference, interval and verdict against the baseline and between each pair of skills | Changed |
| FR-017, FR-018 | Produce JSON and readable reports | The JSON validates against a published, versioned schema | Changed |
| FR-019 | Report uncertainty | Quick mode never prints a verdict | Changed |
| FR-020 | Write a reproducibility manifest | `reproduce <manifest>` reruns the experiment and says whether the intervals overlap | Changed |
| FR-027 | Choose a task pack and several skills for one experiment | Three skills and a baseline share one set of baseline trials | New |
| FR-028 | Measure activation | The report shows how often the agent loaded each skill | New |
| FR-029 | Estimate cost before running | The CLI shows trial count and estimated spend at the chosen model’s prices, then asks to proceed. A model with no known price needs one entered first, or the spending limit cannot work | New |
| FR-030 | Resume an interrupted experiment | Completed trials are not run or paid for twice | New |
| FR-031 | Check tasks | `task check` confirms the reference passes and the known bad solution fails | New |
| FR-037 | Choose the provider and model | Changing provider needs no code change, and a key, address or model that fails a test call stops the run before any review | New |
| FR-038 | Keep to the chosen model | Every model call goes to the chosen model, and the report says if a skill asked for another | New |

### Local app, version 1

Screens and storage details belong to the app design. These are the outcomes it has to deliver.

| ID | Requirement | Done when | Change |
| --- | --- | --- | --- |
| FR-032 | Choose skills and a type of task in the app | A user starts a comparison without using the command line | New |
| FR-033 | Show an existing verified result before running | Choosing a verified skill and task pack shows the result first, and rerunning is optional | New |
| FR-034 | Show results simply | Accuracy, tokens, cost and time for every skill are visible on one screen, beside the baseline | New |
| FR-035 | Save a result locally | A saved result survives a restart and is marked self-saved | New |
| FR-036 | Browse a gallery of verified results | The gallery holds only results the maintainers re-ran, and a user cannot mark their own as verified | New |

Verified results ship with each release, so the gallery works without a hosted service. A verified result applies only to the exact skill version, task pack, agent and model it was run with.

### After version 1

| ID | Requirement | Change |
| --- | --- | --- |
| FR-014 | Score visual quality with a pinned, blind LLM judge | Changed |
| FR-021 to FR-023 | Browse skills, comparisons and individual experiments on a static site | Changed |
| FR-024 | Submit results as a pull request to a results repository, checked automatically | Changed |
| FR-025 | Rank skills within one pack, agent and model; no overall skill score | Changed |
| FR-026 | Label results shared by others Submitted or Reproducible, in addition to Self-saved and Verified | Changed |

“Submitted” means the report is valid. “Reproducible” means its skill and task pack are public and pinned. “Verified” means the maintainers re-ran it and the intervals overlapped.

## Architecture and security

A skill is untrusted code that the agent may run, so the sandbox is the security boundary and holds nothing worth stealing.

*Diagram: The agent sandbox never holds the API key (trial flow and trust boundary)*

Trusted: the engine on your machine\
Skill importer · pins commit, hash\
Experiment runner · shuffles all trials\
Key proxy · adds key, caps spend\
Model API · any provider, your account\
Agent sandbox (untrusted) · real agent CLI, task files, one skill or none · no keys, no personal files, new for each trial\
Verifier sandbox · runs the checks the · agent never sees\
Report: verdict, interval, cost, activation and manifest\
starts each trial\
model calls only\
scores

### Security rules

- Skill scripts never run on the host. Inside the sandbox the agent may run them, because scripts are [part of the skill format](https://agentskills.io/specification.md) and blocking them would test a different skill.
- The sandbox reaches the model only through the key proxy, which forwards only to the chosen provider’s address. Other network access is off unless a task lists the hosts it needs.
- The verifier runs after the agent stops, in a separate container, so a skill cannot read or edit the checks.
- Reports are scanned for secrets before they are saved. Users are advised to use a separate key, with a spending limit where the provider offers one.

### Technology

| Part | Choice |
| --- | --- |
| Engine and CLI | Python |
| Containers and trials | A small Docker runner for the MVP, then that or [Harbor](https://github.com/harbor-framework/harbor) |
| Task format | Set with the runner. [Harbor’s task folders](https://docs.harborframework.com/tasks/overview) plus our pack metadata if we choose Harbor |
| Code review checks | Python scripts that match findings to known defects; Playwright arrives with the frontend pack |
| Local app | Web app served from the user’s computer; framework set in the app design |
| Backend and database | Local only, with a small database in Docker for saved results; nothing hosted |

### Claude Code adapter

The adapter must not use Claude Code’s `--bare` mode. That mode gives clean runs, but Claude [is not told which skills are available](https://code.claude.com/docs/en/headless.md), so activation could not be measured. A fresh container with an empty home folder gives the same cleanliness. The CLI’s reported cost is an estimate and may not match another provider’s prices, so we work out cost from raw token counts and store the prices used.

Claude Code can use any address that speaks Anthropic’s API format, and [DeepSeek documents this setup](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code). It is not guaranteed for every model: Anthropic [does not support non-Claude models](https://code.claude.com/docs/en/llm-gateway) in Claude Code, and OpenRouter [guarantees it only for Claude models served by Anthropic](https://openrouter.ai/docs/guides/coding-agents/claude-code-integration). The app therefore labels each provider tested or untested.

### Harbor check

The MVP does not use Harbor. Before moving to it, all five answers must be yes. Its documentation suggests the first four are, but nothing has been tested. The MVP answers the fifth with its own runner:

- [ ] Can a skill be installed for one arm and left out of another without changing the task?
- [ ] Can model calls go through our key proxy, with no real key in the container?
- [ ] Can the verifier run in a separate container?
- [ ] Can we read the full transcript, token counts and skill activation?
- [ ] Do skills and sub-agents work when Claude Code runs a model that is not Claude?

## Roadmap

Each milestone ends at a gate. Missing a gate means changing the plan, not moving on.

| Milestone | Delivers | Gate |
| --- | --- | --- |
| M0: MVP | Two skills and a baseline compared on one task from one command, with effectiveness and real cost | Kai can say how many bugs each skill found compared with no skill and what each review cost, a hand check agrees with the scores, and the sandbox passes its safety test |
| M1: Working local app | The app to choose, run, view and save, with 5 tasks | A new user gets a quick report within 30 minutes of installing, excluding run time |
| M2: First verdict | 20 tasks, statistics, manifest, and the first verified comparison of at least 3 skills in the gallery | A second person reproduces it with overlapping intervals |
| M3: Results site | Static site, submissions by pull request, Codex adapter | Codex works without engine changes; 5 outside submissions |
| M4: Community | Second pack, contributed tasks, rankings, LLM judge | Set after M3 |

## Success measures

| Measure | Target for version 1 |
| --- | --- |
| Outside users who complete a run | 5 |
| Published comparisons | 1, covering at least 3 public skills |
| Independent reproductions with overlapping intervals | 1 |
| Trials lost to infrastructure errors | Under 5% |
| Someone installs, drops or fixes a skill because of a result | 3 reported cases |

The last measure is the one that shows the product works. Stars and total runs are tracked, but are not goals.

## Risks

| Risk | Response |
| --- | --- |
| Most results read “no clear difference” | Say so plainly, show the interval, and pick tasks with room to improve |
| A standard run costs more than people will pay | Measure cost in M0, share baselines, offer quick mode, cap spend |
| SkillzBench or Skillarena adds code review comparisons | Keep tasks portable, so the pack stays useful in another runner |
| A provider only partly supports the API format, so a result reflects the gap rather than the skill | Test call before each run, a tested or untested label, and the same model for every arm |
| Provider or agent updates change results | Pin versions, shuffle arms, date every result, and mark old ones stale |
| Skill authors tune for the public tasks | Leakage scan, private verification set, new pack versions |
| A skill author disputes a poor result | Publish transcripts and the manifest, and offer a rerun |
| A malicious skill steals data | Key proxy, network off by default, nothing personal in the sandbox |

## Cost, funding and launch decisions

Kai decided these on 22 December 2026, and changed the first on 25 December:

- **Model:** any model the user has an API key for, instead of Claude Opus 5.6 only. DeepSeek is the first one tested.
- **Funding:** Kai pays for maintainer re-runs for now.
- **Contacting authors:** skill authors are not told before a poor result is published, for now.

The cost of a trial is still unknown and depends on the model. These rough estimates are to be replaced by M0’s measurements.

| Run | Trials | DeepSeek Flash | DeepSeek V4 Pro | Claude Opus 5.6 |
| --- | --- | --- | --- | --- |
| One review | 1 | $0.02 to $0.08 | $0.10 to $0.38 | $0.45 to $1.60 |
| MVP comparison: 1 task, baseline and 2 skills, 5 runs | 15 | $0.35 to $1.25 | $1.50 to $6 | $6 to $24 |
| Quick: 5 tasks, baseline and 5 skills, 3 runs | 90 | $2 to $7 | $9 to $34 | $39 to $144 |
| Standard: 20 tasks, baseline and 1 skill, 5 runs | 200 | $5 to $17 | $21 to $75 | $86 to $320 |
| Standard: 20 tasks, baseline and 5 skills, 5 runs | 600 | $14 to $50 | $62 to $226 | $260 to $960 |

The estimate uses these list prices per million tokens. DeepSeek charges half as much outside its peak hours.

| Model | Input | Cache write | Cache read | Output |
| --- | --- | --- | --- | --- |
| [DeepSeek Flash, peak](https://api-docs.deepseek.com/quick_start/pricing) | $0.30 | Same as input | $0.006 | $1.20 |
| [DeepSeek V4 Pro, peak](https://api-docs.deepseek.com/quick_start/pricing) | $1.32 | Same as input | $0.044 | $3.96 |
| [Claude Opus 5.6](https://platform.claude.com/docs/en/about-claude/pricing?hsLang=en) | $4 | $5 | $0.20 | $20 |

The token counts are assumptions, and the same ones are used for every model: the low end is 8 turns, 50,000 tokens of context and 5,000 of output. The high end is 25 turns, 90,000 tokens of average context, 150,000 written to cache and 20,000 of output. Another model may need more or fewer turns. Skills that start several subagents could cost more.

## Principles

1. Publish evidence, including null and negative results.
2. Never print a verdict the data cannot support.
3. Test what a user actually gets after installing.
4. Show cost beside quality.
5. Keep the engine, tasks and method open.

## Sources

Checked on 22 December 2026, and the DeepSeek, OpenRouter and Claude Code gateway pages on 25 December. Small GitHub projects change quickly, so recheck them before launch.

- SkillzBench [home](https://skillzbench.com/), [comparisons](https://skillzbench.com/versus) and [methodology](https://skillzbench.com/methodology)
- [Skillarena](https://github.com/caioagiani/skillarena) and [Skillmark](https://skillmark.sh/)
- [ReviewBench](https://github.blog/ai-and-ml/reviewbench-an-open-benchmark-for-ai-code-review/)

* [SkillsBench paper, current version](https://arxiv.org/abs/2602.12670) and [first version](https://arxiv.org/html/2602.12670v1)
* [SkillsBench dataset, version 1.1, Apache-2.0](https://huggingface.co/datasets/benchflow/skillsbench)
* [Vals AI SkillsBench model leaderboard](https://vals.ai/benchmarks/skillsbench)
* [NVIDIA SkillEvaluator](https://docs.nvidia.com/skills/skillevaluator/tier3-live-evaluation.md)
* [Agent Skills specification](https://agentskills.io/specification.md) and [evaluation guide](https://agentskills.io/skill-creation/evaluating-skills.md)
* [Claude Code headless documentation](https://code.claude.com/docs/en/headless.md)
* [Claude Code gateway documentation](https://code.claude.com/docs/en/llm-gateway)
* [DeepSeek guide for Claude Code](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code) and [prices](https://api-docs.deepseek.com/quick_start/pricing)
* [OpenRouter guide for Claude Code](https://openrouter.ai/docs/guides/coding-agents/claude-code-integration)
* [OpenAI guide to evaluating skills with Codex](https://developers.openai.com/blog/eval-skills.md)
* [Harbor repository](https://github.com/harbor-framework/harbor) and [task format](https://docs.harborframework.com/tasks/overview)
* [Advent of Code FAQ](https://adventofcode.com/about)
