"""The website: its data, its links, and that it can be read by everyone."""

import json
import re
from urllib.parse import urljoin

import pandas as pd
import pytest

from src.pipeline.export_site import export
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read
from src.pipeline.parse_bulletin_page import read_page
from tests.conftest import ROOT

SITE = ROOT / "site"
PAGES = {str(path.relative_to(SITE).as_posix()): path.read_text(encoding="utf-8")
         for path in SITE.rglob("*.html")}
CSS = (SITE / "site.css").read_text(encoding="utf-8")


# --- The data ---

@pytest.fixture(scope="module")
def data():
    return read(ROOT / OUTPUT)


@pytest.fixture(scope="module")
def exported(data, tmp_path_factory):
    folder = tmp_path_factory.mktemp("site") / "data"
    export(data, folder)
    return folder


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_files_hold_every_value_and_nothing_else(data, exported):
    shown = data["priority_date"].dt.strftime("%Y-%m-%d")
    shown = shown.mask(data["is_current"], "C").mask(data["is_unavailable"], "U")
    expected = {(*key, month): value for *key, month, value in
                zip(*(data[column] for column in SERIES), month_number(data), shown)}
    found = {}
    for path in (exported / "series").iterdir():
        series = load(path)
        year, month = map(int, series["first"].split("-"))
        for i, value in enumerate(series["values"]):
            if value is not None:
                found[(*path.stem.split("-"), year * 12 + month - 1 + i)] = value
    assert found == expected


def test_the_index_matches_the_files(data, exported):
    index = load(exported / "index.json")
    assert index["latest"] == month_name(month_number(data).max())
    assert set(index["series"]) == {path.stem for path in (exported / "series").iterdir()}
    for name, (first, last) in index["series"].items():
        table, category, country = name.split("-")
        assert table in index["tables"] and category in index["categories"] and country in index["countries"]
        series = load(exported / "series" / f"{name}.json")
        assert series["first"] == first
        assert len(series["values"]) == len(pd.period_range(first, last, freq="M"))


def test_a_known_value_reaches_the_site(exported):
    assert load(exported / "series/FAD-EB2-IND.json")["values"][-1] == "2014-03-01" or \
        load(exported / "index.json")["latest"] != "2027-01"


def test_the_latest_month_has_each_value_and_the_one_before(data, exported):
    index = load(exported / "index.json")
    assert set(index["now"]) == {name for name, (_, last) in index["series"].items() if last == index["latest"]}
    for name, values in index["now"].items():
        assert ([None] + load(exported / "series" / f"{name}.json")["values"])[-2:] == values[::-1]


def test_january_2027_matches_the_official_page(exported):
    """The page that was saved from travel.state.gov, read without our data."""
    cells = read_page(ROOT / "data/raw/bulletins/Visa Bulletin For January 2027.html")
    for cell in cells:
        series = load(exported / "series" / f"{cell['table_type']}-{cell['category']}-{cell['chargeability']}.json")
        year, month = map(int, series["first"].split("-"))
        value = series["values"][2027 * 12 + 1 - year * 12 - month]
        official = "C" if cell["is_current"] else "U" if cell["is_unavailable"] else f"{cell['priority_date']:%Y-%m-%d}"
        assert value == official, cell
    assert len(cells) == 150


def test_the_site_says_which_table_uscis_accepts(data, tmp_path, monkeypatch):
    monkeypatch.setattr("src.pipeline.export_site.forecast", lambda df: {})  # slow, and not needed here
    latest = month_name(month_number(data).max())
    export(data, tmp_path / "a", {latest: {"family": "DFF"}, "2020-01": {"family": "FAD"}})
    assert load(tmp_path / "a/index.json")["filing"] == {"family": "DFF"}
    export(data, tmp_path / "b", {})
    assert load(tmp_path / "b/index.json")["filing"] == {}


# --- The pages ---

def test_links_inside_the_site_lead_somewhere():
    for name, page in PAGES.items():
        base = "https://site/greencard-compass/"
        here = urljoin(base, name) if "<base " not in page else base
        for link in re.findall(r'(?:href|src)="([^"]+)"', page):
            url, _, anchor = urljoin(here, link).partition("#")
            if not url.startswith("https://site/"):
                assert url.startswith("https://"), (name, link)
                continue
            assert url.startswith(base), (name, link)  # the site is not at the top of its address
            path = url.removeprefix(base)
            target = path + "index.html" if path == "" or path.endswith("/") else path
            assert (SITE / target).is_file(), (name, link)
            if anchor:
                assert f'id="{anchor}"' in (PAGES[target] if link[0] != "#" else page), (name, link)


def test_nothing_is_loaded_from_another_server():
    for name, page in PAGES.items():
        assert '''content="default-src 'self'"''' in page, name
        assert not re.search(r"<(?:script|img|iframe)[^>]+src=.https?:|\sstyle=|<style|<script>|\son\w+=", page), name
    assert not re.search(r"url\(.?https?:|@import", CSS)


def test_every_page_has_what_a_screen_reader_needs():
    for name, page in PAGES.items():
        assert '<html lang="en">' in page and "<title>" in page, name
        assert page.count("<h1") == page.count('<main id="main"') == 1, name
        assert "#main\">Skip to the page</a>" in page, name
        ids = re.findall(r'\sid="([^"]+)"', page)
        assert len(ids) == len(set(ids)), name


def test_every_page_says_it_is_not_a_government_site():
    for name, page in PAGES.items():
        assert "independent project" in page and "legal advice" in page, name


def luminance(color):
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize("text", ["--text", "--muted", "--accent"])
@pytest.mark.parametrize("background", ["--bg", "--accent-l", "#ffffff"])
def test_text_can_be_read(text, background):
    colors = dict(re.findall(r"(--[\w-]+):(#[0-9a-f]{6})", CSS))
    a, b = sorted((luminance(colors.get(c, c)) for c in (text, background)), reverse=True)
    assert (a + 0.05) / (b + 0.05) >= 4.5


@pytest.mark.parametrize("page, script, more", [
    ("index.html", "dates.js", {"table", "category", "country", "years"}),
    ("predictor/index.html", "predictor.js",
     {f"{table}-{part}" for table in ("FAD", "DFF") for part in ("answer", "why", "now", "facts")} | {"private", "trust"}),
])
def test_scripts_use_elements_that_the_page_has(page, script, more):
    page = PAGES[page]
    used = set(re.findall(r'\$\("([\w-]+)"\)', (SITE / script).read_text(encoding="utf-8"))) | more
    assert len(used) > 10
    assert used <= set(re.findall(r'id="([\w-]+)"', page))


def test_scripts_import_names_that_exist():
    for script in SITE.glob("*.js"):
        for names, module in re.findall(r'import \{([^}]+)\} from "\./([\w.]+)"', script.read_text(encoding="utf-8")):
            exported = re.findall(r"export (?:async )?(?:function|const) ([\w$]+)", (SITE / module).read_text(encoding="utf-8"))
            assert {name.strip() for name in names.split(",")} <= set(exported), (script.name, module)


@pytest.mark.parametrize("name", ["accent", "current", "unavailable"])
def test_chart_colors_stand_out_from_the_card(name):
    shade = re.search(rf"--{name}:(#[0-9a-f]{{6}})", CSS).group(1)
    assert 1.05 / (luminance(shade) + 0.05) >= 3


def test_the_example_in_the_help_is_true(exported):
    assert "In January 2027\n    the Final Action Dates cutoff was March 1, 2014" in PAGES["help/index.html"]
    series = load(exported / "series/FAD-EB2-IND.json")
    year, month = map(int, series["first"].split("-"))
    assert series["values"][2027 * 12 + 1 - year * 12 - month] == "2014-03-01"


def test_search_engines_may_list_every_page_but_404_and_the_predictor():
    for name, page in PAGES.items():
        # The Predictor joins in week 16, together with its links
        assert ("noindex" in page) == (name in ("404.html", "predictor/index.html")), name
        assert "predictor/" not in page or name == "predictor/index.html", name
