# Global Economic Growth and Recovery (2000–2024)

This repository contains the data preparation scripts and datasets for our CS ELEC 3C final project. We use World Bank World Development Indicators (WDI) to compare economic size, real GDP growth, and output recovery across economies from 2000 through 2024.

The project is descriptive. In particular, the recovery index compares real GDP in 2024 with its 2019 level; it does not estimate what output would have been without the pandemic.

## Dashboard

Published SAS Visual Analytics report: [Global Economic Growth and Recovery](https://vfl-072.engage.sas.com/SASVisualAnalytics/?reportUri=%2Freports%2Freports%2Fe89dc08d-0dec-4f4a-84c8-a21afedfff9d)

The published report may require SAS Viya access. The final paper and dashboard link are also submitted separately through the course LMS.

## Data and scripts

The four archived WDI downloads are in `data/raw/`. The files in `data/prepared/` are the resulting analysis tables; the `va/` folder contains additional tables sliced or shaped for use in SAS Visual Analytics. See [`docs/data_dictionary.md`](docs/data_dictionary.md) for the main variables and derived measures.

To rebuild the tables from the archived downloads, run these commands from the repository root:

```bash
python -m pip install -r requirements.txt
python data/prepare_data.py
python scripts/prepare_va_data.py
```

The first script reads the WDI ZIP archives and writes the main CSVs to `data/prepared/`. The second script builds the matched-sample, growth-change, and SAS-ready tables there. Running the scripts replaces the generated CSVs in that folder.

## Study scope

The country-level files include 217 World Bank-classified economies. The WDI world aggregate (`WLD`) is retained separately for global time-series context; regional and income aggregates are not mixed into country-level comparisons. The analysis window is 2000–2024. Missing source values remain blank rather than being recoded as zero.

The project uses four indicators:

- `NY.GDP.MKTP.CD` — GDP in current US dollars
- `NY.GDP.MKTP.KD.ZG` — annual real GDP growth
- `NY.GDP.PCAP.KD.ZG` — annual real GDP per capita growth
- `NY.GDP.MKTP.KD` — GDP in constant 2015 US dollars

## Source

World Bank, *World Development Indicators*. The archived indicator extracts and country metadata were downloaded on 5 October 2026; the source files identify a data update of 13 July 2026. Indicator pages: [GDP, current US$](https://data.worldbank.org/indicator/NY.GDP.MKTP.CD), [GDP growth](https://data.worldbank.org/indicator/NY.GDP.MKTP.KD.ZG), [GDP per capita growth](https://data.worldbank.org/indicator/NY.GDP.PCAP.KD.ZG), and [GDP, constant 2015 US$](https://data.worldbank.org/indicator/NY.GDP.MKTP.KD).

The archived ZIP files are included so the preparation steps can be reproduced against the same source snapshot. Consult the World Bank's terms for data reuse and attribution.
