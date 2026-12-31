# How good are the Predictor's ranges?

Made by `python -m src.models.wait --write` from the bulletins up to 2027-01.
Don't edit it by hand.

The Predictor says when the cutoff may pass a priority date, as a range. The goal is that the real
month falls inside the range 8 times in 10. This page tests that on the past: each fiscal year since
October 2015 got the ranges that could be made at its start. [wait.py](../src/models/wait.py) explains the method.

## Where the real month fell

| | Inside | Sooner | Later | Cases |
|---|---:|---:|---:|---:|
| **Final Action Dates** | 85% | 3% | 12% | 34,474 |
| **Dates for Filing** | 76% | 3% | 21% | 17,593 |
| First guess of 1 to 3 months | 83% | 0% | 17% | 15,971 |
| First guess of 4 to 6 months | 81% | 0% | 19% | 8,096 |
| First guess of 7 to 12 months | 76% | 3% | 21% | 8,070 |
| First guess of 13 to 24 months | 74% | 5% | 21% | 7,261 |
| First guess of 25 to 36 months | 84% | 7% | 9% | 3,697 |
| First guess of 37 to 60 months | 91% | 9% | 0% | 4,484 |
| First guess of 61 to 120 months | 93% | 7% | 0% | 4,488 |
| Made in fiscal year 2016 | 91% | 5% | 4% | 4,311 |
| Made in fiscal year 2017 | 91% | 6% | 3% | 4,704 |
| Made in fiscal year 2018 | 93% | 3% | 4% | 4,326 |
| Made in fiscal year 2019 | 88% | 4% | 8% | 7,869 |
| Made in fiscal year 2020 | 88% | 4% | 8% | 8,262 |
| Made in fiscal year 2021 | 71% | 2% | 27% | 7,035 |
| Made in fiscal year 2022 | 56% | 2% | 41% | 5,427 |
| Made in fiscal year 2023 | 69% | 1% | 31% | 5,089 |
| Made in fiscal year 2024 | 91% | 0% | 8% | 3,686 |
| Made in fiscal year 2025 | 96% | 0% | 4% | 1,358 |

"Later" is counted only where the range ends within 5 years. Cases overlap a lot, because months
next to each other share the same events. So single years can be far from 8 in 10.

## The ranges now

| First guess | 1 in 10 sooner than | Middle | 1 in 10 later than |
|---|---:|---:|---:|
| 3 months | 1 month | 4 months | 23 months |
| 6 months | 1 month | 7 months | 30 months |
| 12 months | 3 months | 12 months | 42 months |
| 24 months | 4 months | 21 months | over 5 years |
| 36 months | 6 months | 31 months | over 5 years |
| 60 months | 11 months | 49 months | over 5 years |
| 120 months | 16 months | over 5 years | over 5 years |

A first guess of more than 10 years gets no range. Since October 2015, 38% of those
dates were reached within 5 years after all.
