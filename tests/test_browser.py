"""
The website in a real browser: on a phone, by keyboard, and when something goes wrong.

Uses the Chrome that is installed on this computer. GitHub's computers have it too.
"""

import json
import re
import shutil
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd
import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect, sync_playwright

from src.pipeline.export_site import export
from src.pipeline.load_bulletins import OUTPUT, read
from tests.conftest import ROOT

SIZES = {"phone": (375, 812), "small phone": (320, 568), "desktop": (1280, 900)}
CHOICES = "?table=FAD&category=EB2&country=IND"
PREDICTOR = "predictor/?category=EB2&country=IND"
PAGES = [(CHOICES, "#rows tr"), ("help/", None), (PREDICTOR, "#category option")]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("browser") / "site"
    shutil.copytree(ROOT / "site", folder, ignore=shutil.ignore_patterns("data"))
    both = {"family": "DFF", "employment": "DFF"}
    export(read(ROOT / OUTPUT), folder / "data", {f"{y}-{m:02}": both for y in range(2027, 2040) for m in range(1, 13)})
    return folder


@pytest.fixture(scope="module")
def address(folder):
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="module")
def chrome():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        yield browser
        browser.close()


@pytest.fixture
def visit(chrome, address):
    """Open a page. Any error on it fails the test, unless the test expects one."""
    contexts, errors = [], []

    def visit(path="", size="desktop", ready="#rows tr", before=None, **more):
        width, height = SIZES[size]
        contexts.append(chrome.new_context(viewport={"width": width, "height": height}, has_touch=size != "desktop",
                                           reduced_motion="reduce", **more))
        page = contexts[-1].new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        if before:
            before(page)
        page.goto(address + path)
        if ready:
            page.wait_for_selector(ready, state="attached")
        return page

    visit.errors = errors
    yield visit
    for context in contexts:
        context.close()
    assert not errors


# --- For everyone ---

@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("path, ready", PAGES)
def test_nothing_that_axe_finds_is_wrong(visit, path, ready, size):
    page = visit(path, size, ready)
    if path == CHOICES:
        page.locator("summary").click()
    if path == PREDICTOR:
        page.locator("#date").fill("2016-05-01")
        expect(page.locator("#result")).to_be_visible()
    results = Axe().run(page, options={"runOnly": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa",
                                                   "best-practice"]})
    assert results.violations_count == 0, results.generate_report()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("path, ready", PAGES)
def test_the_page_does_not_scroll_sideways(visit, path, ready, size):
    page = visit(path, size, ready)
    if path == CHOICES:
        page.locator("summary").click()
    if path == PREDICTOR:
        page.locator("#date").fill("2016-05-01")
        expect(page.locator("#result")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_everything_works_by_keyboard(visit):
    page = visit(CHOICES)
    page.keyboard.press("Tab")
    expect(page.locator(".skip")).to_be_focused()
    page.keyboard.press("Enter")
    page.keyboard.press("Tab")  # the first control after the skip link's target
    expect(page.locator("#table")).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.press("ArrowUp")
    expect(page.locator("#title")).to_have_text("EB-1 Priority workers, India")
    for _ in range(4):
        page.keyboard.press("Tab")
    chart = page.locator("svg.chart")
    expect(chart).to_be_focused()
    latest = chart.get_attribute("aria-valuetext")
    page.keyboard.press("Home")
    assert chart.get_attribute("aria-valuetext").startswith("October 1991 bulletin. ")
    expect(page.locator(".tip")).to_be_visible()
    page.keyboard.press("End")
    assert chart.get_attribute("aria-valuetext") == latest
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(page.locator("#rows tr").first).to_be_visible()


def test_the_focus_can_always_be_seen(visit):
    page = visit(CHOICES)
    seen = 0
    for _ in range(30):
        page.keyboard.press("Tab")
        style = page.evaluate("""() => { const e = document.activeElement, s = getComputedStyle(e);
            return e === document.body ? null : [e.outerHTML.slice(0, 80), s.outlineStyle, parseFloat(s.outlineWidth)] }""")
        if style:
            seen += 1
            assert style[1] != "none" and style[2] >= 1, style
    assert seen > 20


# --- The Dates page ---

def test_every_series_shows_its_latest_value(visit, folder):
    page = visit()
    shown = page.evaluate("""async () => {
        const $ = id => document.getElementById(id), found = {};
        const pick = async (id, value) => {
            $(id).value = value;
            $(id).dispatchEvent(new Event("change", {bubbles: true}));
            while ($("result").getAttribute("aria-busy")) await new Promise(r => setTimeout(r, 1));
        };
        const codes = id => [...$(id).options].map(o => o.value);
        for (const table of codes("table")) { await pick("table", table);
            for (const category of codes("category")) { await pick("category", category);
                for (const country of codes("country")) { await pick("country", country);
                    found[[table, category, country].join("-")] = [$("latest").textContent, $("rows").rows.length] }}}
        return found; }""")
    words = {"C": "Current", "U": "Unavailable"}
    paths = list((folder / "data/series").iterdir())
    assert set(shown) == {path.stem for path in paths}
    for path in paths:
        values = json.loads(path.read_text())["values"]
        year = values[-1][:4]
        text, rows = shown[path.stem]
        assert rows == len(values), path.stem
        assert text == words.get(values[-1]) or text.endswith(f", {year}"), path.stem


def test_the_address_keeps_the_choice(visit):
    page = visit(CHOICES)
    page.select_option("#country", "CHN")
    page.select_option("#years", "5")
    expect(page.locator("#title")).to_contain_text("China")
    expect(page.locator("#rows tr")).to_have_count(60)
    page.reload()
    expect(page.locator("#title")).to_contain_text("China")
    assert page.locator("#years").input_value() == "5"


def test_a_wrong_address_still_shows_dates(visit):
    page = visit("?table=X&category=<b>&country=FRA&years=-3")
    expect(page.locator("#title")).to_have_text("EB-2 Advanced degree or exceptional ability, All other countries")


def test_a_date_in_the_monthly_table_opens_its_history(visit):
    page = visit(CHOICES, "phone")
    page.locator("#month-table a[href*='category=F4'][href*='country=PHL']").tap()
    expect(page.locator("#title")).to_have_text("F4 Brothers and sisters of adult US citizens, Philippines")
    assert page.evaluate("scrollY") == 0


def test_a_tap_on_the_chart_shows_that_month(visit):
    page = visit(CHOICES, "phone")
    page.locator("svg.chart").tap()
    expect(page.locator(".tip")).to_be_visible()
    box, tip = (page.locator(name).bounding_box() for name in ("#chart", ".tip"))
    assert box["x"] <= tip["x"] and tip["x"] + tip["width"] <= box["x"] + box["width"]
    page.locator("h1").tap()
    expect(page.locator(".tip")).to_be_hidden()


# --- The Predictor ---

def predict(page, choices, dates):
    """Every answer: {category-country: {date: {table: [answer, why, now]}}}"""
    return page.evaluate("""([choices, dates]) => {
        const $ = id => document.getElementById(id), found = {};
        const pick = (id, value) => { $(id).value = value; $(id).dispatchEvent(new Event("change", {bubbles: true})) };
        const codes = id => [...$(id).options].map(o => o.value);
        for (const category of codes("category")) { pick("category", category);
            for (const country of codes("country")) {
                const name = `${category}-${country}`;
                if (choices && !choices.includes(name)) continue;
                pick("country", country);
                found[name] = Object.fromEntries(dates.map(date => { pick("date", date);
                    if ($("result").hidden) throw new Error(`No answer: ${name} ${date}`);
                    return [date, Object.fromEntries(["FAD", "DFF"].map(table =>
                        [table, ["answer", "why", "now"].map(part => $(`${table}-${part}`).textContent)]))] })) }}
        return found; }""", [choices, dates])


def test_every_choice_gets_an_answer(visit, folder):
    index = json.loads((folder / "data/index.json").read_text())
    cutoffs = {value for value, _ in index["now"].values() if len(value) > 1}
    dates = sorted(cutoffs | {"1970-01-01", "2016-02-29", "2024-07-01", "2026-12-31"})
    page = visit(PREDICTOR, ready="#category option")
    page.evaluate("document.getElementById('date').max = '2040-01-01'")
    found = predict(page, None, dates)
    assert {f"{table}-{name}" for name in found for table in ("FAD", "DFF")} == set(index["now"])
    for name, answers in found.items():
        for date, tables in answers.items():
            for table, (answer, why, now) in tables.items():
                case, cutoff = (table, name, date), index["now"][f"{table}-{name}"][0]
                assert answer and why and not re.search("undefined|null|NaN|Infinity", answer + why + now), case
                # The same day as the cutoff is not early enough
                assert (answer == "Now") == (cutoff == "C" or (cutoff != "U" and date < cutoff)), case


def months(text):
    return [pd.Timestamp(month) for month in re.findall(r"[A-Z][a-z]+ \d{4}", text)]


def test_a_later_priority_date_never_gets_an_earlier_answer(visit):
    page = visit(PREDICTOR, ready="#category option")
    dates = [f"{year}-{month:02}-15" for year in range(2014, 2020) for month in range(1, 13, 2)]
    answers = [tables["FAD"][0] for tables in predict(page, ["EB2-IND"], dates)["EB2-IND"].values()]
    assert len(set(answers)) > 10
    starts = [months(answer)[0] for answer in answers if months(answer)]
    assert starts == sorted(starts)


SPEED = [10, "2017-01"]
FORECAST = {"made": "2027-01", "ranges": [[1, 2, 5]] * 10 + [[3, 20, None]] * 10 + [[30, None, None]] * 10
            + [[None, None, None]] * 90, "inside": {"FAD": 0.8, "DFF": 0.8}, "since": "2015-10", "far": 0.38}


@pytest.mark.parametrize("cutoff, speed, answer, words", [
    ("U", SPEED, "No forecast", "No visas can be given for now"),
    ("C", None, "Now", "There is no cutoff"),
    ("2016-01-02", SPEED, "Now", "earlier than the cutoff"),
    ("2016-01-01", SPEED, "February 2027 to June 2027", "2 months or less, which would be March 2027. About 8 in 10"),
    ("2015-09-01", SPEED, "April 2027 or later", "20 months or less, which would be September 2028. At least 1 in 10"),
    ("2015-05-20", SPEED, "July 2029 or later", "more than half of similar waits took over 5 years"),
    ("2014-06-01", SPEED, "Probably more than 5 years", "at least 9 in 10"),
    ("2010-01-01", SPEED, "Probably more than 5 years", "about 18 years"),
    ("2015-01-01", None, "No forecast", "less than 3 years old"),
    ("2015-01-01", [0, "2017-01"], "No forecast", "not moved forward since January 2017"),
    ("2015-01-01", [-3.5, "2017-01"], "No forecast", "not moved forward since January 2017"),
])
def test_what_the_predictor_says(visit, folder, cutoff, speed, answer, words):
    """Also for what the bulletin doesn't have today"""
    index = json.loads((folder / "data/index.json").read_text())
    index["latest"], index["now"]["FAD-EB2-IND"] = "2027-01", [cutoff, None]
    forecast = FORECAST | {"speeds": {"FAD-EB2-IND": speed} if speed else {}}

    def before(page):
        page.route("**/data/index.json", lambda route: route.fulfill(json=index))
        page.route("**/data/forecast.json", lambda route: route.fulfill(json=forecast))
    page = visit(PREDICTOR, ready="#category option", before=before)
    page.locator("#date").fill("2016-01-01")
    expect(page.locator("#FAD-answer")).to_have_text(answer)
    expect(page.locator("#FAD-why")).to_contain_text(words)


@pytest.mark.parametrize("zone", ["Pacific/Kiritimati", "Pacific/Pago_Pago"])
def test_the_time_zone_changes_no_answer(visit, zone):
    dates = ["2014-02-28", "2014-03-01", "2014-03-02", "2015-08-01"]
    here, there = (predict(visit(PREDICTOR, ready="#category option", timezone_id=name), ["EB2-IND"], dates)
                   for name in ("UTC", zone))
    assert here == there


def test_the_priority_date_stays_on_the_device(visit):
    asked = []
    page = visit(PREDICTOR, ready="#category option", before=lambda page: page.on("request", lambda r: asked.append(r.url)))
    page.locator("#date").fill("2016-05-04")
    page.select_option("#country", "CHN")
    expect(page.locator("#result")).to_be_visible()
    assert page.url.endswith("predictor/?category=EB2&country=CHN")
    assert asked and not any("2016" in url for url in asked)
    assert page.evaluate("[document.cookie, localStorage.length, sessionStorage.length]") == ["", 0, 0]


@pytest.mark.parametrize("date, words", [
    ("", "Enter your priority date"), ("2090-01-01", "can't be in the future"), ("0201-01-01", "check the year")])
def test_a_wrong_priority_date_gets_a_message(visit, date, words):
    page = visit(PREDICTOR, ready="#category option")
    page.locator("#date").fill("2016-05-04")
    page.locator("#date").fill(date)
    expect(page.locator("#status")).to_contain_text(words)
    expect(page.locator("#result")).to_be_hidden()


def test_a_wrong_address_still_opens_the_predictor(visit):
    page = visit("predictor/?category=<b>&country=FRA", ready="#category option")
    assert [page.locator(name).input_value() for name in ("#category", "#country")] == ["EB2", "ROW"]


# --- When something goes wrong ---

@pytest.mark.parametrize("file", ["index.json", "forecast.json"])
def test_a_message_when_the_forecast_does_not_load(visit, file):
    page = visit(PREDICTOR, ready=None, before=lambda page: page.route(f"**/data/{file}", lambda route: route.abort()))
    expect(page.locator("#status")).to_contain_text("could not be loaded")
    expect(page.locator("#choices")).to_be_hidden()
    assert visit.errors
    visit.errors.clear()


@pytest.mark.parametrize("files", ["index.json", "series/*"])
def test_a_message_when_the_dates_do_not_load(visit, files):
    page = visit(CHOICES, ready=None, before=lambda page: page.route(f"**/data/{files}", lambda route: route.abort()))
    expect(page.locator("#status")).to_contain_text("could not be loaded")
    expect(page.locator("#result")).to_be_hidden()
    assert visit.errors
    visit.errors.clear()


@pytest.mark.parametrize("filing, words", [
    ({}, "We don't know yet"),
    ({"family": "DFF"}, "We don't know yet"),
    ({"family": "DFF", "employment": "DFF"}, "USCIS accepts the Dates for Filing table"),
    ({"family": "DFF", "employment": "FAD"}, "Dates for Filing table for family, and Final Action Dates for employment"),
])
def test_what_uscis_accepts(visit, folder, filing, words):
    index = json.loads((folder / "data/index.json").read_text()) | {"filing": filing}
    page = visit(CHOICES, before=lambda page: page.route("**/data/index.json", lambda route: route.fulfill(json=index)))
    expect(page.locator("#filing")).to_contain_text(words)
