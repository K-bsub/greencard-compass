# How far off are simple forecasts?

Made by `python -m src.models.bench --write` from the bulletins up to 2027-01.
Don't edit it by hand.

For every past month, each method got the bulletins up to that month and no later ones. Its forecasts
were then compared with the bulletins that followed. The methods are in [simple.py](../src/models/simple.py).

- A forecast needs a series with 3 years behind it and a date in its latest bulletin.
- Countries that share one date count once.
- A forecast can't be later than the bulletin's own month, because no cutoff can.
- A forecast is in the earlier period only if it also ended there.

The scores leave out later bulletins that were Current or Unavailable, because they have no date to
compare with. This is how many there were:

|  | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No date later on | 2% | 4% | 6% | 7% | 9% | 10% | 11% |

## Until September 2015

**Average days off** (the best in bold)

| Method | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | 69 | 180 | 291 | 404 | 651 | 885 | 1,360 |
| Average speed, 3 years | 64 | 159 | 254 | 333 | 483 | 614 | 885 |
| Average speed, 10 years | **63** | 156 | 245 | 314 | 455 | 581 | 823 |
| Seasonal, 10 years | 84 | 190 | 279 | 341 | 510 | 663 | 948 |
| Trend line, 3 years | 65 | 161 | 255 | 334 | 488 | 618 | 865 |
| Trend line, 10 years | **63** | **155** | **240** | **303** | **428** | **540** | **757** |
| First version (old OLS) | 299 | 548 | 940 | 1,100 | 1,858 | 2,447 | 6,044 |

**Middle value of the days off** (the best in bold)

| Method | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | 21 | 75 | 160 | 289 | 518 | 760 | 1,247 |
| Average speed, 3 years | **16** | 47 | 89 | 160 | 286 | **363** | **571** |
| Average speed, 10 years | **16** | 45 | 85 | 153 | 280 | 391 | 637 |
| Seasonal, 10 years | 25 | 72 | 129 | 182 | 324 | 438 | 710 |
| Trend line, 3 years | 17 | 49 | 96 | 172 | 314 | 398 | 599 |
| Trend line, 10 years | **16** | **43** | **83** | **150** | **267** | 373 | 621 |
| First version (old OLS) | 98 | 124 | 163 | 220 | 343 | 430 | 656 |

**Average days off, divided by those of no change.** Below 1 is better than no change. The range
shows how much it could be luck: if it includes 1, the difference is not certain.

| Method | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| Average speed, 3 years | 0.93 (0.90 to 0.95) | 0.89 (0.85 to 0.92) | 0.87 (0.82 to 0.92) | 0.82 (0.76 to 0.88) | 0.74 (0.68 to 0.82) | 0.69 (0.64 to 0.75) | 0.65 (0.57 to 0.72) |
| Average speed, 10 years | 0.92 (0.89 to 0.94) | 0.87 (0.84 to 0.89) | 0.84 (0.80 to 0.87) | 0.78 (0.74 to 0.82) | 0.70 (0.66 to 0.74) | 0.66 (0.62 to 0.70) | 0.60 (0.58 to 0.64) |
| Seasonal, 10 years | 1.22 (1.13 to 1.32) | 1.06 (0.98 to 1.14) | 0.96 (0.90 to 1.02) | 0.84 (0.80 to 0.89) | 0.78 (0.72 to 0.84) | 0.75 (0.71 to 0.79) | 0.70 (0.65 to 0.74) |
| Trend line, 3 years | 0.94 (0.91 to 0.97) | 0.90 (0.86 to 0.93) | 0.88 (0.83 to 0.92) | 0.83 (0.77 to 0.88) | 0.75 (0.69 to 0.82) | 0.70 (0.64 to 0.75) | 0.64 (0.56 to 0.70) |
| Trend line, 10 years | 0.92 (0.89 to 0.94) | 0.86 (0.83 to 0.88) | 0.82 (0.78 to 0.86) | 0.75 (0.71 to 0.79) | 0.66 (0.62 to 0.69) | 0.61 (0.58 to 0.64) | 0.56 (0.54 to 0.58) |
| First version (old OLS) | 4.34 (3.28 to 5.65) | 3.05 (1.79 to 4.65) | 3.23 (1.53 to 5.44) | 2.72 (1.17 to 4.78) | 2.85 (0.78 to 5.38) | 2.77 (0.72 to 5.42) | 4.44 (0.65 to 8.84) |

## Since October 2015

**Average days off** (the best in bold)

| Method | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | **50** | **135** | 234 | 384 | 665 | 955 | 1,527 |
| Average speed, 3 years | 58 | 143 | 238 | 381 | 625 | 876 | 1,107 |
| Average speed, 10 years | 58 | 138 | **226** | **346** | **546** | **748** | **955** |
| Seasonal, 10 years | 72 | 164 | 254 | 360 | 561 | 764 | 961 |
| Trend line, 3 years | 59 | 145 | 241 | 389 | 645 | 918 | 1,137 |
| Trend line, 10 years | 58 | 139 | 227 | 349 | 547 | 770 | 963 |
| First version (old OLS) | 386 | 737 | 1,229 | 1,804 | 2,855 | 3,567 | 7,069 |

**Middle value of the days off** (the best in bold)

| Method | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| No change | **0** | **54** | 132 | 276 | 536 | 839 | 1,386 |
| Average speed, 3 years | 23 | 69 | **128** | 251 | 461 | 601 | 843 |
| Average speed, 10 years | 26 | 72 | 130 | **228** | **417** | 546 | 804 |
| Seasonal, 10 years | 28 | 84 | 153 | 245 | 436 | **545** | **789** |
| Trend line, 3 years | 23 | 67 | 132 | 256 | 469 | 627 | 832 |
| Trend line, 10 years | 27 | 74 | 135 | 236 | 418 | 569 | 810 |
| First version (old OLS) | 142 | 185 | 246 | 366 | 529 | 678 | 886 |

**Average days off, divided by those of no change.** Below 1 is better than no change. The range
shows how much it could be luck: if it includes 1, the difference is not certain.

| Method | 1 month | 3 months | 6 months | 1 year | 2 years | 3 years | 5 years |
|---|---:|---:|---:|---:|---:|---:|---:|
| Average speed, 3 years | 1.16 (1.06 to 1.27) | 1.05 (0.96 to 1.16) | 1.02 (0.91 to 1.15) | 0.99 (0.83 to 1.17) | 0.94 (0.76 to 1.14) | 0.92 (0.73 to 1.13) | 0.73 (0.58 to 0.88) |
| Average speed, 10 years | 1.15 (1.04 to 1.27) | 1.02 (0.93 to 1.13) | 0.97 (0.86 to 1.09) | 0.90 (0.76 to 1.07) | 0.82 (0.68 to 0.99) | 0.78 (0.64 to 0.94) | 0.63 (0.54 to 0.73) |
| Seasonal, 10 years | 1.43 (1.31 to 1.58) | 1.21 (1.11 to 1.32) | 1.09 (0.97 to 1.21) | 0.94 (0.79 to 1.11) | 0.84 (0.70 to 1.01) | 0.80 (0.64 to 0.97) | 0.63 (0.55 to 0.72) |
| Trend line, 3 years | 1.18 (1.08 to 1.30) | 1.07 (0.96 to 1.19) | 1.03 (0.91 to 1.17) | 1.01 (0.83 to 1.22) | 0.97 (0.77 to 1.19) | 0.96 (0.73 to 1.22) | 0.74 (0.59 to 0.92) |
| Trend line, 10 years | 1.16 (1.04 to 1.29) | 1.03 (0.92 to 1.15) | 0.97 (0.85 to 1.11) | 0.91 (0.75 to 1.09) | 0.82 (0.67 to 1.00) | 0.81 (0.64 to 0.98) | 0.63 (0.54 to 0.73) |
| First version (old OLS) | 7.71 (4.85 to 10.29) | 5.45 (2.12 to 8.60) | 5.26 (1.46 to 9.19) | 4.70 (1.14 to 8.69) | 4.29 (1.04 to 9.76) | 3.73 (0.78 to 8.35) | 4.63 (0.68 to 10.05) |

The ranges draw whole fiscal years again and again, because months next to each other share the same
events. For 3 and 5 years ahead they are still too narrow, because those forecasts overlap for longer.
