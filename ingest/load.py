"""Load the downloaded RTT CSVs into DuckDB and log format differences.

Creates data/rtt.duckdb with:
  raw_rtt        every row of every CSV, all columns as text, plus source_file.
                 Files with different columns are combined by column name;
                 a column missing from a file is NULL for its rows.
  load_log       one row per file: period, rows, column count, added and
                 missing columns compared with the most recent file.

Also writes data/format_log.md, a readable summary of the differences, which
is the "log every format difference" task of Day 1.

Usage
    python ingest/load.py
"""

import re
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
CSV_DIR = ROOT / "data" / "raw" / "csv"
DB = ROOT / "data" / "rtt.duckdb"
LOG_MD = ROOT / "data" / "format_log.md"


def period_of(name):
    m = re.match(r"rtt_full_(\d{4})_(\d{2})__", name)
    return f"{m.group(1)}-{m.group(2)}" if m else "unknown"


def main():
    files = sorted(CSV_DIR.glob("rtt_full_*.csv"))
    if not files:
        sys.exit(f"No CSVs in {CSV_DIR}. Run ingest/download.py first.")

    con = duckdb.connect(str(DB))

    # Columns per file, read from the header only.
    cols = {}
    for f in files:
        rel = con.execute(
            "SELECT * FROM read_csv(?, all_varchar=true, header=true, sample_size=-1) LIMIT 0", [str(f)]
        )
        cols[f.name] = [d[0] for d in rel.description]

    latest = files[-1].name
    ref = set(cols[latest])

    con.execute("DROP TABLE IF EXISTS raw_rtt")
    con.execute(
        """
        CREATE TABLE raw_rtt AS
        SELECT *, regexp_extract(filename, '[^/\\\\]+$') AS source_file
        FROM read_csv(?, all_varchar=true, header=true, union_by_name=true,
                      filename=true, sample_size=-1)
        """,
        [[str(f) for f in files]],
    )
    con.execute("ALTER TABLE raw_rtt DROP COLUMN filename")

    counts = dict(con.execute("SELECT source_file, count(*) FROM raw_rtt GROUP BY 1").fetchall())

    log_rows = []
    for f in files:
        c = set(cols[f.name])
        log_rows.append((
            period_of(f.name), f.name, counts.get(f.name, 0), len(c),
            "; ".join(sorted(c - ref)), "; ".join(sorted(ref - c)),
        ))
    con.execute("DROP TABLE IF EXISTS load_log")
    con.execute("""CREATE TABLE load_log (period VARCHAR, source_file VARCHAR, n_rows BIGINT,
                   n_columns INTEGER, extra_vs_latest VARCHAR, missing_vs_latest VARCHAR)""")
    con.executemany("INSERT INTO load_log VALUES (?, ?, ?, ?, ?, ?)", log_rows)

    total = con.execute("SELECT count(*) FROM raw_rtt").fetchone()[0]
    week_cols = [c for c in cols[latest] if re.search(r"week", c, re.I)]

    lines = [
        "# RTT load and format log",
        "",
        f"- Files loaded: {len(files)} ({log_rows[0][0]} to {log_rows[-1][0]})",
        f"- Rows loaded: {total:,}",
        f"- Columns in the latest file: {len(ref)}",
        f"- Weeks-waited columns in the latest file: {len(week_cols)}"
        + (f" (first: {week_cols[0]}, last: {week_cols[-1]})" if week_cols else ""),
        "",
        "## Files whose columns differ from the latest file",
        "",
    ]
    diffs = [r for r in log_rows if r[4] or r[5]]
    if not diffs:
        lines.append("None: every file has the same columns as the latest one.")
    for p, name, n, nc, extra, missing in diffs:
        lines.append(f"### {p} ({name})")
        if extra:
            lines.append(f"- Extra columns: {extra}")
        if missing:
            lines.append(f"- Missing columns: {missing}")
        lines.append("")
    lines += ["", "## Rows per month", "", "| Period | Rows | Columns |", "| --- | ---: | ---: |"]
    lines += [f"| {p} | {n:,} | {nc} |" for p, _, n, nc, _, _ in log_rows]
    LOG_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Loaded {total:,} rows from {len(files)} files into {DB} (table raw_rtt)")
    print(f"Files with column differences: {len(diffs)}. Details in {LOG_MD}")
    print("\nNext: open data/format_log.md, then explore with:")
    print("  duckdb data/rtt.duckdb \"SELECT * FROM load_log\"")
    con.close()


if __name__ == "__main__":
    main()
