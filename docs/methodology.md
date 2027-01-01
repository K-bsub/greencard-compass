# How the forecasts are made

This describes the method of the Predictor since week 14 (December 2026). The method is frozen: a test fails if an answer
or a setting changes. Another test compares the settings on this page with the code.

The [help page](https://k-bsub.github.io/greencard-compass/help/predictor/) explains the same in simpler words.

## The question

A visitor gives a category, a country and a priority date. In which month will the cutoff be later than that date?

The answer is a range of months, for each of the two tables. A date counts as reached in the first month when the cutoff is
later than it, or when the category is Current. The cutoff may still move back after that.

## The data

Only the cutoff dates are used: Final Action Dates since October 1991, and Dates for Filing since October 2015.
[data-sources.md](data-sources.md) says where they come from. A "cutoff" here means one table, category and country.

## Step 1: one model for all cutoffs

[pooled.py](../src/models/pooled.py) forecasts how far a cutoff moves in 1, 3, 6, 12, 24, 36 and 60 months, with one
model for each. The models are sets of small decision trees (gradient boosting, `HistGradientBoostingRegressor` in
scikit-learn).

- **They learn a correction.** The forecast is the average speed of the last 10 years, plus what the trees add or take away.
- **They learn from all cutoffs together**, so that a new one can use what happened to others.
- **They minimize absolute errors**, so that a few jumps of many years don't decide everything.
- **Countries that share one date count once.**
- **A cutoff can't be later than its own bulletin**, so no forecast is.
- **A cutoff needs 3 years of history.** Without it there is no forecast.
- **They are made again each October**, from what had happened by then. The bulletins that follow change what goes into the
  models, but not the models.

The models know this about each cutoff:

| Name | What it is |
|---|---|
| `speed_1` | Days a month, on average over the last year |
| `speed_3` | The same for 3 years |
| `speed_10` | The same for 10 years |
| `move_1` | Days moved in the last month |
| `move_6` | Days a month over the last 6 months |
| `below` | Days under the highest cutoff of the last 5 years. Above 0 after a move backward. |
| `still` | Months since the cutoff last moved |
| `back` | The share of the last 36 bulletins in which the cutoff moved backward |
| `age` | Days from the cutoff to the bulletin |
| `fiscal_month` | 0 is October, when a new year's visas start |
| `employment` | 1 for employment categories, 0 for family |
| `filing` | 1 for Dates for Filing, 0 for Final Action Dates |

## Step 2: a first guess of the wait

[wait.py](../src/models/wait.py) draws straight lines between the seven forecasts. After 60 months the line goes on at the
average speed of those 60 months. The line never falls. The first guess is the first month in which it has passed the
priority date.

## Step 3: a range from past guesses

The same guess is made for every month since October 2000 and for priority dates from 15 days to 14 years after
the cutoff. Each one is compared with the real wait.

- **A guess learns from guesses of about the same length:** up to 1.5 times shorter or longer, from the last 15 years. Their
  waits are first scaled to its own length.
- **The range goes from the wait that 1 in 10 stayed under to the one that 9 in 10 stayed under.** The middle is the wait
  that half stayed under.
- **The chances** within 1, 2 and 5 years are the shares of the same waits that had ended by then.
- **Waits that have not ended yet count too**, as longer than so far (Kaplan-Meier). Leaving them out would make waits look
  shorter than they are.
- **A priority date further back in line never gets an earlier answer.**
- Months more than 5 years away are not shown. A first guess of more than 10 years gets no range.

Unlike the models, the ranges are made again with each bulletin.

## The chance of moving back

[risk.py](../src/models/risk.py) counts. In the last 15 years, how often did a cutoff of the same table and category have
an earlier date, or no visas at all, in one of the next 12 bulletins? Categories with few months are pulled toward the average of
their table and kind (employment or family), as if that average had given them 2 more years. A model of trees was no better than one
rate for all.

## How it is tested

- **Each past month is replayed** with only what was known then. The models, the ranges and the chances for one fiscal year are
  made from what had happened by its first month.
- **Months next to each other share the same events.** So the ranges for luck in the reports draw whole fiscal years again and
  again, not single forecasts.
- **New bulletins are the real test.** [save_forecast.py](../src/pipeline/save_forecast.py) keeps each month's forecasts since January
  2027 in `data/forecasts/`, and never changes them. The [scorecard](scorecard.md) compares them with the real dates.

| Report | What it says |
|---|---|
| [forecast-scores.md](forecast-scores.md) | How far off simple forecasts are |
| [model-scores.md](model-scores.md) | The pooled model against them, the other variables, and the risk of moving back |
| [wait-scores.md](wait-scores.md) | How often the real month was inside the range, and whether the chances were right |

## Known weaknesses

- **It can't foresee new laws, rules or pauses.**
- **Ranges fail together.** Only 61% of those made in fiscal year 2022 held the real month, because many cutoffs stopped at once.
- **Ranges are a little too wide for Final Action Dates (86% inside) and a little too narrow for Dates for Filing (76%).** The
  goal is 80%. We did not adjust them, because that would fit the test and not the future.
- **Chances within 5 years were too hopeful.** Where we gave 25% to 90%, the average was 69% and 56% came true.
- **We chose the inputs after seeing scores from the same years.** The settings of the trees were chosen once and not tuned. Only new
  bulletins are a fully fair test.
- **Dates for Filing began in October 2015**, so its record is short. Ranges for both tables are learned together.

## What we tried and left out

| Idea | Result |
|---|---|
| People waiting by priority date, yearly visa limits, the gap between the two tables | No better |
| Unemployment and economic growth | Slightly worse |
| President, Congress, shutdowns, pauses on visas | No better |
| The usual October jumps and summer stops | Worse than an average speed |
| A trend line per cutoff with a 36-month window (the first version) | Far worse than assuming no change |
| ARIMAX, a Hidden Markov Model, a limit by yearly visas, an average of several models (the plan of February 2026) | Not built. The pooled model met the goal without them. |

## Settings

The names are those in `src/models/`.

| Setting | Value | What it does |
|---|---|---|
| `bench.HORIZONS` | 1, 3, 6, 12, 24, 36, 60 | Months ahead that are forecast |
| `bench.HISTORY` | 36 | Months of history that a cutoff needs |
| `bench.RECENT` | October 2015 | Scores start here |
| `pooled.SINCE` | October 2000 | The first month that is replayed |
| `pooled.LEAST` | 300 | Past examples that a model needs |
| `pooled.TREES.max_iter` | 120 | Trees in a model |
| `pooled.TREES.learning_rate` | 0.05 | How much each tree may correct |
| `pooled.TREES.max_leaf_nodes` | 8 | Groups that one tree can make |
| `pooled.TREES.l2_regularization` | 10 | Pulls small groups toward no correction |
| `pooled.TREES.random_state` | 0 | Makes every run the same |
| `risk.AHEAD` | 12 | Months in which a move back counts |
| `risk.YEARS` | 15 | Years that are counted |
| `risk.PULL` | 24 | Months that the wider group adds |
| `wait.GAPS` | 15, 30, 61, 91, 137, 182, 274, 365, 548, 730, 1095, 1461, 1826, 2557, 3653, 5114 | Days from the cutoff to the priority dates that are replayed |
| `wait.SPEED_YEARS` | 10 | Years of the average speed that the page shows |
| `wait.LEARN_YEARS` | 15 | Years of past guesses that are used |
| `wait.LONGEST_GUESS` | 120 | Months. A longer guess gets no range. |
| `wait.HORIZON` | 60 | Months. Later than that is only called "later". |
| `wait.SHARES` | 0.1, 0.5, 0.9 | The start, middle and end of the range |
| `wait.WITHIN` | 12, 24, 60 | Months for which a chance is given |
| `wait.ALIKE` | 1.5 | How different in length a guess may be to learn from it |
| `wait.LEAST` | 50 | Past guesses that a range needs |

Each tree group also needs 150 past examples, or an eighth of all of them if that is less.

## To change the method

`tests/test_frozen.py` says how: score the change first, write in the [plan](plan-20-weeks.md) why it is better, save the new
answers, and then update this page and the help.
