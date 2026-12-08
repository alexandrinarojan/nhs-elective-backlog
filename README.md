# Where should the NHS add elective capacity?

> Work in progress. The title will become the finding once the analysis is done.

**Stakeholder question:** which hospital trusts and specialties in England are furthest from the 18-week referral-to-treatment standard, and where would extra capacity cut the longest waits fastest?

## Status

- [x] Day 1: download and load scripts
- [ ] Day 2: clean, unpivot, star schema, reconcile with published totals
- [ ] Day 3: KPIs and ranking in SQL
- [ ] Day 4: Power BI report
- [ ] Day 5: executive summary, memo, screenshots

## Reproduce

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python ingest/download.py --dry-run   # check which files it will fetch
python ingest/download.py             # latest 36 months into data/raw/
python ingest/load.py                 # builds data/rtt.duckdb and data/format_log.md
```

## Data

NHS England, Consultant-led Referral to Treatment (RTT) Waiting Times, monthly "Full CSV data file" extracts. See [data/README.md](data/README.md) for source, licence and column notes.
