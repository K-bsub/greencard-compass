"""The update accepts a normal new month, and refuses anything else."""

from types import SimpleNamespace

import pandas as pd
import pytest
import requests

from src.pipeline import load_bulletins as load
from src.pipeline.load_bulletins import BulletinError, build, check_update, convert


def source(months=("2026-11", "2026-12"), **cells):
    """The source's CSV for a tiny bulletin. cells: e.g. F1_IN="2020-01-01"."""
    lines = ["bulletin,chart,kind,category,country,status,date"]
    for month in months:
        for chart in ("final_action", "dates_for_filing"):
            for category in ("F1", "EB2", "EB5_UNRESERVED_I5_R5"):
                for country in ("ROW", "IN"):
                    value = cells.get(f"{category}_{country}", "2014-03-01")
                    status = {"C": "current", "U": "unavailable"}.get(value, "date")
                    date = value if status == "date" else ""
                    lines.append(f"{month},{chart},x,{category},{country},{status},{date}")
    return "\n".join(lines) + "\n"


EARLY = pd.DataFrame(columns=[*load.MONTH, *load.SERIES, *load.CELL]).astype(
    {"bulletin_year": int, "bulletin_month": int, "priority_date": "datetime64[ns]",
     "is_current": bool, "is_unavailable": bool})


def made(text):
    return build(text, EARLY)


def test_codes_and_values():
    df = convert(source(F1_IN="C", EB2_IN="U"))
    assert set(df["category"]) == {"F1", "EB2", "EB5U"} and set(df["chargeability"]) == {"ROW", "IND"}
    assert df.query("category == 'F1' and chargeability == 'IND'")["is_current"].all()
    assert df.query("category == 'EB2' and chargeability == 'IND'")["is_unavailable"].all()


def test_the_unreserved_correction_leaves_may_2022_alone():
    assert "EB5UR" in set(convert(source(["2022-05"]))["category"])
    assert "EB5UR" not in set(convert(source(["2022-06"]))["category"])


def test_movement():
    two = made(source(["2026-11"]) + source(["2026-12"], EB2_IN="2014-02-01").split("\n", 1)[1])
    moved = two.query("table_type == 'FAD' and category == 'EB2' and chargeability == 'IND'")["delta_days"]
    assert pd.isna(moved.iloc[0]) and moved.iloc[1] == -28


@pytest.mark.parametrize("old, new, error", [
    (",F1,", ",F9,", "Unknown category"),
    (",IN,", ",BR,", "Unknown country"),
    ("final_action", "final", "Unknown chart"),
    ("date,2014-03-01", "date,01MAR14", "Unreadable date"),
    ("date,2014-03-01", "date,", "Unreadable date"),
    ("date,2014-03-01", "date,2034-03-01", "Impossible cutoff"),
    ("2026-12,", "2027-01,", "Missing bulletins: 2026-12"),
    ("2026-12,final_action,x,EB2,IN,date,2014-03-01\n", "", "empty cells"),
])
def test_bad_data_is_refused(old, new, error):
    text = source()
    assert old in text
    with pytest.raises(BulletinError, match=error):
        made(text.replace(old, new))


def test_a_repeated_cell_is_refused():
    with pytest.raises(BulletinError, match="Two values"):
        made(source() + source(["2026-12"]).split("\n", 1)[1])


def test_a_new_month_is_accepted():
    assert check_update(made(source()), made(source(["2026-11", "2026-12", "2027-01"]))) == 1
    assert check_update(made(source()), made(source())) == 0


def test_a_changed_past_is_refused():
    with pytest.raises(BulletinError, match="4 cells of past bulletins"):
        check_update(made(source()), made(source(F1_IN="2014-04-01")))


def test_a_lost_month_is_refused():
    with pytest.raises(BulletinError, match="disappeared"):
        check_update(made(source()), made(source(["2026-11"])))


def test_a_new_month_with_other_rows_is_refused():
    new = source(["2026-11", "2026-12", "2027-01"])
    kept = "\n".join(line for line in new.split("\n") if not line.startswith("2027-01,final_action,x,EB2"))
    with pytest.raises(BulletinError, match="other rows or columns"):
        check_update(made(source()), made(kept))


def test_nothing_is_written_when_the_data_is_refused(tmp_path, monkeypatch):
    output = tmp_path / "data.csv"
    made(source()).to_csv(output, index=False)
    before = output.read_bytes()
    monkeypatch.setattr(load, "OUTPUT", output)
    monkeypatch.setattr(load, "SOURCE_NOTE", tmp_path / "note.json")
    monkeypatch.setattr(load, "read", lambda path, _read=load.read: EARLY if path == load.EARLY else _read(path))
    monkeypatch.setattr(load, "fetch", lambda: ("abc", source(F1_IN="2014-04-01")))
    with pytest.raises(BulletinError):
        load.update()
    assert output.read_bytes() == before and not (tmp_path / "note.json").exists()
    monkeypatch.setattr(load, "fetch", lambda: ("abc", source(["2026-11", "2026-12", "2027-01"])))
    assert load.update() == "1 new bulletin(s). The latest is 2027-01."
    assert len(load.read(output)) == 36


def test_a_failed_download_is_tried_again(monkeypatch):
    waits, answers = [], [requests.ConnectionError("down"), requests.ConnectionError("down"), "the data"]

    def get(url, **_):
        assert "/abc123/" in url
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        response = requests.Response()
        response.status_code, response._content = 200, answer.encode()
        return response

    monkeypatch.setattr(load.subprocess, "run", lambda *_, **__: SimpleNamespace(stdout="abc123\tHEAD\n"))
    monkeypatch.setattr(load.requests, "get", get)
    monkeypatch.setattr(load.time, "sleep", waits.append)
    assert load.fetch() == ("abc123", "the data") and len(waits) == 2
    answers[:] = [requests.ConnectionError("down")] * 4
    with pytest.raises(BulletinError, match="could not be reached"):
        load.fetch()
