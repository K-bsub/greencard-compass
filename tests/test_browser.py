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

import numpy as np
import pandas as pd
import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect, sync_playwright

from src.models.wait import guess
from src.pipeline.export_site import export
from src.pipeline.load_bulletins import OUTPUT, read
from tests.conftest import ROOT

SIZES = {"phone": (375, 812), "small phone": (320, 568), "desktop": (1280, 900)}
CHOICES = "?table=FAD&category=EB2&country=IND"
PREDICTOR = "predictor/?category=EB2&country=IND"
PAGES = [(CHOICES, "#rows tr"), ("help/", None), (PREDICTOR, "#category option"), ("help/predictor/", None)]


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # browsers ask for many files at once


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
    server = Server(("127.0.0.1", 0), partial(Quiet, directory=str(folder)))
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
    for _ in range(5):  # country, period, and the links to the help and the Predictor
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


def test_the_dates_page_leads_to_the_predictor_with_the_same_choice(visit):
    page = visit("?table=DFF&category=F4&country=PHL", "phone")
    page.locator("#predict").tap()
    expect(page.locator("#category")).to_have_value("F4")
    expect(page.locator("#country")).to_have_value("PHL")


def test_no_link_to_the_predictor_for_what_it_does_not_have(visit):
    page = visit("?table=FAD&category=EB5RC&country=IND")
    expect(page.locator("#title")).to_contain_text("until April 2022")
    expect(page.locator("#predict")).to_be_hidden()
    page.select_option("#category", "EB2")
    expect(page.locator("#predict")).to_be_visible()


# --- The Predictor ---

def predict(page, choices, dates):
    """Every answer: {category-country: {date: {table: [answer, why, now, facts]}}}"""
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
                        [table, ["answer", "why", "now", "facts"].map(part => $(`${table}-${part}`).textContent)]))] })) }}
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
            for table, (answer, why, now, facts) in tables.items():
                case, cutoff = (table, name, date), index["now"][f"{table}-{name}"][0]
                assert answer and why and not re.search("undefined|null|NaN|Infinity", answer + why + now + facts), case
                # The same day as the cutoff is not early enough
                assert (answer == "Now") == (cutoff == "C" or (cutoff != "U" and date < cutoff)), case


def months(text):
    return [pd.Timestamp(month) for month in re.findall(r"[A-Z][a-z]+ \d{4}", text)]


def test_the_page_finds_the_same_row_as_the_model(visit, folder):
    """The first guess is made twice: in wait.py for the scores, and in predictor.js for the visitor"""
    forecast, index = (json.loads((folder / f"data/{name}.json").read_text()) for name in ("forecast", "index"))
    gaps = [0, 1, 40, 400, 900, 1500, 2200, 3000, 4500]
    page = visit(PREDICTOR, ready="#category option")
    page.evaluate("document.getElementById('date').max = '2060-01-01'")
    for name in ("FAD-EB2-IND", "DFF-F4-MEX", "FAD-EB3S-CHN"):
        cutoff = pd.Timestamp(index["now"][name][0])
        dates = [f"{cutoff + pd.Timedelta(gap, 'D'):%Y-%m-%d}" for gap in gaps]
        found = predict(page, [name[4:]], dates)[name[4:]]
        for gap, date in zip(gaps, dates):
            row, text = int(guess(gap, np.array(forecast["cutoffs"][name]["path"]))) - 1, found[date][name[:3]][3]
            chances = forecast["chances"][row] if row < len(forecast["chances"]) else []
            assert text.count("Chance within") == len(chances), (name, gap)
            for years, share in zip((1, 2, 5), chances):
                words = re.search(rf"Chance within {years} years?(about|less than|more than) (\d+)%", text)
                assert abs(int(words[2]) / 100 - share) < 0.051, (name, gap)


def test_a_later_priority_date_never_gets_an_earlier_answer(visit):
    page = visit(PREDICTOR, ready="#category option")
    dates = [f"{year}-{month:02}-15" for year in range(2014, 2020) for month in range(1, 13, 2)]
    answers = [tables["FAD"][0] for tables in predict(page, ["EB2-IND"], dates)["EB2-IND"].values()]
    assert len(set(answers)) > 10
    starts = [months(answer)[0] for answer in answers if months(answer)]
    assert starts == sorted(starts)


ABOUT = {"path": list(range(10, 1210, 10)), "speed": [10, "2017-01"], "off": 300}
FORECAST = {"made": "2027-01", "ranges": [[1, 2, 5]] * 10 + [[3, 20, None]] * 10 + [[30, None, None]] * 10
            + [[None, None, None]] * 90, "chances": [[0.5, 0.98, 0.99]] * 10 + [[0.02, 0.33, 0.71]] * 110,
            "back": {"FAD-EB2": 0.29, "DFF-EB2": 0.01}, "inside": {"FAD": 0.8, "DFF": 0.8}, "since": "2015-10", "far": 0.07,
            "hopeful": [0.69, 0.56]}


@pytest.fixture
def made_up(visit, folder):
    """The Predictor with another cutoff and forecast for EB-2 India, and the priority date January 1, 2016"""
    def open_page(cutoff, about=ABOUT):
        index = json.loads((folder / "data/index.json").read_text())
        index["latest"], index["now"]["FAD-EB2-IND"] = "2027-01", [cutoff, None]
        forecast = FORECAST | {"cutoffs": {"FAD-EB2-IND": about} if about else {}}

        def before(page):
            page.route("**/data/index.json", lambda route: route.fulfill(json=index))
            page.route("**/data/forecast.json", lambda route: route.fulfill(json=forecast))
            page.route("**/series/FAD-EB2-IND.json", lambda route: route.fulfill(json={"first": "2026-11", "values": ["2012-01-01", "2013-01-01", cutoff]}))
        page = visit(PREDICTOR, ready="#category option", before=before)
        page.locator("#date").fill("2016-01-01")
        return page
    return open_page


@pytest.mark.parametrize("cutoff, about, answer, words", [
    ("U", ABOUT, "No forecast", "No visas can be given for now"),
    ("C", None, "Now", "There is no cutoff"),
    ("2016-01-02", ABOUT, "Now", "earlier than the cutoff"),
    ("2016-01-02", None, "Now", "earlier than the cutoff"),
    ("2016-01-01", ABOUT, "February 2027 to June 2027", "2 months or less, which would be March 2027. About 8 in 10"),
    ("2015-09-01", ABOUT, "April 2027 or later", "20 months or less, which would be September 2028. At least 1 in 10"),
    ("2015-05-20", ABOUT, "July 2029 or later", "more than half of similar waits took over 5 years"),
    ("2014-06-01", ABOUT, "Probably more than 5 years", "at least 9 in 10"),
    ("2010-01-01", ABOUT, "Probably more than 5 years", "more than 10 years. That is too long for a range. Of such dates in the past, 7%"),
    ("2015-12-31", ABOUT | {"path": [0] * 120}, "Probably more than 5 years", "more than 10 years"),
    ("2015-01-01", None, "No forecast", "less than 3 years old"),
])
def test_what_the_predictor_says(made_up, cutoff, about, answer, words):
    """Also for what the bulletin doesn't have today"""
    page = made_up(cutoff, about)
    expect(page.locator("#FAD-answer")).to_have_text(answer)
    expect(page.locator("#FAD-why")).to_contain_text(words)


BACK, OFF = ["Chance that the cutoff moves back within 1 year", "about 30%"], ["How far off we were 1 year ahead, on average", "10 months"]


@pytest.mark.parametrize("cutoff, about, facts", [
    ("2015-12-01", ABOUT, [["Chance within 1 year", "about 50%"], ["Chance within 2 years", "more than 95%"],
                           ["Chance within 5 years", "more than 95%"], BACK, OFF]),
    ("2015-05-20", {k: v for k, v in ABOUT.items() if k != "off"},
     [["Chance within 1 year", "less than 5%"], ["Chance within 2 years", "about 35%"], ["Chance within 5 years", "about 70%"], BACK]),
    ("2010-01-01", ABOUT, [BACK, OFF]),
    ("2016-01-02", ABOUT, [BACK, OFF]),
    ("2015-01-01", None, []), ("C", None, []), ("U", ABOUT, []),
])
def test_the_chances_that_the_predictor_shows(made_up, cutoff, about, facts):
    page = made_up(cutoff, about)
    expect(page.locator("#result")).to_be_visible()
    rows = page.locator("#FAD-facts div")
    assert [[row.locator("dt").text_content(), row.locator("dd").text_content()] for row in rows.all()] == facts
    assert page.locator("#FAD-facts").is_visible() == bool(facts)


@pytest.mark.parametrize("cutoff, about, bar, rows, future", [
    ("2016-01-01", ABOUT, (1, 2, 5), ["1 year", "2 years", "5 years", "1 year"], True),
    ("2015-09-01", ABOUT, (3, 20, None), ["1 year", "2 years", "5 years", "1 year"], True),
    ("2015-05-20", ABOUT, (30, None, None), ["1 year", "2 years", "5 years", "1 year"], True),
    ("2014-06-01", ABOUT, (None, None, None), ["1 year", "2 years", "5 years", "1 year"], True),
    ("2010-01-01", ABOUT, (None, None, None), ["1 year"], True),
    ("2016-01-02", ABOUT, None, ["1 year"], False),
    ("2015-01-01", None, None, [], None), ("C", None, None, [], None), ("U", ABOUT, None, [], None),
])
def test_the_pictures_show_the_same_as_the_words(made_up, cutoff, about, bar, rows, future):
    page = made_up(cutoff, about)
    expect(page.locator("#result")).to_be_visible()
    page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    line, path = page.locator("#FAD-range"), page.locator("#FAD-path")
    assert line.is_visible() == bool(bar)
    if bar:
        low, middle, high = bar
        box = lambda name: {key: float(line.locator(name).first.get_attribute(key)) for key in ("x", "width")}
        track = box("rect.track")
        at = lambda months: pytest.approx(track["x"] + track["width"] * months / 61, abs=0.5)
        assert line.locator("rect.range").count() == bool(low)
        assert line.locator("path.range").count() == (high is None)  # the arrow
        if low:
            assert box("rect.range")["x"] == at(low)
            assert sum(box("rect.range").values()) == at(high + 1 if high else 61)
        assert line.locator("rect.middle").count() == bool(middle)
        if middle:
            assert box("rect.middle")["x"] + 1.5 == at(middle + 0.5)
    shown = page.locator("#FAD-chances .dots")
    assert [row.locator("span").first.text_content() for row in shown.all()] == rows
    for row in shown.all():
        filled = row.locator("circle.full").count() + row.locator("path.full").count() / 2
        words, percent = re.match(r"(about|less than|more than) (\d+)%", row.locator("span").last.text_content()).groups()
        assert filled == (0 if words == "less than" else 9.5 if words == "more than" else int(percent) / 10)
    if future is None:
        expect(path).to_be_hidden()
    else:
        expect(path.locator("svg")).to_be_visible()
        assert ("Next 5 years" in path.locator("svg").text_content()) == future
        # The dashed line is under the cutoff only when the turn has come
        goal, now = float(path.locator(".goal").get_attribute("y1")), float(path.locator(".dot").get_attribute("cy"))
        assert goal > now if not future else goal <= now


def test_the_pictures_fit_the_screen_when_it_turns(visit):
    page = visit(PREDICTOR, "phone", ready="#category option")
    page.locator("#date").fill("2016-05-01")
    expect(page.locator("#FAD-path svg")).to_be_visible()
    before = float(page.locator("#FAD-path svg").get_attribute("width"))
    page.set_viewport_size({"width": 700, "height": 375})
    page.wait_for_function("width => document.querySelector('#FAD-path svg').getAttribute('width') > width + 200", arg=before)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_the_words_stay_when_the_history_does_not_load(visit):
    page = visit(PREDICTOR, ready="#category option", before=lambda page: page.route("**/series/**", lambda route: route.abort()))
    page.locator("#date").fill("2016-05-01")
    expect(page.locator("#FAD-facts")).to_be_visible()
    expect(page.locator("#FAD-range svg")).to_be_visible()
    page.wait_for_timeout(300)
    expect(page.locator("#FAD-path")).to_be_hidden()
    assert visit.errors and all("Failed to load resource" in error for error in visit.errors)
    visit.errors.clear()


@pytest.mark.parametrize("speed, words", [
    (10, "Since January 2017 it moved forward 10 days a month"), (1, "1 day a month"), (0.2, "less than a day a month"),
    (0, "It has not moved forward since January 2017"), (-3.5, "It has not moved forward since January 2017")])
def test_how_fast_the_cutoff_moved(made_up, speed, words):
    page = made_up("2015-12-01", ABOUT | {"speed": [speed, "2017-01"]})
    expect(page.locator("#FAD-now")).to_contain_text(words)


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
