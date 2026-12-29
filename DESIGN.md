---
name: openskillsbench
description: Results night. One green top gives the answer in three lanes, and everything below it is the evidence.
colors:
  ground: "#EEF4EF"
  band: "#0B4A3B"
  lane: "#115848"
  deep: "#083B2F"
  ink: "#0C2B22"
  muted: "#3F5A50"
  line: "#C3D3C8"
  panel: "#FFFFFF"
  tint: "#D9ECE1"
  on-band: "#D5EBDD"
  good: "#35B87F"
  open: "#FFD23F"
  bad: "#F4704F"
  error: "#A8300F"
typography:
  display:
    fontFamily: "League Spartan, Futura, Century Gothic, Arial, sans-serif"
    fontWeight: 700
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Karla, Arial, sans-serif"
    fontSize: "17px"
    lineHeight: 1.5
rounded:
  none: "0"
---

# Design

## Overview

Results are shown the way election coverage shows them: a clear call for each skill, with "too close to call" as a normal outcome. The app is used at a desk beside an editor, so it is light, flat and quick to scan.

The shared look is in `src/openskillsbench/look.css`. `app/style.py`, `results.css` and `designs/judging_page.py` add what only their pages need. The files in `mockup/` show an earlier look.

## One question for each page

The green top of a page answers the one thing the page is about, and holds the next button. Everything below it is supporting detail.

| Page | The green top says | Next button |
| --- | --- | --- |
| Compare | Which skill is worth installing? | See the cost, in a bar that stays in view |
| Cost | What it will cost, and where it stops | Start |
| Running now | How many are done | Stop, Go on, Rank the pages or Open the results |
| My runs | Nothing but its name. The answers are in the list | One for each run |
| Ranking | Which would you put online? | Save and go on, in a bar that stays in view |
| Results | The answer, as a sentence | None |

What few people need is folded. The heading of a fold says what is in it, such as "3 of 10. Aldergate Bread, Neap, Tillbook", so you can leave it closed. A fold opens by itself if something in it is wrong.

## Three lanes

The first skill, the second skill and no skill always stand side by side in this order. You fill the lanes in on the setup page and read them on the results page. Tables and pictures keep the same order. The lane without a skill is darker, because the others are measured against it.

On the results page, a lane holds the name, one large figure, the cost and the call against no skill. A strip below the first two lanes compares the skills with each other.

## Colors

- **Band, lane and deep** are the green top. They are never a verdict.
- **Good, open and bad** are verdict colours. Open yellow also marks anything that needs you, such as a limit that was reached.
- **Error** red is for the message at a field on a light ground. On green, the message is yellow.
- **White** on a light ground is something you can choose or fill in.
- A verdict always has its word as well as its colour.
- **Pale green and pale red** are for the badges in the table of numbers. They are not verdicts, because a badge can be luck. So the strong verdict colours stay for the calls at the top.
- **Black** (#000000) and a plain **grey** (#5C5C5C) are only for the rows of the dropdown, where the name has to stand out from two lines of detail.
- Text has a contrast of at least 4.5 to 1.

## Typography

League Spartan Bold is for headings, figures, buttons and names. Karla is for everything you read. Both are free under the SIL Open Font License. They are in `src/openskillsbench/fonts/` and are built into every page, so a page looks the same without internet.

Lines stay under 80 characters. Labels are in sentence case, never in capitals.

## Layout

Content is at most 1,240px wide. Groups are separated by space and a thin line, not by boxes. Below 820px the lanes stack, and a table row becomes its name above three figures.

## Components

- **Buttons:** square, 48px high, 2px outline. One solid button for each view.
- **Choice:** a white block that turns green when it is chosen. What belongs to it appears below, on a tint.
- **Dropdown:** a white box that opens a list below it. You can type to search. Arrow keys, Enter, Escape and Tab all work. A row has three levels. The name of the skill is bold, black and the largest, at 20px. Below it is one line of its description, in grey at 15px. On the right is where the skill comes from, in the same grey at 13px. A tick marks the skill you chose. The list can be wider than its field, so that the description says something.
- **Form field:** label above, help below, and any error between the field and its help. The first field with an error gets focus.
- **Alert:** a yellow strip above the green top, with the problem and what to do.
- **Badge:** a small square label beside a number, such as "9% cheaper". It compares a skill with no skill, and only in the table of numbers. From 1,020px down it stands below its number.
- **Fold:** a heading with a short summary and an arrow. The summary names at most five things, and then says how many more there are.
- **List to tick:** in a fold, with "Tick all" and "Tick none" as small underlined buttons above it.

## Motion

One moment: the calls wipe in when results open. It is off when reduced motion is requested.

## Do's and Don'ts

- Do give an unclear result as much visual weight as a clear one.
- Do put the evidence on the same page as the answer.
- Don't add a winner badge, rank or overall score.
- Don't show the same fact twice on one page.
- Don't use rounded cards, blur, gradients or decorative shadows.
