"""Use Claude to turn each posting's text into table columns (years required, skills, pay...).

Every answer is checked in code before it is trusted: quotes must really appear in the
posting, and numbers must be in a believable range. Results are cached, so you can stop
and rerun without paying twice.

    python src/extract.py --limit 5        # try a few first
    python src/extract.py --estimate       # see the rough cost without calling the API
    python src/extract.py                  # everything not yet extracted
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from collect import POSTINGS, ROOT, load_postings
from fields import SCHEMA

EXTRACTED = ROOT / "data" / "extracted.jsonl"
MODEL = "claude-opus-5-5"
PRICES = {  # US dollars per million tokens (input, output)
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

SYSTEM = """You read job postings and fill in a form about what the job requires. Only record what \
the posting says; never guess from the company or title.

- level_stated: the seniority the posting itself states ("entry level", "new grad", "senior"). Use \
"not_stated" if it doesn't say. Don't infer it from years of experience.
- min_years: the smallest number of years of work experience REQUIRED (not "preferred" or "nice to \
have"). "3-5 years" is 3. "1+ years" is 1. If a degree can substitute ("2 years with a master's or 4 \
with a bachelor's"), use the bachelor's figure. null if no requirement is stated.
- years_quote: copy the exact words from the posting that state min_years, or null.
- degree_min: the lowest degree REQUIRED. "Bachelor's or equivalent experience" is bachelors with \
degree_or_experience_ok true.
- skills_required / skills_preferred: only skills from the list that the posting names. Put a skill \
in preferred if it is under "nice to have", "preferred", "bonus" or similar, otherwise required. \
"LLMs or AI tools" means the posting asks candidates to use or build with AI/LLM tools.
- salary_min / salary_max: yearly US-dollar base pay as whole dollars, if the posting gives a US \
range. Convert hourly pay by multiplying by 2080. If several US locations have different ranges, use \
the lowest minimum and the highest maximum. null if there is no US pay information.
- work_arrangement: what the posting says about remote, hybrid or in-office work.
- asks_for_ai_tools: true if the posting asks candidates to use AI tools (for example ChatGPT, \
Copilot, Claude, LLMs) in their work. ai_quote: the exact words, or null."""


def build_prompt(p: dict) -> str:
    extra = []
    if p.get("workplace"):
        extra.append(f"Job board's workplace field: {p['workplace']}")
    if p.get("pay_text"):
        extra.append(f"Job board's pay field: {p['pay_text']}")
    return (
        f"Company: {p['company']}\nTitle: {p['title']}\nLocation: {p['location']}\n"
        + "".join(e + "\n" for e in extra)
        + f"\nPosting:\n{p['text']}"
    )


def squash(s: str) -> str:
    return re.sub(r"[^a-z0-9+]+", " ", s.lower()).strip()


def check(fields: dict, p: dict) -> list[str]:
    """Problems with an extraction that code can catch. An empty list means it passed."""
    problems = []
    source = squash(p["text"] + " " + (p.get("pay_text") or ""))
    for quote_key in ("years_quote", "ai_quote"):
        q = fields.get(quote_key)
        if q and squash(q) not in source:
            problems.append(f"{quote_key} not found in posting")
    if fields["min_years"] is not None:
        if not 0 <= fields["min_years"] <= 20:
            problems.append("min_years out of range")
        if not fields.get("years_quote"):
            problems.append("min_years has no quote")
    if fields["asks_for_ai_tools"] and not fields.get("ai_quote"):
        problems.append("asks_for_ai_tools has no quote")
    lo, hi = fields["salary_min"], fields["salary_max"]
    for v in (lo, hi):
        if v is not None and not 15_000 <= v <= 1_000_000:
            problems.append("salary out of range")
            break
    if lo is not None and hi is not None and lo > hi:
        problems.append("salary_min above salary_max")
    if set(fields["skills_required"]) & set(fields["skills_preferred"]):
        problems.append("skill listed as both required and preferred")
    return problems


def extract_one(client, p: dict, model: str = MODEL) -> dict:
    response = client.beta.messages.create(
        model=model,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": build_prompt(p)}],
    )
    usage = response.usage
    record = {
        "id": p["id"], "model": getattr(response, "model", model),
        "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
    }
    if response.stop_reason != "end_turn":
        return record | {"fields": None, "problems": [f"stopped: {response.stop_reason}"]}
    text = next(b.text for b in response.content if b.type == "text")
    fields = json.loads(text)
    return record | {"fields": fields, "problems": check(fields, p)}


def load_extracted(path: Path = EXTRACTED) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f) if r.get("fields") is not None}  # failed rows get retried


def cost(records, model: str = MODEL) -> float:
    pin, pout = PRICES.get(model, PRICES[MODEL])
    return sum(r["input_tokens"] * pin + r["output_tokens"] * pout for r in records) / 1e6


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract fields from postings with Claude.")
    ap.add_argument("--limit", type=int, help="only extract this many (good for a first test)")
    ap.add_argument("--model", default=MODEL, choices=sorted(PRICES))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--estimate", action="store_true", help="print a rough cost and stop")
    args = ap.parse_args()

    postings = load_postings(POSTINGS)
    done = load_extracted()
    todo = [p for pid, p in sorted(postings.items()) if pid not in done][: args.limit]
    if not todo:
        print("Nothing to extract.")
        return

    pin, pout = PRICES[args.model]
    est_in = sum(len(SYSTEM) + len(build_prompt(p)) for p in todo) / 3.5  # ~3.5 characters per token
    est_out = len(todo) * 700  # the form plus some thinking at low effort
    print(f"{len(todo)} postings to extract with {args.model}: roughly ${(est_in * pin + est_out * pout) / 1e6:.2f}")
    if args.estimate:
        return

    import anthropic  # imported here so --estimate and the tests don't need it

    client = anthropic.Anthropic()
    lock = threading.Lock()
    new, flagged = [], 0
    with EXTRACTED.open("a", encoding="utf-8") as out, ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(extract_one, client, p, args.model): p for p in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            p = futures[fut]
            try:
                rec = fut.result()
            except anthropic.APIError as e:
                print(f"  {p['id']}: API error, will retry next run ({e.__class__.__name__})", file=sys.stderr)
                continue
            with lock:
                out.write(json.dumps(rec) + "\n")
                out.flush()
            new.append(rec)
            flagged += bool(rec["problems"])
            if i % 25 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)} done, ${cost(new, args.model):.2f} so far")
    print(f"Extracted {len(new)}; {flagged} failed a check (see 'problems' in {EXTRACTED.name}). "
          f"Cost ${cost(new, args.model):.2f}.")


if __name__ == "__main__":
    main()
