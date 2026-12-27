# Roadmap

27 December 2026 · Draft

This starts with a small MVP and grows it into the app in the [PRD](prd-v0.2.md). FR numbers refer to the PRD, and F and T numbers to the [design review](design-review.md).

## Direction

**The MVP answers one question: on this task, which of my two skills works better, and what does each cost?**

After that, each phase removes one limit:

1. **Get one honest comparison** (MVP). Two skills and no skill, on one task, with numbers you can check by hand.
2. **Make it easy.** The app in the mockup replaces the command line.
3. **Make it general.** Twenty tasks instead of one, so a result says something about the skill and not only about one task.
4. **Share it.** Published results that other people can repeat.

The app stays model agnostic throughout: any provider with an address in Anthropic’s API format, using your own key.

## Where things stand

Phases 1 and 2 are built, and both gates pass on Kai’s Mac. The [README](../README.md) shows how to run a comparison on the free stand-in model. No paid provider has been tried yet. Phase 3 has its two skills, and waits for a DeepSeek key and approval of the $5 limit.

| | Phase | Outcome | Status | API spend on DeepSeek Flash | Claude’s build time |
| --- | --- | --- | --- | --- | --- |
| **Now: MVP** | 1. Safe runner | Claude Code reviews code in a sealed container | Done | None | 20 to 40 minutes |
| | 2. Task, scoring and results | One command runs a full comparison on a stand-in model | Done | None | 20 to 40 minutes |
| | 3. Real comparison | Your two skills, measured | Blocked: needs a key and the $5 approval | $0.50 to $1.80, capped at $5 | Under 15 minutes |
| **Next** | 4. App | The same comparison without the command line | Not started | $2.50 to $9 | 2 to 3 hours |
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
| Runs where the skill loaded | – | 5 of 5 | 4 of 5 |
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

**What it cannot tell you:** whether a skill is better in general. The result covers one task on one model.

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
| 2.1 Write the task | A small Python change has six planted bugs, some visible in the change and some only by reading another file, plus two harmless look-alikes to tempt false alarms | Claude | – | FR-031 |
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
| 3.1 Choose and connect | Two skills are chosen, a DeepSeek key is set in the terminal, and the $5 limit is approved | Kai | – | 0 |
| 3.2 One review per skill | The transcript, tokens and cost are saved, and we can see whether each skill loaded | Claude | 3.1, phase 2 | 2 |
| 3.3 Check the difficulty | With no skill, the agent finds 2 to 4 of the 6 bugs on average. If not, change the task and repeat. These runs are not reused | Claude | 3.2 | 5 |
| 3.4 Run the comparison | All 15 reviews are finished and the results page is filled in | Claude | 3.3 | 15 |
| 3.5 Check by hand | Kai has read one review from each setup and every finding the script could not match, and agrees with the scores | Kai | 3.4 | 0 |
| 3.6 Update the plan | Real costs replace the PRD’s estimates, and the next phase is confirmed or changed | Claude, Kai | 3.5 | 0 |

**The MVP is done when** Kai can say how many bugs each skill found compared with no skill, and what each review cost. The key must appear in no saved file, and comparing two other code review skills must need only two new folder paths.

## After the MVP

### Phase 4: App (M1)

| Task | Notes |
| --- | --- |
| 4.1 Build Compare, Run and Results | Uses the reviews saved in phase 3, so it is free to build. FR-032, FR-034 |
| 4.2 Connect real runs | Start, progress, stop, resume and spending limit. FR-012, FR-029, FR-030 |
| 4.3 Build Models and Connect a provider | Decide where the key is kept between sessions. Show “Tested” only for a provider that has completed a real run. FR-005, FR-037 |
| 4.4 Add skills from GitHub | Keep the subfolder in the link (F11) and check the skill before spending (F12). FR-002, FR-003 |
| 4.5 Choose the runner | Decide between Harbor and the MVP’s runner before more tasks are written, because it sets the task format |
| 4.6 Grow to five tasks and more skills | Allows the quick check, with one set of no-skill runs shared by every skill. FR-027 |
| 4.7 Save results on the computer | FR-035 |
| 4.8 Handle what goes wrong | Docker off, key rejected, limit reached. Lost connection, rate limit and sleep share one “paused” screen |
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
| Approve a $5 limit and create a DeepSeek key for this | Task 3.1 | Approve. The phase 1 safety test passes |
| Make the repository private? It is public, along with the PRD’s note that authors will not be warned about poor results | Now | Private until the MVP is done |
| The most a quick check and a full run may cost | Task 3.2 | Set both before seeing real costs, so the results cannot sway them |
| Where saved results live. The PRD says a database in Docker | Task 4.7 | A single SQLite file, so results open when Docker is off |
| Which model the first verified results use | Phase 5 | Decide after the MVP |

## Risks

| Risk | Sign | Response |
| --- | --- | --- |
| Claude Code does not load a skill by itself, so its result is really the no-skill result | Loaded in fewer than 4 of 5 runs | Say so on the results page, and add runs that name the skill, reported separately |
| Skills or sub-agents misbehave on a model that is not Claude, which Anthropic [does not support](https://code.claude.com/docs/en/llm-gateway) | Task 3.2 fails | Try DeepSeek V4 Pro, then another provider. Only the settings file changes |
| The task is too easy or too hard to separate the skills | With no skill, the agent averages more than 4 bugs, or fewer than 2 | Change the task in 3.3, before paying for the comparison |
| The script misses valid findings, or the agent finds a real bug nobody planted | Unmatched findings that look right in 3.5 | Fix the matching or the answers, and rescore the saved reviews for free |
| The container can still reach the internet or this Mac | The safety test fails. It passes today, but a Docker update could change that | Fix it before any paid run |
| One model call passes the spending limit. DeepSeek may raise the output limit that the estimate relies on | In 3.2, a call costs more than was set aside | The next call is refused, so the excess is one call. A small prepaid balance at the provider works as a second limit |
| Reviews cost more than people will pay | Task 3.2 costs well over $0.08 a review | Try a cheaper model before starting phase 4 |

## What changed on 27 December

- **Smaller first version.** It was an app with five tasks. It is now one command with one task and two skills.
- **The pilot is folded in.** Its safety test, first paid review and hand check are now tasks 1.5, 3.2 and 3.5. The [pilot plan](pilot-plan.md) is kept for its list of candidate skills.
- **Harbor is no longer needed first.** That removes the least certain step from the start.
- **Moved to phase 4:** the app screens, GitHub links, provider screens and tasks two to five.
- **Phases 1 and 2 are built.** Claude Code’s own built-in skills stay on in every setup, because that is what users have. The results page counts how often they were used.
- **The two skills are chosen:** `code-review` from ECC and `review-agent` from Codex. Both load in the sandbox on the free stand-in model. ECC’s is a command, so it runs as a copy with a skill name added.
- **The task’s change is now uncommitted.** ECC’s `code-review` looks only at uncommitted changes, and would have found nothing to review on a branch. The bugs, the answers and the scoring are the same.
- **Kept:** the no-skill comparison, sealed containers, the spending limit, resume and the choice of provider.
