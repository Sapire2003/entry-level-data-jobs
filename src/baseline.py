"""The no-AI way: keyword and pattern matching. It's free and instant, so the AI has to beat it to be worth paying for.

    python src/baseline.py      # writes data/baseline.jsonl
"""
from __future__ import annotations

import json
import re

from collect import POSTINGS, ROOT, load_postings
from fields import SKILLS

BASELINE = ROOT / "data" / "baseline.jsonl"

NUM = r"(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)"
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
YEARS = re.compile(NUM + r"\s*\+?\s*(?:-|–|to)?\s*(?:\d{1,2})?\s*\+?\s*years?", re.I)
MONEY = re.compile(r"\$\s?(\d{2,3}(?:,\d{3})+|\d{2,3}(?:\.\d)?\s?[kK])\b")
SKILL_PATTERNS = {
    "SQL": r"\bsql\b", "Python": r"\bpython\b", "R": r"(?<![\w&/-])R(?![\w&/'-])", "Excel": r"\bexcel\b",
    "Google Sheets": r"google sheets", "Tableau": r"\btableau\b", "Power BI": r"power ?bi", "Looker": r"\blooker\b",
    "Mode": r"\bmode analytics\b", "Hex": r"\bhex\b", "dbt": r"\bdbt\b", "Snowflake": r"\bsnowflake\b",
    "BigQuery": r"\bbig ?query\b", "Redshift": r"\bredshift\b", "Databricks": r"\bdatabricks\b",
    "Spark": r"\b(py)?spark\b", "Airflow": r"\bairflow\b", "AWS": r"\baws\b|amazon web services",
    "GCP": r"\bgcp\b|google cloud", "Azure": r"\bazure\b", "Git": r"\bgit(hub)?\b",
    "statistics": r"\bstatistic", "A/B testing": r"a/b test|experimentation", "machine learning": r"machine learning",
    "LLMs or AI tools": r"\bllms?\b|chatgpt|copilot|generative ai|\bgenai\b|\bai tools\b|\bclaude\b",
    "data visualization": r"visuali[sz]", "data modeling": r"data model", "ETL pipelines": r"\betl\b|\belt\b|pipeline",
    "SAS": r"\bsas\b", "Scala or Java": r"\bscala\b|\bjava\b",
}
assert set(SKILL_PATTERNS) == set(SKILLS)


def to_dollars(s: str) -> int:
    s = s.replace(",", "").replace(" ", "")
    return int(float(s[:-1]) * 1000) if s[-1] in "kK" else int(s)


def extract(p: dict) -> dict:
    text = p["text"]
    lower = text.lower()
    years = []
    for m in YEARS.finditer(text):
        # "experience" must be in the same sentence, close to the number
        after = re.split(r"[.;\n]", lower[m.end(): m.end() + 60])[0]
        before = re.split(r"[.;\n]", lower[max(0, m.start() - 40): m.start()])[-1]
        if "experience" in after or "experience" in before:
            n = m.group(1).lower()
            years.append(int(WORDS.get(n, n)))
    pay = [to_dollars(m.group(1)) for m in MONEY.finditer(text + " " + (p.get("pay_text") or ""))]
    pay = [v for v in pay if 15_000 <= v <= 1_000_000]
    skills = [s for s, pat in SKILL_PATTERNS.items() if re.search(pat, text, 0 if s == "R" else re.I)]
    if re.search(r"\bremote\b", lower) and not re.search(r"\bhybrid\b", lower):
        arrangement = "remote"
    elif re.search(r"\bhybrid\b|days? (a|per) week in (the )?office", lower):
        arrangement = "hybrid"
    elif re.search(r"\bin[- ]office\b|\bon[- ]?site\b", lower):
        arrangement = "onsite"
    else:
        arrangement = "not_stated"
    if re.search(r"\bph\.?d\b", lower) and not re.search(r"bachelor|\bbs\b|\bba\b|master", lower):
        degree = "phd"
    elif re.search(r"bachelor|\bb\.?s\.?\b|\bb\.?a\.?\b|undergraduate degree|4-year degree", lower):
        degree = "bachelors"
    elif re.search(r"master'?s|\bm\.?s\.?\b", lower):
        degree = "masters"
    else:
        degree = "not_stated"
    return {
        "min_years": min(years) if years else None,
        "degree_min": degree,
        "skills_required": skills,  # regex can't tell required from preferred
        "skills_preferred": [],
        "salary_min": min(pay) if pay else None,
        "salary_max": max(pay) if pay else None,
        "work_arrangement": arrangement,
        "asks_for_ai_tools": "LLMs or AI tools" in skills,
    }


def main() -> None:
    postings = load_postings(POSTINGS)
    with BASELINE.open("w", encoding="utf-8") as f:
        for pid, p in sorted(postings.items()):
            f.write(json.dumps({"id": pid, "fields": extract(p)}) + "\n")
    print(f"Wrote {len(postings)} rows to {BASELINE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
