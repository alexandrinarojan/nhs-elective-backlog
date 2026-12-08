"""Download NHS England RTT "Full CSV data file" extracts for the latest N months.

How it works
1. Reads the main RTT page and finds the yearly data pages (rtt-data-2024-25, ...).
2. On each yearly page, finds every "Full CSV data file <Mon><YY>" zip link.
3. Keeps the latest N months. If a month has a revised and an original file,
   the revised one wins.
4. Downloads each zip into data/raw/zips/ and extracts the CSV into data/raw/csv/.
   Files already downloaded are skipped, so you can re-run it safely.
5. Writes data/raw/manifest.csv: month, link text, URL, file names, size.

Usage
    python ingest/download.py                 # latest 36 months
    python ingest/download.py --months 60     # latest 60 months
    python ingest/download.py --dry-run       # list what it would download

Source: NHS England, Consultant-led Referral to Treatment Waiting Times.
Check the licence statement on the NHS England statistics site before publishing.
"""

import argparse
import csv
import re
import sys
import time
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

INDEX_URL = "https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/"
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
HEADERS = {"User-Agent": "Mozilla/5.0 (nhs-elective-backlog portfolio project; python-requests)"}
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
LINK_RE = re.compile(r"full\s+csv\s+data\s+file\s+([a-z]{3})[\s-]?(\d{2})", re.I)


@dataclass
class Extract:
    period: date
    text: str
    url: str
    revised: bool


def get(session, url, retries=3):
    """GET with retries and a polite pause between requests."""
    for attempt in range(1, retries + 1):
        try:
            r = session.get(url, headers=HEADERS, timeout=60)
            r.raise_for_status()
            time.sleep(1)
            return r
        except requests.RequestException as e:
            if attempt == retries:
                raise
            print(f"  retry {attempt}/{retries - 1} after error: {e}")
            time.sleep(5 * attempt)


def year_pages(session, index_url):
    """Find the yearly RTT data pages linked from the main page."""
    soup = BeautifulSoup(get(session, index_url).text, "html.parser")
    pages = set()
    for a in soup.find_all("a", href=True):
        if re.search(r"rtt-data-20\d\d", a["href"]):
            pages.add(urljoin(index_url, a["href"]))
    return sorted(pages, reverse=True)


def extracts_on_page(session, page_url):
    """Find all 'Full CSV data file' zip links on one yearly page."""
    soup = BeautifulSoup(get(session, page_url).text, "html.parser")
    found = []
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text(" ").split())
        m = LINK_RE.search(text)
        if not m or not a["href"].lower().split("?")[0].endswith(".zip"):
            continue
        mon, yy = m.group(1).lower(), int(m.group(2))
        if mon not in MONTHS:
            continue
        found.append(Extract(
            period=date(2000 + yy, MONTHS[mon], 1),
            text=text,
            url=urljoin(page_url, a["href"]),
            revised="revised" in text.lower(),
        ))
    return found


URL_RE = re.compile(r"full-csv-data-file-([a-z]{3})(\d{2})", re.I)


def extracts_from_file(path):
    """Read links collected in the browser: one per line, 'link text<TAB>url' or just 'url'."""
    found = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        text, _, url = line.rpartition("\t") if "\t" in line else ("", "", line)
        m = LINK_RE.search(text) or URL_RE.search(url)
        if not m or m.group(1).lower() not in MONTHS:
            print(f"  skipped (no month found): {line[:100]}")
            continue
        found.append(Extract(
            period=date(2000 + int(m.group(2)), MONTHS[m.group(1).lower()], 1),
            text=text or Path(url).name,
            url=url,
            revised="revised" in (text + url).lower(),
        ))
    return found


def pick_latest(extracts, n):
    """One file per month (revised wins), latest n months."""
    best = {}
    for e in extracts:
        cur = best.get(e.period)
        if cur is None or (e.revised and not cur.revised):
            best[e.period] = e
    return [best[p] for p in sorted(best, reverse=True)[:n]]


def download(session, e, zips_dir, csv_dir):
    zip_path = zips_dir / f"rtt_full_{e.period:%Y_%m}.zip"
    if not zip_path.exists():
        print(f"  downloading {e.period:%b %Y}: {e.url}")
        r = get(session, e.url)
        tmp = zip_path.with_suffix(".part")
        tmp.write_bytes(r.content)
        tmp.rename(zip_path)
    else:
        print(f"  already have {zip_path.name}")

    names = []
    with zipfile.ZipFile(zip_path) as z:
        for member in z.namelist():
            if member.lower().endswith(".csv"):
                target = csv_dir / f"rtt_full_{e.period:%Y_%m}__{Path(member).name}"
                if not target.exists():
                    target.write_bytes(z.read(member))
                names.append(target.name)
    if not names:
        print(f"  WARNING: no CSV inside {zip_path.name}")
    return zip_path, names


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--months", type=int, default=36, help="how many latest months to fetch (default 36)")
    ap.add_argument("--index-url", default=INDEX_URL, help="main RTT page (change only for testing)")
    ap.add_argument("--dry-run", action="store_true", help="list files without downloading")
    ap.add_argument("--links-file", help="text file of zip links collected in the browser (see README)")
    args = ap.parse_args()

    zips_dir, csv_dir = RAW / "zips", RAW / "csv"
    zips_dir.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)

    with requests.Session() as s:
        if args.links_file:
            print(f"Reading links from {args.links_file}...")
            found = extracts_from_file(args.links_file)
            pages = []
        else:
            print("Finding yearly data pages...")
            pages = year_pages(s, args.index_url)
            if not pages:
                sys.exit("No yearly RTT data pages found. The site may be blocking scripts: "
                         "collect the links in your browser and use --links-file (see README).")
            found = []
        for page in pages:
            page_extracts = extracts_on_page(s, page)
            print(f"  {len(page_extracts):3d} extracts on {page}")
            found += page_extracts
            if len(pick_latest(found, args.months)) >= args.months and page_extracts:
                oldest_needed = pick_latest(found, args.months)[-1].period
                if min(e.period for e in page_extracts) <= oldest_needed:
                    break

        chosen = pick_latest(found, args.months)
        if not chosen:
            sys.exit("No 'Full CSV data file' links found. Check the link text on a yearly page.")
        print(f"\n{len(chosen)} months selected: {chosen[-1].period:%b %Y} to {chosen[0].period:%b %Y}")
        missing = args.months - len(chosen)
        if missing > 0:
            print(f"WARNING: only {len(chosen)} of {args.months} months found.")

        if args.dry_run:
            for e in chosen:
                print(f"  {e.period:%Y-%m}  {'revised ' if e.revised else 'original'}  {e.url}")
            return

        rows = []
        for e in sorted(chosen, key=lambda x: x.period):
            zip_path, names = download(s, e, zips_dir, csv_dir)
            rows.append({
                "period": f"{e.period:%Y-%m}",
                "revised": e.revised,
                "link_text": e.text,
                "url": e.url,
                "zip_file": zip_path.name,
                "zip_bytes": zip_path.stat().st_size,
                "csv_files": ";".join(names),
            })

    manifest = RAW / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nDone. {len(rows)} months in {csv_dir}\nManifest: {manifest}")


if __name__ == "__main__":
    main()
