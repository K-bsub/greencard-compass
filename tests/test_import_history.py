"""Reading an original bulletin with the old layout. The PDFs are not in the repository."""

import pytest

from src.pipeline.import_history import read_old_page

PAGE = """<title>Visa Bulletin for March 2013</title>
<table><tr><td>Family- Sponsored</td><td>All Chargeability Areas Except Those Listed</td><td>CHINA- mainland born</td>
<td>DOMINICAN REPUBLIC</td><td>INDIA</td><td>MEXICO</td><td>PHILIPPINES</td></tr>{family}</table>
<table><tr><td></td><td>All Chargeability Areas Except Those Listed</td><td>CHINA</td><td>INDIA</td><td>MEXICO</td>
<td>PHILIPPINES</td></tr><tr><td>Employment- Based</td><td></td><td></td><td></td><td></td><td></td></tr>{employment}</table>"""


def rows(labels, *values):
    return "".join("<tr>" + "".join(f"<td>{v}</td>" for v in (label, *values)) + "</tr>" for label in labels)


def read(tmp_path, extra="5th Targeted EmploymentAreas/ Regional Centers and Pilot Programs"):
    path = tmp_path / "page.html"
    path.write_text(PAGE.format(
        family=rows(["1st", "2A*", "2B", "3rd", "F4"], "A", "B", "DOMINICAN", "C", "D", "E"),
        employment=rows(["1st", "2nd", "3rd", "Other Workers", extra], "a", "b", "c", "d", "e"),
    ), encoding="utf-8")
    return read_old_page(path)


def test_each_value_goes_to_its_row_and_country(tmp_path):
    cells, march = read(tmp_path), 2013 * 12 + 2
    assert len(cells) == 55 and "DOMINICAN" not in cells.values()
    assert cells[march, "F2A", "IND"] == "C" and cells[march, "F4", "PHL"] == "E"
    assert cells[march, "EB1", "IND"] == "c"
    assert cells[march, "EB5NR", "MEX"] == cells[march, "EB5RC", "MEX"] == "d"


def test_an_unknown_row_is_refused(tmp_path):
    with pytest.raises(ValueError, match="unknown row '6th'"):
        read(tmp_path, extra="6th")
