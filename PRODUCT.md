# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Developers choosing which public agent skill to install for a job such as code review. They want a quick answer they can trust. Skill authors are a secondary audience.

## Product Purpose

Runs several rival skills, plus a no-skill baseline, on the same tasks in the real agent, and shows which, if any, is worth installing. Success is a developer making a decision they can defend, including the decision to install nothing.

## Positioning

Rival skills are compared head to head, on repeated runs of the same job-specific tasks, in the agent the developer already uses. The result says plainly when a gap could be luck.

## Operating Context

A web app served from the user's own computer. Runs use an API key from whichever provider the user chooses, cost real money and can take a long time, so people leave and come back. Skills run inside Docker. Results are read on a desktop screen beside an editor, and shared as a report.

## Capabilities and Constraints

- Compare 1 to 8 skills with a no-skill baseline. Quick check: 5 tasks, 3 runs each, never a verdict. Full run: 20 tasks, 5 runs each, 95% intervals and a verdict.
- Code review is the only task type in the first version.
- Any model with an address in Anthropic's API format: from a provider, with the user's API key, or on the user's own computer. One model per run. DeepSeek is the first one tested.
- Finished runs save themselves. Each run keeps its own spending limit.
- "Self-saved" marks a user's own results. "Verified" marks results the maintainers re-ran.
- No overall score, no winner badge and no ranking.
- The mockup is a Claude Design canvas export in `mockup/project/`, with one clickable app in `Main.dc.html` and boards that import it.
- Undecided: the public name. The mockup shows "openskillsbench"; the PRD calls it SkillBench.

## Brand Commitments

Plain, direct wording. The logo, colours and letters are in `brand/`, and `DESIGN.md` says how the app uses them. The name is still undecided.

## Evidence on Hand

All skills, scores and costs in the mockup are made-up sample data, labelled "Sample data". There are no testimonials, users or real results yet; do not invent any.

## Product Principles

1. Honesty first: an unclear result is stated as clearly as a clear one.
2. The baseline is always in view, because "install nothing" is a real answer.
3. Show the evidence behind a verdict, down to each task.
4. Say what a run costs before it starts, and never spend past the limit.

## Accessibility & Inclusion

Verdicts never depend on colour alone. Text contrast, keyboard use and reduced motion are expected to meet WCAG 2.2 AA.
