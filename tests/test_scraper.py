"""Finding and reading the tables of a bulletin page. No network is used."""

import pytest
from bs4 import BeautifulSoup

from src.pipeline.scrape_bulletin import _classify_table, _map_row_label, _parse_html_table

HEADER = ("<tr><td>Employment-based</td><td>All Chargeability Areas Except Those Listed</td>"
          "<td>CHINA-mainland born</td><td>INDIA</td><td>MEXICO</td><td>PHILIPPINES</td></tr>")
# The page has one h2 at the top. Each table's own title is in the paragraph before it.
PAGE = f"""
<h2>Visa Bulletin For April 2026</h2>
<p><b>A. FINAL ACTION DATES FOR EMPLOYMENT-BASED PREFERENCE CASES</b></p>
<table>{HEADER}
<tr><td>1st</td><td>C</td><td>01APR23</td><td>01APR23</td><td>C</td><td>C</td></tr>
<tr><td>2nd</td><td>C</td><td>01SEP21</td><td>15JUL14</td><td>C</td><td>C</td></tr>
<tr><td>Other Workers</td><td>01NOV21</td><td>01FEB19</td><td>15NOV13</td><td>01NOV21</td><td>U</td></tr>
</table>
<p><b>B. DATES FOR FILING OF EMPLOYMENT-BASED VISA APPLICATIONS</b></p>
<table>{HEADER}
<tr><td>2nd</td><td>C</td><td>01JAN22</td><td>15JAN15</td><td>C</td><td>C</td></tr>
</table>
"""


@pytest.fixture
def tables():
    return BeautifulSoup(PAGE, "lxml").find_all("table")


def test_reads_every_cell(tables):
    rows = _parse_html_table(tables[0], "FAD", 2026, 4, is_eb=True)
    cells = {(r["category"], r["chargeability"]): r for r in rows}
    assert len(rows) == len(cells) == 15
    assert str(cells["EB2", "IND"]["priority_date"]) == "2014-07-15"
    assert cells["EB1", "ROW"]["is_current"] and cells["EB1", "ROW"]["priority_date"] is None
    assert cells["EB3O", "PHL"]["is_unavailable"]


def test_first_table_is_final_action(tables):
    assert _classify_table(tables[0], 2026) == ("FAD", True)


@pytest.mark.xfail(reason="Plan problem 7, week 2: Dates for Filing is read as Final Action")
def test_second_table_is_dates_for_filing(tables):
    assert _classify_table(tables[1], 2026) == ("DFF", True)


@pytest.mark.parametrize("label, employment, code", [
    ("1st", True, "EB1"), ("3rd", True, "EB3S"), ("Other Workers", True, "EB3O"),
    ("5th Set Aside: Rural (20%)", True, "EB5R"), ("F2A", False, "F2A"), ("F4", False, "F4"),
    ("Something new", True, None),
])
def test_row_labels(label, employment, code):
    assert _map_row_label(label, employment) == code


@pytest.mark.xfail(reason="Plan problem 9, week 2: religious workers are dropped")
def test_religious_workers_have_a_category():
    assert _map_row_label("Certain Religious Workers", True) is not None
