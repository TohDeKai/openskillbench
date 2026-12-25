# Roadmap to the first working version

25 December 2026 · Draft

This covers the work from today’s mockup to milestone M1 in the [PRD](prd-v0.2.md): an app someone can install and use to compare real skills. FR numbers refer to the PRD, and F and T numbers to the [design review](design-review.md).

## What the first working version does

A developer opens the app on their own computer, adds an API key from a provider of their choice, picks a model and one or more code review skills, and sees the estimated cost. They start a quick check, and the app runs the skills and a no-skill baseline on five tasks in Docker. It then shows reviews passed, tokens, cost and time side by side. The result is still there after a restart.

The app is model agnostic: it works with any provider that offers an address in Anthropic’s API format, because that is what Claude Code speaks. DeepSeek is the first one tested. Each run uses one model, so comparing two models takes two runs.

**It will not say which skill is better.** A quick check is 5 tasks with 3 runs each, which the PRD’s simulation shows is too few for a verdict. Verdicts need 20 tasks and arrive in M2.

## Where things stand

The PRD, pilot plan and mockup are done. No working code exists yet. Stage 1 can start now, but its paid part is blocked on Kai.

| Stage | Outcome | Status | API spend on DeepSeek Flash | Claude’s build time |
| --- | --- | --- | --- | --- |
| **Now:** 1. Pilot | We know the approach is safe and what a review costs | Not started; paid runs blocked | $0.40 to $1.50, capped at $10 | 30 to 45 minutes |
| **Next:** 2. Engine | One command runs a real comparison and writes a report | Not started | $0.70 to $2.50 | 1 to 2 hours |
| **Next:** 3. App | The same comparison, without the command line | Not started | Up to $0.50 | 1 to 2 hours |
| **Next:** 4. First outside user | Someone new installs it and gets a result | Not started | $0.70 to $2.50 | About 30 minutes |

Total spend is about $2 to $7 on DeepSeek Flash. The same work on Claude Opus 5.6 would cost about $40 to $130. Both use the PRD’s unproven token counts, which the pilot replaces with real ones.

There are no calendar dates because no deadline has been set. Build times are rough and exclude paid runs. At the 15-minute limit per review, the pilot takes at most 4.5 hours and a quick check with one skill at most 7.5, one review at a time. Kai’s decisions, the hand check and finding an outside user will set the real pace.

## Stage 1: Pilot

Follows the [pilot plan](pilot-plan.md), with the riskiest free check moved first.

| Step | Owner | Needs |
| --- | --- | --- |
| 1. Test Harbor’s network lock and the key proxy on this Mac, with a fake key | Claude | Go-ahead |
| 2. Write three tasks and the scoring script | Claude | Go-ahead |
| 3. Check the files and licences of the five candidate skills | Claude | Go-ahead |
| 4. Run one paid review, then the other 17 | Claude | Steps 1 and 2, DeepSeek API key, $10 approval |
| 5. Read all 18 reviews against the script’s scores | Kai | Step 4 |

**Gate:** all six questions below are answered yes, scoring matches the hand check on at least 17 of 18 reviews, five rival skills are usable, and the cost per review is acceptable.

Harbor’s documentation, read on 25 December 2026, supports most of this, but nothing has been tested:

| Question | What the documentation says | Still to prove |
| --- | --- | --- |
| Skill in one arm only? | [Skills are set per agent entry](https://docs.harborframework.com/jobs/configs), not in the task | The baseline sees no skill |
| No real key in the container? | A custom model address can be set | It works for Claude Code, through our proxy |
| Separate verifier? | [Supported](https://docs.harborframework.com/tasks/configuration) | The agent cannot see the answers |
| Transcript, tokens and activation? | Claude Code runs produce a transcript | Token counts and skill loading can be read from it |
| Works with a model that is not Claude? | [DeepSeek documents its setup](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code); Anthropic [does not support it](https://code.claude.com/docs/en/llm-gateway) | Skills load and sub-agents run |
| Network locked down? | [Works in local Docker](https://docs.harborframework.com/tasks/network-policies) only if the system supports certain nftables features | Docker Desktop on a Mac has them |

## Stage 2: Engine

| Step | Requirements |
| --- | --- |
| 1. Fix the format of a saved review, manifest and report, since everything else reads it | FR-007, FR-017, FR-018 |
| 2. Import, check and pin skills from a folder or GitHub | FR-001 to FR-004 |
| 3. Add model connections: Anthropic and DeepSeek built in, any other address by hand, each with its prices and a test call | FR-005, FR-037, FR-038 |
| 4. Run all arms shuffled, isolated and within limits, with resume | FR-006, FR-008 to FR-012, FR-027, FR-030 |
| 5. Score reviews, record skill loading, and add tasks four and five | FR-013, FR-015, FR-028, FR-031 |
| 6. Show the estimate before running and write the report | FR-019, FR-029 |

Steps 2, 3 and 5 can run alongside step 4. Three skills sharing one baseline is tested with a stand-in agent, so it costs nothing.

**Gate:** one command compares a real skill with the baseline on five tasks. A run killed halfway resumes without paying twice, the key appears in no saved file, and the report gives no verdict. Changing provider is only a settings change: DeepSeek for real, and a second provider through a stand-in server until someone has a key for one.

## Stage 3: App

| Step | Requirements |
| --- | --- |
| 1. Build Compare, Run and Results on reviews recorded in the pilot, which costs nothing | FR-032, FR-034 |
| 2. Connect real runs: start, progress, stop, resume and spending limit | FR-012, FR-029, FR-030 |
| 3. Save results on the computer | FR-035 |
| 4. Build the Models and Connect a provider screens: choose a model, test a connection, replace or remove a key | FR-005, FR-037 |
| 5. Handle Docker off, key rejected, skill not loadable and limit reached. Lost connection, rate limit and sleep share one “paused” screen | Mockup run screens |

The mockup leaves gaps that this stage has to close:

- It marks DeepSeek and Anthropic as “Tested”. Show that only after a real run has worked on each one.
- It says the key stays on this computer, but where the key is stored between sessions is not decided.
- GitHub links to a subfolder lose their path (F11).
- A skill is checked only after money is spent (F12).
- The dearest run size is the default (F22). Only the quick check should be available in this version.
- Keyboard focus and announcements need building in from the start (T3, T4, T5, T8).

**Gate:** a comparison goes from adding a skill to a saved result without the command line, and the result survives a restart. One real run with a $0.50 limit stops at the limit.

## Stage 4: First outside user

1. Reduce setup to one install command that checks for Docker and helps them connect a provider.
2. Write install instructions.
3. Watch one person who has never seen the app install it and run a quick check, then fix what stops them.

**Gate:** they get a quick report within 30 minutes of starting the install, not counting run time. This is the PRD’s gate for M1.

## Not in this version

| Left out | Arrives |
| --- | --- |
| Verdicts, intervals and comparing skills with each other (FR-016) | M2 |
| The full run, which needs 15 more tasks | M2 |
| Verified gallery (FR-033, FR-036). Its page stays hidden, because all the mockup’s results are made up | M2 |
| `reproduce` command (FR-020) | M2 |
| Results website, outside submissions, and Codex with providers that only offer OpenAI’s format | M3 |
| Frontend tasks, rankings, LLM judge | M4 |
| Signing in with a subscription such as Claude Pro. Anthropic [does not let other apps handle those logins](https://code.claude.com/docs/en/legal-and-compliance) | Not planned |

If stage 3 has to shrink, cut the task preview and Markdown export first. Keep resume and the spending limit, because they protect people’s money.

## Decisions for Kai

| Decision | Needed before | Recommendation |
| --- | --- | --- |
| Approve the pilot and its $10 limit, and create a DeepSeek key for it | Stage 1, step 4 | Approve once the free safety checks pass |
| Make the repository private? The pilot plan assumes it is, but it is public, along with the PRD’s note that authors will not be warned about poor results | Now | Make it private until the pilot is done |
| The most a quick check and a full run may cost. The PRD’s gate says “affordable” without a number | Pilot results | Set both figures now, so the results cannot sway them |
| Which model the first verified results use, since they apply to that model only | M2 | Decide after the pilot |
| Confirm PRD decisions 4 to 7: Claude Code, the real CLI, Harbor, code review first | Stage 2 | Confirm. The others can wait for M2 |
| Where saved results live. The PRD says a database in Docker | Stage 3 | A single SQLite file, so results still open when Docker is off |

## Risks

| Risk | Sign | Response |
| --- | --- | --- |
| A quick check on a dear model costs too much for a result with no verdict | The estimate for one skill on Opus 5.6 is $14 to $48 | Show the cost for the chosen model before starting, and suggest a cheaper one |
| A provider only partly supports the API format | Reviews fail, or skills and sub-agents misbehave on that provider only | Make a test call before each run, and label each provider tested or untested |
| Harbor’s network lock does not work on Docker Desktop | Stage 1, step 1 fails | Fix it or write a small runner, which adds a stage before the engine |
| The script cannot match findings to planted bugs | Fewer than 17 of 18 agree | Fix the tasks or matching and rescore the saved reviews for free |
| Claude Code rarely loads the skill | Low activation in the pilot | Show the rate beside every result, and plan the forced arm |
| The mockup draws in M2 work | Verdict or gallery screens get built early | Build only what a quick check needs |
