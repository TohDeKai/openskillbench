# openskillsbench

A locally hosted app for comparing AI agent skills on the same tasks, by accuracy, tokens, cost and time, using an API key from the provider you choose.

This project is at the design stage. There is no working app in this repository yet.

| Path | What it is |
| --- | --- |
| [docs/prd-v0.2.md](docs/prd-v0.2.md) | Product requirements, draft v0.2 (working title: SkillBench) |
| [docs/pilot-plan.md](docs/pilot-plan.md) | Earlier 18-review pilot, replaced by the MVP in the roadmap. Never run |
| [docs/roadmap.md](docs/roadmap.md) | Phases and tasks, from a two-skill MVP to public results. Draft |
| [PRODUCT.md](PRODUCT.md) | Who the app is for and what must stay true |
| [DESIGN.md](DESIGN.md) | Colours, type and rules for the mockup’s look |
| [docs/design-review.md](docs/design-review.md) | Design review of the mockup, with what has been fixed |
| [mockup/project/](mockup/project/) | Source of the clickable mockup |

## About the mockup

`Main.dc.html` holds every screen. The other `.dc.html` files open it at a particular state, and `canvas.json` sets the layout. The files are exported from a Claude Design canvas and need its `support.js` runtime, which is not included, so they don't run when opened directly in a browser. The skills, star counts and scores in them are made up.

The two documents are Markdown exports. The architecture diagram in the PRD was flattened to text.
