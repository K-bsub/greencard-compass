"""
Rule-based annual cap constraint calculator.

Uses statutory rules to compute the maximum possible priority date advancement
given the remaining visa numbers for a fiscal year.

Statutory basis:
  - Immigration Act of 1990, as amended
  - Annual worldwide EB limit: ~140,000 (adjusted by unused family-based numbers)
  - Per-country cap: 7% of combined EB + family-based annual limits
  - Per-category allocation: EB1/EB2/EB3 = ~28.6% each; EB4/EB5 = ~7.1% each
  - Spillover: unused higher-preference numbers flow to lower preferences
"""

# Annual numerical limits (FY2024 approximate; update annually)
ANNUAL_EB_LIMIT = 140_000
ANNUAL_FB_LIMIT = 226_000  # Family-based
COMBINED_ANNUAL_LIMIT = ANNUAL_EB_LIMIT + ANNUAL_FB_LIMIT

# Per-country cap: 7% of combined limit
PER_COUNTRY_CAP_PCT = 0.07
PER_COUNTRY_CAP = int(COMBINED_ANNUAL_LIMIT * PER_COUNTRY_CAP_PCT)  # ~25,620

# Per-category allocation (as fraction of EB annual limit)
CATEGORY_ALLOC = {
    "EB1": 0.2857,
    "EB2": 0.2857,
    "EB3": 0.2857,
    "EB4": 0.0714,
    "EB5": 0.0714,
}

# Family-based category allocation (as fraction of FB annual limit)
FAMILY_ALLOC = {
    "F1": 0.23,
    "F2A": 0.27,
    "F2B": 0.20,
    "F3": 0.20,
    "F4": 0.10,
}


def estimate_remaining_numbers(
    category: str,
    chargeability: str,
    fiscal_month: int,
    visas_used_ytd=None,
):
    """
    Estimate remaining visa numbers for a given category and country in the
    current fiscal year.

    Args:
        category: Category code (e.g., 'EB2', 'F1')
        chargeability: Country code (e.g., 'IND', 'ROW')
        fiscal_month: Current fiscal month (1=October, 12=September)
        visas_used_ytd: Actual visas used year-to-date (from DOS issuance data).
                        If None, uses a pro-rata estimate.

    Returns:
        Estimated remaining visa numbers, or None if insufficient data.
    """
    is_eb = category.startswith("EB")
    annual_limit = ANNUAL_EB_LIMIT if is_eb else ANNUAL_FB_LIMIT

    alloc = CATEGORY_ALLOC if is_eb else FAMILY_ALLOC
    category_family = category[:3] if is_eb else category  # e.g., 'EB2', 'F1'
    category_annual = int(annual_limit * alloc.get(category_family, 0))

    # Per-country cap applies to oversubscribed countries
    oversubscribed = chargeability in ("IND", "CHN", "MEX", "PHL")
    if oversubscribed:
        category_annual = min(category_annual, PER_COUNTRY_CAP)

    if visas_used_ytd is not None:
        remaining = category_annual - visas_used_ytd
    else:
        # Pro-rata estimate: assume uniform consumption across 12 months
        months_elapsed = fiscal_month - 1
        estimated_used = int(category_annual * (months_elapsed / 12))
        remaining = category_annual - estimated_used

    return max(0, remaining)


def max_advancement_days(remaining_numbers: int, pending_count=None):
    """
    Estimate the maximum number of days a priority date could advance given
    the remaining visa supply and pending applicant count.

    This is a simplified estimate; actual advancement depends on DOS modeling
    of demand that is not publicly disclosed.

    Args:
        remaining_numbers: Estimated remaining visa numbers this fiscal year
        pending_count: Number of pending I-485 applications ahead of current cutoff.
                       If None, cannot compute constraint.

    Returns:
        Maximum advancement in days, or None if cannot compute.
    """
    if pending_count is None or pending_count == 0:
        return None

    # Rough heuristic: each visa number "serves" one applicant;
    # advancement stops when remaining numbers = 0
    # This is a very simplified model; actual DOS algorithm is proprietary
    if remaining_numbers >= pending_count:
        # Enough numbers to clear entire backlog -- date becomes current
        return 365 * 100  # Effectively unlimited; treat as "C"

    # Fraction of pending queue that can be served
    fraction_served = remaining_numbers / pending_count

    # Convert to approximate days of advancement (highly uncertain)
    # Assumes pending applications are uniformly distributed over priority date range
    # This should be calibrated against historical data
    return None  # Placeholder; implement after data pipeline is built
