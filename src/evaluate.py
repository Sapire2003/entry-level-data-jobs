"""Score the AI extraction and the regex baseline against your hand labels.

    python src/evaluate.py      # prints a table and writes reports/accuracy.csv
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from baseline import BASELINE
from collect import ROOT
from extract import EXTRACTED, load_extracted
from fields import CORE_SKILLS
from label import LABELS

REPORT = ROOT / "reports" / "accuracy.csv"
FIELDS = ["min_years", "degree_min", "salary", "work_arrangement", "asks_for_ai_tools", "skills"]


def read(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f)}


def close(a, b, tolerance: int = 1000) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tolerance


def field_scores(pred: dict, truth: dict) -> dict[str, float]:
    """1.0 if a field matches the hand label, 0.0 if not. Skills get partial credit (share of the 7 core skills right)."""
    have = set(pred["skills_required"]) | set(pred["skills_preferred"])
    true_skills = set(truth["skills"])
    return {
        "min_years": float(pred["min_years"] == truth["min_years"]),
        "degree_min": float(pred["degree_min"] == truth["degree_min"]),
        "salary": float(close(pred["salary_min"], truth["salary_min"]) and close(pred["salary_max"], truth["salary_max"])),
        "work_arrangement": float(pred["work_arrangement"] == truth["work_arrangement"]),
        "asks_for_ai_tools": float(pred["asks_for_ai_tools"] == truth["asks_for_ai_tools"]),
        "skills": sum((s in have) == (s in true_skills) for s in CORE_SKILLS) / len(CORE_SKILLS),
    }


def score(preds: dict[str, dict], labels: dict[str, dict]) -> tuple[dict[str, float], int]:
    ids = [i for i in labels if i in preds and preds[i].get("fields")]
    if not ids:
        return {}, 0
    totals = dict.fromkeys(FIELDS, 0.0)
    for i in ids:
        for k, v in field_scores(preds[i]["fields"], labels[i]).items():
            totals[k] += v
    return {k: v / len(ids) for k, v in totals.items()}, len(ids)


def main() -> None:
    labels = read(LABELS)
    if not labels:
        print("No hand labels yet. Run: python src/label.py")
        return
    rows = []
    for name, preds in [("AI", load_extracted(EXTRACTED)), ("regex", read(BASELINE))]:
        scores, n = score(preds, labels)
        if n:
            rows.append({"method": name, "postings": n} | {k: round(v, 3) for k, v in scores.items()})
    if not rows:
        print("Hand-labeled postings haven't been extracted yet.")
        return
    REPORT.parent.mkdir(exist_ok=True)
    with REPORT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{'method':8}{'n':>5}" + "".join(f"{k:>18}" for k in FIELDS))
    for r in rows:
        print(f"{r['method']:8}{r['postings']:>5}" + "".join(f"{r[k]:>18.0%}" for k in FIELDS))
    print(f"\nShare of postings where each field matches your label. Saved to {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
