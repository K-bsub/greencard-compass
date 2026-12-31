"""
Build the political context CSV for GreenCard Compass.

Generates a monthly row for every month from January 1992 through the current month,
encoding US political context variables that may correlate with Visa Bulletin movement.

Output: data/raw/political_context/political_context.csv

Schema (matches docs/political-features.md):
    year            int    calendar year
    month           int    1–12
    president       str    last name of president
    wh_party        str    "D" or "R"
    senate_majority str    "D" or "R"
    house_majority  str    "D" or "R"
    eo_restrictive  bool   True if an executive order restricting immigrant visas is active
    gov_shutdown    bool   True if federal government shutdown is active this month
    notes           str    notable immigration events

Usage:
    python -m src.pipeline.build_political_context
    python -m src.pipeline.build_political_context --output path/to/file.csv
    python -m src.pipeline.build_political_context --through 2027-12
"""

from __future__ import annotations

import argparse
import csv
import logging
from datetime import date
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

OUTPUT_PATH = Path("data/raw/political_context/political_context.csv")

# ---------------------------------------------------------------------------
# Historical records
# Each entry is a half-open interval [start, end) with start/end as (year, month).
# The LAST matching entry for a given month wins (entries are applied in order).
# ---------------------------------------------------------------------------

# (start_year, start_month, end_year, end_month, field_name, value)
# end of None means "through the current month"
_INTERVALS: list[tuple] = []


def _interval(
    start: tuple[int, int],
    end: Optional[tuple[int, int]],
    field: str,
    value,
) -> None:
    _INTERVALS.append((start, end, field, value))


# ── President & White House party ──────────────────────────────────────────

_interval((1992, 1),  (1993, 1),  "president", "Bush")
_interval((1992, 1),  (1993, 1),  "wh_party",  "R")

_interval((1993, 1),  (2001, 1),  "president", "Clinton")
_interval((1993, 1),  (2001, 1),  "wh_party",  "D")

_interval((2001, 1),  (2009, 1),  "president", "Bush")
_interval((2001, 1),  (2009, 1),  "wh_party",  "R")

_interval((2009, 1),  (2017, 1),  "president", "Obama")
_interval((2009, 1),  (2017, 1),  "wh_party",  "D")

_interval((2017, 1),  (2021, 1),  "president", "Trump")
_interval((2017, 1),  (2021, 1),  "wh_party",  "R")

_interval((2021, 1),  (2025, 1),  "president", "Biden")
_interval((2021, 1),  (2025, 1),  "wh_party",  "D")

_interval((2025, 1),  None,       "president", "Trump")
_interval((2025, 1),  None,       "wh_party",  "R")

# ── Senate majority ─────────────────────────────────────────────────────────
# Congress terms: new Congress seated ~Jan 3 of odd years.
# Transitions mid-congress noted individually.

_interval((1992, 1),  (1995, 1),  "senate_majority", "D")   # 102nd–103rd
_interval((1995, 1),  (2001, 6),  "senate_majority", "R")   # 104th–106th; early 107th
# May 2001: Jeffords (R→I, caucus D) flips Senate 50→49 R
_interval((2001, 6),  (2003, 1),  "senate_majority", "D")   # 107th (post-Jeffords)
_interval((2003, 1),  (2007, 1),  "senate_majority", "R")   # 108th–109th
_interval((2007, 1),  (2015, 1),  "senate_majority", "D")   # 110th–113th
_interval((2015, 1),  (2021, 1),  "senate_majority", "R")   # 114th–116th
_interval((2021, 1),  (2025, 1),  "senate_majority", "D")   # 117th–118th (VP tiebreak / 51-49)
_interval((2025, 1),  None,       "senate_majority", "R")   # 119th

# ── House majority ──────────────────────────────────────────────────────────

_interval((1992, 1),  (1995, 1),  "house_majority", "D")    # 102nd–103rd
_interval((1995, 1),  (2007, 1),  "house_majority", "R")    # 104th–109th (Gingrich revolution)
_interval((2007, 1),  (2011, 1),  "house_majority", "D")    # 110th–111th
_interval((2011, 1),  (2019, 1),  "house_majority", "R")    # 112th–115th
_interval((2019, 1),  (2023, 1),  "house_majority", "D")    # 116th–117th
_interval((2023, 1),  None,       "house_majority", "R")    # 118th–119th

# ── Executive orders restricting immigrant visa issuances ──────────────────
# Default: False everywhere; then set True for specific periods.

_interval((1992, 1), None,        "eo_restrictive", False)

# Trump 1st term: travel bans (EO 13769 → 13780) — affected some immigrant categories
_interval((2017, 1),  (2021, 2),  "eo_restrictive", True)
# Biden revoked EO 10014 and travel bans in Jan–Feb 2021
_interval((2021, 2),  (2025, 1),  "eo_restrictive", False)
# Trump 2nd term: new restrictive EOs from day one
_interval((2025, 1),  None,       "eo_restrictive", True)

# ── Government shutdowns ────────────────────────────────────────────────────
# Default: False everywhere; then set True for shutdown months.

_interval((1992, 1), None,        "gov_shutdown", False)

_interval((1995, 11), (1995, 12), "gov_shutdown", True)   # Nov 14–19, 1995
_interval((1995, 12), (1996, 1),  "gov_shutdown", True)   # Dec 16 1995 – Jan 6 1996
_interval((1996, 1),  (1996, 2),  "gov_shutdown", True)   # Jan 1996 (continued above)
_interval((2013, 10), (2013, 11), "gov_shutdown", True)   # Oct 1–16, 2013
_interval((2018, 1),  (2018, 2),  "gov_shutdown", True)   # Jan 20–22, 2018
_interval((2018, 12), (2019, 1),  "gov_shutdown", True)   # Dec 22, 2018 – Jan 25, 2019
_interval((2019, 1),  (2019, 2),  "gov_shutdown", True)   # Jan 2019 (continued above, longest ever)

# ── Notable immigration notes ───────────────────────────────────────────────

_NOTES: list[tuple[int, int, str]] = [
    (1996, 9,  "IIRAIRA signed (Illegal Immigration Reform and Immigrant Responsibility Act)"),
    (2001, 9,  "Post-9/11 USCIS reorganization begins; INS folded into DHS"),
    (2003, 3,  "DHS created; USCIS, CBP, ICE replace INS"),
    (2005, 5,  "REAL ID Act signed"),
    (2012, 6,  "DACA program announced"),
    (2017, 1,  "EO 13769 (travel ban 1.0) signed"),
    (2017, 3,  "EO 13780 (travel ban 2.0) signed"),
    (2020, 4,  "EO 10014 suspends most immigrant visa issuances at US consulates (COVID-19)"),
    (2021, 1,  "Biden revokes EO 13769/13780 travel bans"),
    (2021, 2,  "Biden revokes EO 10014; immigrant visa issuances resume"),
    (2022, 3,  "EB-5 Reform and Integrity Act of 2022 enacted (IRCA 2022)"),
    (2025, 1,  "Trump 2nd term executive orders restrict immigrant visa categories"),
    (2025, 3,  "Additional Trump 2nd term enforcement actions"),
]


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

def _in_interval(
    year: int, month: int, start: tuple[int, int], end: Optional[tuple[int, int]]
) -> bool:
    """Return True if (year, month) falls in [start, end)."""
    ym = (year, month)
    if ym < start:
        return False
    if end is not None and ym >= end:
        return False
    return True


def _build_notes_index() -> dict[tuple[int, int], str]:
    return {(y, m): note for y, m, note in _NOTES}


def build_political_context(
    start: tuple[int, int] = (1992, 1),
    end: Optional[tuple[int, int]] = None,
) -> list[dict]:
    """
    Generate monthly political context rows from *start* through *end* (inclusive).
    *end* defaults to the current calendar month.
    """
    if end is None:
        today = date.today()
        end = (today.year, today.month)

    notes_index = _build_notes_index()
    rows: list[dict] = []

    year, month = start
    while (year, month) <= end:
        # Default row
        row: dict = {
            "year": year,
            "month": month,
            "president": "",
            "wh_party": "",
            "senate_majority": "",
            "house_majority": "",
            "eo_restrictive": False,
            "gov_shutdown": False,
            "notes": notes_index.get((year, month), ""),
        }

        # Apply intervals (later entries override earlier ones)
        for iv_start, iv_end, field, value in _INTERVALS:
            if _in_interval(year, month, iv_start, iv_end):
                row[field] = value

        rows.append(row)

        # Advance one month
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1

    return rows


def save_csv(rows: list[dict], output_path: Path) -> None:
    """Write rows to CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "year", "month", "president", "wh_party",
        "senate_majority", "house_majority",
        "eo_restrictive", "gov_shutdown", "notes",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    logger.info("Saved %d monthly rows -> %s", len(rows), output_path)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    ap = argparse.ArgumentParser(
        description="Generate the political context CSV for GreenCard Compass."
    )
    ap.add_argument(
        "--output", default=str(OUTPUT_PATH),
        help=f"Output CSV path (default: {OUTPUT_PATH})",
    )
    ap.add_argument(
        "--through", default=None, metavar="YYYY-MM",
        help="Generate rows through this month (default: current month). Format: YYYY-MM",
    )
    ap.add_argument(
        "--print", action="store_true", dest="print_only",
        help="Print first and last 5 rows to stdout without saving.",
    )
    args = ap.parse_args()

    end: Optional[tuple[int, int]] = None
    if args.through:
        y, m = args.through.split("-")
        end = (int(y), int(m))

    rows = build_political_context(end=end)

    if args.print_only:
        import json
        print(f"\n{len(rows)} rows generated\n")
        print("First 5:")
        for r in rows[:5]:
            print(" ", json.dumps(r))
        print("Last 5:")
        for r in rows[-5:]:
            print(" ", json.dumps(r))
    else:
        save_csv(rows, Path(args.output))
        print(f"Generated {len(rows)} monthly rows -> {args.output}")

        # Quick sanity check: show rows around key transitions
        import io, csv as csv_mod
        check_months = [
            (1993, 1), (1995, 1), (2001, 6), (2017, 1), (2020, 4), (2021, 2), (2025, 1)
        ]
        idx = {(r["year"], r["month"]): r for r in rows}
        print("\nKey transition months:")
        print(f"  {'Year-Mo':<10} {'President':<10} {'WH':<4} {'Senate':<8} {'House':<7} {'EO_Restr':<10} {'Shutdown'}")
        print(f"  {'-'*70}")
        for ym in check_months:
            if ym in idx:
                r = idx[ym]
                print(
                    f"  {r['year']}-{r['month']:02d}     "
                    f"{r['president']:<10} {r['wh_party']:<4} "
                    f"{r['senate_majority']:<8} {r['house_majority']:<7} "
                    f"{str(r['eo_restrictive']):<10} {r['gov_shutdown']}"
                )
