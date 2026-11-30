"""The fields pulled from each posting, shared by the AI extractor, the regex baseline and hand labels."""
from __future__ import annotations

ROLE_FAMILIES = ["data_analyst", "product_analyst", "business_analyst", "analytics_engineer", "data_scientist", "other"]
LEVELS = ["entry", "mid", "senior", "not_stated"]
DEGREES = ["not_stated", "bachelors", "masters", "phd"]
ARRANGEMENTS = ["remote", "hybrid", "onsite", "not_stated"]
SKILLS = [
    "SQL", "Python", "R", "Excel", "Google Sheets", "Tableau", "Power BI", "Looker", "Mode", "Hex",
    "dbt", "Snowflake", "BigQuery", "Redshift", "Databricks", "Spark", "Airflow", "AWS", "GCP", "Azure",
    "Git", "statistics", "A/B testing", "machine learning", "LLMs or AI tools", "data visualization",
    "data modeling", "ETL pipelines", "SAS", "Scala or Java",
]
# The skills hand labels cover. Labeling all 30 by hand would take too long to do well.
CORE_SKILLS = ["SQL", "Python", "R", "Excel", "Tableau", "Power BI", "LLMs or AI tools"]


def nullable(kind: str) -> dict:
    return {"type": [kind, "null"]}


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "role_family", "level_stated", "min_years", "years_quote", "degree_min", "degree_or_experience_ok",
        "skills_required", "skills_preferred", "salary_min", "salary_max", "work_arrangement",
        "asks_for_ai_tools", "ai_quote",
    ],
    "properties": {
        "role_family": {"type": "string", "enum": ROLE_FAMILIES},
        "level_stated": {"type": "string", "enum": LEVELS},
        "min_years": nullable("integer"),
        "years_quote": nullable("string"),
        "degree_min": {"type": "string", "enum": DEGREES},
        "degree_or_experience_ok": {"type": "boolean"},
        "skills_required": {"type": "array", "items": {"type": "string", "enum": SKILLS}},
        "skills_preferred": {"type": "array", "items": {"type": "string", "enum": SKILLS}},
        "salary_min": nullable("integer"),
        "salary_max": nullable("integer"),
        "work_arrangement": {"type": "string", "enum": ARRANGEMENTS},
        "asks_for_ai_tools": {"type": "boolean"},
        "ai_quote": nullable("string"),
    },
}
