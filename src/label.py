"""Label postings by hand, so the AI and the regex baseline can be checked against you.

Shows one posting at a time and asks a few questions. Your answers are saved after each
posting, so you can quit (Ctrl+C) and continue later. Aim for at least 50.

    python src/label.py
"""
from __future__ import annotations

import json
import random

from collect import POSTINGS, ROOT, load_postings
from fields import CORE_SKILLS

LABELS = ROOT / "labels" / "hand_labels.jsonl"
SAMPLE = ROOT / "labels" / "sample_ids.txt"
SAMPLE_SIZE = 80


def sample_ids(postings: dict) -> list[str]:
    """A fixed random sample, saved to a file so it doesn't change as new postings arrive."""
    if SAMPLE.exists():
        return SAMPLE.read_text().split()
    ids = sorted(postings)
    random.Random(2026).shuffle(ids)
    SAMPLE.parent.mkdir(exist_ok=True)
    SAMPLE.write_text("\n".join(ids[:SAMPLE_SIZE]) + "\n")
    return ids[:SAMPLE_SIZE]


def ask(prompt: str, parse):
    while True:
        raw = input(prompt).strip()
        try:
            return parse(raw)
        except ValueError as e:
            print(f"  {e}")


def int_or_none(raw: str):
    return int(raw.replace(",", "").replace("$", "")) if raw else None


def choice(options: dict):
    def parse(raw: str):
        if raw.lower() not in options:
            raise ValueError("type one of: " + ", ".join(options))
        return options[raw.lower()]
    return parse


def skills(raw: str) -> list[str]:
    picked = []
    for part in raw.replace(",", " ").split():
        i = int(part)
        if not 1 <= i <= len(CORE_SKILLS):
            raise ValueError(f"numbers 1-{len(CORE_SKILLS)}")
        picked.append(CORE_SKILLS[i - 1])
    return sorted(set(picked))


def main() -> None:
    postings = load_postings(POSTINGS)
    done = set()
    if LABELS.exists():
        done = {json.loads(line)["id"] for line in LABELS.open(encoding="utf-8")}
    todo = [i for i in sample_ids(postings) if i in postings and i not in done]
    print(f"{len(done)} labeled so far, {len(todo)} to go. Ctrl+C to stop anytime.\n")
    skill_menu = "  ".join(f"{n}={s}" for n, s in enumerate(CORE_SKILLS, 1))
    for pid in todo:
        p = postings[pid]
        print("=" * 80, f"\n{p['title']} at {p['company']} ({p['location']})")
        if p.get("pay_text"):
            print("Pay field:", p["pay_text"])
        print("-" * 80, f"\n{p['text']}\n", "-" * 80, sep="")
        label = {
            "id": pid,
            "min_years": ask("Minimum years REQUIRED (blank = none stated): ", int_or_none),
            "degree_min": ask("Lowest degree required [n]one stated / [b]achelor's / [m]aster's / [p]hD: ",
                              choice({"n": "not_stated", "b": "bachelors", "m": "masters", "p": "phd"})),
            "salary_min": ask("Lowest yearly US pay (blank = none): ", int_or_none),
            "salary_max": ask("Highest yearly US pay (blank = none): ", int_or_none),
            "work_arrangement": ask("[r]emote / [h]ybrid / [o]nsite / [n]ot stated: ",
                                    choice({"r": "remote", "h": "hybrid", "o": "onsite", "n": "not_stated"})),
            "asks_for_ai_tools": ask("Asks candidates to use AI tools? [y/n]: ", choice({"y": True, "n": False})),
            "skills": ask(f"Skills it names, required or preferred ({skill_menu}): ", skills),
        }
        with LABELS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(label) + "\n")
        print("Saved.\n")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Your labels so far are saved.")
