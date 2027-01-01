"""The website: its data, its links, and that it can be read by everyone."""

import json
import re
from urllib.parse import urljoin

import pandas as pd
import pytest

from src.pipeline.export_site import export
from src.pipeline.load_bulletins import OUTPUT, SERIES, month_name, month_number, read
from src.pipeline.parse_bulletin_page import read_page
from src.pipeline.save_forecast import save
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
     {f"{table}-{part}" for table in ("FAD", "DFF") for part in ("answer", "why", "now", "facts", "range", "chances", "path")} | {"private", "trust"}),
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


HELP = " ".join(re.sub(r"<[^>]+>", " ", PAGES["help/predictor/index.html"]).split())


def test_the_example_in_the_predictor_help_is_true(exported):
    """It is about the January 2027 bulletin, so it can only be checked while that is the latest."""
    forecast = load(exported / "forecast.json")
    if forecast["made"] != "2027-01":
        pytest.skip("The example is from an older bulletin")
    cutoff = forecast["cutoffs"]["FAD-EB2-IND"]
    gap = (pd.Timestamp("2015-06-01") - pd.Timestamp("2014-03-01")).days
    guess = next(i for i, days in enumerate(cutoff["path"]) if days > gap)
    low, middle, high = forecast["ranges"][guess]
    month = lambda wait: f"{pd.Timestamp('2027-01-01') + pd.DateOffset(months=wait):%B %Y}"
    chances = [f"{round(share * 20) * 5}%" for share in (*forecast["chances"][guess], forecast["back"]["FAD-EB2"])]
    for words in (f"the cutoff needs {guess + 1} months", f"{month(low)} to {month(high)}", f"Half took {middle} months or less",
                  f"{month(middle)} is the middle", "about {}, {} and {}".format(*chances[:3]),
                  f"moves back within 1 year: about {chances[3]}", f"1 year ahead: {round(cutoff['off'] / 30.44)} months",
                  f"less than {low} months, half took {middle} months or less, and 1 in 10 took more than {high} months"):
        assert words in HELP, words


def rows(text):
    """Every row of the tables in a page of docs/, by its first cell. The later one counts if a name comes twice."""
    lines = [line.strip("| ").split("|") for line in text.splitlines() if line.startswith("|")]
    return {first.strip("* "): [cell.strip("* ") for cell in cells] for first, *cells in lines}


def table(name):
    body = re.search(rf'<table id="{name}">.*?<tbody>(.*?)</tbody>', PAGES["help/predictor/index.html"], re.S).group(1)
    return [re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row) for row in body.split("</tr>") if "<td>" in row]


def test_the_scores_in_the_predictor_help_are_those_of_the_reports():
    model = (ROOT / "docs/model-scores.md").read_text(encoding="utf-8")
    since = model.split("## Since October 2015")[1].split("**Middle value")[0]
    header = re.search(r"^\|  \| (.+) \|$", since, re.M).group(1).split(" | ")
    scores = rows(since)
    for ahead, ours, still in table("days-off"):
        assert [ours, still] == [f"{scores[name][header.index(ahead)]} days" for name in ("Pooled model", "No change")]

    waits = rows((ROOT / "docs/wait-scores.md").read_text(encoding="utf-8"))
    names = ["Final Action Dates", "Dates for Filing", "Made in fiscal year 2022"]
    assert [cells for _, *cells in table("inside")] == [waits[name][:3] for name in names]
    given, real = re.match(r"(\d+%), (\d+%)", waits["50% to 75%"][2]).groups()
    assert f"Where we gave 50% to 75%, only {real} of the dates were reached" in HELP

    risk = rows(model)
    for kind, words in (("Employment", "we gave {} on average, and it happened {} of the time"), ("Family", "we gave {}, and it happened {} of the time")):
        cells = risk[f"{kind}, Final Action Dates"]
        assert words.format(cells[1], cells[3]) in HELP


def test_search_engines_may_list_every_page_but_404():
    for name, page in PAGES.items():
        assert ("noindex" in page) == (name == "404.html"), name
        if name != "404.html":
            address = "https://k-bsub.github.io/greencard-compass/" + name.removesuffix("index.html")
            assert f'rel="canonical" href="{address}"' in page and f'property="og:url" content="{address}"' in page, name


def test_every_page_links_to_the_three_parts_of_the_site():
    for name, page in PAGES.items():
        base = "https://site/greencard-compass/"
        here = urljoin(base, name) if "<base " not in page else base
        links = re.findall(r'<a href="([^"]+)"[^>]*>(\w+)</a>', re.search(r'<nav aria-label="Site">(.*?)</nav>', page).group(1))
        assert [(urljoin(here, link).removeprefix(base), text) for link, text in links] == [
            ("", "Dates"), ("predictor/", "Predictor"), ("help/", "Help")], name


# --- The saved forecasts ---

def test_a_forecast_is_saved_once_and_never_changed(data, exported, tmp_path, monkeypatch):
    monkeypatch.setattr("src.pipeline.save_forecast.forecast", lambda df: load(exported / "forecast.json"))
    path = save(data, tmp_path / "forecasts")
    assert path.name == f"{month_name(month_number(data).max())}.json"
    saved, index = load(path), load(exported / "index.json")
    assert saved.pop("now") == {name: index["now"][name][0] for name in saved["cutoffs"]}
    assert saved == load(exported / "forecast.json")
    before = path.read_bytes()
    monkeypatch.setattr("src.pipeline.save_forecast.forecast", lambda df: pytest.fail("made again"))
    assert save(data, tmp_path / "forecasts") is None
    assert path.read_bytes() == before


def test_the_saved_forecasts_are_complete():
    files = sorted((ROOT / "data/forecasts").iterdir())
    assert files[0].name == "2027-01.json"
    for path in files:
        saved = load(path)
        assert saved["made"] == path.stem
        assert set(saved["now"]) == set(saved["cutoffs"]) and len(saved["cutoffs"]) > 50
        assert len(saved["ranges"]) == len(saved["chances"]) == 120
        assert all(len(about["path"]) == 120 for about in saved["cutoffs"].values())


def test_the_daily_update_saves_the_forecast_before_it_commits():
    steps = (ROOT / ".github/workflows/update.yml").read_text(encoding="utf-8")
    assert steps.index("load_bulletins $OPTIONS") < steps.index("src.pipeline.save_forecast") < steps.index("git add data/")
    assert "data/forecasts" in steps[steps.index("git add data/"):steps.index("git commit")]
