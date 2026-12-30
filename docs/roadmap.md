# Roadmap

28 December 2026 · Draft

This starts with a small MVP and grows it into the app in the [PRD](prd-v0.2.md). FR numbers refer to the PRD, and F and T numbers to the [design review](design-review.md).

## Direction

**The MVP answers one question: on this task, which of my two skills works better, and what does each cost?**

After that, each phase removes one limit:

1. **Get one honest comparison** (MVP). Two skills and no skill, on one task, with numbers you can check by hand.
2. **Make it easy.** The app in the mockup replaces the command line.
3. **Make it general.** Twenty tasks instead of one, so a result says something about the skill and not only about one task.
4. **Share it.** Published results that other people can repeat.

The app stays model agnostic throughout: any provider with an address in Anthropic’s API format, using your own key, or a model on your own computer.

## Where things stand

Phases 1 and 2 are built, and both gates pass on Kai’s Mac. Phase 3 has started. Kai ran the first paid test on DeepSeek: one review for each setup, $0.03 in total. It showed two problems. Neither skill loaded, and every setup found all six bugs. Skills are now started by name, which is tested only on the free stand-in model. The bugs were made harder, but five more reviews without a skill still found 5.8 of 6, for $0.11. A larger task with 18 possible bugs did not help: five reviews without a skill found 17.4 of 18, for $0.36. So there are no six bugs to keep, and task 3.3c is dropped. Kai chose another kind of task instead: hard programming problems, judged by running the program. It is built and tested on the free stand-in model. A design task is built as well: small web pages that Kai ranks without knowing who made them. Kai made and ranked the first nine heroes with two real skills, for $1.01. The app is built too, ahead of the rest of phase 4, and works with the stand-in model. Still open: measure how many of the 73 problems DeepSeek Flash solves without a skill, and decide whether to pay for the full set of heroes.

| | Phase | Outcome | Status | API spend on DeepSeek Flash | Claude’s build time |
| --- | --- | --- | --- | --- | --- |
| **Now: MVP** | 1. Safe runner | Claude Code reviews code in a sealed container | Done | None | 20 to 40 minutes |
| | 2. Task, scoring and results | One command runs a full comparison on a stand-in model | Done | None | 20 to 40 minutes |
| | 3. Real comparison | Your two skills, measured | In progress: the first design comparison is done, and the reported bugs and programming problems are ready for a real model | Reported bugs, a rough guess: $0.20 to $1 to measure all 12, then $1.40 to $7.30 to compare on 6 of them. Problems: $1 to $5.50 to measure, then about $2.50 to $13.50 to compare. Designs: about $1.25 for 9 whole pages, from six real ones. 9 heroes with low thinking cost $1.01, so all 90 would cost about $10 | Under 15 minutes |
| **Next** | 4. App | The same comparison without the command line | In progress: 4.1 is done, and 4.2, 4.3 and 4.8 in part | $2.50 to $9 | 2 to 3 hours |
| **Later** | 5. Verdicts | “Better”, “worse” or “no clear difference”, from 20 tasks | Not started | $9 to $33 for each three-skill comparison | Set after phase 4 |
| | 6. Sharing | Public results that others can repeat | Not started | Set later | Set later |

There are no calendar dates because no deadline has been set. Spend uses the PRD’s assumed token counts, which phase 3 replaces with real ones. Build times are rough and exclude paid runs. Reviews run one at a time with a 15-minute limit each, so the 15 reviews in one comparison take at most 3 hours 45 minutes.

## What the MVP does

You name two skill folders and start one command. It shows the estimated cost and asks before spending. Then it runs 15 code reviews in shuffled order: five with no skill, five with skill A and five with skill B. A results page opens in the browser.

*Example of the results. These numbers are made up.*

| | No skill | Skill A | Skill B |
| --- | --- | --- | --- |
| **Effectiveness:** bugs found, out of 6 | 2.8 | 4.8 | 3.2 |
| Lowest and highest run | 2 to 4 | 4 to 5 | 2 to 4 |
| False alarms per review | 0.6 | 1.8 | 0.4 |
| Runs where the skill loaded | – | 5 of 5 | 5 of 5 |
| **Cost** per review | $0.04 | $0.07 | $0.05 |
| Cost per bug found | $0.014 | $0.015 | $0.016 |
| Time per review | 3 min | 6 min | 4 min |

> On this task, Skill A found more bugs than Skill B or no skill. It cost $0.03 more per review than no skill and raised more false alarms. Skill B and no skill are too close to call.

### Why it is set up this way

| Choice | Reason |
| --- | --- |
| The task is a code review with six planted bugs | With one task, pass or fail says almost nothing. Six known bugs give a score from 0 to 6 |
| No skill is always included | Without it you could learn that A beats B while both are worse than installing nothing. It adds five reviews to the ten the skills need |
| Five runs each, not three | The same skill scores differently each time. If two skills are equally good, three runs still put them a bug or more apart about 1 time in 3, and five runs about 1 in 6 |
| A gap counts only from 1.5 bugs | With five runs, two equal skills get that far apart about 3% of the time. A real gap of two bugs is caught 78% of the time, and three bugs 95% |
| A small runner on Docker, not Harbor | The MVP needs little of what Harbor offers, and Harbor’s network lock is unproven on a Mac. Docker [documents its own](https://docs.docker.com/reference/cli/docker/network/create/#internal). Harbor is looked at again in phase 4 |
| One command, no app screens yet | The app is the largest piece of work, and it should be built around real results |

The percentages come from a simulation of this design, not from real reviews. Phase 3 shows whether real skills vary as much.

**What it cannot tell you:** whether a skill is better in general, because the result covers one task on one model. It also cannot tell you whether Claude Code would choose the skill by itself, because each skill is started by name.

## MVP tasks

### Phase 1: Safe runner

**Done on 27 December.** Free. Everything here uses a stand-in model and a fake key.

| Task | Done when | Owner | Needs | PRD |
| --- | --- | --- | --- | --- |
| 1.1 Settings file | It holds two skill folders, the provider’s address, model, prices, number of runs and limits. It names where the key is, never the key itself | Claude | – | FR-037 |
| 1.2 Skill check | A folder without a valid `SKILL.md` is refused before anything runs, and each skill’s fingerprint is recorded | Claude | – | FR-001, FR-003, FR-004 |
| 1.3 Container | Each review gets a new container with a pinned Claude Code, the task, and one skill or none | Claude | 1.2 | FR-007, FR-011 |
| 1.4 Key proxy | It adds the key outside the container, forwards only to the chosen provider and model, counts tokens, and stops at the spending limit | Claude | 1.1 | FR-005, FR-012, FR-038 |
| 1.5 Safety test | All the checks in the gate pass | Claude | 1.3, 1.4 | FR-005, FR-007, FR-011, FR-012 |

**Gate:** from inside the container, the key cannot be found, and nothing but the key proxy can be reached: no website, and no other service on this Mac. Each setup sees only its own skill, and the spending limit stops a run.

**Result:** passed. `tests/test_safety.py` checks each point with real containers and the real Claude Code. Run it again after any change to the runner or to Docker.

### Phase 2: Task, scoring and results

**Done on 27 December.** Free.

| Task | Done when | Owner | Needs | PRD |
| --- | --- | --- | --- | --- |
| 2.1 Write the task | A small Python change has six planted bugs, one visible in the change and five only by reading another file, plus two harmless look-alikes to tempt false alarms | Claude | – | FR-031 |
| 2.2 Score a review | Once the container has stopped, a script outside it matches each finding to a planted bug by file and line, and lists anything it cannot match. The answers never enter the container | Claude | 2.1 | FR-013, FR-015 |
| 2.3 Test the scoring | A perfect review scores 6 with no false alarms, an empty one scores 0, a wrong one counts as false alarms, and scoring twice gives the same answer | Claude | 2.2 | FR-013, FR-031 |
| 2.4 `compare` command | It shows the estimate, asks, runs all 15 reviews shuffled, and saves each one as it finishes | Claude | Phase 1, 2.3 | FR-008 to FR-010, FR-029, FR-030 |
| 2.5 Results page | It shows the table above and every review behind it with its tokens, applies the 1.5-bug rule, and saves the raw data | Claude | 2.4 | FR-017 to FR-019, FR-028 |

**Gate:** a full comparison runs on the stand-in model. Stopping it halfway and starting again repeats no finished review.

**Result:** passed. A comparison was killed after 6 of 15 reviews. Starting it again did the other 9 and left the first 6 unchanged.

### Phase 3: Real comparison

Costs money. Every step counts towards the $5 limit.

| Task | Done when | Owner | Needs | Reviews |
| --- | --- | --- | --- | --- |
| 3.1 Choose and connect | Two skills are chosen, a DeepSeek key is set in the terminal, and the $5 limit is approved | Kai | – | 0. Done, except for approving the $5 |
| 3.2 One review per setup | The transcript, tokens and cost are saved, and we can see whether each skill loaded | Kai | 3.1, phase 2 | 3. Done: neither skill loaded, so skills are now started by name |
| 3.3a Check the difficulty | With no skill, the agent finds 2 to 4 of the 6 bugs on average | Kai starts it | 3.2 | 5. Done: 5.8 of 6, so the task is too easy |
| 3.3b Measure 18 bugs | Five reviews without a skill show how often each bug of the `pauses` task is found. Claude reads every finding and keeps six bugs that were found about half the time | Kai starts it, Claude chooses | 3.3a | 5. Done: 17.4 of 18, so there are no six to keep |
| 3.3c Check the six | Dropped, because 3.3b left nothing to check | – | 3.3b | 0 |
| 3.3d Build the programming problems | 73 hard contest problems can be tried, judged and compared, tested on the stand-in model | Claude | 3.3b | 0. Done |
| 3.3e Measure the problems | Each problem is tried once without a skill, and the ones the model fails are known | Kai starts it | 3.3d | 73 tries |
| 3.3f Build the reported bugs | 12 small projects with a bug report can be fixed, judged and compared, tested on the stand-in model | Claude | 3.3b | 0. Done |
| 3.3g Measure the reported bugs | Each bug is tried once without a skill, and the ones the model fails are known | Kai starts it | 3.3f | 12 tries |
| 3.4 Run the comparison | Two skills and no skill have tried the chosen problems, and the results page is filled in | Kai starts it | 3.3e | 180 tries for 20 problems with 3 runs |
| 3.4a Build the design task | Ten briefs can be made, checked, judged blind and compared, tested on the stand-in model | Claude | – | 0. Done |
| 3.4b First look at designs | Three heroes are made once by each setup. We can see that both skills load, that the model reads its screenshots, and what a hero costs | Kai starts it and judges 3 rounds | 3.4e | 9 heroes. Done, for $1.01. One reached the time limit |
| 3.4c Compare the design skills | Kai has judged all rounds, and the results page shows design and cost | Kai starts it and judges 30 rounds | 3.4b | 90 heroes |
| 3.4d Go on when a skill asks something | Every setup is told that nobody can answer. An agent that stops without its answer gets one fixed reply, and the results page counts how often | Claude | 3.4a | 0. Done |
| 3.4e Make designs cheaper | A task for the first screen only, and a setting for how much the model thinks, tested on the stand-in model | Claude | 3.4a | 0. Done |
| 3.5 Check by hand | Kai has read one try from each setup and agrees with the verdicts | Kai | 3.4 | 0 |
| 3.6 Update the plan | Real costs replace the PRD’s estimates, and the next phase is confirmed or changed | Claude, Kai | 3.5 | 0 |

**The MVP is done when** Kai can say how many problems each skill solved compared with no skill, and what each try cost. The key must appear in no saved file, and comparing two other skills must need only two new folder paths.

## After the MVP

### Phase 4: App (M1)

| Task | Notes |
| --- | --- |
| 4.1 Build Compare, Run and Results | Done on 28 December. The results open as the saved page. FR-032, FR-034 |
| 4.2 Connect real runs | Built, and tested on the stand-in model. Done when Kai has finished one real run in the app. FR-012, FR-029, FR-030 |
| 4.3 Build Models and Connect a provider | Built as part of the form. For now the key is not kept between sessions. Still open: show “Tested” only for a provider that has completed a real run. FR-005, FR-037 |
| 4.4 Add skills from GitHub | Keep the subfolder in the link (F11) and check the skill before spending (F12). FR-002, FR-003 |
| 4.5 Choose the runner | Decide between Harbor and the MVP’s runner before more tasks are written, because it sets the task format |
| 4.6 Grow to five tasks and more skills | Allows the quick check, with one set of no-skill runs shared by every skill. FR-027 |
| 4.7 Save results on the computer | FR-035 |
| 4.8 Handle what goes wrong | Docker off, key rejected and limit reached are done. Still open: lost connection, rate limit and sleep share one “paused” screen |
| 4.9 One install command and instructions | Then watch one person who has never seen the app use it, and fix what stops them |

The quick check is the only run size, so it becomes the default (F22). Keyboard focus and announcements are built in from the start (T3, T4, T5, T8). If this phase has to shrink, cut the task preview and Markdown export first.

**Gate:** someone new gets a result within 30 minutes of starting the install, not counting run time.

### Phase 5: Verdicts (M2)

- Fifteen more tasks, making 20
- The full run, with intervals, verdicts and skills compared with each other (FR-016)
- A `reproduce` command (FR-020)
- The gallery, starting with one verified comparison of three skills (FR-033, FR-036). Until then its page stays hidden, because the mockup’s results are made up

**Gate:** a second person repeats the comparison and gets overlapping intervals.

### Phase 6: Sharing (M3, then M4)

- A public results site, with results sent in by pull request
- Codex, which also opens the app to providers that only offer OpenAI’s format (FR-006)
- Then a second type of task, contributed tasks and rankings

**Not planned:** signing in with a subscription such as Claude Pro. Anthropic [does not let other apps handle those logins](https://code.claude.com/docs/en/legal-and-compliance).

## Decisions for Kai

| Decision | Needed before | Recommendation |
| --- | --- | --- |
| How much to spend on measuring the problems | Task 3.3e | Start with the $1 limit. The order is mixed, so what is done by then is a fair sample. Raise it if the first results look useful |
| Which two skills to compare on programming problems, or on reported bugs | Task 3.4 | `tdd-workflow` and `verification-loop` from ECC, which are already installed. The two review skills do not fit this task |
| How much the comparison may cost. The $5 limit may be too low for 180 tries | Task 3.4 | Decide with the real cost for each try from 3.3e |
| How much the 90 heroes may cost | Task 3.4c | Decide with the real cost for each hero from 3.4b |
| Make the repository private? It is public, along with the PRD’s note that authors will not be warned about poor results | Now | Private until the MVP is done |
| The most a quick check and a full run may cost | Task 3.2 | Set both before seeing real costs, so the results cannot sway them |
| Where saved results live. The PRD says a database in Docker | Task 4.7 | A single SQLite file, so results open when Docker is off |
| Which model the first verified results use | Phase 5 | Decide after the MVP |

## Risks

| Risk | Sign | Response |
| --- | --- | --- |
| A skill does not load, so its result is really the no-skill result. This happened in the first paid test | The results page warns when a skill loaded in fewer than all its runs | Skills are now started by name. Check the row “where the skill loaded” before reading the scores |
| Skills or sub-agents misbehave on a model that is not Claude, which Anthropic [does not support](https://code.claude.com/docs/en/llm-gateway) | Task 3.2 fails | Try DeepSeek V4 Pro, then another provider. Only the settings file changes |
| The task is too easy or too hard to separate the skills. All three versions so far were too easy | With no skill, the agent averages more than 4 bugs, or fewer than 2 | Making the project four times larger did not help, so the next task is not built on a guess. It takes problems that others marked as hard, and keeps the ones the model fails |
| The model solves nearly all 73 problems, or almost none | Task 3.3e leaves fewer than 10 problems, or the ones left are never solved by anyone | A weaker model, or a different kind of task. Decide after the first round |
| The three pages in a round look alike, so the choices are noise | Many shared places in 3.4b, or pages that differ only in small ways | Write briefs that leave more room, or compare skills that differ more |
| A skill keeps asking questions, so its result says little about it | The row “had to be told to go on” is high for one skill, or its pages are missing | Read what it asked. If it matters, let a second model play the client with a fixed answer sheet for each brief |
| The model cannot use its screenshots | In 3.4b, the transcripts show no picture, or an error after one | Compare anyway, because every setup has the same limit, or use another model |
| The script misses valid findings, or the agent finds a real bug nobody planted | Unmatched findings that look right in 3.5 | Fix the matching or the answers, and rescore the saved reviews for free |
| The container can still reach the internet or this Mac | The safety test fails. It passes today, but a Docker update could change that | Fix it before any paid run |
| One model call passes the spending limit. DeepSeek may raise the output limit that the estimate relies on | In 3.2, a call costs more than was set aside | The next call is refused, so the excess is one call. A small prepaid balance at the provider works as a second limit |
| Reviews cost more than people will pay | Task 3.2 costs well over $0.08 a review | Try a cheaper model before starting phase 4 |

## What changed on 29 December

- **A new kind of task: reported bugs.** Kai asked for debugging or review tasks from a list of bugs that are hard for a model. There are 12, two of each kind: timing, several systems, state, environment, logic and security. The agent has to fix the bug, not only name it, because the review tasks showed that naming bugs is too easy for DeepSeek Flash. How hard these are for a real model is not known yet.

## What changed on 28 December

- **First paid test.** Three reviews on DeepSeek cost $0.03. Neither skill loaded, and all three reviews found 6 of 6 bugs with no false alarms.
- **Skills are started by name.** The first plan was to let Claude Code choose, and to add named runs if it did not. It did not, so named runs are now the only kind. The PRD still has it the other way round, with named runs only as an extra check. Measuring whether a skill loads by itself moves to a later phase.
- **Harder bugs were not hard enough.** All six were replaced, and five of them need a file that the change does not touch. Five reviews without a skill still found 5.8 of 6, for $0.11. The project was small enough to read whole, and its comments gave every rule.
- **A second, larger task.** `pauses` is a billing service of about 4,900 lines, four times as many as `refunds`. It has 18 possible bugs that can be switched on and off. Measuring comes first, and then six are kept. That adds one round of five reviews.
- **The larger task is too easy as well.** Five reviews without a skill found 17.4 of 18 bugs, for $0.36. Seventeen were found every time. The share found is the same as for `refunds`, 97%, so a larger project did not make the bugs harder to find.
- **The model suspects a test.** All five reviews mention planted bugs or a grader in their reasoning.
- **A new kind of task: programming problems.** Kai asked for algorithm problems, such as Advent of Code. Its author asks people not to copy its puzzles and not to use AI on them, so the problems come from LiveCodeBench. Its licence is unclear, so each user downloads the file and nothing from it is in this repository.
- **Seven of the 80 hard problems are left out.** Six accept several right answers but are judged against one. One has a wrong answer in its published tests.
- **A design task.** Kai asked to compare skills on a landing page or a small component. There are ten briefs. A person ranks the pages, because designers often disagree and no program can settle it. The skills to start with are Anthropic’s `frontend-design` and `impeccable`.
- **Whole pages cost too much, so there are heroes.** Kai's first design run made 6 of 9 pages and stopped at its $1 limit. About 60% of the money went on thinking. Kai asked for something smaller, so a second design task asks for the first screen only, and the settings can now ask the model to think less. The unfinished run is kept, but cannot go on since the briefs changed.
- **The app came early.** Kai wanted to start comparisons from the browser. It sets up, starts, stops and resumes a comparison, asks for a higher limit, and opens the ranking and the results. It shares its steps and its saved runs with the command line.
- **Heroes are not as cheap as guessed.** Nine cost $1.01 with low thinking. The guess was $0.20 to $0.55.
- **All pages were redesigned.** Kai asked for less clutter and a clearer order. Each page now starts with its one answer and the next button. The first skill, the second skill and no skill stand in the same order everywhere, and details are folded. [The design document](../DESIGN.md) has the rules.
- **New briefs, with a style.** Kai asked for more varied businesses, a guideline for the style, and no names of fonts. Eight heroes and three pages were replaced, among others by a real estate firm, a todo app and a passport office. Every brief now says how the page should look. Results from before this cannot be compared with new ones.
- **The finished pages can be opened.** Kai asked how to see them. After the reveal, the results page links to each page live, without internet access.
- **The sandbox can have a browser.** Only the design task uses it. It takes about 1 GB, not the few hundred MB that Claude first guessed.
- **Skills that ask questions.** Kai asked what happens when a skill wants an answer. The agent would have stopped with nothing done. It is now told that nobody can answer, and gets one reply if it stops anyway. `impeccable` is likely to need it, because its instructions tell it to interview the user first.
- **The scoring missed right findings.** The page first said 16.2 of 18. Two bugs can share a spot in the code, and the script credited both findings to one bug. It now gives the same result as reading the findings by hand.
- **The difficulty check is no longer thrown away.** `--no-skill-only` does the five no-skill reviews first, and the full comparison reuses them. That saves five reviews, but they run at another time than the rest.

## What changed on 27 December

- **Smaller first version.** It was an app with five tasks. It is now one command with one task and two skills.
- **The pilot is folded in.** Its safety test, first paid review and hand check are now tasks 1.5, 3.2 and 3.5. The [pilot plan](pilot-plan.md) is kept for its list of candidate skills.
- **Harbor is no longer needed first.** That removes the least certain step from the start.
- **Moved to phase 4:** the app screens, GitHub links, provider screens and tasks two to five.
- **Phases 1 and 2 are built.** Claude Code’s own built-in skills stay on in every setup, because that is what users have. The results page counts how often they were used.
- **The two skills are chosen:** `code-review` from ECC and `review-agent` from Codex. Both load in the sandbox on the free stand-in model. ECC’s is a command, so it runs as a copy with a skill name added.
- **The task’s change is now uncommitted.** ECC’s `code-review` looks only at uncommitted changes, and would have found nothing to review on a branch. The bugs, the answers and the scoring are the same.
- **Kept:** the no-skill comparison, sealed containers, the spending limit, resume and the choice of provider.
