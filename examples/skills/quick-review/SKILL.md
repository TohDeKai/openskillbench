---
name: quick-review
description: Review a code change quickly and report only clear bugs. Use when asked to review a branch, a diff or a pull request.
---

# Quick review

Read the diff once. Report only bugs you are sure of from what you can see.

- Look for wrong conditions, missing checks, unhandled failures and values that can be missing.
- Open another file only when a changed line cannot be understood without it.
- Give each bug one line: where it is and what goes wrong.
- Skip style, naming and anything you would call "maybe".

Stop after one pass.
