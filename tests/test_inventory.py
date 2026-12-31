"""Reading the USCIS reports, with small reports made here."""

import io

import openpyxl
import pandas as pd
import pytest

from src.pipeline import inventory
from src.pipeline.inventory import MONTHS, as_of, parse, published, read_lines


def excel(country_name="Rest of the World", first_year=2017, category="Employment-Based 2nd Preference Category (EB2)"):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for sheet in ("Rest of the World", "China", "India (EB2 EB3)", "Mexico", "Philippines"):
        page = book.create_sheet(sheet)
        page.append(["Form I-485"])
        page.append(["As of October 5, 2026"])
        page.append(["Country Of Chargeability", "Preference Category", "Visa Status", "Priority Date Month",
                     "Priority Date Year - Prior Years", *(f"Priority Date Year - {first_year + i}" for i in range(10))])
        name = country_name if sheet == "Rest of the World" else sheet
        page.append([name, category, "Available", "March", 40, "D", "-", 3, *[0] * 7])
        page.append([name, category, "Awaiting Availability", "March", 0, "D", 0, 4, *[0] * 7])
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()


def test_excel_report():
    table = parse("report.xlsx", excel())
    rest = table[table["chargeability"] == "ROW"].set_index("priority")
    assert set(table["as_of"]) == {pd.Timestamp("2026-10-05")}
    assert rest["pending"].to_dict() == {"2017-03": 0, "2019-03": 7, "<2017-03": 40}
    assert rest["hidden"].to_dict() == {"2017-03": 2, "2019-03": 0, "<2017-03": 0}


def test_a_row_without_a_country_uses_the_name_of_its_sheet():
    assert len(parse("report.xlsx", excel(country_name=None))) == len(parse("report.xlsx", excel()))


def test_an_unknown_label_is_an_error():
    with pytest.raises(ValueError, match="Unknown label"):
        parse("report.xlsx", excel(category="Employment-Based 9th Preference"))


NAMES = {"ALL": "All Employment-Based I-485 Inventory", "CHN": "Employment-Based I-485 Inventory for Individuals Born in China",
         "IND": "Employment-Based I-485 Inventory for Individuals Born in India",
         "ROW": "Employment-Based I-485 Inventory for Individuals Born in All Other Chargeability Except China, India or Mexico",
         "MEX": "Employment-Based I-485 Inventory for Individuals Born in Mexico",
         "PHL": "Employment-Based I-485 Inventory for Individuals Born in Philappines"}


def lines(everyone=10, years=("1997", "1998", "1999")):
    for country, name in NAMES.items():
        yield [name + " as of April 2016"]
        for category in ("1st Preference", "2nd Preference", "3rd Preference", "4th Preference", "5th Preference", "OTHER (EW)"):
            yield [category]
            yield ["", *years, "Total"]
            for month in MONTHS:
                yield [month, "", str(everyone if country == "ALL" else 2), "0", "99"]
            yield ["Grand Total", "", "", "", ""]
        yield ["Grand Total", "1"]


def as_csv(rows):
    return "\n".join(",".join(f'"{cell}"' for cell in row) for row in rows).encode()


def test_old_report():
    table = parse("report.csv", as_csv(lines()))
    assert len(table) == 5 * 6 * 12 and set(table["pending"]) == {2}
    assert set(table["priority"].str[:4]) == {"1998"}
    assert set(table["category"]) == {"EB1", "EB2", "EB3S", "EB4", "EB5", "EB3O"}


def test_the_countries_must_add_up():
    with pytest.raises(ValueError, match="differ from the total by"):
        parse("report.csv", as_csv(lines(everyone=11)))


def test_a_wrong_year_in_a_header_is_corrected():
    assert set(parse("report.csv", as_csv(lines(years=("1996", "1998", "1998"))))["priority"].str[:4]) == {"1998"}


@pytest.mark.parametrize("spoil", [
    lambda rows: [row for i, row in enumerate(rows) if i != 5],  # a month is missing
    lambda rows: [row[:3] if i == 5 else row for i, row in enumerate(rows)],  # a row is too short
    lambda rows: [row for i, row in enumerate(rows) if i != 15],  # a table has no end
    lambda rows: rows[:-20],  # the last tables are missing
])
def test_a_damaged_report_is_an_error(spoil):
    with pytest.raises(ValueError):
        read_lines(spoil(list(lines())))


@pytest.mark.parametrize("text, day", [
    ("Pending as of May 3rd 2012", "2012-05-03"), ("as of 1/12/ 2015", "2015-01-12"),
    ("as of October, 2016", "2016-10-31"), ("As of February 22, 2024", "2024-02-22")])
def test_dates(text, day):
    assert as_of(text) == pd.Timestamp(day)


def test_old_reports_get_a_late_date():
    moved = "Mon, 22 Jun 2020 10:00:00 GMT"
    assert published(moved, pd.Timestamp("2016-04-30")) == pd.Timestamp("2016-09-27")
    assert published("Mon, 26 Oct 2026 19:45:00 GMT", pd.Timestamp("2026-10-05")) == pd.Timestamp("2026-10-26")


def test_no_report_took_longer_than_the_delay_we_assume():
    reports = pd.read_csv(inventory.REPORTS, parse_dates=["as_of", "published"])
    dated = reports[reports["as_of"].dt.year >= 2024]
    assert (dated["published"] - dated["as_of"]).dt.days.max() < inventory.LONGEST_DELAY
