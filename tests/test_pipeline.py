import json
import sys
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import analyze  # noqa: E402
import baseline  # noqa: E402
import collect  # noqa: E402
import evaluate  # noqa: E402
import extract  # noqa: E402
from fields import SCHEMA, SKILLS  # noqa: E402

TODAY = "2026-11-19"


# ---------- collect ----------

@pytest.mark.parametrize("title, keep", [
    ("Data Analyst", True),
    ("Senior Data Scientist, Growth", True),  # kept; marked senior below
    ("Analytics Engineer", True),
    ("Business Intelligence Analyst", True),
    ("Analyst, Product Analytics", True),
    ("Data Analyst Intern", False),
    ("Software Engineer", False),
    ("Security Analyst", False),
    ("Financial Analyst", False),
])
def test_title_filter(title, keep):
    assert collect.is_target_title(title) is keep


@pytest.mark.parametrize("title, level", [
    ("Senior Data Analyst", "senior"),
    ("Data Scientist II", "senior"),
    ("Associate Director, Analytics", "senior"),
    ("Junior Data Analyst", "entry"),
    ("Data Analyst I", "entry"),
    ("Data Analyst, New Grad", "entry"),
    ("Data Analyst", "unspecified"),
])
def test_title_level(title, level):
    assert collect.title_level(title) == level


def test_html_to_text_handles_greenhouse_double_escaping():
    raw = "&lt;p&gt;You have &amp;amp; love SQL&lt;/p&gt;&lt;ul&gt;&lt;li&gt;2+ years&lt;/li&gt;&lt;/ul&gt;"
    assert collect.html_to_text(raw) == "You have & love SQL\n- 2+ years"


def test_parsers_keep_only_data_jobs():
    gh = {"jobs": [
        {"id": 1, "title": "Data Analyst", "location": {"name": "NYC"}, "absolute_url": "u",
         "first_published": "2026-11-01T10:00:00-05:00", "content": "&lt;p&gt;SQL&lt;/p&gt;"},
        {"id": 2, "title": "Recruiter", "location": {"name": "NYC"}, "content": ""},
    ]}
    lever = [{"id": "a", "text": "Product Analyst", "categories": {"location": "Remote"}, "hostedUrl": "u",
              "createdAt": 1_790_000_000_000, "descriptionPlain": "Intro", "lists": [{"text": "You have", "content": "<li>SQL</li>"}],
              "additionalPlain": "", "workplaceType": "remote", "salaryRange": {"min": 90000, "max": 120000, "currency": "USD", "interval": "per-year-salary"}}]
    ashby = {"jobs": [{"id": "z", "title": "Data Scientist", "location": "SF", "jobUrl": "u", "publishedAt": "2026-10-30T00:00:00Z",
                       "isRemote": False, "workplaceType": "Hybrid", "descriptionPlain": "Python",
                       "compensation": {"compensationTierSummary": "$150K - $190K"}}]}
    g = collect.from_greenhouse("Acme", "acme", TODAY, gh)
    lv = collect.from_lever("Acme", "acme", TODAY, lever)
    ab = collect.from_ashby("Acme", "acme", TODAY, ashby)
    assert [p.id for p in g] == ["greenhouse:acme:1"] and g[0].text == "SQL" and g[0].published == "2026-11-01"
    assert lv[0].pay_text.startswith("USD 90000-120000") and "You have\n- SQL" in lv[0].text
    assert ab[0].workplace == "Hybrid" and ab[0].pay_text == "$150K - $190K"


def posting(pid="greenhouse:acme:1", **kw):
    base = dict(id=pid, company="Acme", title="Data Analyst", location="NYC", url="u", published=None,
                workplace=None, pay_text=None, text="We need SQL. 2+ years of experience required.",
                first_seen=TODAY, last_seen=TODAY)
    return collect.Posting(**(base | kw))


def test_merge_keeps_first_seen_and_counts_new():
    old = {"greenhouse:acme:1": {"id": "greenhouse:acme:1", "first_seen": "2026-11-01"}}
    merged, new = collect.merge(old, [posting(), posting("greenhouse:acme:2")])
    assert new == 1
    assert merged["greenhouse:acme:1"]["first_seen"] == "2026-11-01"
    assert merged["greenhouse:acme:1"]["last_seen"] == TODAY


# ---------- extract ----------

def good_fields(**kw):
    f = {"role_family": "data_analyst", "level_stated": "not_stated", "min_years": 2,
         "years_quote": "2+ years of experience", "degree_min": "bachelors", "degree_or_experience_ok": False,
         "skills_required": ["SQL"], "skills_preferred": [], "salary_min": None, "salary_max": None,
         "work_arrangement": "not_stated", "asks_for_ai_tools": False, "ai_quote": None}
    return f | kw


def test_schema_is_strict_compatible():
    assert SCHEMA["additionalProperties"] is False
    assert set(SCHEMA["required"]) == set(SCHEMA["properties"])


def test_check_passes_good_extraction():
    p = collect.asdict(posting())
    assert extract.check(good_fields(), p) == []


@pytest.mark.parametrize("change, problem", [
    ({"years_quote": "5+ years of experience"}, "years_quote not found in posting"),
    ({"years_quote": None}, "min_years has no quote"),
    ({"min_years": 40}, "min_years out of range"),
    ({"salary_min": 150000, "salary_max": 90000}, "salary_min above salary_max"),
    ({"salary_min": 95}, "salary out of range"),
    ({"asks_for_ai_tools": True}, "asks_for_ai_tools has no quote"),
    ({"skills_preferred": ["SQL"]}, "skill listed as both required and preferred"),
])
def test_check_catches_bad_extractions(change, problem):
    p = collect.asdict(posting())
    assert problem in extract.check(good_fields(**change), p)


def test_quote_check_ignores_spacing_and_punctuation():
    p = collect.asdict(posting(text="Requirements:\n- 2+ years of\nexperience (required)"))
    assert extract.check(good_fields(years_quote="2+ years of experience"), p) == []


class FakeClient:
    def __init__(self, fields, stop_reason="end_turn"):
        self.calls = []
        response = SimpleNamespace(
            model="claude-opus-5-5", stop_reason=stop_reason,
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
            content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=json.dumps(fields))],
        )

        def create(**kwargs):
            self.calls.append(kwargs)
            return response

        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


def test_extract_one_sends_schema_and_checks_result():
    client = FakeClient(good_fields())
    rec = extract.extract_one(client, collect.asdict(posting()))
    call = client.calls[0]
    assert call["output_config"]["format"]["schema"] is SCHEMA
    assert call["fallbacks"] == "default"
    assert "We need SQL" in call["messages"][0]["content"]
    assert rec["problems"] == [] and rec["fields"]["min_years"] == 2
    assert extract.cost([rec]) == pytest.approx((1000 * 4 + 200 * 20) / 1e6)


def test_extract_one_records_refusal_without_fields():
    rec = extract.extract_one(FakeClient({}, stop_reason="refusal"), collect.asdict(posting()))
    assert rec["fields"] is None and rec["problems"] == ["stopped: refusal"]


def test_failed_rows_are_retried(tmp_path):
    path = tmp_path / "x.jsonl"
    path.write_text(json.dumps({"id": "a", "fields": None}) + "\n" + json.dumps({"id": "b", "fields": {}}) + "\n")
    assert list(extract.load_extracted(path)) == ["b"]


# ---------- baseline ----------

def test_baseline_reads_years_pay_and_skills():
    p = collect.asdict(posting(text="3-5 years of experience with SQL and Tableau. Pay: $95,000 - $120,000. "
                                    "Hybrid, 3 days a week in office. Bachelor's degree. Familiar with R."))
    f = baseline.extract(p)
    assert f["min_years"] == 3
    assert (f["salary_min"], f["salary_max"]) == (95000, 120000)
    assert {"SQL", "Tableau", "R"} <= set(f["skills_required"])
    assert f["work_arrangement"] == "hybrid" and f["degree_min"] == "bachelors"


def test_baseline_skill_patterns_cover_every_skill():
    assert set(baseline.SKILL_PATTERNS) == set(SKILLS)


def test_baseline_ignores_years_not_about_experience():
    f = baseline.extract(collect.asdict(posting(text="Founded 10 years ago. No experience requirement.")))
    assert f["min_years"] is None


# ---------- evaluate ----------

def test_field_scores():
    truth = {"min_years": 2, "degree_min": "bachelors", "salary_min": None, "salary_max": None,
             "work_arrangement": "not_stated", "asks_for_ai_tools": False, "skills": ["SQL", "Python"]}
    s = evaluate.field_scores(good_fields(), truth)
    assert s["min_years"] == s["degree_min"] == s["salary"] == 1.0
    assert s["skills"] == pytest.approx(6 / 7)  # missed Python, right about the other six


def test_salary_within_1000_counts_as_match():
    assert evaluate.close(100_000, 100_800) and not evaluate.close(100_000, 102_000) and not evaluate.close(None, 5)


# ---------- analyze (SQL) ----------

def test_sql_runs_on_small_dataset(tmp_path):
    import pandas as pd
    postings = pd.DataFrame([
        {"id": "a", "company": "A", "title": "Data Analyst", "title_level": "unspecified", "first_seen": TODAY, "last_seen": TODAY},
        {"id": "b", "company": "B", "title": "Senior Data Scientist", "title_level": "senior", "first_seen": TODAY, "last_seen": TODAY},
        {"id": "c", "company": "C", "title": "Marketing Analytics Partner", "title_level": "unspecified", "first_seen": TODAY, "last_seen": TODAY},
    ])
    fields = pd.DataFrame([
        {"id": "a"} | {k: good_fields()[k] for k in analyze.FIELD_COLUMNS},
        {"id": "b"} | {k: good_fields(min_years=5)[k] for k in analyze.FIELD_COLUMNS},
        {"id": "c"} | {k: good_fields(role_family="other")[k] for k in analyze.FIELD_COLUMNS},
    ])
    skills = pd.DataFrame([{"id": "a", "skill": "SQL", "kind": "required"}, {"id": "b", "skill": "SQL", "kind": "required"}])
    con = duckdb.connect()
    for name, df in [("postings", postings), ("fields", fields), ("skills", skills)]:
        con.register(name, df)
    results = analyze.run_queries(con, tmp_path)
    assert con.execute("SELECT count(*) FROM jobs").fetchone()[0] == 2  # "other" dropped
    exp = results["02_experience"]
    row = exp[(exp.family == "All non-senior") & (exp.required == "2 years")]
    assert int(row.postings.iloc[0]) == 1
    analyze.charts(results, tmp_path, "ai")
    assert (tmp_path / "experience.png").exists() and (tmp_path / "skills.png").exists()
    text = analyze.summary(results, "ai", 2, 0, 2)
    assert "SQL (100%)" in text
