# Data

Raw data is not committed. Run `python ingest/download.py` to fetch it.

## Source

NHS England, Consultant-led Referral to Treatment (RTT) Waiting Times:
https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/

Each yearly data page lists one "Full CSV data file" zip per month. The download script picks the revised version when one exists.

## Licence

TODO before publishing: copy the licence statement from the NHS England statistics site here, and credit the source in the README and the dashboard.

## What is created

| Path | What it is |
| --- | --- |
| data/raw/zips/ | The original zip files, renamed rtt_full_YYYY_MM.zip |
| data/raw/csv/ | The extracted CSVs |
| data/raw/manifest.csv | Month, original link text, URL and file sizes |
| data/rtt.duckdb | DuckDB database: raw_rtt (all rows, text columns) and load_log |
| data/format_log.md | Which months have different columns from the latest file |

## Column notes (fill in on Day 2)

Read the RTT user guidance first:
https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/rtt-statistics-user-guidance/

- RTT counts pathways, not patients. One person can be on several pathways.
- Note what each RTT part type means (incomplete, admitted, non-admitted, new periods) and which you use.
- Note the weeks-waited band columns and how you unpivot them.
- Note missing trusts per month (see the monthly statistical press notices).
