# How good are the Predictor's ranges?

Made by `python -m src.models.wait --write` from the bulletins up to 2027-01.
Don't edit it by hand.

The Predictor says when the cutoff may pass a priority date, as a range. The goal is that the real
month falls inside the range 8 times in 10. This page tests that on the past: each fiscal year since
October 2015 got the ranges that could be made at its start. [wait.py](../src/models/wait.py) explains the method.

## Where the real month fell

| | Inside | Sooner | Later | Cases |
|---|---:|---:|---:|---:|
| **Both tables** | 83% | 4% | 13% | 50,450 |
| **Final Action Dates** | 86% | 4% | 10% | 33,206 |
| **Dates for Filing** | 76% | 4% | 19% | 17,244 |
| First guess of 1 to 3 months | 88% | 0% | 12% | 14,137 |
| First guess of 4 to 6 months | 80% | 4% | 16% | 8,315 |
| First guess of 7 to 12 months | 75% | 6% | 19% | 8,446 |
| First guess of 13 to 24 months | 73% | 6% | 21% | 8,015 |
| First guess of 25 to 36 months | 84% | 7% | 9% | 3,478 |
| First guess of 37 to 60 months | 95% | 5% | 0% | 3,727 |
| First guess of 61 to 120 months | 95% | 5% | 0% | 4,332 |
| Made in fiscal year 2016 | 91% | 5% | 4% | 4,118 |
| Made in fiscal year 2017 | 94% | 4% | 3% | 4,225 |
| Made in fiscal year 2018 | 93% | 3% | 4% | 4,073 |
| Made in fiscal year 2019 | 92% | 3% | 5% | 7,746 |
| Made in fiscal year 2020 | 83% | 9% | 8% | 7,924 |
| Made in fiscal year 2021 | 76% | 2% | 22% | 6,755 |
| Made in fiscal year 2022 | 61% | 2% | 37% | 5,361 |
| Made in fiscal year 2023 | 72% | 2% | 26% | 5,226 |
| Made in fiscal year 2024 | 87% | 5% | 8% | 2,982 |
| Made in fiscal year 2025 | 95% | 0% | 5% | 1,432 |
| Made in fiscal year 2026 | 90% | 0% | 10% | 608 |

"Later" is counted only where the range ends within 5 years. Cases overlap a lot, because months
next to each other share the same events. So single years can be far from 8 in 10.

## Against the simple method

The same 44,776 cases, with the first guess from each method. "Over 5 years" counts as 61 months.
The score adds the width of the range and 10 times the months by which it missed. Lower is better.

| First guess from | Inside | Width | Middle off by | Score |
|---|---:|---:|---:|---:|
| Average speed, 10 years | 82% | 26 months | 11.0 months | 53 |
| Pooled model | 83% | 26 months | 9.9 months | 47 |

The score of the pooled model is 0.89 times that of the simple method (0.85 to 0.94). If the range
includes 1, the difference could be luck.

## Were the chances right?

The average chance that was given, how often the date was really reached by then, and the number of cases.

| Chance given | Within 1 year | Within 2 years | Within 5 years |
|---|---:|---:|---:|
| 0% to 10% | 6%, 3% (10,811) | 8%, 4% (2,709) | too few |
| 10% to 25% | 18%, 15% (9,258) | 17%, 11% (5,562) | too few |
| 25% to 50% | 37%, 37% (14,393) | 39%, 30% (7,826) | 39%, 25% (1,877) |
| 50% to 75% | 63%, 58% (11,666) | 63%, 60% (9,073) | 64%, 45% (3,378) |
| 75% to 90% | 83%, 76% (13,076) | 84%, 76% (10,970) | 84%, 75% (5,028) |
| 90% to 100% | 94%, 91% (11,611) | 95%, 91% (24,591) | 97%, 98% (25,431) |

## The ranges now

| First guess | 1 in 10 sooner than | Middle | 1 in 10 later than |
|---|---:|---:|---:|
| 3 months | 1 month | 3 months | 15 months |
| 6 months | 1 month | 6 months | 25 months |
| 12 months | 2 months | 11 months | 36 months |
| 24 months | 5 months | 20 months | 56 months |
| 36 months | 7 months | 29 months | over 5 years |
| 60 months | 15 months | 50 months | over 5 years |
| 120 months | 37 months | over 5 years | over 5 years |

A first guess of more than 10 years gets no range. Since October 2015, 7% of those
dates were reached within 5 years after all.
