# Why the runner is built this way

A skill is code and instructions from a stranger. The comparison runs it with an agent that can use a shell, and pays for that agent with your API key. The design follows from those two facts.

## One review, two containers

Each review gets its own network and two containers.

- **The agent's container** holds Claude Code, the task and one skill or none. Its network has no way out, so it reaches only the key proxy.
- **The key proxy** holds the API key and is the only thing that talks to the provider. The key arrives through standard input, so it is in no container file, container environment variable or `docker inspect` output.

No folder of your computer is mounted. Files are copied in and the results are copied out. The answers are never copied in. One exception is harmless: on programming problems, the stand-in model writes programs that look up the right answer. It is not a real model, so nothing is being measured then.

The proxy forwards only to the address and model in your settings. It refuses tools that run at the provider, links that the provider would fetch, and any request field it does not know, because some fields change the model or the price.

## The spending limit

Before each call, the proxy works out the most that the call could cost. It lets the call through only if that still fits the limit. When a call ends, the real cost replaces the estimate.

If a review reaches its limit partway, its score counts and the results page says that a limit stopped it. The same goes for a model whose answers keep being cut off for length. It has used up its try, and a second one would cost as much and most likely end the same way. If the limit is too low for even one call, the run stops instead. Otherwise every review would score zero, and the page would call the skills equal.

## The run folder is the only state

There is no database and no progress file. A review is finished when its `review.json` exists, and that file is written last and in one step. After a crash, the next run reads the folder and does what is missing. Scores are always worked out again from the saved findings, so a better scoring rule costs nothing to apply.

One long-lived proxy with a shared database was the other option. It would have needed cleanup and locking between reviews, and one leak would have affected them all.

## The change under review is not committed

The task commits the project as it was and leaves the change staged. Some review skills look only at uncommitted changes and stop when there are none. With the change committed on a branch, such a skill would score badly because of the setup, not because of its reviews.

The change is staged because `git diff HEAD` leaves out new files that are not. A skill that runs plain `git diff` sees nothing, so the task's instructions name the command to use.

## Skills are started by name

A review with a skill starts with `/skill-name`, followed by the task. In the first paid test the skills were only installed, and the model could choose to use them. It used neither, so all three setups were really the same one.

Starting by name leaves no trace in Claude Code's transcript. So the proxy looks for the skill's text in what the model is sent, and the results page counts the reviews where it was there. A skill that says users cannot start it (`user-invocable: false`) is refused before anything runs.

## Bugs can be switched on and off

A task is useful only if the model misses some of its bugs without a skill. We guessed wrong about that twice. In the first paid test, the model found all six bugs of the `refunds` task. After they were replaced with bugs that need a second file, it still found 5.8 of 6. The project was small enough to read whole, and its comments spelled out every rule.

So the next task, `pauses`, starts with more bugs than it needs. Its project has about 4,900 lines, four times as many as `refunds`. The plan was to see how often real reviews find each of the 18 bugs, and to keep six that are found about half the time.

That did not work either. Five reviews without a skill found 17.4 of 18 on average. Seventeen bugs were found every time. The last one, `fee-uses-up-coupon`, was reported twice. The other three reviews saw it too, and left it out because it might be intended. The larger project made no difference: the share found was 97% in both tasks. So all 18 bugs are still in the task.

- **`before/`** is the project before the change.
- **`change/`** holds the files that the change adds or edits, with no bug in them.
- **`answers.json`** holds each bug as an edit to those files: the right lines, and the wrong ones that replace them. `planted` names the bugs to put in. Without it, all of them go in.

A bug can undo the only edit to a file. That file then drops out of the change, and the review has to notice what is missing.

Bugs can share a spot, because reviews point at different lines for the same bug. Each bug counts for one finding at most, and the first place in its list must be its own. `tests/test_task_pauses.py` checks the score against five real reviews that were read by hand.

A saved run can be scored again after the answers improve, for example when a finding was right but on a line that nobody had listed. It cannot be scored again after a change to anything the model was shown.

## Programming problems, judged by running the program

Three versions of a review task were too easy, so `hard-problems` does not depend on our own guess of what is hard. It takes the 80 problems that LiveCodeBench marks as hard, and leaves out seven. You measure which ones your model fails, and compare skills on those.

Each try is one problem in its own sealed session. So one hard problem cannot use up the time or money of the others.

**The judge** runs the program in a second container, with no network at all. Only the inputs go in. The answers are compared outside, so a program cannot find them. The agent is told to stay under 6 seconds for each test, and the judge allows 10, so that a busy computer does not fail a good program. The first failed test ends it.

**Seven problems are left out**, and `task.json` gives the reason for each. Six accept several right answers, and the published tests know only one. For `arc192_b`, a published test holds a wrong answer. We noticed that when a correct program failed, and [someone had already reported it](https://github.com/LiveCodeBench/LiveCodeBench/issues/172).

**The file of problems is not trusted.** Its hidden tests are packed in Python's pickle format, which can run code when it is opened. Our reader accepts plain text only. The file must also match a fixed fingerprint.

**A gap counts only if chance is an unlikely reason.** Suppose two setups are equally good. Then for each problem, it was luck which of them got the successes. The page counts every way that luck could have dealt them out, and how many give a gap at least as big. That share must be under 1 in 60. Three pairs are compared, so the chance of any wrong call is under 5%. A comparison too small to ever pass is refused before it starts.

**Choosing the problems your model failed does not favour a skill.** The comparison tries them all again without a skill. The first round is not counted.

## Every bug is proved, and there must be no others

`tests/test_task_refunds.py` and `tests/test_task_pauses.py` use each project and check that a bug shows when it is planted, and only then. They do this in four mixes: with all bugs, with all but this one, with only this one, and with none. So any six can be kept.

A real bug that nobody planted would count against the review that found it. So the tests also run each project without its bugs, under hundreds of random orders or requests, and compare every result with their own count. For `pauses` that is most of a year, checked several times a day.

## Known limits

- **Neither task can show that a skill helps DeepSeek Flash.** Without a skill it already finds about 97% of the bugs, so there is almost nothing left to add. The tasks can still show what a skill costs, and whether it makes reviews worse.
- **We do not know yet how hard the programming problems are for DeepSeek Flash.** No paid run has been done on them.
- **The model may have seen the problems.** They are public contest problems from early 2025. That helps every setup the same way, but it leaves less room for a skill.
- **Some hidden tests are small.** In 25 of the 53 problems from AtCoder, the largest one is under 10 KB. A program that is too slow for the real contest can pass here. One of our own did.
- **Other published answers could be wrong too.** We judged correct programs for only eight of the 73 problems, and all eight passed. A wrong answer makes a problem look unsolvable. That favours no setup, but it wastes money.
- **The model suspects a test.** In all five reviews of `pauses`, its reasoning mentions planted bugs or a grader. It may search harder than it would in real work. We have not measured whether it does.
- **Doing the no-skill reviews first weakens the shuffled order.** With `--no-skill-only`, they run at another time than the rest. If the provider changes the model in between, that shows up as a difference between setups.
- **A skill can receive the task twice.** Claude Code puts the text after the name where the skill says `$ARGUMENTS`. A skill that says it twice gets the task twice, which costs a few more tokens.
- **One call can pass the limit.** DeepSeek says that it may raise `max_tokens` for Claude Code. That call can then cost more than the proxy set aside. The next call is refused.
- **A hard kill loses one cost.** If the process is killed outright, the cost of the call in progress is not recorded.
- **Matching is by place, not meaning.** A finding on the right line with the wrong reason still counts as found. Two findings at one spot count for two bugs if two are there, even if both describe the same one. Read the findings before you trust a close result.
- **Claude Code's built-in skills stay on in every setup.** One of them reviews code. The results page counts how often they were used.
- **Containers have no disk limit.** A hostile skill could fill Docker's disk until its time limit.
- **Linux is untested.** The stand-in model probably cannot be reached from containers there.
