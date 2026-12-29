# Pilot plan: code review skill comparison

Dec 22, 2026 · Kai · Updated Dec 25, 2026 to use DeepSeek

> **Replaced on Dec 27, 2026** by the MVP in the [roadmap](roadmap.md), which compares two skills on one task and does not use Harbor. Nothing here needs approval any more. It is kept for the list of candidate skills and the notes on Harbor.

The pilot runs 18 code reviews with DeepSeek Flash in Claude Code to show whether the approach works and what it costs. Spending stops at $10. The app is meant to work with any provider’s API key, and DeepSeek is the first one tested. It is too small to say whether a skill is good.

## Questions it answers

1. Can Harbor run the comparison safely, so we do not build our own runner?
2. What does one review cost, and how long does it take?
3. Can a script reliably match an agent’s findings to known bugs?
4. Does Claude Code load the skill without being told to?
5. Do skills and sub-agents work when Claude Code runs a model that is not Claude?

## Approval needed

Approving this plan covers building the pilot and spending up to $10 on the DeepSeek API. It needs three things from Kai:

- [ ] A DeepSeek API key made for this pilot, set in the terminal and never pasted into chat
- [ ] A computer with Docker to run it on
- [ ] A yes to creating a private GitHub repository named `openskillsbench`

## Setup

| Part | Choice |
| --- | --- |
| Runner | Harbor, in local Docker containers |
| Agent and model | Claude Code, version pinned, with `deepseek-flash`. DeepSeek can update the model behind that name, so the version it lists is recorded on the day |
| Compared | No skill, and one skill |
| Runs | 3 tasks × 2 setups × 3 runs = 18 reviews |
| Expected cost | $0.40 to $1.50 at peak prices, from assumed token counts |
| Limits | $1 and 15 minutes per review, $10 in total, enforced by our key proxy |

### Why Harbor first

Harbor’s documentation covers [installing and pinning skills per run](https://docs.harborframework.com/jobs/skills), [limiting network access and scoring in a separate container](https://docs.harborframework.com/tasks/configuration), and [using a custom model address and saving transcripts](https://docs.harborframework.com/llms-full.txt). The custom address is how we would keep the real API key out of the sandbox. None of this has been tested yet.

Skillarena is not a safe fit today. Its page says it has [no container sandbox and bypasses permissions](https://github.com/caioagiani/skillarena), so an untrusted skill would run directly on the computer.

### Tasks

Each is a small Python change we write ourselves, with the correct answers known in advance.

1. One serious bug that is visible in the change itself.
2. One serious bug that only shows when reading another file.
3. A clean change, to catch false alarms.

### Skill

The pilot uses `code-review` from mattpocock/skills. It [reviews local changes and starts sub-agents](https://skills.pub/en/blog/best-code-review-skills-for-claude-code), so it should also test the expensive end of the cost range.

A later five-skill comparison has enough candidates. Install counts come from [one third-party guide](https://skillselion.com/guides/best-code-review-skills-claude-code) that contradicts itself in places, so treat them as rough.

| Skill | Source | Listed installs |
| --- | --- | --- |
| `requesting-code-review` | obra/superpowers | 159,110 |
| `code-review` | mattpocock/skills | 43,778 |
| `code-review-excellence` | wshobson/agents | 24,356 |
| `code-reviewer` | google-gemini/gemini-cli | 8,141 |
| `code-review` | [Inselite/agent-review-skills](https://github.com/Inselite/agent-review-skills) | Not listed |

Each skill’s own files and licence still need checking before that comparison.

## Steps

1. **Build without spending.** Write the three tasks and the scoring script. Confirm that a correct review passes, a bad review fails, and an empty review passes only on the clean change.
2. **Check safety without spending.** Confirm that the sandbox holds no real key, cannot reach other websites, and cannot see the answers.
3. **Run one paid review.** Check the transcript, token count, cost and skill loading. Stop here if any are missing.
4. **Run the other 17 reviews** in shuffled order.
5. **Check scoring by hand.** Read all 18 reviews and compare them with the script’s scores.
6. **Report** the answers to the five questions, and update the cost table in the [PRD](prd-v0.2.md).

## What happens next

| Result | Next step |
| --- | --- |
| Harbor passes the safety checks, and scoring matches the hand check on at least 17 of 18 reviews | Plan the 20-task set and a budget for five skills |
| Harbor fails a safety check | Compare fixing it with writing a small runner, before any paid run |
| Scoring disagrees more often | Fix the tasks or the matching, and rerun only the scoring |
| Spending reaches $10 | Stop, report what finished, and ask before spending more |
| Skills or sub-agents do not work with DeepSeek | Try DeepSeek V4 Pro, then compare another agent that supports skills |
| The skill never loads by itself | Report it as a finding, and plan the forced comparison from the PRD |

The pilot has no website, no second agent, no second provider and no published results.
