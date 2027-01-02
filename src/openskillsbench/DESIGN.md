# Why the runner is built this way

A skill is code and instructions from a stranger. The comparison runs it with an agent that can use a shell, and pays for that agent with your API key. The design follows from those two facts.

## One review, two containers

Each review gets its own network and two containers.

- **The agent's container** holds Claude Code, the task and one skill or none. Its network has no way out, so it reaches only the key proxy.
- **The key proxy** holds the API key and is the only thing that talks to the provider. The key arrives through standard input, so it is in no container file, container environment variable or `docker inspect` output.

No folder of your computer is mounted. Files are copied in and the results are copied out. The answers are never copied in. One exception is harmless: on programming problems and reported bugs, the stand-in model writes answers that are known to be right. It is not a real model, so nothing is being measured then.

The proxy forwards only to the address and model in your settings. It refuses tools that run at the provider, links that the provider would fetch, and any request field it does not know, because some fields change the model or the price.

## The spending limit

Before each call, the proxy works out the most that the call could cost. It lets the call through only if that still fits the limit. When a call ends, the real cost replaces the estimate.

If a review reaches its limit partway, its score counts and the results page says that a limit stopped it. The same goes for a model whose answers keep being cut off for length. It has used up its try, and a second one would cost as much and most likely end the same way. If the limit is too low for even one call, the run stops instead. Otherwise every review would score zero, and the page would call the skills equal.

## A model on this computer

A model on this computer goes through the same proxy and the same sandbox. Four things differ, and all of them follow from its address.

- **It needs no key and no prices.** The proxy sends a placeholder where the key would be. The placeholder is a long made-up word, because a file that holds the key is never saved. With a usual one such as `ollama`, a transcript that names the program would stop the run.
- **The proxy refuses system messages inside the conversation.** Claude Code sends some of its notes that way. The templates of many models take a system message only at the start, and llama.cpp then fails with a 500. Claude Code sends the same request again after a 500, for minutes. After a 400 that says `Unexpected role "system"`, it moves the text into the user's messages and keeps it there. Its [documents](https://code.claude.com/docs/en/llm-gateway-protocol) describe this. So the proxy gives that answer, and does not rewrite any message itself. It has to use the full sentence of Anthropic's API. After a shorter one, Claude Code tried three other changes first. It stopped searching for tools and sent all of them with every call, which made the first call 80 KB instead of 52.
- **The context must be set.** Claude Code does not know the model's name and takes it for one with room for a million tokens. It would not shorten the conversation in time. An address with prices needs no context, because a program there passes the calls on to a provider.
- **The address is tried before anything starts.** Without this check, a model that is not running would show only after minutes of new tries.

The least context is 64,000 tokens. We tried Claude Code 2.1.352 with a made-up model that reads 4,000 tokens in each step. With 20,000 it did not start. With 32,000 to 48,000 it shortened the conversation after every step or two and gave up. With 56,000 it worked, but had to do so every three steps. With 65,536 it worked, and shortened the conversation at about 30,000.

The context counts as part of the comparison, like the level of thinking. If you change it, a new comparison starts.

## The run folder is the only state

There is no database and no progress file. A review is finished when its `review.json` exists, and that file is written last and in one step. After a crash, the next run reads the folder and does what is missing. Scores are always worked out again from the saved findings, so a better scoring rule costs nothing to apply.

One long-lived proxy with a shared database was the other option. It would have needed cleanup and locking between reviews, and one leak would have affected them all.

## The change under review is not committed

The task commits the project as it was and leaves the change staged. Some review skills look only at uncommitted changes and stop when there are none. With the change committed on a branch, such a skill would score badly because of the setup, not because of its reviews.

The change is staged because `git diff HEAD` leaves out new files that are not. A skill that runs plain `git diff` sees nothing, so the task's instructions name the command to use.

## Skills are started by name

A review with a skill starts with `/skill-name`, followed by the task. In the first paid test the skills were only installed, and the model could choose to use them. It used neither, so all three setups were really the same one.

Starting by name leaves no trace in Claude Code's transcript. So the proxy looks for the skill's text in what the model is sent, and the results page counts the reviews where it was there. A skill that says users cannot start it (`user-invocable: false`) is refused before anything runs.

## Nobody answers questions

Some skills tell the agent to ask the user and wait. Claude Code takes away its question tool when it runs without a person, so the agent can only write its question and stop. Without help, that try would have no answer at all, and the page would not say why.

So every task ends with the same sentence: nobody can answer. That may not be enough. `impeccable`, for example, tells the agent not to rely on being told that nobody is there. If the agent stops and its answer file is as it was at the start, it gets one reply that tells it to decide for itself and finish.

- **The reply is the same for every setup**, and it does not depend on what the agent asked. A better answer would help the skills that ask, and we would be measuring our answers too.
- **It is sent once.** An agent that stops again has used its try.
- **It goes into the same conversation, in the same container.** So the limits of time and money cover both parts, and the skill is still loaded.
- **It is not sent if the model was never asked.** That happens when a skill cannot be started. A reply would then start the model without the skill, and the result would be a no-skill result under the skill's name.

The results page counts the reply, not the question, because an agent can also stop early for another reason. The words are part of what makes two runs the same, so a run that was started under other words is not continued. It can still be scored again.

A second model could play the user and give real answers. We left that out for now. It would cost more, and its answers would add chance to every result.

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

## Reported bugs, judged by trying out the fix

In the review tasks, the model found nearly everything without help. So `bug-reports` asks for more than finding: the agent has to fix the bug, and the report says only what somebody saw. The bugs are of kinds that are said to be hard for a model, because the code looks right when it is read: timing, several systems, state, environment, logic and security. We do not know yet if they are hard for a real one.

**Each bug has more than one place where it goes wrong, or an easy fix that opens another hole.** The report shows one sign of it. The project's `README.md` says how everything has to work, so nothing that is checked is a surprise.

**Every check is proved.** For each bug we wrote fixes that are right and fixes that only look right. All 20 right ones pass, also when they are repeated ten times. All 33 wrong ones are refused, and so are the 12 projects as they were reported. For eight of the bugs there is a second right fix that works in another way, so that the checks do not accept only our own.

**The answer is what changed in the project.** The files are compared with the ones that the agent got. Only text counts, up to 1 MB for each file and 16 MB together. A name that points outside the project is refused. The project's own tests are run as they were before, because the agent may have changed them.

**The fix and the checks share one container.** They must, because the checks call the code of the fix. So a fix could be written to cheat, for example by changing how tests are reported. Each check runs in a process of its own, and one that ends without a clear pass counts as failed. That stops the simple tricks, which we tried. It would not stop a clever one, but the agent never sees the checks, and the results page shows every change.

**The numbers are the same as for programming problems.** A gap counts by the same rule. The page advises 5 repeats, because there are few bugs.

## Programming problems, judged by running the program

Three versions of a review task were too easy, so `hard-problems` does not depend on our own guess of what is hard. It takes the 80 problems that LiveCodeBench marks as hard, and leaves out seven. You measure which ones your model fails, and compare skills on those.

The form lists the problems by title. The titles are in the file of 134 MB, so the app reads it once and keeps only the titles for as long as it is open. After a first round, a button in the form ticks what the model got wrong. It takes this from the saved results, and only from a round with a real model on every part. What the stand-in gets wrong is made up, and paying to compare skills on that would be a waste.

Each try is one problem in its own sealed session. So one hard problem cannot use up the time or money of the others.

**The judge** runs the program in a second container, with no network at all. Only the inputs go in. The answers are compared outside, so a program cannot find them. The agent is told to stay under 6 seconds for each test, and the judge allows 10, so that a busy computer does not fail a good program. The first failed test ends it.

**Seven problems are left out**, and `task.json` gives the reason for each. Six accept several right answers, and the published tests know only one. For `arc192_b`, a published test holds a wrong answer. We noticed that when a correct program failed, and [someone had already reported it](https://github.com/LiveCodeBench/LiveCodeBench/issues/172).

**The file of problems is not trusted.** Its hidden tests are packed in Python's pickle format, which can run code when it is opened. Our reader accepts plain text only. The file must also match a fixed fingerprint.

**A gap counts only if chance is an unlikely reason.** Suppose two setups are equally good. Then for each problem, it was luck which of them got the successes. The page counts every way that luck could have dealt them out, and how many give a gap at least as big. That share must be under 1 in 60. Three pairs are compared, so the chance of any wrong call is under 5%. A comparison too small to ever pass is refused before it starts.

**Choosing the problems your model failed does not favour a skill.** The comparison tries them all again without a skill. The first round is not counted.

## Designs, judged blind by you

No program can say which of two pages looks better, so a person decides. In [one study](https://arxiv.org/abs/2511.20513), 20 designers judged the same designs and often disagreed. So the result is presented as your taste and nothing more. We did not add an AI judge, because it would add a second opinion that we cannot check.

**Nothing gives the maker away before the end.** While pages are being made, the terminal shows no setup and no cost for each page. The results page waits as well. The rounds and the three positions are shuffled, and the shuffle depends only on the run, so stopping does not move anything. After the reveal, choices can no longer change. The saved files do name the setups, so do not read those first.

**A hero is a page with a smaller job.** `heroes` uses the same rules, checks and rounds as `pages`. Only the first paragraph of the instructions and the briefs differ. We added it because whole pages cost more than we guessed. In the rounds, a hero fits into its window, so you see all of it at once. Nothing checks that the agent stops after the first screen. If it builds more, you see that in the picture, and it pays for it in the cost.

**Every brief says how the page should look.** The first briefs left that open, so they tested only the taste of a skill. Now they also test if it can follow a direction. The direction describes a mood, colours and what to leave out, and is different for each business. General advice on good design is left out on purpose: that is the job of the skill, and every setup would get it for free. A skill with a strong style of its own may do worse here than with the first briefs.

**No font is named.** A list of names in the instructions pushes every page towards the same few. The agent is only told that installed fonts are the ones that show, and that `fc-list` lists them. Without that, a page would ask for a web font, and quietly get another one. The list also holds a few plain fonts of the system, such as Liberation Sans. The live pages do not bring those, so there they can look slightly different from the picture.

**A run keeps to the task it began with.** If its briefs or instructions change, more pages would not be comparable with the first ones. My runs then no longer offers to go on, or to rank them, and the results stay as they are. For the programming problems this is not checked, because the list would have to read a file of 134 MB each time. There, look at the number of tries on the cost page: it says how many are already done.

**The browser is a second image.** Reviews and problems keep the image they had, so adding the browser changes nothing for them. The agent gets a `screenshot` command, because skills often ask the agent to look at its work.

**The checks run as another user, in another container.** A page cannot edit them, and the agent cannot read them. They measure from a separate JavaScript world, so a page that overwrites built-in functions does not fool them. If the checker itself does not start, the command stops. It does not blame the page.

**A page is not trusted either.** It was written by a model that followed a stranger's skill. In the rounds it is a picture. "Try it live" opens the real page in a frame, under strict rules: no network, no new windows, and no form can be sent. The choices are on `127.0.0.1` and the live page on `localhost`. To a browser these are two sites, so the page cannot read or make a choice. We tried this in Chromium with a hostile page. It tried to read the outer page, make a choice, move the tab, open a window and reach the internet, and all of it was blocked.

**The results page links to live pages, but only after the reveal.** Their file names and titles give the maker away, so they are not written before that. They are saved files in `live/` in the run folder, and need no running program. Each one is two files: a copy of the design with the rules added at its start, and a page around it. The first keeps the design from loading or sending anything. The second keeps it from going to another address, which its own rules cannot do. The original in `reviews/` is never changed. A test opens a hostile page this way in Chromium, and also without the protection, to show that the attack works there. We tried the same page once in Safari's engine, and it did not get out. We have not tried Firefox.

**The live pages bring their fonts.** They are copied from the sandbox once for each run, about 13 MB. If Docker does not answer, the results page is still made. It says that the fonts are missing and how to add them.

**A gap counts only if chance is an unlikely reason.** For each pair of setups, we count the rounds in which one was ranked above the other. Ties are left out. If both were equally good, each round would be a coin toss. The chance of a gap at least as big must be under 1 in 60, as with the programming problems. Seven rounds that all go one way are the fewest that can pass.

**Pictures are counted as pictures.** A screenshot reaches the model as a long text. The proxy first counted that text as tokens, and a few screenshots would have used up the spending limit. It now sets aside 5,000 tokens for each picture. DeepSeek says that it uses at most 1,024.

## How much the model thinks

On the first real design run, seven tries cost $0.91. Output was 84% of that, and by the length of the text, about 70% of the output was thinking. A smaller brief alone does not change this much: the two components reached a first version for about $0.09, and the bakery landing page for about $0.13.

So the settings have `thinking`. It is passed to Claude Code as `CLAUDE_CODE_EFFORT_LEVEL`, and arrives at the provider as `output_config.effort`. We checked that with a model name that Claude Code does not know. The simpler `--effort` flag is not enough: a skill can name a level of its own, and that one then wins. We tried it, and a skill that asked for `max` got `max` while the settings said `low`. With the variable, every setup thinks at the same level.

The level is part of what makes two runs the same. If it is not set, it is left out of that comparison, so runs from before this setting can still go on.

## The app is a second way in, not a second runner

`compare.py` holds the steps: make the order, find an unfinished run, connect, carry out. The command line prints each step, and the app shows it on a page. So both make the same runs, and one can go on with what the other started.

The app adds no package. It is Python's own web server, plain HTML and three short scripts. One asks for the progress. One makes the skill fields into dropdowns that you can search. One says in the heading of a folded part of the form what is in it. Components such as those of shadcn need React and a build step, which is a lot for one field. Without the scripts, everything but the counting still works, and the skill fields use the browser's own suggestions.

**The form steers away from comparisons that cannot show anything.** Every real run so far was too close to call, mostly because the model needed no skill. So the two skills start empty, even when the rest comes from the last run: comparing the same two again by mistake costs money. Which kinds of task a skill fits is guessed from the words in its name and description, in `app/fit.py`. A model could guess better, but it would cost money and time on every page, so the guess only sorts the list and adds a note, and never stops the form. A task is marked too easy from the newest real run on all of it, for each model. For a review, that is when less than one bug is left to find on average. For bugs and problems, it is only when every part was right every time, because a second round can still compare skills on the few that were wrong. Without such a run, the numbers in the README for DeepSeek Flash are used, and the note says that they are ours.

**Other web pages must not be able to use it.** Any page in your browser can send requests to this computer. So the server listens only on this computer, its address holds a random part, and a form counts only if the browser says that it comes from the app. The app's pages run only their own script and cannot be put inside another page.

**The key stays in memory.** It is kept by the address of its model, so a key typed for one provider is never sent to another. It is in no page, address, log or file. The form shows an empty field each time.

**One comparison at a time.** Two at once would share the provider's rate limit, and their times could not be compared. A run is also locked, so the app and the command line cannot work on the same one.

**Stopping is clean.** This holds for the button, Ctrl-C and a closed terminal window. The app removes the container of the try that was running, and that try starts again later. Its cost so far stays in the total.

**The badges in the table of numbers are plain differences.** They say how many percent a skill is above or below no skill, without asking if chance could do that. The calls at the top do ask. A note below the table says that a small difference can be luck. Two setups are compared only if they did the same tries, because in an unfinished run one may have had the easier part so far. From zero there is no percentage, so the badge says "up from 0". A difference that rounds to 0% gets no badge.

**Results open as files.** The live pages in them come from a model and a stranger's skill. As files they are never served from the address of the app.

**Every page brings its typefaces.** The two are built into the page, about 160 KB. So a results file looks the same on another computer, and nothing is asked from the internet.

**Saved results get the newest look.** Each results page has a mark with the version of its look. If the app opens a page without that mark, it makes the page again from the saved run. If that cannot be done, for example because the task has changed, the page stays as it is.

## Every bug is proved, and there must be no others

`tests/test_task_refunds.py` and `tests/test_task_pauses.py` use each project and check that a bug shows when it is planted, and only then. They do this in four mixes: with all bugs, with all but this one, with only this one, and with none. So any six can be kept.

A real bug that nobody planted would count against the review that found it. So the tests also run each project without its bugs, under hundreds of random orders or requests, and compare every result with their own count. For `pauses` that is most of a year, checked several times a day.

## Known limits

- **Neither task can show that a skill helps DeepSeek Flash.** Without a skill it already finds about 97% of the bugs, so there is almost nothing left to add. The tasks can still show what a skill costs, and whether it makes reviews worse.
- **We do not know yet how hard the reported bugs and the programming problems are for DeepSeek Flash.** No paid run has been done on them.
- **The guess of the cost for reported bugs is not based on a real run.** It was made from the sizes of the projects.
- **The projects with reported bugs are small.** They have a few files each, so they show little about finding the right place in a large one.
- **We wrote the reported bugs ourselves.** They may be easier, or more alike, than those in real projects.
- **The design task has been tried only in part.** Six pages were made on DeepSeek Flash. The limit of $0.25 stopped all six at $0.13 to $0.15, because the proxy sets aside the price of the longest possible answer before each call. The files are whole, but the agents had not said that they were done.
- **Low thinking has not been compared with high thinking.** Nine heroes were made with low thinking on DeepSeek Flash, for $1.01. One of them reached the time limit of 15 minutes. We do not know what they would have cost, or how they would have looked, with more thinking.
- **The app has been tried only with the stand-in model.** It uses the same steps as the command line, which has done real runs. A real provider and a real key have not been used through the app yet.
- **Only llama.cpp has been tried for a model on this computer.** Ollama and LM Studio offer the same API, by their documents.
- **On Linux, a model on this computer has not been tried.** The sandbox reaches it over Docker's own network there, so a program that listens only on `127.0.0.1` may not be found.
- **One person's choices are not a general result.** They also depend on these briefs. Three pages from one brief are three rounds, but they are not fully independent.
- **Some design skills lose a part of themselves here.** `impeccable` normally downloads a helper program. The sandbox has no internet, so the skill has to use its own instructions for working without it.
- **A skill that works by asking is undersold.** It gets no real answers here, so its result shows how it works alone. The reply has been tried only with the stand-in model.
- **You may recognise a skill by its style.** After a few rounds, one skill's pages can look alike. The names stay hidden, but the habit does not.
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
