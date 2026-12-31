"""Reading a saved bulletin page. The page is a short copy of a real one's structure."""

from datetime import date

import pytest

from src.pipeline.codes import category_of, country_of
from src.pipeline.parse_bulletin_page import parse_page

HEADER = ("<tr><td>{}</td><td>All Chargeability&nbsp; Areas Except Those Listed</td>"
          "<td>CHINA-mainland born</td><td>INDIA</td><td>MEXICO</td><td>PHILIPPINES</td></tr>")
FAMILY, EMPLOYMENT = HEADER.format("Family-Sponsored"), HEADER.format("Employment-based")
PAGE = f"""
<h2>Visa Bulletin For January 2027</h2>
<p>This bulletin has "Final Action Dates" and "Dates for Filing Applications" charts.</p>
<p><b>A. FINAL ACTION DATES FOR FAMILY-SPONSORED PREFERENCE CASES</b></p>
<table>{FAMILY}<tr><td>F1</td><td>22JAN21</td><td>22JAN21</td><td>22JAN21</td><td>22SEP08</td><td>01NOV13</td></tr></table>
<p><b>B. DATES FOR FILING FAMILY-SPONSORED VISA APPLICATIONS</b></p>
<p>This chart may be used in lieu of the Final Action Dates chart in paragraph 4.A.</p>
<table>{FAMILY}<tr><td>F1</td><td>01JAN22</td><td>01JAN22</td><td>01JAN22</td><td>01JAN10</td><td>22APR15</td></tr></table>
<p><b>A. FINAL ACTION DATES FOR EMPLOYMENT-BASED PREFERENCE CASES</b></p>
<table>{EMPLOYMENT}<tr><td>1st</td><td>C</td><td>01OCT23</td><td>01JUN23</td><td>C</td><td>C</td></tr>
<tr><td>Certain Religious Workers</td><td>U</td><td>U</td><td>U</td><td>U</td><td>U</td></tr></table>
<p><b>B. DATES FOR FILING OF EMPLOYMENT-BASED VISA APPLICATIONS</b></p>
<table>{EMPLOYMENT}<tr><td>2nd</td><td>C</td><td>01JAN23</td><td>15JAN15</td><td>C</td><td>C</td></tr></table>
"""


def test_every_cell_goes_to_its_table_row_and_country():
    cells = {(r["table_type"], r["category"], r["chargeability"]): r for r in parse_page(PAGE, 2027, 1)}
    assert len(cells) == 25
    assert cells["FAD", "F1", "MEX"]["priority_date"] == date(2008, 9, 22)
    assert cells["DFF", "F1", "MEX"]["priority_date"] == date(2010, 1, 1)
    assert cells["DFF", "EB2", "IND"]["priority_date"] == date(2015, 1, 15)
    assert cells["FAD", "EB1", "ROW"]["is_current"]
    assert cells["FAD", "EB4R", "PHL"]["is_unavailable"]


@pytest.mark.parametrize("old, new, error", [
    ("<td>1st</td>", "<td>6th</td>", "Unknown row"),
    ("INDIA</td><td>MEXICO", "INDIA</td><td>BRAZIL", "Unknown column"),
    ("01OCT23", "see note", "Not a bulletin date"),
    ("<td>01OCT23</td>", "", "4 cells for 5 countries"),
    ("B. DATES FOR FILING OF EMPLOYMENT", "B. EMPLOYMENT", "no title"),
])
def test_an_unexpected_page_is_refused(old, new, error):
    assert old in PAGE
    with pytest.raises(ValueError, match=error):
        parse_page(PAGE.replace(old, new), 2027, 1)


def test_a_page_without_all_tables_is_refused():
    with pytest.raises(ValueError, match="four tables"):
        parse_page(PAGE[:PAGE.index("<p><b>B. DATES FOR FILING OF EMPLOYMENT")], 2027, 1)


@pytest.mark.parametrize("label, code", [
    ("3rd", "EB3S"), ("Other Workers", "EB3O"), ("Certain Religious Workers", "EB4R"),
    ("5th Unreserved (including C5, T5, I5, R5, NU, RU)", "EB5U"),
    ("5th Set Aside: (Rural: NR, RR - 20%)", "EB5R"),
    ("5th Set Aside: High Unemployment (10%, including NH, RH)", "EB5HU"),
    ("5th Non-Regional Center (C5 and T5)", "EB5NR"), ("5th Regional Center (I5 and R5)", "EB5RC"),
    ("F2A", "F2A"),
])
def test_row_labels(label, code):
    assert category_of(label) == code


def test_country_headers():
    assert country_of("CHINA - mainland born") == "CHN"
    assert country_of("EL SALVADOR GUATEMALA HONDURAS") == "NCA"
