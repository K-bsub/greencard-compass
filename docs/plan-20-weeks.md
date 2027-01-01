# 20-week plan: GreenCard Compass on the web

**Written:** December 30, 2026
**Runs:** January 4 to May 23, 2027
**Replaces:** Phases 2 and 3 of [project-plan.md](project-plan.md)

## Goal

A free public website that runs without your laptop and updates itself each month. It has three pages:

1. **Dates**: the latest month's cutoff dates, and the history of any table, category and country.
2. **Predictor**: when a priority date may become current, as a range with a stated track record.
3. **Help**: how to read the dates, how the forecast works, and its limits.

The site goes public in **week 8** with history and latest dates. The predictor follows in **week 16**,
after its forecasts have been tested.

## Main decisions

| Decision | Choice | Why |
|---|---|---|
| Hosting | GitHub Pages | Free, no server. The repository is already public. |
| Updates | GitHub Actions, daily check | Rebuilds only when a new bulletin appears. |
| Front end | New: plain HTML, CSS and JavaScript, no build step | Streamlit needs a running server, so it cannot run on Pages. RewildFinder already works this way. |
| Look | RewildFinder's `site.css`, Lexend Deca, header, cards and help layout | Yours to reuse. Use a different accent color so the two sites are easy to tell apart. |
| Pipeline | Keep Python, rebuild parts of it | The date parsing is sound. The table detection, models and features are not. |
| Forecasts | Computed in Actions, saved as JSON | The browser only looks up the answer. A visitor's priority date never leaves their device. |
| Streamlit app | Keep until week 8, then delete | It is useful for comparison while the new pages are built. |

```
bulletin data ─┐
USCIS inventory ├─> GitHub Actions: check, build, test, forecast ─> JSON ─> GitHub Pages
FRED, events ──┘
```

## The largest risk: getting new bulletins

travel.state.gov now shows a Cloudflare bot check. On December 30, 2026 it answered a script with
error 403, and also stopped the browser in Claude. Other projects report the same from GitHub Actions.
The current scraper therefore can't be relied on, and this plan does not try to get around the check.

| Route | Use | Weakness |
|---|---|---|
| [armanckeser/visa-bulletin-data](https://github.com/armanckeser/visa-bulletin-data) (data CC0, code MIT) | Main source. Both tables, October 2015 to January 2027. | One volunteer runs it, and it faces the same block. |
| You save the bulletin from your own browser into `data/raw/bulletins/` | Backup, about five minutes a month. The Action does the rest. | Needs you. |
| The State Department's email subscription | Tells you a bulletin is out | Must be confirmed. The address I found is from 2006. |

**Checked in week 2:** all 19,641 cells of the 131 web bulletins and every row of the 5 PDFs match the
CC0 data. One category was filed under a wrong code, and is corrected on loading.

## How far back the history can go

The app said "FY1992 to present", which was not true of its data.

**Found in week 4:** the State Department publishes PDF tables with the history of its Final Action
Dates, for family and employment, in all five country groups. They cover every month from October 1991
to September 2023, with no gaps. **Final Action Dates now start in October 1991.**

| Checked against | Values | Different |
|---|---|---|
| Our data, October 2014 to September 2023 | 7,070 | 7. Six are typing errors in the PDFs. For EB-5 in May 2022, the PDF uses the other of two rows. |
| An independent project, employment, 2003 to 2014 | 3,670 | 2. Original bulletins show that the PDFs are wrong. |
| Eight original bulletins, 2002 to 2013 | 488 | 5. Two are the ones above. |

- So about 1 in 1,000 of the older values may be a typing error. The State Department's site has no
  bulletins from before December 2001, so nothing older was checked. The site must say so.
- We leave out EB-2 Philippines for April 1992. The PDF shows a date five years in the future.
- When a PDF and a bulletin differ, we use the bulletin.

| Table | In the app now | Available now | Possible |
|---|---|---|---|
| Final Action Dates | October 1991 to January 2027 | The same | Nothing earlier. The categories began in October 1991. |
| Dates for Filing | October 2015 to January 2027 | The same | Nothing earlier. The table began in October 2015. |

[koshiyomi/visa-bulletin-tracker](https://github.com/koshiyomi/visa-bulletin-tracker) has employment
dates from about 2003, with gaps. It shows no license, so use it only to check our own work unless its
owner agrees to more. The site will state the true first month for each series.

## Problems found

### Wrong answers shown to people

| # | Problem | Evidence | Fix in week |
|---|---|---|---|
| 1 | **Forecasts are worse than assuming no change.** | Backtest median error 12 months ahead: 350 days, against 273 for no change. One month ahead: 178 against 16. | 10 to 14 |
| 2 | **The "90%" band is far too narrow.** It covers the uncertainty of the trend line, not of a future date. | It held the real date 28% of the time at 1 month and 17% at 12 months. | 10 to 14 |
| 3 | **Forecasts didn't start from the latest cutoff. Fixed.** | EB-2 India's first forecast month is 251 days before the current cutoff. 23 of 46 series drop back more than 30 days. | 10 |
| 4 | **The dates were nine months old. Fixed.** | The app showed EB-2 India at July 15, 2014. The January 2027 cutoff is March 1, 2014, so some people are told they are current when they are not. | 2 |
| 5 | **A priority date equal to the cutoff counts as current.** The bulletin requires an earlier date. | `<=` in the old Predictor, deleted in week 8. **Fixed** in the new one, with a test. | 12 |

### Crashes and missing data

| # | Problem | Evidence | Fix in week |
|---|---|---|---|
| 6 | **The Predictor crashes for 24 of 70 choices**, every one that is Current now. | `NaTType does not support strftime`, for example EB-1 Rest of World. **Fixed:** a test tries every choice. | 12 |
| 7 | **Dates for Filing was missing entirely. Fixed.** | 0 of 8,365 rows. Likely cause: `_classify_table` reads the page's heading instead of the table's, labels both tables Final Action, and the duplicates are dropped. | 2 |
| 8 | **Unreadable cells were saved as "Unavailable", or as a wrong date. Fixed.** | `32JAN18` became January 18, 2032 in `parse_bulletin_date` | 2 |
| 9 | **Some rows overwrote each other or were lost. Fixed.** Examples: EB-4 religious workers and older EB-5 types. | The CC0 data keeps them apart | 2 |
| 10 | **Original bulletins are not kept**, so parsing can't be repeated. | `data/raw/bulletins/` is empty | 4 |

### Phase 2 code that isn't ready

| # | Problem | Fix in week |
|---|---|---|
| 11 | `fetch_uscis_inventory.py` looks at a page that links to I-485 performance data, not the inventory by country and priority date. It was never run. **Replaced** by `inventory.py`. | 11 |
| 12 | `retrogression_flag` and two related features contain the month being predicted. A model would score well in tests and fail in use. **Replaced** by `variables.py`, with a test. | 11 |
| 13 | GDP and recession data are used before they were published. The GDP "lag" is one month, not one quarter. **Replaced** by `economy.py`, which uses the first published numbers. | 11 |
| 14 | Political data misses the October to November 2025 shutdown, and changes presidents on January 1 instead of January 20. 70 rows have no values because the file ends in March 2026. **Replaced** by `events.csv`. | 11 |
| 15 | `cap_calculator.py` has wrong family shares (F4 is 65,000 of 226,000, about 29%, not 10%). It applies the country limit to a whole category, and assumes 140,000 employment visas when FY2026 had 186,317. **Replaced** by `visa_limits.csv`. | 11 |
| 16 | The methodology describes a different model (12 months of changes) from the one in the code (36 months of levels). **Fixed:** rewritten, and a test compares its settings with the code. | 15 |

### Security and upkeep

| # | Problem | Fix in week |
|---|---|---|
| 17 | **A GitHub token was stored in plain text** in this repository's remote address and in the local Claude settings. It is not in any commit, and a test now checks for tokens. Revoke it on GitHub. | 1 |
| 18 | There were no tests, and package versions weren't pinned. **Fixed.** | 1 |
| 19 | `.claude/settings.local.json` wasn't ignored, so a broad commit would have published it. **Fixed.** | 1 |
| 20 | The Phase 2 work existed only on this laptop. **Committed.** `features.csv` is left out: it is rebuilt by a script, and holds the errors in problem 12. | 1 |

## Weekly schedule

### Part 1: Safe data (weeks 1 to 4)

| Week | Starts | Work | Done when |
|---|---|---|---|
| 1 (done) | Jan 4 | Revoke the token and set the remote without one. Fix `.gitignore`. Commit current work. Pin packages. Start tests, and run them on every push. | Tests run on GitHub |
| 2 (done) | Jan 11 | Load the CC0 data. Settle the category codes. Reject unknown rows and unreadable cells. Compare with our data. | Both tables load through January 2027 |
| 3 (built, first week running) | Jan 18 | Daily Action: fetch, check, commit if new. It opens an issue asking you to compare five cells with the official bulletin. It fails loudly if no bulletin has appeared by the 25th. | It runs unattended for a week |
| 4 (done) | Jan 25 | Backup route: parse a bulletin that you saved. Decide how far back to go, from a trial of 10 old bulletins. | A saved bulletin gives the same rows as the CC0 data |

### Part 2: Public site with history (weeks 5 to 8)

| Week | Starts | Work | Done when |
|---|---|---|---|
| 5 (done) | Feb 1 | Page shell from RewildFinder. Export one small JSON file per series. Deploy to Pages without announcing it. | A page loads from Pages |
| 6 (done) | Feb 8 | Dates page: three selectors, a step chart, gaps for Current and Unavailable, and the same data as a table. The address keeps the selection so it can be shared. | All series display |
| 7 (done) | Feb 15 | Latest month: every category and country in one table, with the change since last month. State which table USCIS accepts for filing. | It matches the official bulletin |
| 8 (done) | Feb 22 | First help pages. Test on phones and by keyboard. Delete Streamlit. **Launch 1.** | The site is public without a predictor |

### Part 3: Forecasts that are tested (weeks 9 to 14)

| Week | Starts | Work | Done when |
|---|---|---|---|
| 9 (done early, in week 4) | Mar 1 | Older history: import the PDF tables from October 1991, with the corrections found in week 4. | Each series states its first month |
| 10 (done) | Mar 8 | Test bench: replay each past month using only what was known then. Score no change, average movement, seasonal movement and a corrected OLS. | A published score table |
| 11 (done) | Mar 15 | Other variables, each with its publication date: USCIS inventory by priority date, visa limits, the gap between the two tables, FRED, political events. | No feature uses later information |
| 12 (done) | Mar 22 | Predictor page on the best simple model, not yet linked. Handle Current, Unavailable, equal dates and "beyond five years". | No choice crashes |
| 13 (done) | Mar 29 | Models with more variables: a pooled model for all series, and a separate one for the risk of moving backward. | Scored on the same bench |
| 14 (done) | Apr 5 | Choose the model. Set the ranges from past errors. **Decision point**, below. | The method is frozen, and tests fail if it changes |

### Part 4: Predictor, help and launch (weeks 15 to 20)

| Week | Starts | Work | Done when |
|---|---|---|---|
| 15 (done) | Apr 12 | Finish the help: reading the bulletin, using the predictor, method, track record, limits, sources, questions. | The method page matches the code |
| 16 (done) | Apr 19 | Link the predictor. **Launch 2.** Save each month's forecasts so they can be checked later. | The full site is public |
| 17 (materials ready) | Apr 26 | Ask 5 to 8 people to try it, including someone from India or China with a long wait. | Notes on where they got stuck |
| 18 | May 3 | Fix what they found. Ask an immigration attorney to read the help, if you know one. | No serious problem is open |
| 19 (done) | May 10 | Automatic scorecard: last month's forecast against the real date. Practice a failed update and a manual one. | Both recoveries work |
| 20 | May 17 | Accessibility and speed checks, README, changelog. **Version 1.0.** | A month passes with no work beyond the comparison |

## The predictor

**What it shows**, for a table, category, country and priority date:

- The likely month, and an 80% range such as "between March 2028 and June 2030".
- The chance of being current within 1, 2 and 5 years.
- The chance that the cutoff moves backward in the next 12 months.
- How far off past forecasts were for that series.

**Variables, most promising first.** Each one stays only if it lowers the error on the test bench.

| Variable | Why it may help | Concern |
|---|---|---|
| Past movement and month of the fiscal year | Dates often jump in October and stall by summer | None |
| Dates for Filing minus Final Action | Shows where the State Department expects to go | Starts in 2015 |
| USCIS inventory by priority date | Counts the people ahead in line | Leaves out applicants abroad |
| Yearly visa limits | FY2026 had 46,317 more employment visas than the usual minimum | Known late |
| Presidential proclamations, shutdowns | Recent large moves followed policy changes | Few past examples |
| Unemployment, GDP | More hiring means more petitions, years later | Weak and slow |
| Party control | Discussed earlier | Three changes of president since 2015. A model could learn coincidence. |

**Decision point, week 14.** Publish the richer model only if it beats "no change" and the best simple
model at both 6 and 12 months, and its 80% range holds the real date 75% to 85% of the time. Otherwise
publish the simple model with honest ranges. The Hidden Markov Model and the ensemble in the old plan are
dropped unless the test bench shows a need for them.

Even good forecasts will miss policy changes. F-2A moved almost three years between April 2026 and
January 2027, and nothing in the past dates would have shown that.

**Found in week 10:** the test bench replays every past month. The full table is in
[forecast-scores.md](forecast-scores.md).

| Average days off since October 2015 | 1 month | 6 months | 1 year | 5 years |
|---|---:|---:|---:|---:|
| No change | 50 | 234 | 384 | 1,527 |
| Average speed of the last 10 years | 58 | 226 | 346 | 955 |
| First version (old OLS) | 386 | 1,229 | 1,804 | 7,069 |

- **The first version was far worse than no change.** A few absurd forecasts raise its average, but its middle
  value one year ahead was worse too: 366 days off, against 276.
- **The best simple model is the average speed of the last 10 years**, or the slope of a line through them,
  which scores about the same. Since 2015, no change was as good or better up to 3 months ahead.
- **The lead over no change is certain only for longer forecasts.** One year ahead it was 10% better since
  2015, but that could be luck. Five years ahead it was 37% better.
- **The usual October jumps and summer stalls don't help** when they are taken from the last 10 years.
- **Even the best one is about a year off, one year ahead.** The ranges must be wide.
- The bench scores the cutoff in a given month. The Predictor answers another question, the month in which a
  priority date is reached. Week 12 must score that too.

**Found in week 11:** [variables.py](../src/models/variables.py) gives every past cutoff the 13 variables
that were public before its bulletin was written. A test removes everything that came out later and checks
that nothing changes. Week 13 decides which ones help.

- **The best new source is the number of people waiting, by priority date.** USCIS has 52 usable reports. They
  cover employment categories only, and we found none from November 2019 to January 2024. So this
  variable is missing from December 2020 to July 2024, and always for family categories.
- **The yearly visa limit is usually stated in September**, when the fiscal year is almost over. Only for 2021
  and 2023 did a bulletin say it early.
- **Politics gives few examples to learn from.** There were 3 changes of president since 2015. The pandemic,
  the worldwide pause on visas and the highest unemployment all fell in 2020, so a model can't tell them apart.
- **Family forecasts gain the least**, because only the gap, the economy and politics apply to them.
- The new files are updated by hand for now. Week 14 adds those that the chosen model needs to the daily update.

**Found in week 12:** the Predictor page is at `/predictor/`. No page links to it, and it asks search engines to
leave it out. [wait-scores.md](wait-scores.md) has the test of its ranges, made by `src/models/wait.py`.

- **The answer is a range of months.** The first guess is the average speed of the last 10 years. Past guesses
  of about the same length then show how much sooner or later the real month came. This already does part of week 14.
- **On past data the real month was inside the range 85% of the time for Final Action Dates and 76% for Dates
  for Filing.** The goal for week 14 is 75 to 85%. But it was only 56% for ranges made in fiscal year 2022, when many
  cutoffs stopped or moved back.
- **The ranges are wide.** A first guess of 12 months becomes 3 to 42 months. Week 13 should try to make them
  narrower without making them wrong more often.
- **The other simple methods do no better on this question.** The speed of 3 years, or a trend line of 10
  years, was off by about as much.
- The first test let past ranges see a little of the future. Two countries with the same date counted as one only if
  they stayed the same later. This is corrected, and a test now compares the ranges with ones made from older data.

**Found in week 13:** one model for all series, made of small decision trees, beats both simple methods. The full
scores are in [model-scores.md](model-scores.md), made by `src/models/pooled.py`.

| Average days off since October 2015 | 1 month | 6 months | 1 year | 5 years |
|---|---:|---:|---:|---:|
| No change | 50 | 234 | 384 | 1,527 |
| Average speed of the last 10 years | 58 | 226 | 346 | 955 |
| Pooled model | 49 | 201 | 315 | 742 |

- **It meets the first condition of week 14.** At 6 and 12 months it is 9% to 18% better than each simple method,
  and the ranges for luck stay below 1. It was better before 2015 too.
- **It is still about 10 months off, one year ahead.** At 1 month it is no better than no change.
- **The other variables don't help.** People waiting, visa limits, the economy and politics change the error by
  3% at most, in both directions. The economy makes it slightly worse. So the model uses the past dates only, and
  the daily update needs no new files.
- **For the risk of moving backward, counting is best.** How often it happened in the same table and category over the last 15
  years has an 18% lower error than one rate for all. The tree model is no better than one rate for all.
- **In a trial, the pooled model helped the Predictor's ranges a little.** They held the real month as often and were as
  wide, but the real month was closer to them when it fell outside. A score of both width and misses was about 9% better.
  Week 14 should build this properly.
- The settings of the trees were chosen once and not tuned, so that the scores stay honest. But we chose the inputs
  after seeing scores from the same years. New bulletins are the real test.

**Decided in week 14: the Predictor uses the pooled model.** It meets both conditions of the decision point:

| Condition | Result since October 2015 |
|---|---|
| Better than both simple methods at 6 and 12 months | 9% to 18% fewer days off |
| The 80% range holds the real month 75% to 85% of the time | 83% for both tables together |

- **By table it is 86% for Final Action Dates and 76% for Dates for Filing.** The first is a little above the goal, so those
  ranges are slightly too wide. We did not adjust them, because that would fit the test and not the future.
- **The ranges are as wide as before, but better placed.** A score of width and misses is 11% better than with the average speed.
  Only 61% of the ranges made in fiscal year 2022 held the real month.
- **The page also shows** the chance within 1, 2 and 5 years, the chance that the cutoff moves back within a year, and how far
  off the model was for that cutoff one year ahead.
- **Chances within 1 year were about right. Those within 5 years were too hopeful:** where we gave 25% to 90%, the average was
  69% and 56% came true. The page says so.
- **The test of week 12 had a mistake.** It also asked about priority dates in the future, which nobody could have. And it stopped
  at 7 years after the cutoff, while many priority dates are later than that. Both are corrected. So "38% of the
  dates without a range were reached within 5 years" was wrong. With the pooled model it is 7%.
- **The method is frozen.** `tests/test_frozen.py` runs it on made-up bulletins and fails if an answer or a setting changes. It also
  says how to change the method on purpose.
- The model is made again each October, as in the test. The daily update needs no other data.

**Done in week 15: the help is finished.**

- **The Predictor has its own help page**, at `/help/predictor/`: how to read the answer, how it is made, how good it was, what it
  can't know, and questions. Only the Predictor links to it until week 16.
- **The main help page** now also explains how to read the official bulletin, and that some people can use the country where
  their husband or wife was born.
- **[methodology.md](methodology.md) is new** and describes the method in the code, with every setting.
- **Tests keep them true.** They compare the settings with the code, the scores in the help with the reports, and the example in
  the help with the forecast. The example can only be checked while January 2027 is the latest bulletin.
- **After a new run of the reports**, copy the new numbers into the help. A test fails until this is done.

**Done in week 16: Launch 2.**

- **Every page links to the Predictor**, and search engines may list it. The Dates page opens it with the same category and country.
- **The Predictor shows pictures**, above the table with the same numbers: the range on a timeline, the chances as dots, and the
  cutoff's last 10 years with the priority date. `site/pictures.js` draws them.
- **Each month's forecasts are saved** in `data/forecasts/`, by the daily update. A saved month is never changed, so the record shows
  what people were told. It starts with January 2027, and that file is the same as what the site showed.
- **The February bulletin is the first real test** of the forecasts, and of saving them automatically.
- Week 19 compares the saved forecasts with the real dates.

**Ready in week 17:** [user-test.md](user-test.md) has the invitation, ten tasks with their answers, a notes sheet, and rules for what to
fix. The tests themselves need you. Notes about people stay out of this public repository.

**Done in week 19, before week 18, because it doesn't depend on the tests with people:**

- **The [scorecard](scorecard.md) makes itself.** With each new bulletin, the daily update compares it with all saved forecasts. The
  issue "Check the (month) bulletin" says in one sentence how good last month's forecasts were. The first result comes with the
  February bulletin.
- **The update was practiced on a copy**, with the real steps and a made-up February bulletin. Only GitHub itself was replaced.

| Practiced | Result |
|---|---|
| The source has an unknown category | Nothing saved, and an issue opens |
| A test fails after the new bulletin was read | Nothing saved, and an issue opens |
| The next day the source is right | February is saved, and the failure issue closes itself |
| The source is gone, and the page is saved by hand | February is saved, with exactly the same files |

- **Not practiced:** saving to `main` from GitHub itself. The rules of `main` allow it, but it happens for the first time with the
  February bulletin.

## If time runs short

Cut in this order: older history (week 9), party control and FRED (week 11), the richer model (week 13).
Do not cut the test bench, the data checks or the help.

## Decisions made

1. **Older history:** show employment history before 2014 even if family dates can't be found, if the
   week 4 trial goes well.
2. **Monthly check:** you compare about five cells with the official bulletin each month.
3. **Pace:** one work session and one review a week.
4. **Address:** `k-bsub.github.io/greencard-compass` unless you choose a custom domain, which costs a
   little each year.
