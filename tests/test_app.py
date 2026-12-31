"""The Streamlit pages open. Delete this file with the app in week 8."""

import pytest
from streamlit.testing.v1 import AppTest

from tests.conftest import ROOT

PREDICTOR = "app/pages/2_Priority_Date_Predictor.py"


def open_page(path):
    return AppTest.from_file(str(ROOT / path), default_timeout=60).run()


@pytest.mark.parametrize("path", [
    "app/streamlit_app.py", "app/pages/1_Historical_Trends.py", PREDICTOR,
])
def test_page_opens(path):
    assert not open_page(path).exception


@pytest.mark.xfail(reason="Plan problem 6, week 12: the Predictor crashes when a category is Current")
def test_predictor_handles_a_current_category():
    page = open_page(PREDICTOR)
    page.selectbox[1].set_value("EB1")
    page.selectbox[2].set_value("ROW").run()
    assert not page.exception
