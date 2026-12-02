# Data notes

## Main prepared tables

| File | Contents |
| --- | --- |
| `gdp_country.csv` | Economy-year observations for 2000–2024, with four WDI indicators and derived measures. |
| `gdp_world.csv` | The WDI world aggregate by year, kept separate from economy-level records. |
| `gdp_region_median.csv` | Regional medians of annual real GDP growth and per-capita growth, with observed counts. |
| `gdp_recovery.csv` | Real GDP recovery index from 2019 through 2024 for economies with a valid 2019 baseline, plus the World aggregate. |
| `gdp_missing.csv` | Missing counts and percentages by indicator and year, using 217 economies as the denominator. |
| `gdp_country_matched.csv` | Economy-year records with a flag identifying economies observed in both 2020 and 2024. |
| `gdp_growth_change.csv` | Growth in 2020 and 2024, their percentage-point difference, and the map classification band. |
| `va/*.csv` | SAS Visual Analytics support tables, including selected-year, ranking, map, and recovery subsets. |

## Derived measures

- `GDP_Billions` is current-dollar GDP divided by one billion.
- `Log10_GDP_Billions` is the base-10 logarithm of GDP in billions, calculated only for positive GDP values.
- `Recovery_Index` is constant-price GDP for a given year divided by that economy's 2019 constant-price GDP, multiplied by 100. An index of 100 means output is at the 2019 level.
- `Growth_Change` is 2024 real GDP growth minus 2020 real GDP growth. It is a difference in percentage points.
- `Growth_Change_Band` and `Recovery_Band` are categorical intervals used to color the maps. Numeric prefixes in some source labels preserve intended category order.

Blank values represent missing observations. They are not zeroes and were not imputed.
