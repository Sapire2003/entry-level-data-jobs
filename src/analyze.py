"""Answer the questions with SQL (DuckDB) and save tables, charts, and a flat file for Tableau.

    python src/analyze.py               # uses the AI extraction
    python src/analyze.py --source regex   # uses the free regex baseline (a preview before you run the AI)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from baseline import BASELINE  # noqa: E402
from collect import POSTINGS, ROOT, load_postings  # noqa: E402
from extract import EXTRACTED, load_extracted  # noqa: E402

SQL_DIR = ROOT / "sql"
FIELD_COLUMNS = ["role_family", "level_stated", "min_years", "degree_min", "degree_or_experience_ok",
                 "salary_min", "salary_max", "work_arrangement", "asks_for_ai_tools"]
BLUE, GREY = "#2a6fb0", "#b8c2cc"


def load_fields(source: str) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Returns (fields, skills, number skipped because they failed a check)."""
    if source == "ai":
        records = load_extracted(EXTRACTED)
    else:
        with BASELINE.open(encoding="utf-8") as f:
            records = {r["id"]: r for r in map(json.loads, f)}
    rows, skill_rows, skipped = [], [], 0
    for pid, r in records.items():
        if r.get("problems"):
            skipped += 1
            continue
        f = r["fields"]
        rows.append({"id": pid} | {c: f.get(c) for c in FIELD_COLUMNS})
        skill_rows += [{"id": pid, "skill": s, "kind": "required"} for s in f["skills_required"]]
        skill_rows += [{"id": pid, "skill": s, "kind": "preferred"} for s in f["skills_preferred"]]
    fields = pd.DataFrame(rows, columns=["id", *FIELD_COLUMNS])
    for c in ("min_years", "salary_min", "salary_max"):
        fields[c] = fields[c].astype("Int64")
    return fields, pd.DataFrame(skill_rows, columns=["id", "skill", "kind"]), skipped


def run_queries(con, out_dir: Path) -> dict[str, pd.DataFrame]:
    results = {}
    for path in sorted(SQL_DIR.glob("*.sql")):
        sql = path.read_text()
        if path.stem.startswith("00_"):
            con.execute(sql)
            continue
        try:
            df = con.execute(sql).df()
        except duckdb.Error as e:
            raise SystemExit(f"{path.name}: {e}") from e
        df.to_csv(out_dir / f"{path.stem}.csv", index=False)
        results[path.stem] = df
    return results


def charts(results: dict[str, pd.DataFrame], out_dir: Path, source: str) -> None:
    note = "" if source == "ai" else "  (PREVIEW: regex baseline, not checked)"

    exp = results["02_experience"]
    order = ["None stated", "0-1 years", "2 years", "3-4 years", "5+ years"]
    allrows = exp[exp.family == "All non-senior"].set_index("required").reindex(order)
    allrows["pct_of_family"] = allrows.pct_of_family.fillna(0.0)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    colors = [GREY, BLUE, BLUE, BLUE, BLUE]
    ax.bar(allrows.index, allrows.pct_of_family, color=colors)
    for i, v in enumerate(allrows.pct_of_family):
        ax.text(i, v + 1, f"{v:.0f}%", ha="center")
    ax.set_ylabel("% of postings")
    ax.set_title("Experience required by data jobs not titled senior" + note, fontsize=10, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_dir / "experience.png", dpi=150)
    plt.close(fig)

    sk = results["03_skills"]
    sk = sk[sk.level == "Not senior"].sort_values("pct_of_postings").tail(12)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.barh(sk.skill, sk.pct_required, color=BLUE, label="Required")
    ax.barh(sk.skill, sk.pct_of_postings - sk.pct_required, left=sk.pct_required, color=GREY, label="Preferred")
    ax.set_xlabel("% of postings not titled senior")
    ax.set_title("Most-requested skills" + note, fontsize=10, loc="left")
    ax.legend(frameon=False, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_dir / "skills.png", dpi=150)
    plt.close(fig)


def summary(results: dict[str, pd.DataFrame], source: str, n: int, skipped: int, companies: int) -> str:
    levels = results["01_levels"].set_index("title_level")
    exp = results["02_experience"]
    allr = exp[exp.family == "All non-senior"].set_index("required")
    pct = lambda key: float(allr.pct_of_family.get(key, 0.0))  # noqa: E731
    three_plus = pct("3-4 years") + pct("5+ years")
    sk = results["03_skills"]
    top = sk[sk.level == "Not senior"].head(5)
    ai = results["05_ai_and_remote"].set_index("level")
    lines = [
        f"# Findings ({'AI extraction' if source == 'ai' else 'PREVIEW from the regex baseline: not yet checked'})",
        "",
        f"- {n} data job postings from {companies} companies"
        + (f" ({skipped} more were left out because they failed an automatic check)." if skipped else "."),
        f"- Only {levels.pct.get('entry', 0):.0f}% are titled entry-level (junior, new grad, associate, \"I\").",
        f"- Of jobs not marked senior, {three_plus:.0f}% require 3+ years of experience; "
        f"{pct('None stated'):.0f}% state no requirement.",
        "- Most-named skills in jobs not marked senior: "
        + ", ".join(f"{r.skill} ({r.pct_of_postings:.0f}%)" for r in top.itertuples()) + ".",
    ]
    if "Not senior" in ai.index:
        lines.append(f"- {ai.loc['Not senior', 'pct_ask_for_ai_tools']:.0f}% of jobs not marked senior ask "
                     "candidates to use AI tools.")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["ai", "regex"], default="ai")
    ap.add_argument("--out", type=Path, default=ROOT / "reports")
    args = ap.parse_args()

    postings = pd.DataFrame(load_postings(POSTINGS).values()).drop(columns=["text"])
    fields, skills, skipped = load_fields(args.source)
    if fields.empty:
        raise SystemExit("No extracted fields yet. Run src/extract.py (or src/baseline.py and use --source regex).")
    args.out.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.register("postings", postings)
    con.register("fields", fields)
    con.register("skills", skills)
    results = run_queries(con, args.out)
    jobs = con.execute("SELECT * FROM jobs").df()
    jobs.to_csv(args.out / "jobs_for_tableau.csv", index=False)
    charts(results, args.out, args.source)
    text = summary(results, args.source, len(jobs), skipped, jobs.company.nunique())
    (args.out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"Tables, charts and jobs_for_tableau.csv are in {args.out}")


if __name__ == "__main__":
    main()
