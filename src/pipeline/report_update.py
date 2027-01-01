"""
Tell the owner about the daily update, through issues on GitHub.

    python -m src.pipeline.report_update success|failure [log file]

- A new bulletin: compare five values with the official page.
- A failed update: what went wrong. The issue closes itself when an update succeeds.
- No new bulletin by the 25th: it is late. The issue closes itself when it appears.
- The month has begun, and we don't know which table USCIS accepts. The issue closes itself too.

Each issue is opened once. Every run looks for the ones that should exist, so an issue
that could not be opened today is opened tomorrow.
"""

import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from src.models import scorecard
from src.pipeline.codes import COUNTRIES, EMPLOYMENT, TABLES
from src.pipeline.filing_charts import CHARTS, KINDS, PAGE, read_charts
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read

OFFICIAL = "https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html"
SCORECARD = "https://github.com/K-bsub/greencard-compass/blob/main/docs/scorecard.md"
BOT = "github-actions[bot]"
FAILED = "The daily bulletin update failed"
LATE_AFTER = 25  # day of the month before

# The bulletin's own row labels, where they differ from ours
_ROWS = {"EB1": "1st", "EB2": "2nd", "EB3S": "3rd", "EB3O": "Other Workers", "EB4": "4th",
         "EB4R": "Certain Religious Workers", "EB5U": "5th Unreserved", "EB5R": "5th Set Aside: Rural",
         "EB5HU": "5th Set Aside: High Unemployment", "EB5I": "5th Set Aside: Infrastructure"}


def bulletin_name(number: int) -> str:
    return date(number // 12, number % 12 + 1, 1).strftime("%B %Y")


def _shown(row, suffix="") -> str:
    """A value as the bulletin prints it."""
    if row[f"is_current{suffix}"]:
        return "C"
    if row[f"is_unavailable{suffix}"]:
        return "U"
    return row[f"priority_date{suffix}"].strftime("%d%b%y").upper()


# --- The issues ----------------------------------------------------------------------

def cells_to_compare(df: pd.DataFrame) -> pd.DataFrame:
    """
    Five values of the latest bulletin: the largest change in each of the four tables, and
    the largest of the rest. A wrong value usually looks like a large change.
    """
    number = month_number(df)
    now, before = df[number == number.max()], df[number == number.max() - 1]
    cells = now.merge(before[SERIES + ["priority_date", "is_current", "is_unavailable"]],
                      on=SERIES, suffixes=("", "_before"))
    cells["value"] = cells.apply(_shown, axis=1)
    cells["last_month"] = cells.apply(_shown, axis=1, suffix="_before")
    days = (cells["priority_date"] - cells["priority_date_before"]).dt.days.abs()
    # To or from Current or Unavailable is the largest change of all
    cells["size"] = days.where(cells["value"] == cells["last_month"], days.fillna(float("inf"))).fillna(0)
    cells["kind"] = cells["category"].isin(EMPLOYMENT)

    cells = cells.sort_values(["size", *SERIES], ascending=[False, True, True, True])
    first = cells.drop_duplicates(["table_type", "kind"])
    # Countries often share one date, so the fifth comes from another row of the bulletin
    seen = set(zip(first["table_type"], first["category"]))
    rest = cells[[key not in seen for key in zip(cells["table_type"], cells["category"])]]
    return pd.concat([first, rest.head(1)]).sort_values(["kind", "table_type"], ascending=[True, False])


def new_bulletin(df: pd.DataFrame, score: str = "") -> tuple[str, str]:
    """score: how good last month's forecasts were, in one sentence."""
    name = bulletin_name(month_number(df).max())
    lines = [f"| {TABLES[c.table_type]}, {'employment' if c.kind else 'family'} "
             f"| {_ROWS.get(c.category, c.category)} | {COUNTRIES[c.chargeability]} "
             f"| **{c.value}** | {c.last_month} |" for c in cells_to_compare(df).itertuples()]
    return f"Check the {name} bulletin", "\n".join([
        f"The {name} bulletin is in the data. Please compare these five values with the "
        f"[official bulletin]({OFFICIAL}). They are among the largest changes this month.",
        "",
        "| Table | Row | Country | Should be | Last month |",
        "|---|---|---|---|---|",
        *lines,
        "",
        "- **All five match:** close this issue.",
        "- **One is different:** leave the issue open, and add a comment with the official value.",
        *(["", f"{score} See the [scorecard]({SCORECARD})."] if score else []),
    ])


def failed_update(log: str, run_url: str) -> tuple[str, str]:
    reason = next((line for line in reversed(log.splitlines()) if line.strip()), "No message was saved.")
    # In a code block, so that nothing in the message can become a link or a mention
    reason = reason.replace("`", "'")[:1000]
    return FAILED, "\n".join([
        "Nothing was saved. The data still ends with the last bulletin that passed the checks.",
        "",
        "```text",
        reason,
        "```",
        "",
        f"[See the full run]({run_url}). The update tries again every day, and this issue closes "
        "itself when it works.",
        "",
        "If the message says that past bulletins changed, or that a month has other rows or columns, "
        "compare them with the official bulletin first. If the new values are right, open the Actions "
        "tab, choose **Update bulletins**, then **Run workflow**, and tick the box to accept them.",
    ])


def late_bulletin(df: pd.DataFrame, today: date, repository: str) -> tuple[str, str] | None:
    expected = today.year * 12 + today.month - 1 + (today.day > LATE_AFTER)
    if month_number(df).max() >= expected:
        return None
    name = bulletin_name(expected)
    return f"The {name} bulletin is late", "\n".join([
        f"The data source does not have the {name} bulletin yet.",
        "",
        f"Please look at the [official page]({OFFICIAL}). If the bulletin is not there, wait. "
        "If it is there, add it yourself:",
        "",
        "1. Open the bulletin in your browser and press Ctrl+S.",
        "2. Under **Save as type**, choose **Webpage, HTML Only**. Keep the name.",
        f"3. [Upload the file here](https://github.com/{repository}/upload/main/data/raw/bulletins) "
        "and choose **Commit changes**.",
        "",
        "The update then runs within a few minutes. This issue closes itself when the bulletin is added.",
    ])


def unknown_chart(df: pd.DataFrame, charts: dict, today: date, repository: str) -> tuple[str, str] | None:
    number = month_number(df).max()
    known = charts.get(month_name(number), {})
    if today.year * 12 + today.month - 1 < number or set(known) == set(KINDS.values()):
        return None
    name = bulletin_name(number)
    return f"Which table does USCIS accept in {name}?", "\n".join([
        f"The site can't say which table USCIS accepts in {name}. USCIS may have changed the words on its page.",
        "",
        f"1. Read [the USCIS page]({PAGE}).",
        f"2. [Edit this file](https://github.com/{repository}/edit/main/{CHARTS.as_posix()}). "
        "`DFF` is Dates for Filing, and `FAD` is Final Action Dates. The month should look like this:",
        "",
        "```json",
        f'"{month_name(number)}": {{"employment": "DFF", "family": "DFF"}}',
        "```",
        "",
        "This issue closes itself after the next daily update.",
    ])


# --- GitHub --------------------------------------------------------------------------

class Issues:
    def __init__(self, repository: str, token: str):
        self.url = f"https://api.github.com/repos/{repository}/issues"
        self.repository = repository
        self.owner = repository.split("/")[0]
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
        # Only our own: anyone can open an issue with the same title in a public repository
        self.ours = self._call("GET", params={"creator": BOT, "state": "all", "per_page": 100})

    def _call(self, method: str, path: str = "", **kwargs):
        response = requests.request(method, self.url + path, headers=self.headers, timeout=30, **kwargs)
        response.raise_for_status()
        return response.json()

    def open(self, title: str, body: str, again: bool = False) -> None:
        """Open an issue unless there is one. again: a closed one does not count."""
        if any(i["title"] == title and (i["state"] == "open" or not again) for i in self.ours):
            return
        self._call("POST", json={"title": title, "body": body, "assignees": [self.owner]})
        print(f"Opened: {title}")

    def close(self, matches) -> None:
        for issue in self.ours:
            if issue["state"] == "open" and matches(issue["title"]):
                self._call("PATCH", f"/{issue['number']}", json={"state": "closed"})
                print(f"Closed: {issue['title']}")


def report(issues: Issues, succeeded: bool, log: str, run_url: str, today: date) -> None:
    if not succeeded:
        issues.open(*failed_update(log, run_url), again=True)
        return
    df = read(OUTPUT)
    issues.close(lambda title: title == FAILED)
    issues.open(*new_bulletin(df, scorecard.summary(df, scorecard.saved())))
    late = late_bulletin(df, today, issues.repository)
    issues.close(lambda title: title.endswith(" bulletin is late") and (not late or title != late[0]))
    if late:
        issues.open(*late)
    unknown = unknown_chart(df, read_charts(), today, issues.repository)
    issues.close(lambda title: title.startswith("Which table does USCIS accept") and
                 (not unknown or title != unknown[0]))
    if unknown:
        issues.open(*unknown)


if __name__ == "__main__":
    outcome, *log_file = sys.argv[1:]
    log_path = Path(log_file[0]) if log_file else None
    report(
        Issues(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]),
        succeeded=outcome == "success",
        log=log_path.read_text(encoding="utf-8", errors="replace") if log_path and log_path.exists() else "",
        run_url=os.environ["RUN_URL"],
        today=datetime.now(timezone.utc).date(),
    )
