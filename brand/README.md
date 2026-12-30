# openskillsbench logo

![The openskillsbench logo](presentation/1-cover.png)

The O of openskillsbench, cut into the three lanes of the results page: first skill, second skill, no skill. Each lane lands at its own height, because each one gets its own result. All three are the same width and colour, so the logo never picks a winner.

The colours and letters are those of [tohdekai.com](https://www.tohdekai.com/).

## Which file to use

Every version is in `logo/` as an SVG. The main ones are there as a PNG too. Use the SVG when you can.

| Where | File |
| --- | --- |
| Page header, README, documents | `horizontal` |
| Narrow or square spaces | `stacked` |
| Profile picture, or where the name is already shown | `symbol` |
| Symbol at 32 pixels or below | `symbol-small` |
| Beside a symbol that is already there | `wordmark` |

Each name ends in the ground it is for:

- `on-dark` is cream, for black and other dark grounds. This is the main version. The gaps in its symbol are slightly wider, because a light logo looks heavier on dark
- `on-light` is near-black, for white and other light grounds
- `mono-black` and `mono-white` are for print or engraving in one colour

## Space and size

Keep an empty space around the logo as wide as one lane of the symbol. The files have less than that built in, so add the rest yourself.

| Version | Smallest on screen | Smallest in print |
| --- | --- | --- |
| `horizontal` | 160 pixels wide | 35 mm wide |
| `stacked` | 120 pixels wide | 25 mm wide |
| `symbol` | 33 pixels wide | 8 mm wide |
| `symbol-small` | 16 pixels wide | 5 mm wide |

The print sizes are estimates. Print a test before a large order.

## Colour

| Name | HEX | RGB | Use |
| --- | --- | --- | --- |
| Cream | `#FDF0D5` | 253, 240, 213 | The logo and main text on dark |
| Warm black | `#030101` | 3, 1, 1 | The page |
| Ink | `#111111` | 17, 17, 17 | The logo on light |
| Muted | `#A39B8A` | 163, 155, 138 | Longer text on dark |
| Line | `#2A2520` | 42, 37, 32 | Borders and rules, 1 pixel |
| Signal orange | `#F97316` | 249, 115, 22 | One live or selected thing |

The contrast of cream on warm black is 18.4 to 1, of ink on white 18.9 to 1 and of muted text on warm black 7.5 to 1.

Orange never goes inside the logo. One orange lane would look like a verdict. For orange text, use `#FB923C`, which is easier to read on black.

## Letters

Gabarito at weight 600 is for headings, and Figtree is for everything else. Both are in `fonts/` with their licences. Both are free under the SIL Open Font License, which allows their use in a logo.

## Don't

- Don't colour one lane differently or move a lane.
- Don't stretch, turn or outline the logo, or add a shadow or gradient.
- Don't put it on a photo or pattern without a plain block behind it. The faint page grid is fine.
- Don't type the name in a font instead of using the file. The spacing is adjusted.

## Icons

`icons/` has the browser tab icon, the phone icons and `head-snippet.html`, which holds the lines for the `<head>` of a page. The browser tab icon is a black tile, so it shows on light and dark tabs.

## Before you use it in public

No trademark search has been done, for the symbol or for the name. Do one first.

The name needs a decision too. [SkillsBench](https://arxiv.org/abs/2602.12670) is a published benchmark that also compares agent skills with no skill, so people may take openskillsbench for a version of it. The symbol is an O, so it only fits a name that starts with O.

The app uses this kit: the logo, the colours, the letters and the tab icon. How it uses them is described in `DESIGN.md`.

The slides are in `presentation/`. The ideas that were not chosen are in `concepts/`, and the green version of this logo is in `concepts/c-green/`.
