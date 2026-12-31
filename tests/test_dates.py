"""Reading the bulletin's cells, and the fiscal calendar."""

from datetime import date

import pytest

from src.utils.date_utils import (
    calendar_to_fiscal, date_to_int, int_to_date, parse_bulletin_date,
)


@pytest.mark.parametrize("cell, expected", [
    ("01JAN18", date(2018, 1, 1)),
    ("15JUL14", date(2014, 7, 15)),
    ("08DEC2008", date(2008, 12, 8)),
    ("22-NOV-99", date(1999, 11, 22)),
    (" 01mar05 ", date(2005, 3, 1)),
])
def test_dates(cell, expected):
    assert parse_bulletin_date(cell) == (expected, False, False)


@pytest.mark.parametrize("cell", ["C", "c", " Current "])
def test_current(cell):
    assert parse_bulletin_date(cell)[1:] == (True, False)


@pytest.mark.parametrize("cell", ["U", "u", "Unavailable"])
def test_unavailable(cell):
    assert parse_bulletin_date(cell) == (None, False, True)


@pytest.mark.xfail(reason="Plan problem 8, week 2: unreadable cells become Unavailable, or a wrong date")
@pytest.mark.parametrize("cell", ["", "see note", "32JAN18", "01JAN"])
def test_unreadable_cells_are_rejected(cell):
    with pytest.raises(ValueError):
        parse_bulletin_date(cell)


@pytest.mark.parametrize("year, month, expected", [
    (2025, 10, (2026, 1)), (2025, 12, (2026, 3)), (2026, 1, (2026, 4)), (2026, 9, (2026, 12)),
])
def test_fiscal_year_starts_in_october(year, month, expected):
    assert calendar_to_fiscal(year, month) == expected


def test_day_numbers_round_trip():
    assert int_to_date(date_to_int(date(2014, 7, 15))) == date(2014, 7, 15)
