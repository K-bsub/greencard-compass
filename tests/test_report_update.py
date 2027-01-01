"""The issues that the daily update opens and closes."""

from datetime import date

import pandas as pd
import pytest
import requests

from src.pipeline import load_bulletins, report_update
from src.pipeline.load_bulletins import month_number
from src.pipeline.report_update import (
    FAILED, Issues, cells_to_compare, failed_update, late_bulletin, new_bulletin, report,
)

CHECK, LATE = "Check the January 2027 bulletin", "The February 2027 bulletin is late"


@pytest.fixture
def january():
    df = load_bulletins.read(load_bulletins.OUTPUT)
    return df[month_number(df) <= 2027 * 12]


class GitHub:
    """Stands in for GitHub's issues."""

    def __init__(self, monkeypatch, *existing):
        self.issues = [{"number": n, "title": t, "state": s} for n, (t, s) in enumerate(existing)]
        monkeypatch.setattr(requests, "request", self.request)

    def request(self, method, url, headers, timeout, params=None, json=None):
        assert url.startswith("https://api.github.com/repos/owner/repo/issues")
        result = {}
        if method == "GET":
            assert params["creator"] == "github-actions[bot]"
            result = [dict(i) for i in self.issues]
        elif method == "POST":
            assert json["assignees"] == ["owner"]
            self.issues.append({"number": len(self.issues), "title": json["title"], "state": "open"})
        else:
            self.issues[int(url.rsplit("/", 1)[1])].update(json)
        response = requests.Response()
        response.status_code = 200
        response.json = lambda: result
        return response

    def run(self, succeeded=True, today=date(2027, 1, 10)):
        report(Issues("owner/repo", "test"), succeeded, "BulletinError: no", "https://run", today)
        return [(i["title"], i["state"]) for i in self.issues]


@pytest.fixture(autouse=True)
def saved_data(monkeypatch, january):
    monkeypatch.setattr(report_update, "read", lambda path: january)


def test_a_new_bulletin_is_reported_once(monkeypatch):
    github = GitHub(monkeypatch)
    assert github.run() == github.run() == [(CHECK, "open")]


def test_a_finished_check_is_not_opened_again(monkeypatch):
    assert GitHub(monkeypatch, (CHECK, "closed")).run() == [(CHECK, "closed")]


def test_a_failure_opens_one_issue_which_a_success_closes(monkeypatch):
    github = GitHub(monkeypatch, (CHECK, "closed"))
    github.run(succeeded=False)
    assert github.run(succeeded=False) == [(CHECK, "closed"), (FAILED, "open")]
    assert github.run() == [(CHECK, "closed"), (FAILED, "closed")]
    assert github.run(succeeded=False)[2:] == [(FAILED, "open")]


def test_a_late_bulletin_is_reported_once_and_closed_when_it_appears(monkeypatch, january):
    github = GitHub(monkeypatch, (CHECK, "closed"))
    github.run(today=date(2027, 1, 26))
    assert github.run(today=date(2027, 1, 27))[1:] == [(LATE, "open")]
    february = january[month_number(january) == 2027 * 12].assign(bulletin_month=2)
    monkeypatch.setattr(report_update, "read", lambda path: pd.concat([january, february]))
    assert (LATE, "closed") in github.run(today=date(2027, 1, 28))


@pytest.mark.parametrize("today, late", [
    (date(2026, 12, 31), False), (date(2027, 1, 25), False), (date(2027, 1, 26), True), (date(2027, 2, 1), True),
])
def test_when_a_bulletin_is_late(january, today, late):
    assert bool(late_bulletin(january, today, "owner/repo")) == late


def test_five_values_cover_all_four_tables(january):
    cells = cells_to_compare(january)
    assert len(cells) == 5
    assert len(set(zip(cells["table_type"], cells["kind"]))) == 4


def test_a_change_from_current_is_the_first_choice(january):
    changed = january.copy()
    cell = ((month_number(changed) == 2027 * 12) & (changed["table_type"] == "FAD")
            & (changed["category"] == "EB1") & (changed["chargeability"] == "ROW"))
    assert changed.loc[cell, "is_current"].all()
    changed.loc[cell, ["is_current", "is_unavailable"]] = [False, True]
    assert "| 1st | All other countries | **U** | C |" in new_bulletin(changed)[1]


def test_the_values_are_written_as_the_bulletin_prints_them(january):
    title, body = new_bulletin(january)
    assert title == CHECK
    assert "| Final Action Dates, family | F2A | Mexico | **22JUN26** | 22MAY26 |" in body


def test_a_message_from_the_source_stays_in_its_code_block():
    body = failed_update("Traceback\nUnknown row: ```\u0060 @someone\n\n", "https://run")[1]
    assert body.count("```") == 2 and "Unknown row" in body and "Traceback" not in body


def test_the_issue_says_how_good_the_forecasts_were(january):
    assert "[scorecard](" in new_bulletin(january, "Off by 5 days.")[1]
    assert "scorecard" not in new_bulletin(january)[1]  # nothing to compare yet
