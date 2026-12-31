"""
Which table USCIS accepts each month from people who apply inside the United States.

    python -m src.pipeline.filing_charts

USCIS names it on one web page, for this month and often the next. Each run adds what the
page says to data/processed/filing_charts.json:

    {"2027-01": {"employment": "DFF", "family": "DFF"}}

A sentence that is not recognized is left out, never guessed. The website then says that the
table is not known, and report_update opens an issue once the month has begun.
"""

import json
import re
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from src.pipeline.load_bulletins import HEADERS

PAGE = ("https://www.uscis.gov/green-card/green-card-processes-and-procedures/visa-availability-priority-dates/"
        "adjustment-of-status-filing-charts-from-the-visa-bulletin")
CHARTS = Path("data/processed/filing_charts.json")
KINDS = {"family-sponsored": "family", "employment-based": "employment"}

_SENTENCE = re.compile(
    r"For all (family-sponsored|employment-based) preference categories, you must use the "
    r"(Dates for Filing|Final Action Dates) chart in the Department of State Visa Bulletin for ([A-Z][a-z]+ \d{4})\b")


def parse(page: str) -> dict:
    """The table for each month and kind that the page names."""
    text = " ".join(BeautifulSoup(page, "lxml").get_text(" ").split())
    said = {}
    for kind, table, month in _SENTENCE.findall(text):
        month = datetime.strptime(month, "%B %Y").strftime("%Y-%m")
        said.setdefault((month, KINDS[kind]), set()).add("FAD" if table.startswith("Final") else "DFF")
    charts = {}
    for (month, kind), tables in sorted(said.items()):
        if len(tables) == 1:  # the page must not contradict itself
            charts.setdefault(month, {})[kind] = tables.pop()
    return charts


def read_charts(path: Path = CHARTS) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def add(old: dict, new: dict) -> dict:
    """Keep the earlier months. What USCIS says now replaces what it said before."""
    return {month: {**old.get(month, {}), **new.get(month, {})} for month in sorted({*old, *new})}


def update(path: Path = CHARTS) -> str:
    try:
        response = requests.get(PAGE, headers=HEADERS, timeout=30)
        response.raise_for_status()
    except requests.RequestException as error:
        return f"The USCIS page could not be read today: {type(error).__name__}"
    found = parse(response.text)
    if not found:
        return "The USCIS page has no sentence that we recognize"
    old = read_charts(path)
    new = add(old, found)
    if new != old:
        path.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8", newline="\n")
    return f"USCIS filing charts: {json.dumps(found)}"


if __name__ == "__main__":
    print(update())
