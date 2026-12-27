# Why the runner is built this way

A skill is code and instructions from a stranger. The comparison runs it with an agent that can use a shell, and pays for that agent with your API key. The design follows from those two facts.

## One review, two containers

Each review gets its own network and two containers.

- **The agent's container** holds Claude Code, the task and one skill or none. Its network has no way out, so it reaches only the key proxy.
- **The key proxy** holds the API key and is the only thing that talks to the provider. The key arrives through standard input, so it is in no container file, container environment variable or `docker inspect` output.

No folder of your computer is mounted. Files are copied in and the results are copied out. The answers are never copied in.

The proxy forwards only to the address and model in your settings. It refuses tools that run at the provider, links that the provider would fetch, and any request field it does not know, because some fields change the model or the price.

## The spending limit

Before each call, the proxy works out the most that the call could cost. It lets the call through only if that still fits the limit. When a call ends, the real cost replaces the estimate.

If a review reaches its limit partway, its score counts and the results page says that a limit stopped it. If the limit is too low for even one call, the run stops instead. Otherwise every review would score zero, and the page would call the skills equal.

## The run folder is the only state

There is no database and no progress file. A review is finished when its `review.json` exists, and that file is written last and in one step. After a crash, the next run reads the folder and does what is missing. Scores are always worked out again from the saved findings, so a better scoring rule costs nothing to apply.

One long-lived proxy with a shared database was the other option. It would have needed cleanup and locking between reviews, and one leak would have affected them all.

## The change under review is not committed

The task commits the project as it was and leaves the change staged. Some review skills look only at uncommitted changes and stop when there are none. With the change committed on a branch, such a skill would score badly because of the setup, not because of its reviews.

The change is staged because `git diff HEAD` leaves out new files that are not. A skill that runs plain `git diff` sees nothing, so the task's instructions name the command to use.

## Known limits

- **One call can pass the limit.** DeepSeek says that it may raise `max_tokens` for Claude Code. That call can then cost more than the proxy set aside. The next call is refused.
- **A hard kill loses one cost.** If the process is killed outright, the cost of the call in progress is not recorded.
- **Matching is by place, not meaning.** A finding on the right line with the wrong reason still counts as found. Read the findings before you trust a close result.
- **Claude Code's built-in skills stay on in every setup.** One of them reviews code. The results page counts how often they were used.
- **Containers have no disk limit.** A hostile skill could fill Docker's disk until its time limit.
- **The stand-in ignores a skill named `dataviz`.** Claude Code has a built-in skill with that name, and the stand-in cannot tell the two apart. Real models are not affected.
- **Linux is untested.** The stand-in model probably cannot be reached from containers there.
