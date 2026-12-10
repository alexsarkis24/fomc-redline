"""Download FOMC statements and the 2-year Treasury yield, with a simple disk cache.

Every download is saved under data/. The next run reads the saved copy instead of
going to the network, so reruns are instant and demos do not depend on the Fed or FRED
being reachable.
"""
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

FED = "https://www.federalreserve.gov"
CALENDAR_URL = FED + "/monetarypolicy/fomccalendars.htm"
# cosd = start date; we only need recent history, which keeps the file small.
DGS2_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2&cosd=2021-01-01"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Statement press releases look like /newsevents/pressreleases/monetary20240918a.htm
STATEMENT_LINK = re.compile(r"/newsevents/pressreleases/monetary(\d{8})a\.htm$")


def download(url, path, refresh=False):
    """Return the text at `url`, using the copy saved at `path` when there is one."""
    path = Path(path)
    if path.exists() and not refresh:
        return path.read_text(encoding="utf-8")
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
    except requests.RequestException as error:
        if path.exists():  # a refresh failed: keep working with the old copy
            return path.read_text(encoding="utf-8")
        raise RuntimeError(f"Could not download {url}: {error}") from error
    # Both sites send UTF-8 but the Fed does not say so in its headers, so
    # requests would guess the wrong encoding. Decode the bytes ourselves.
    text = response.content.decode("utf-8", errors="replace")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def statement_dates(calendar_html):
    """Dates (YYYYMMDD) of the policy statements linked from the FOMC calendar page.

    On the calendar each meeting has 'Statement: PDF | HTML'. We keep the HTML links
    only, which skips other press releases such as the August 2025 strategy statement.
    """
    soup = BeautifulSoup(calendar_html, "html.parser")
    dates = set()
    for link in soup.find_all("a", href=True):
        match = STATEMENT_LINK.search(link["href"])
        if match and link.get_text(strip=True) == "HTML":
            dates.add(match.group(1))
    return sorted(dates)


def list_meetings(refresh=False):
    html = download(CALENDAR_URL, DATA_DIR / "calendar.html", refresh)
    return statement_dates(html)


def get_statement_html(date):
    """Statements never change after release, so they are downloaded once."""
    url = f"{FED}/newsevents/pressreleases/monetary{date}a.htm"
    return download(url, DATA_DIR / "statements" / f"{date}.html")


def get_dgs2_csv(refresh=False):
    return download(DGS2_URL, DATA_DIR / "dgs2.csv", refresh)
