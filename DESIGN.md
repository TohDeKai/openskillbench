---
name: openskillsbench
description: Results night. Flat, confident colour and condensed headlines, with uncertainty given its own bright state.
colors:
  ground: "#E6EFE8"
  band: "#0B4A3B"
  ink: "#0C2B22"
  muted: "#3F5A50"
  line: "#C6D6CB"
  panel: "#FFFFFF"
  tint: "#D3EBDD"
  on-band: "#D5EBDD"
  good: "#35B87F"
  open: "#FFD23F"
  bad: "#F4704F"
  error: "#A8300F"
typography:
  display:
    fontFamily: "Archivo, Arial, sans-serif"
    fontWeight: 800
    fontStretch: "72%"
    letterSpacing: "-0.01em"
  heading:
    fontFamily: "Archivo, Arial, sans-serif"
    fontWeight: 750
    fontStretch: "85%"
  body:
    fontFamily: "Archivo, Arial, sans-serif"
    fontSize: "16px"
    lineHeight: 1.5
rounded:
  none: "0"
---

# Design

## Overview

Results are shown the way election coverage shows them: a clear call for each skill, with "no clear difference" as a normal outcome. The app is used at a desk beside an editor, so it is light, flat and quick to scan. The styles live in the `<style>` block of `mockup/project/Main.dc.html`.

## Colors

- **Band** is the shell: header, page title and cost strip. It is never used for a verdict.
- **Good, open and bad** are verdict colours. Open yellow also marks anything that needs attention, such as a paused run or a failed connection check.
- **Error** red is for field borders and the message under a field. It is never a verdict.
- A verdict always has its word as well as its colour. Unclear intervals are also striped.
- Grey-green blocks mean there is no verdict.

## Typography

One variable family, Archivo, does every job by changing width. Condensed 72% is for page titles and large figures, 85% for section headings, normal width for reading, and 115% for the product name only.

## Layout

A full-width green band holds the page title. The main panel overlaps it by 28px where the page is about one result or run. Rows are separated by 6px gaps, not borders and shadows. Below 820px, columns stack and each result row becomes name and figure, chart, then call.

## Components

- **Result row:** name, interval against a zero line, difference, and a call block.
- **Buttons:** square, 48px high, 2px outline. One solid button per view.
- **Alert:** a solid yellow block with the problem, what to do and the action.
- **Tags:** outlined for self-saved and untested, solid green for verified, tinted for tested, stopped or pending.
- **Dropdown:** a white box with a 2px outline that opens a list below it, used for task and model. Arrow keys, Home, End, Escape and Tab all work.
- **Form field:** label above, help below, and any error between the field and its help. The first field with an error gets focus.
- **Check strip:** the steps of a connection test side by side, each with an icon and a word. A failed step turns yellow.

## Motion

One moment: calls and intervals wipe in when results open. It is off when reduced motion is requested.

## Do's and Don'ts

- Do give an unclear result as much visual weight as a clear one.
- Don't add a winner badge, rank or overall score.
- Don't use rounded cards, blur, gradients or decorative shadows.
