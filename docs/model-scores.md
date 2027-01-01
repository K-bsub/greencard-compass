# Does a richer model do better?

Made by `python -m src.models.pooled --write` from the bulletins up to 2027-01.
Don't edit it by hand.

The pooled model learns from all series together. [pooled.py](../src/models/pooled.py) explains it. The rules are
those of [forecast-scores.md](forecast-scores.md). Each fiscal year is forecast by a model that only learned
from what had happened when that year began.

## Until September 2015

**Average days off** (the best in bold)

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | 82 | 213 | 337 | 441 | 696 | 945 | 1,448 |
| Average speed, 10 years | 75 | 187 | 288 | 348 | 481 | 593 | 839 |
| Pooled model | **69** | **175** | **271** | **332** | **475** | **590** | **792** |

**Middle value of the days off** (the best in bold)

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | 22 | 84 | 181 | 311 | 553 | 808 | 1,369 |
| Average speed, 10 years | 16 | 46 | 92 | **166** | **300** | **403** | 692 |
| Pooled model | **11** | **40** | **90** | 174 | 310 | 420 | **585** |

**Average days off of the pooled model, divided by those of a simple method.** Below 1 is better. If the
range includes 1, the difference could be luck.

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| Against no change | 0.85 (0.81 to 0.87) | 0.82 (0.78 to 0.86) | 0.80 (0.77 to 0.84) | 0.75 (0.73 to 0.79) | 0.68 (0.65 to 0.72) | 0.62 (0.58 to 0.66) | 0.55 (0.51 to 0.59) |
| Against average speed, 10 years | 0.92 (0.90 to 0.93) | 0.93 (0.91 to 0.96) | 0.94 (0.92 to 0.97) | 0.95 (0.94 to 0.97) | 0.99 (0.95 to 1.03) | 0.99 (0.96 to 1.03) | 0.94 (0.87 to 1.02) |

## Since October 2015

**Average days off** (the best in bold)

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | 50 | 135 | 234 | 384 | 665 | 955 | 1,527 |
| Average speed, 10 years | 58 | 138 | 226 | 346 | 546 | 748 | 955 |
| Pooled model | **49** | **119** | **201** | **315** | **473** | **608** | **742** |

**Middle value of the days off** (the best in bold)

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | **0** | 54 | 132 | 276 | 536 | 839 | 1,386 |
| Average speed, 10 years | 26 | 72 | 130 | 228 | 417 | 546 | 804 |
| Pooled model | 8 | **44** | **94** | **200** | **341** | **440** | **605** |

**Average days off of the pooled model, divided by those of a simple method.** Below 1 is better. If the
range includes 1, the difference could be luck.

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| Against no change | 0.98 (0.90 to 1.06) | 0.88 (0.81 to 0.95) | 0.86 (0.79 to 0.94) | 0.82 (0.72 to 0.93) | 0.71 (0.60 to 0.84) | 0.64 (0.53 to 0.76) | 0.49 (0.43 to 0.55) |
| Against average speed, 10 years | 0.86 (0.82 to 0.89) | 0.86 (0.83 to 0.90) | 0.89 (0.85 to 0.93) | 0.91 (0.86 to 0.98) | 0.87 (0.82 to 0.91) | 0.81 (0.78 to 0.85) | 0.78 (0.75 to 0.80) |

## Do the other variables help?

Each group was added to the pooled model. The numbers are its average days off, divided by those of the pooled
model without it, since October 2015.

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| People waiting, visa limits, gap | 1.00 (0.99 to 1.00) | 1.00 (1.00 to 1.01) | 1.00 (0.99 to 1.01) | 0.99 (0.97 to 1.01) | 1.00 (0.98 to 1.01) | 1.01 (0.99 to 1.02) | 1.00 (0.99 to 1.00) |
| Economy | 1.00 (1.00 to 1.00) | 1.01 (1.00 to 1.02) | 1.01 (1.00 to 1.03) | 1.02 (1.00 to 1.04) | 1.03 (1.01 to 1.06) | 1.02 (1.01 to 1.04) | 1.00 (0.99 to 1.02) |
| Politics | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.01) | 1.00 (0.99 to 1.00) | 0.99 (0.99 to 1.00) | 0.99 (0.98 to 0.99) | 1.02 (1.01 to 1.04) | 1.01 (0.99 to 1.03) |
| All of them | 1.00 (1.00 to 1.00) | 1.01 (1.00 to 1.02) | 1.01 (0.99 to 1.03) | 1.00 (0.98 to 1.03) | 1.01 (0.99 to 1.04) | 1.03 (1.01 to 1.05) | 1.01 (0.99 to 1.03) |

## How likely is a move backward within a year?

This counts an earlier date, or no visas at all, in one of the next 12 bulletins. [risk.py](../src/models/risk.py)
explains the four ways to give a chance. The error is the average of (chance - what happened)², where what
happened is 1 or 0. Lower is better. All since October 2015.

|  | Error | Divided by the first |
|---|---:|---:|
| Every cutoff the same | 0.131 |  |
| By table and kind | 0.115 | 0.88 (0.84 to 0.93) |
| By table and category | 0.107 | 0.82 (0.76 to 0.88) |
| Trees | 0.135 | 1.03 (0.96 to 1.11) |

**The average chance given, and how often it happened**

|  | By table and kind | By table and category | Trees | It happened | Cases |
|---|---:|---:|---:|---:|---:|
| Employment, Final Action Dates | 38% | 38% | 31% | 35% | 1,604 |
| Family, Final Action Dates | 15% | 15% | 20% | 7% | 1,780 |
| Employment, Dates for Filing | 22% | 22% | 22% | 17% | 1,029 |
| Family, Dates for Filing | 5% | 5% | 14% | 0% | 1,215 |
