"""
Simple forecasts of one series of cutoff dates.

Every method gets the past only: `past` has one value for each month up to the month in
which the forecast is made, in days, and nan where the bulletin had no date (Current or
Unavailable). The last value is a date. `month` is that last month, counted from year 0.
Each returns the cutoff 1, 2, ... `ahead` months later.
"""

import numpy as np

SINCE_1900 = 25567  # days from 1900 to 1970


def no_change(past, month, ahead):
    """The cutoff stays where it is."""
    return np.full(ahead, past[-1])


def average(past, month, ahead, years):
    """The cutoff keeps the average speed of the last years."""
    days = past[-12 * years - 1:]
    first = np.flatnonzero(~np.isnan(days))[0]
    months = len(days) - 1 - first
    speed = (days[-1] - days[first]) / months if months else 0.0
    return past[-1] + speed * np.arange(1, ahead + 1)


def seasonal(past, month, ahead, years=10, least=3):
    """Each month of the year moves as it did on average in the last years."""
    moves = np.diff(past[-12 * years - 1:])
    names = (month - np.arange(len(moves))[::-1]) % 12
    known = ~np.isnan(moves)
    usual = moves[known].mean() if known.any() else 0.0
    by_name = np.array([moves[known & (names == name)].mean()
                        if (known & (names == name)).sum() >= least else usual for name in range(12)])
    return past[-1] + np.cumsum(by_name[(month + np.arange(1, ahead + 1)) % 12])


def trend(past, month, ahead, years=3):
    """The slope of a straight line (OLS) through the last years, from the latest cutoff onward."""
    days = past[-12 * years:]
    known = np.flatnonzero(~np.isnan(days))
    slope = np.polyfit(known, days[known], 1)[0] if len(known) >= 4 else 0.0
    return past[-1] + slope * np.arange(1, ahead + 1)


def old_ols(past, month, ahead):
    """
    The first version's model, only to compare with. It does not start from the latest
    cutoff, and it counts the months that had a date instead of all months.
    """
    known = np.flatnonzero(~np.isnan(past))[-36:]
    if len(known) < 4:
        return no_change(past, month, ahead)
    fiscal = lambda months: (months + 3) % 12 + 1.0  # October is 1
    t = np.arange(len(known))
    x = np.column_stack([np.ones(len(t)), t, fiscal(month - (len(past) - 1 - known))])
    # It counted days from 1900. That matters where the months are too few for one answer
    weights = np.linalg.lstsq(x, past[known] + SINCE_1900, rcond=None)[0]
    later = np.arange(1, ahead + 1)
    return np.column_stack([np.ones(ahead), t[-1] + later, fiscal(month + later)]) @ weights - SINCE_1900


METHODS = {
    "No change": no_change,
    "Average speed, 3 years": lambda *a: average(*a, years=3),
    "Average speed, 10 years": lambda *a: average(*a, years=10),
    "Seasonal, 10 years": seasonal,
    "Trend line, 3 years": trend,
    "Trend line, 10 years": lambda *a: trend(*a, years=10),
    "First version (old OLS)": old_ols,
}
