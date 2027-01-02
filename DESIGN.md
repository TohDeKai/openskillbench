---
name: openskillsbench
description: Three lanes on an open grid. One large thing on the left of every page, and the next step on its right.
colors:
  light:
    ground: "#F8F7F4"
    panel: "#FFFFFF"
    well: "#F0EEE9"
    raise: "#E6E2DA"
    ink: "#111111"
    muted: "#5E594F"
    line: "#E3DFD7"
    edge: "#8A8478"
    signal: "#E25A0B"
    good: "#08713F"
    open: "#7D5200"
    bad: "#B0203C"
  dark:
    ground: "#030101"
    panel: "#0B0807"
    well: "#171210"
    raise: "#231D19"
    ink: "#FDF0D5"
    muted: "#A39B8A"
    line: "#2A2520"
    edge: "#6F685C"
    signal: "#F97316"
    good: "#5FD697"
    open: "#F2C14B"
    bad: "#FF8296"
typography:
  display:
    fontFamily: "Gabarito, Avenir Next, system-ui, sans-serif"
    fontWeight: 600
    fontSize: "56px"
    letterSpacing: "-0.025em"
  heading:
    fontFamily: "Gabarito, Avenir Next, system-ui, sans-serif"
    fontWeight: 600
    fontSize: "24px"
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Figtree, system-ui, sans-serif"
    fontSize: "16px"
    lineHeight: 1.55
rounded:
  field: "8px"
  panel: "12px"
  pill: "999px"
---

# Design

## Overview

A bench for testing things: an open grid, thin lines, and three lanes, one below the other. Nothing crowns a winner, and "too close to call" is a normal outcome. The app is used at a desk beside an editor, by day and by night, so it comes in light and dark.

The layout takes its cue from [skillsbench.ai](https://www.skillsbench.ai/): one dominant thing for each page, titles on the left, two thirds beside one third, a dashed line to measure against, the floating menu and the grid. The colours, letters and logo are our own, from `brand/`. Nothing is copied from that site.

The shared look is in `src/openskillsbench/look.css` and `src/openskillsbench/look.py`. `src/openskillsbench/app/style.py`, `src/openskillsbench/results.css`, `src/openskillsbench/designs/judging_page.py` and `src/openskillsbench/designs/live.py` add what only their pages need. The files in `mockup/` show an earlier look.

## One question for each page

The top left of a page says the one thing the page is about, in by far the largest letters. The next step stands to its right, in the same place on every page. Everything below is supporting detail.

| Page | The largest thing says | On the right |
| --- | --- | --- |
| Compare | Which skill is worth installing? | What is chosen so far, the limit, and See the cost |
| Cost | What it will cost, and where it stops | What you chose, and Start |
| Running now | How many are done | What it has spent, and Stop, Go on, Rank the pages or Open the results |
| My runs | What came out of each run. What still needs you comes first | A button for each run |
| Ranking | Which would you put online? | Save and go on, in a bar that stays in view |
| Results | The answer, as a sentence | The task, the model and what it cost |

What few people need is folded. The heading of a fold says what is in it, such as "3 of 10. Aldergate Bread, Neap, Tillbook", so you can leave it closed. A fold opens by itself if something in it is wrong.

## Three lanes

The first skill, the second skill and no skill are three rows, always in this order. They are one panel with thin lines between them, not three cards. Tables and pictures keep the same order. The lane without a skill has the colour of the ground, because the others are measured against it.

The same three lanes come back at each step, so you follow one thing from the start to the answer:

1. **Compare:** you choose a skill in each of the first two.
2. **Cost:** each lane has an empty cell for every try that is planned.
3. **Running now:** the cells fill up. The one that runs has an orange edge. With more than 48 tries in a lane, a bar takes the place of the cells.
4. **Results:** each lane holds the name, one large figure, its place on the scale, the cost and the call against no skill.

On the results page all lanes share one scale, so further to the right always means more. A dashed line runs through all three at the figure of no skill. A strip at the end compares the skills with each other.

Designs have one lane for all pages while they are made. A lane for each setup would tell you who made the newest page, before you have ranked it.

## Light and dark

The computer decides, until someone uses the switch in the menu. Each colour is written once, with `light-dark()`, so a page has one set of rules for both.

- **In the app**, a cookie remembers the choice. The server reads it, so a page never opens in the wrong colours first. The ranking pages follow the same choice.
- **On a results page**, the switch works without a script and is not remembered, because the page is a single file that has to work anywhere.

Check every change in both.

## Colors

- **Ink** does the work: text, the solid button, and the place you gave a page.
- **Orange (signal)** only marks what is chosen or live: the chosen task and model, the tick in the dropdown, the edge of the try that runs, and the dot at "Running now". It is never a verdict, and never text.
- **Good, open and bad** are the verdict colours: green, gold and rose. Each has a pale wash to stand on. Gold also marks anything that needs you, such as a limit that was reached. Rose is also for the message at a field.
- A verdict always has its word and its sign as well as its colour.
- **Panel** is for what you read or fill in. **Well** is for what is under the pointer, and for quiet buttons.
- On the ranking pages the chosen place is ink, not orange, so that no colour of ours stands beside the designs.
- Text has a contrast of at least 4.5 to 1, and the edge of a field at least 3 to 1.

## Typography

Gabarito is for headings, figures and names. Figtree is for everything you read, and for buttons. Both are free under the SIL Open Font License. They are in `src/openskillsbench/fonts/` and are built into every page, so a page looks the same without internet. Code, paths and changed lines are in the monospaced letters of the computer.

Sizes are fixed: 56, 24 and 18px for headings, 36 and 22px for the first two on a small screen. A cost or a count that is the point of its page is 88px, or 60px on a small screen. Lines stay under 80 characters. In the answer at the top of the results, the name of a skill stays on one line where it fits. Labels are in sentence case, never in capitals, and there is no small label above a heading.

## Layout

Content is at most 1,152px wide, and everything starts at the left. From 1,000px a page has two columns: what it is about, and 320px on the right for the facts and the next step. In the app, the right column follows you down the page. When it is taller than the window, its upper part scrolls and its button stays in reach. The grid behind the top has squares of 48px and fades out before the evidence starts.

- **Compare** is one list of tasks and one list of models. The heading of a group stands to its left. Only the chosen row opens.
- **My runs** has two groups. What is still open stands in a panel. What is finished is a plain list, with the answer of each run as its heading.
- **Results** has the heading of each section to the left of its table, where it stays in view while you read.

Below 1,000px there is one column. The right column then comes straight after the title, except on Compare, where it comes last. In a lane, the scale moves below the figure. Below 820px a table row becomes its name above three figures. Below 620px the menu stops floating and puts its links on a second row.

## Components

- **Menu:** a floating pill with the logo, the links and the switch for light and dark. It is slightly see-through and blurs what scrolls below it.
- **Panel for the next step:** on the right, with a stronger line than other panels. It holds the facts, then one solid button. Nothing else on the page competes with that button.
- **Bar at the bottom:** the same pill as the menu, on the ranking pages only.
- **Pictures to rank:** three panels of the same height, so the buttons for the places line up even when one design is taller.
- **Panel:** a 1px line, corners of 12px and no shadow. A panel never holds another panel.
- **Buttons:** pills, 44px high. One solid button for each view. The others are quiet.
- **Choice:** a row with a round mark. When it is chosen it gets an orange line and a pale wash. What belongs to it appears below, inside the same panel.
- **Dropdown:** a field that opens a list below it. You can type to search. Arrow keys, Enter, Escape and Tab all work. A row has three levels. The name of the skill is bold and the largest, at 17px. Below it is one line of its description, muted at 14px. On the right is where the skill comes from, in the same muted colour at 13px. A tick marks the skill you chose. The list can be wider than its field, so that the description says something. It is the only thing with a shadow, because it lies on top of the page. Once a task is chosen, the skills whose words fit it come first, under a small muted heading with their number, and the rest follow under "others".
- **Note:** a gold sign and a short sentence, for something worth knowing that stops nothing: a task that a model found too easy, below its choice, or a skill that does not seem to fit the task, below its field. The words carry it. The gold only marks it.
- **Form field:** label above, help below, and any error between the field and its help. The first field with an error gets focus.
- **Alert:** a gold panel below the menu, with the problem and what to do.
- **Table:** a panel with a thin line between rows, and figures that line up.
- **Badge:** a small label beside a number, such as "9% cheaper". It compares a skill with no skill, and only in the table of numbers. It can be luck, so it is much smaller than a call. On a small screen it stands below its number.
- **Bar in the table:** as long as the number, measured against the largest number in its row. The grey part is what a skill shares with no skill. The coloured end is the difference: filled where the skill has more, outlined where it has less. When a comparison would not be fair, the bar is only grey.
- **Fold:** a panel with a heading, a short summary and an arrow. The summary names at most five things, and then says how many more there are.
- **List to tick:** in a fold, with "Tick all" and "Tick none" as small underlined buttons above it.
- **Signs:** drawn as lines, 2px thick with round ends, in `src/openskillsbench/look.py` and `src/openskillsbench/page.py`.

## Motion

One moment: the calls wipe in when results open. Hover and focus change in 150ms. All of it is off when reduced motion is requested.

## Do's and Don'ts

- Do give an unclear result as much visual weight as a clear one.
- Do put the evidence on the same page as the answer.
- Do check a change in light, in dark and at 320px wide.
- Don't add a winner badge, rank or overall score.
- Don't show the same fact twice on one page.
- Don't use orange for a result.
- Don't add decorative shadows, colour gradients or a panel inside a panel.
