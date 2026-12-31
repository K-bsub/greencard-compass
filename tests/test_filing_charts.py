"""Which table USCIS accepts: only what its page says, and never a guess."""

from datetime import date

import pytest
import requests

from src.pipeline import filing_charts
from src.pipeline.filing_charts import add, parse, read_charts, update
from src.pipeline.load_bulletins import OUTPUT, month_name, month_number, read
from src.pipeline.report_update import unknown_chart
from tests.conftest import ROOT


def sentence(kind="family-sponsored", table="Dates for Filing", month="January 2027"):
    # As USCIS writes it, with a link and a no-break space
    return (f"<p>For all {kind} preference categories, you must use the&nbsp;<strong>{table}</strong> chart in the "
            f"<a href='#'>Department of State Visa Bulletin for {month}</a>.</p>")


def test_both_months_and_both_kinds():
    page = sentence() + sentence("employment-based", "Final Action Dates") + sentence(month="December 2026")
    assert parse(page) == {"2026-12": {"family": "DFF"}, "2027-01": {"family": "DFF", "employment": "FAD"}}


@pytest.mark.parametrize("page", [
    "", "<p>USCIS January 2027 Adjustment of Status Filing Charts</p>",
    sentence().replace("must use", "may not use"),
    sentence(table="Dates for Filing or Final Action Dates"),
    sentence() + sentence(table="Final Action Dates"),
])
def test_anything_else_is_not_guessed(page):
    assert parse(page) == {}


def test_earlier_months_stay_and_a_correction_counts():
    old = {"2026-12": {"family": "DFF"}, "2027-01": {"family": "DFF", "employment": "DFF"}}
    assert add(old, {"2027-01": {"family": "FAD"}}) == {
        "2026-12": {"family": "DFF"}, "2027-01": {"family": "FAD", "employment": "DFF"}}


def test_a_page_that_does_not_load_changes_nothing(monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise requests.ConnectionError
    monkeypatch.setattr(filing_charts.requests, "get", fail)
    path = tmp_path / "charts.json"
    path.write_text('{"2027-01": {"family": "DFF"}}')
    assert "could not be read" in update(path)
    assert read_charts(path) == {"2027-01": {"family": "DFF"}}


@pytest.mark.parametrize("today, known, asked", [
    (0, {}, True), (0, {"family": "DFF"}, True), (0, {"family": "DFF", "employment": "DFF"}, False), (-1, {}, False)])
def test_the_owner_is_asked_once_the_month_has_begun(today, known, asked):
    data = read(ROOT / OUTPUT)
    latest = month_number(data).max()
    day = date((latest + today) // 12, (latest + today) % 12 + 1, 1)
    assert bool(unknown_chart(data, {month_name(latest): known}, day, "owner/project")) is asked


def test_the_saved_file():
    charts = read_charts(ROOT / filing_charts.CHARTS)
    assert charts["2027-01"] == {"employment": "DFF", "family": "DFF"}
    assert all(set(c) <= {"family", "employment"} and set(c.values()) <= {"FAD", "DFF"} for c in charts.values())
