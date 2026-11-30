"""Download data job postings from company job boards (Greenhouse, Lever, Ashby).

These are the public APIs that power companies' own careers pages, so no scraping of
job sites and no API keys are needed. Each run adds new postings and updates
`last_seen` on ones still open, so running it weekly builds a history.

    python src/collect.py
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "data" / "companies.csv"
POSTINGS = ROOT / "data" / "postings.jsonl"
HEADERS = {"User-Agent": "Mozilla/5.0 (entry-level data jobs study; github.com)"}

# Which titles count as a data job. This is a judgment call: see the README.
ROLE = re.compile(
    r"\b(data|analytics|business intelligence|bi|insights|reporting|product|marketing|growth|"
    r"business|risk|fraud|pricing)\s+(analyst|analytics)\b"
    r"|\banalyst,?\s+(data|analytics|business intelligence|insights|product)\b"
    r"|\bdata scien(ce|tist)\b|\banalytics engineer\b|\bdecision scien(ce|tist)\b",
    re.I,
)
NOT_A_JOB = re.compile(r"\b(intern|internship|co-op|apprentice)\b", re.I)
# Seniority as the title states it. Untitled-level jobs ("Data Analyst") are kept apart on purpose:
# whether they quietly ask for years of experience is one of the questions.
SENIOR = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|manager|director|head|vp|vice president|chief|ii|iii|iv|2|3|4)\b", re.I
)
ENTRY = re.compile(r"\b(new grad|graduate|entry[- ]level|junior|jr\.?|early career|associate|i|1)\b", re.I)


@dataclass
class Posting:
    id: str
    company: str
    title: str
    location: str
    url: str
    published: str | None
    workplace: str | None  # what the job board itself says, if anything
    pay_text: str | None  # structured pay from the job board, if any
    text: str
    first_seen: str
    last_seen: str
    title_level: str = ""

    def __post_init__(self):
        self.title_level = title_level(self.title)


def is_target_title(title: str) -> bool:
    return bool(ROLE.search(title)) and not NOT_A_JOB.search(title)


def title_level(title: str) -> str:
    """'senior', 'entry' or 'unspecified', from the title alone. Senior words win ("Associate Director")."""
    if SENIOR.search(title):
        return "senior"
    if ENTRY.search(title):
        return "entry"
    return "unspecified"


def html_to_text(raw: str) -> str:
    """Job boards send HTML (Greenhouse double-escapes it). Keep line breaks, drop tags."""
    s = html.unescape(html.unescape(raw or ""))
    s = re.sub(r"<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<\s*li[^>]*>", "\n- ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s)
    return s.strip()


def fetch_json(url: str, retries: int = 2):
    req = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404 or attempt == retries:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries:
                raise
        time.sleep(2 * (attempt + 1))


def from_greenhouse(company: str, slug: str, today: str, data) -> list[Posting]:
    out = []
    for j in data.get("jobs", []):
        if not is_target_title(j["title"]):
            continue
        out.append(Posting(
            id=f"greenhouse:{slug}:{j['id']}", company=company, title=j["title"].strip(),
            location=(j.get("location") or {}).get("name") or "", url=j.get("absolute_url") or "",
            published=(j.get("first_published") or j.get("updated_at") or "")[:10] or None,
            workplace=None, pay_text=None, text=html_to_text(j.get("content", "")),
            first_seen=today, last_seen=today,
        ))
    return out


def from_lever(company: str, slug: str, today: str, data) -> list[Posting]:
    out = []
    for j in data:
        if not is_target_title(j["text"]):
            continue
        parts = [j.get("openingPlain") or "", j.get("descriptionBodyPlain") or j.get("descriptionPlain") or ""]
        for section in j.get("lists", []):
            parts.append(section.get("text", "") + "\n" + html_to_text(section.get("content", "")))
        parts.append(j.get("additionalPlain") or "")
        pay = j.get("salaryRange")
        pay_text = None
        if pay and pay.get("min"):
            pay_text = f"{pay.get('currency', '')} {pay['min']}-{pay.get('max')} per {pay.get('interval', '')}".strip()
        created = j.get("createdAt")
        out.append(Posting(
            id=f"lever:{slug}:{j['id']}", company=company, title=j["text"].strip(),
            location=(j.get("categories") or {}).get("location") or "", url=j.get("hostedUrl") or "",
            published=date.fromtimestamp(created / 1000).isoformat() if created else None,
            workplace=j.get("workplaceType"), pay_text=pay_text,
            text="\n".join(p.strip() for p in parts if p and p.strip()), first_seen=today, last_seen=today,
        ))
    return out


def from_ashby(company: str, slug: str, today: str, data) -> list[Posting]:
    out = []
    for j in data.get("jobs", []):
        if not is_target_title(j["title"]):
            continue
        comp = j.get("compensation") or {}
        out.append(Posting(
            id=f"ashby:{slug}:{j['id']}", company=company, title=j["title"].strip(),
            location=j.get("location") or "", url=j.get("jobUrl") or "",
            published=(j.get("publishedAt") or "")[:10] or None,
            workplace=j.get("workplaceType") or ("Remote" if j.get("isRemote") else None),
            pay_text=comp.get("compensationTierSummary") or None,
            text=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
            first_seen=today, last_seen=today,
        ))
    return out


BOARDS = {
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true", from_greenhouse),
    "lever": ("https://api.lever.co/v0/postings/{slug}?mode=json", from_lever),
    "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true", from_ashby),
}


def load_postings(path: Path = POSTINGS) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {p["id"]: p for p in map(json.loads, f) if p}


def merge(existing: dict[str, dict], fresh: list[Posting]) -> tuple[dict[str, dict], int]:
    """Add new postings; for ones already known, keep first_seen and update everything else."""
    merged = dict(existing)
    new = 0
    for p in fresh:
        record = asdict(p)
        if p.id in merged:
            record["first_seen"] = merged[p.id]["first_seen"]
        else:
            new += 1
        merged[p.id] = record
    return merged, new


def save_postings(postings: dict[str, dict], path: Path = POSTINGS) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for p in sorted(postings.values(), key=lambda p: p["id"]):
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    tmp.replace(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--companies", type=Path, default=COMPANIES)
    args = ap.parse_args()
    today = date.today().isoformat()

    fresh: list[Posting] = []
    failed = []
    with args.companies.open(newline="") as f:
        companies = list(csv.DictReader(f))
    for c in companies:
        url, parse = BOARDS[c["ats"]]
        try:
            data = fetch_json(url.format(slug=c["slug"]))
        except Exception as e:  # noqa: BLE001  one broken board shouldn't stop the run
            failed.append(f"{c['company']} ({e})")
            continue
        found = parse(c["company"], c["slug"], today, data)
        fresh.extend(found)
        time.sleep(0.3)  # be polite

    existing = load_postings()
    merged, new = merge(existing, fresh)
    save_postings(merged)
    open_now = sum(p["last_seen"] == today for p in merged.values())
    print(f"{len(fresh)} matching postings open today at {len(companies) - len(failed)} companies; "
          f"{new} new. {len(merged)} total in {POSTINGS.relative_to(ROOT)} ({open_now} still open).")
    if failed:
        print("Could not read:", "; ".join(failed), file=sys.stderr)


if __name__ == "__main__":
    main()
