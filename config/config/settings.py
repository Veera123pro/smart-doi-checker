"""
config/settings.py
------------------
All the "knobs" of the application live here, so you can change behaviour
without touching the logic files.

Nothing secret is stored in this file. The only private value (your contact
email for Crossref's "polite pool") is read from an environment variable or
from Streamlit secrets (see README.md).
"""
import os

APP_NAME = "Smart DOI Checker"
APP_TAGLINE = "Verify Your Research References"
APP_VERSION = "1.5.7"

# ---------------------------------------------------------------- input limits
MAX_REFERENCES = 50          # maximum references per batch (requirement)
MAX_INPUT_CHARS = 150_000    # protects the app from gigantic pastes
MIN_REFERENCE_CHARS = 20     # shorter text cannot be compared reliably

# ---------------------------------------------------------------- API endpoints
CROSSREF_BASE_URL = "https://api.crossref.org"
DATACITE_BASE_URL = "https://api.datacite.org"
DOI_BASE_URL = "https://doi.org"

# ---------------------------------------------------------------- networking
CONNECT_TIMEOUT = 8             # seconds to wait for the connection to open
REQUEST_TIMEOUT = 15            # seconds to wait for one API answer
# If a host fails this many times IN A ROW (timeout, connection error, rate limit,
# server error), further requests to it are paused so a dead service does not make
# the whole batch wait for every single timeout.
CIRCUIT_BREAKER_FAILURES = 4
CIRCUIT_BREAKER_SECONDS = 60
MAX_RETRIES = 2                 # extra tries after the first failed one
RETRY_BACKOFF_SECONDS = 1.0     # wait 1s, then 2s ... between tries
MAX_RETRY_AFTER_SECONDS = 10    # never wait longer than this for "Retry-After"
# Crossref documents a concurrency limit of 3 for polite DOI lookups (1 for the
# public pool). We stay low so a batch of 50 does not hammer the service.
MAX_WORKERS = 3                 # parallel requests to DataCite and doi.org
CROSSREF_WORKERS_POLITE = 3     # Crossref polite pool (contact email set): concurrency limit 3
CROSSREF_WORKERS_PUBLIC = 1     # Crossref public pool (no email): concurrency limit 1
CACHE_TTL_SECONDS = 6 * 60 * 60  # repeated lookups are remembered for 6 hours
SEARCH_RESULTS = 5               # candidate matches shown per registry
SEARCH_QUERY_MAX_CHARS = 300

# ---------------------------------------------------------------- matching thresholds
# Scores run from 0 to 100. They are HINTS, not proof of authenticity.
TITLE_MATCH_THRESHOLD = 90        # title found in reference at >= this score = match
TITLE_CLOSE_THRESHOLD = 75        # between this and the match threshold = "close but different"
AUTHOR_MATCH_FRACTION = 0.66      # share of the first authors that must be found
AUTHORS_TO_CHECK = 3              # how many retrieved authors to look for
NAME_FUZZY_THRESHOLD = 88         # allowed spelling difference for family names
YEAR_TOLERANCE = 0                # 0 = years must be equal
JOURNAL_MATCH_THRESHOLD = 85
JOURNAL_ABBREVIATION_FRACTION = 0.6
DUPLICATE_NEAR_THRESHOLD = 92     # text similarity for "minor formatting differences"

# ---------------------------------------------------------------- optional history
DB_PATH = os.environ.get("DOI_CHECKER_DB", "history.sqlite3")


def contact_email() -> str:
    """Contact email used for Crossref's polite pool (may be empty)."""
    return os.environ.get("DOI_CHECKER_CONTACT_EMAIL", "").strip()


def crossref_workers() -> int:
    """Crossref's documented concurrency limit depends on whether a contact email is given."""
    return CROSSREF_WORKERS_POLITE if contact_email() else CROSSREF_WORKERS_PUBLIC


def user_agent() -> str:
    """An identifiable User-Agent, as the API providers ask for."""
    email = contact_email()
    base = f"SmartDOIChecker/{APP_VERSION} (research reference validation tool"
    return base + (f"; mailto:{email})" if email else ")")
