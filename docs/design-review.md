# Mockup design review

25 December 2026. Covers every screen in [Main.dc.html](../mockup/project/Main.dc.html) at commit 565da53, checked against [PRD v0.2](prd-v0.2.md). Line numbers refer to that file.

- **Design critique:** 21 of 40 (acceptable)
- **Technical audit:** 10 of 20 (acceptable, bottom of the band)
- **Findings:** 50 (1 P0, 15 P1, 22 P2, 12 P3)

P0 blocks the task or loses work, P1 causes major difficulty or misleads, P2 is minor, P3 is polish. F findings come from the design review and T findings from the technical audit. F25 was merged into T5 and T7.

The mockups need a runtime that is not in this repository, so the screens were rendered with a small stand-in. Recheck focus and announcement timing in the real runtime. Not tested: a real screen reader, Safari, Firefox, touch.

## Updates since the review

The results screen was rebuilt on 25 December 2026 around intervals and ties, and the spending limit was fixed the same day. All screens then moved to the new look in DESIGN.md, so findings about the old colours and panels no longer apply. Line numbers below are from before that change. Provider, model and API key screens were added later the same day, and those have not had a design review.

| ID | Status |
| --- | --- |
| F1 | Fixed |
| F2 | Fixed: each run keeps its own limit, and a typed limit stays |
| F3 | Fixed: the limit-reached state stays until the limit is raised |
| F4 | Fixed |
| F6 | Fixed |
| F7 | Fixed |
| F8 | Fixed on Results; Gallery and About still say accuracy |
| F9 | Fixed: keys can be replaced on Models, or on the run screen when one is rejected |
| F10 | Partly fixed: task results and a Markdown report; no transcripts or JSON |
| F13 | Fixed: tags come from saved results on the chosen model |
| F14 | Fixed: only Skill E is tagged Verified, and only on Opus 5.6 |
| F17 | Fixed |
| F27 | Fixed |
| F28 | Fixed |
| F29 | Fixed |
| F34 | Fixed |
| F18 | Partly fixed: shown on Results, not on My results rows |
| F24 | Fixed: every screen stacks, with no sideways overflow from 320px |
| T5 | Partly fixed: View results, Open results, Models and Connect a provider move focus |
| T7 | Fixed for the task and model dropdowns |
| T20 | Partly fixed: names added on Results |

## Findings

| ID | P | Lines | What is wrong | Fix |
| --- | --- | --- | --- | --- |
| F1 | P0 | 353, 426, 431 | Resuming another run erases a finished, unsaved result with no warning | Save every finished run automatically |
| F2 | P1 | 303, 351, 418 | One spending limit is shared by the draft and the live run. Changing skills or run size resets it, even mid-run | Store the limit on the run; keep a limit the user typed |
| F3 | P1 | 351, 369, 391 | "Results so far" clears the limit-reached state, and the run can then resume past its limit | Viewing results must not change run state |
| F4 | P1 | 176-179, 305-310, 422 | No confidence interval, though the PRD requires one | Show "+13 points (low to high)" and plot differences against a zero line |
| F5 | P1 | 54-60, 84-97 | Choosing a verified skill does not show its verified result (FR-033) | Show it inline, with "Run it again anyway" |
| F6 | P1 | 304-305, 422 | Skills are never compared with each other (FR-016) | State ties and how many skills were compared |
| F7 | P1 | 304, 422 | Says "Skill D scored highest" when D got 40% and no skill got 47% | Include the baseline when choosing the headline |
| F8 | P1 | 176, 330 | "Accuracy" is really the pass rate; precision, recall and activation rate are missing | Relabel as "Reviews passed"; add the rest in row detail |
| F9 | P1 | 362 | Says to replace the API key, but no screen has a place to do it | Add a key setting and a "Replace key" action |
| F10 | P1 | 153-184 | No per-task results, transcripts or export for skill authors (FR-015, FR-017/018) | Add a task-by-skill grid and "Export report" |
| F11 | P1 | 321-325 | GitHub subfolder links are cut to the repository, so a second skill from it is refused (FR-002) | Keep the branch and path |
| F12 | P1 | 364, 375-377 | A skill with no SKILL.md is found after money is spent (FR-003) | Validate on add and during preparation |
| F24 | P1 | 29, 45, 53-58, 87, 122-143 | Main clips from about 860px, and other screens lower down, with no way to scroll. Affects 200% zoom (WCAG 1.4.10) | Stack below about 900px; remove the root overflow clip |
| T3 | P1 | 100, 396-400 | Clicking text in the dialog lets Tab reach the page behind it | Use showModal(), or make the background inert |
| T4 | P1 | 107, 109, 398 | Overflowing task detail cannot be scrolled by keyboard (WCAG 2.1.1) | Make the pane focusable and labelled, inside the trap |
| T5 | P1 | 95, 149, 156, 198 | Focus is lost after Start run, View results, Save and Request verification | Move focus to the new heading or replacement control |
| F13 | P2 | 332, 409 | Skill tags are fixed: a tested skill still says "Not tested" | Derive tags from saved results |
| F14 | P2 | 205-218, 332 | Skill H is tagged Verified but is not in the gallery | Use one source for both |
| F15 | P2 | 431 | Resume opens a different run when one is already active | Disable with a reason |
| F16 | P2 | 205-217 | Gallery shows one skill, with no verdict and no way to compare against it | Reuse the results layout; add "Compare with this skill" |
| F17 | P2 | 165-172, 392 | Chart lines nearly overlap and read as one trend. No axis titles; labels collide when narrow | Remove the lines, title the axes, handle collisions |
| F18 | P2 | 193-199, 421, 428 | No date, commit, task version or outcome on results or saved rows | Add them |
| F19 | P2 | 54-60, 193-199 | Skills and results cannot be removed | Add Remove and Delete with undo |
| F20 | P2 | 5, 37, 274 | URL, page title and history never change, so Back leaves the app | Add routes and a title per screen |
| F21 | P2 | 157, 330, 434 | Requesting verification sends data in one click without saying what is sent | Add a short review step |
| F22 | P2 | 270-271, 415-419 | Defaults to the dearest run ($180 to $640) and shows no duration before starting | Default to Quick check; show cost and time per size |
| F23 | P2 | 105, 395 | "20 tasks in this run" sits beside "The other 15 are not written yet" | Move the mockup note off the screen |
| F26 | P2 | 58, 176, 416 | Verdict, Self-saved and Verified are explained only on About | Explain them in place |
| F27 | P2 | 175-181 | Table cannot be sorted, numbers are left-aligned, and added cost and cost per pass are missing | Add sorting, right alignment and both measures |
| F28 | P2 | 155-161, 176-179 | The page title outranks the verdict, and "better" looks like "no clear difference" | Lead with the verdict and give each one a mark |
| F29 | P2 | 305-310, 422 | No "worse than no skill" verdict exists | Add it |
| T7 | P2 | 66-71 | Task dropdown ignores arrow keys and stays open over the run size when focus leaves | Use a native select or the full listbox pattern |
| T8 | P2 | 34, 157, 196 | Save, Request verification and run completion are not announced | Add one polite live region |
| T9 | P2 | 91, 94, 125 | Limit errors are not linked to their inputs | Add aria-invalid and aria-describedby |
| T10 | P2 | 122-125, 367 | The limit input is inside an alert whose text changes while typing | Move controls out of the alert |
| T11 | P2 | 57, 140, 168 | Long skill names truncate to identical text | Give names flexible width or two lines |
| T13 | P2 | whole file | 272 colour literals and no design tokens | Move to CSS variables and shared classes |
| T15 | P2 | 341-342, 364, 370 | "Skill C" and "6 reviews failed" are fixed text | Derive them in the build |
| F30 | P3 | 256-262, 350-351 | The simulated run spends past its limit | Pause at the limit |
| F31 | P3 | 356, 370 | "Run the 6 again" makes progress drop from 394 to 382 | Count only the 6 and show their cost |
| F32 | P3 | 127, 149 | Two equal primary buttons when some reviews failed | Make "View results" primary |
| F33 | P3 | 74, 207, 388, 405, 416 | "Run" has several meanings; Gallery and Verified results name one page | Use one name for each |
| F34 | P3 | 389 | The unsaved-results reminder hides while another result is open | Removed by fixing F1 |
| F35 | P3 | 33, 53, 77, 87 | Background blur has almost no visible effect | Use flat surfaces |
| T14 | P3 | 33, 77, 193, 197, 198 | Duplicate declarations in inline styles | Remove the overridden values |
| T16 | P3 | 67, 141, 229 | Chevrons and progress bars ignore reduced motion | Cover them in the media query |
| T18 | P3 | 50 | aria-describedby points to a missing element when there is no error | Set it only with an error |
| T19 | P3 | 228-229 | The FAQ focus ring is cut off at the sides | Use a negative outline offset |
| T20 | P3 | 175, 215 | Tables have no caption or name | Add captions |
| T21 | P3 | 94, 321-325, 419 | Duplicate skills differing only in case are accepted; large sums lack separators | Compare without case; format numbers |
