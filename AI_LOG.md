# How I used AI on this project

AI shows up twice here: as a coding assistant, and as a tool inside the project (Claude reads the postings). This log records who did what, so it's clear which decisions were mine.

## Log

| Date | What the AI did | What I did |
|---|---|---|
| 2026-11-19 | Claude Code drafted the collector, extraction, regex baseline, labeling tool, SQL and tests. | Picked the question (I'm job hunting, and "entry-level" postings kept asking for years of experience). *(Add what you reviewed and changed.)* |
| | | |

## Decisions I made

Fill these in yourself. They're what interviewers ask about.

- **Which titles count as a data job.** The filter is in `src/collect.py`. *(Why include business and risk analysts? Why leave out data engineers?)*
- **Which companies.** *(How you chose them, and what kinds of employers are missing.)*
- **The skill list.** *(Why these 30?)*
- **Hand labels.** *(How many you labeled, and any postings that were hard to call.)*

## Things I caught or changed

Real examples go here. A few from the first draft:

- **Double-escaped HTML.** Greenhouse sends job text escaped twice, so the first version showed `&lt;p&gt;` everywhere. Fixed by unescaping twice (there's a test).
- **The regex baseline counted "founded 10 years ago" as 10 years of experience.** Fixed by requiring "experience" in the same sentence. It still makes mistakes like this, which is the point of comparing it with the AI.
- **The first title filter let in "Legal Operations Analyst" and trust-and-safety roles.** Removed "operations" from the filter.

## What I'd tell someone using AI for a project like this

*(Write this yourself, after you've worked on the project.)*
