# What do "entry-level" data jobs actually ask for?

I'm a new grad applying for data analyst jobs, and a lot of postings that look entry-level ask for years of experience. This project measures that. It collects real data job postings from company career pages, uses AI to turn each posting into a row of facts (years required, skills, pay, remote or not), checks the AI against my own hand labels, and answers the questions with SQL.

## Results so far

*Preview from the free regex baseline on 513 postings from 153 companies (November 19, 2026). These numbers are not checked yet: replace this section with the AI results once you've run `extract.py` and `evaluate.py`.*

- Only **1%** of data job postings are titled entry-level (junior, new grad, associate, "I").
- Of the jobs not marked senior, about **half** ask for 3+ years of experience.
- **SQL** and **Python** are named in most postings that aren't senior.

![Experience required](reports/experience.png)

## How it works

| Step | Script | What it does |
|---|---|---|
| 1. Collect | `src/collect.py` | Downloads postings from the public job-board APIs behind 174 companies' career pages (Greenhouse, Lever, Ashby). Keeps data analyst, data scientist, analytics engineer, and similar titles. Runs weekly on GitHub Actions, so the dataset grows and shows how long jobs stay open. |
| 2. Baseline | `src/baseline.py` | The no-AI method: keyword and pattern matching. Free and instant, so the AI has to beat it. |
| 3. Extract | `src/extract.py` | Claude reads each posting and fills in a fixed form (structured output). Code then checks each answer: quotes must really appear in the posting, and numbers must be in a believable range. Failures are left out and counted. |
| 4. Hand labels | `src/label.py` | I label a fixed random sample of 80 postings myself. |
| 5. Evaluate | `src/evaluate.py` | Scores the AI and the baseline against my labels, field by field. |
| 6. Analyze | `src/analyze.py` + `sql/` | DuckDB SQL answers the questions; saves tables, charts, and a flat file for a Tableau dashboard. |

## Run it

```bash
pip install -r requirements.txt
python src/collect.py
python src/baseline.py
python src/analyze.py --source regex        # free preview
python src/extract.py --estimate            # about $12 for 513 postings with Claude Opus 5.5
python src/extract.py --limit 5             # try a few first (needs ANTHROPIC_API_KEY)
python src/extract.py
python src/label.py                         # label by hand: aim for 50+
python src/evaluate.py
python src/analyze.py
pytest
```

The weekly GitHub Action commits new postings to `data/`, so run `git pull` before working locally.

## Limits

- **Which companies.** These are companies whose career pages use Greenhouse, Lever, or Ashby, so they lean toward tech, finance, and startups. Banks, retailers, hospitals, and government (which often use Workday or their own sites) are mostly missing. Results describe these employers, not the whole job market.
- **Title filter.** What counts as a "data job" is my call, written down in `src/collect.py`.
- **A snapshot.** Open postings on a given day. Jobs that are hard to fill stay posted longer, so they're overrepresented.
- **Hand labels are one person's.** I'm the only labeler, so there's no check on my own consistency.
