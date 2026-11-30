#!/usr/bin/env python3
"""Release sniper, paper stage first: race on a scheduled public number (studies/gaps/econ_release_sniper).

For ONE release (a JSON config in pilot/releases/) the program starts a minute before the scheduled second T,
polls the configured official source(s) politely (at most 4 requests per second per site in total, conditional
requests, a browser-like User-Agent, stop at T + 180 s), and at the moment the new document appears records the
local receive time and the clock offset measured against the exchange's GET /time. It parses the number(s) with
the release's parser, checks the exact format, and maps them to Polymarket bucket markets through the mapping
table frozen in the config (token ids and the numeric interval of every bucket, read from the market's own text,
with the table's sha256). Then:

  paper (default)  reads the order books of the mapped winning tokens (best ask and size), builds and signs offline
                   a fill-and-kill BUY at limit 0.95 for the ticket (never posts it), records what a marketable order
                   would have filled against the recorded book after the market's taker delay, keeps the books of all
                   buckets once a second from T - 30 s to T + 60 s and the public trade tape of the mapped markets for
                   120 s, so that our detection time can be compared with the first stale-price prints.
  live (--live)    the same, but posts the pre-signed FAK BUY orders of the mapped winners (guards below).

Wrong-bucket protection (the core requirement): the table is frozen in the config with its hash and checked at
start; the parsed value must match the expected format exactly (units, decimals, the headline figure of the
reference month and not a revision of an earlier month) or nothing is sent; a value within rounding distance of a
bucket boundary is skipped; a document that looks like the previous release (other release date in the embargo
line / statement header, other reference month, same body as before T) is not a detection. A detection is a changed
document with the configured release date (or the configured release and month); sending needs an exact parse. BLS
table values are trusted only after the table's column header is verified. The config hash (config_sha256) covers
the tables, the reference, the sources, the cross-check switch, the rate cap and T. Polling backs off on 403 / 429 /
503 (Retry-After honoured) and stops after five 403.

Subcommands
  run       --config pilot/releases/<id>.json [--live] [--ticket USD] [--no-wait]
  report    --config ... [--record FILE] [--fetch]      detection - T, values, buckets, asks, first stale print,
                                                         would-be fill and net after fee, resolution check
  freeze    <spec-id> | --all                           build the mapping table from the LIVE market list and
                                                         write pilot/releases/<spec-id>.json with its hash
  history                                               earlier months: parser / data value -> bucket vs the
                                                         bucket that resolved Yes (gamma), offline fixtures
  selftest                                              offline: parsers on saved fixtures, mapping edge cases,
                                                         every cap and refusal
  testserver --port P --switch-at UTC --before FILE|404 --after FILE   local server that swaps a document at a
                                                         set second (rehearsal of the detector)

Live mode is off by default and guarded like exp_fav.py (constants below; no flag raises them): --live needed;
ticket 10 USD (--ticket may lower it to 5, never raise it); at most 4 orders and 40 USD per release; one order per
market; no retry after an uncertain outcome; nothing is sent if detection (exchange clock, late bound) is later
than T + 1.5 s, if the clock offset is uncertain by more than 0.5 s, or if the parse is not an exact match; a
permanent stop (halt file) at 30 USD of realised losses or on any fill in a bucket that does not resolve Yes; the
STOP file; the balance floor file ~/.polymarket-pilot/FLOOR; a single-instance lock (own lock, plus the live lock
exp_bids.live.lock that exp_fav.py and exp_bids.py hold when live); the geoblock check; a final guard on the signed
order (BUY, FAK, no expiry, the mapped token, limit at most 0.95, spend at most the ticket). Since 1.1 (review
pilot/REVIEW-exp_release.md): a durable 'intent' row before every post; accepted / unknown / intent orders count as
the full ticket in the loss ledger unless a zero match is proven; no post after T + 2.0 s; nothing sent after a wall
clock step > 0.05 s; one detection per session; --record refused in live mode; live needs config_sha256, a table
frozen >= 10 min before T and, for BLS sources, require_cross_check plus the real BLS pages verified.

Records: pilot/out/exp-release-<id>.paper.jsonl or .live.jsonl (one JSON line per event); no key, no API secret,
no wallet address, no trader address (tape rows keep side, outcome, price, size, block time only).

Official SDK only (polymarket-client==0.20.1, enforced through smoke.py). Docs used (read 2026-11-27, see
pilot/README.md): trading/place-orders.md (FAK market orders with max_price), concepts/order-lifecycle.md,
trading/fees.md (fee = C x rate x p x (1-p)), api-reference/data/get-server-time.md, api-reference/geoblock.md,
rate-limits.md. Study: studies/gaps/econ_release_sniper/results.md and audit.md (2026-11-27).
"""
from __future__ import annotations

import argparse
import calendar
import fcntl
import glob
import hashlib
import html
import json
import os
import random
import re
import sys
import threading
import time
from datetime import datetime, timezone
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # smoke.py sits next to this file (python -I)
import smoke  # noqa: E402
from smoke import Refusal  # noqa: E402

VERSION = "exp_release 1.1 (2026-11-30)"

# ----------------------------------------------------------------------------- hard caps (live)
TICKET_DEFAULT = Decimal("10")             # USD per order
TICKET_MIN = Decimal("5")                  # --ticket may lower it to 5 (5 shares at 0.95 = 4.75 USD minimum order)
TICKET_MAX = Decimal("10")                 # ... and never raise it
LIMIT = Decimal("0.95")                    # every order: FAK BUY with this price limit
HARD_MAX_LIMIT = Decimal("0.95")           # no order is ever signed or posted with a higher limit
MAX_ORDERS_PER_RELEASE = 4
MAX_USD_PER_RELEASE = Decimal("40")
MAX_DETECT_LATE_S = Decimal("1.5")         # live: detection (exchange clock, late bound) must be <= T + 1.5 s
MAX_OFFSET_UNCERTAINTY_S = 0.5             # live: clock offset known to +-0.5 s or better
MAX_CLOCK_STEP_S = 0.05                    # live: wall clock may not step more than this between offset and receive
POST_DEADLINE_S = MAX_DETECT_LATE_S + Decimal("0.5")   # live: no post later than T + 2.0 s (exchange clock, late bound)
STOP_LOSS_USD = Decimal("30")              # permanent stop at this realised loss
LIVE_MIN_LEAD_S = 45                       # live: the run must be started at least 45 s before T
MAX_RPS_PER_SITE = 4.0                     # all sources on one host together; a config may only lower it

# ----------------------------------------------------------------------------- timeline (paper and live)
START_BEFORE_S = 60                        # preflight at T - 60 s
FAST_FROM_S = -3                           # 1 request/s per site until T - 3 s, then the full rate
STOP_AFTER_S = 180                         # stop polling at T + 180 s
BOOKS_FROM_S, BOOKS_TO_S = -30, 60         # books of every bucket once a second in this window
TAPE_FOR_S = 120                           # public trade tape of the mapped markets this long after detection
TAPE_EVERY_S = 2.0
BOOKS_CHUNK = 60
FEE_RATE_DEFAULT = Decimal("0.01")
STALE_MAX = Decimal("0.95")                # a print below this on the winner (Yes-equivalent) after T is stale
BLOCK_LAG_S = 3.0                          # lab rule: match time = block time - 3 s (1.06-3.33 s measured)
BLOCK_LAG_MAX_S = 3.33

HERE = Path(__file__).resolve().parent
RELEASES_DIR = HERE / "releases"
FIXTURES_DIR = RELEASES_DIR / "fixtures"
OUT_DIR = HERE / "out"
HOME_DIR = Path("~/.polymarket-pilot").expanduser()
STOP_FILE = HOME_DIR / "STOP"                                  # shared with exp_fav.py / exp_bids.py
HALT_FILE = HOME_DIR / "EXP_RELEASE_HALT"                      # permanent stop; only a human removes it
LOCK_FILE = HOME_DIR / "exp_release.lock"
BIDS_LOCK_FILE = HOME_DIR / "exp_bids.live.lock"               # held by live exp_fav.py and live exp_bids.py
FLOOR_FILE = HOME_DIR / "FLOOR"
FLOOR_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?")
CLOB = "https://clob.polymarket.com"
GAMMA = "https://gamma-api.polymarket.com"
DATA = "https://data-api.polymarket.com/v2"
ADDRESS_RE = re.compile(r"(?<![0-9a-fA-F])0x[0-9a-fA-F]{40}(?![0-9a-fA-F])")
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]

out: smoke.Out


class ReleaseOut(smoke.Out):
    def __init__(self) -> None:
        super().__init__()
        self.log_path = smoke.OUT / f"exp-release-{datetime.now(timezone.utc).strftime('%Y%m%d')}.log"


def scrub(text) -> str:
    """Text bound for a record or the log: known secrets redacted and no 40-hex address left."""
    return ADDRESS_RE.sub("<address>", out._redact(str(text)))  # noqa: SLF001


def D(x) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x))


def S(x):
    return None if x is None else str(x)


def utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse_utc(s: str) -> float:
    s = s.strip().replace("Z", "")
    frac = 0.0
    if re.search(r"\.\d+$", s):
        s, f = s.rsplit(".", 1)
        frac = float("0." + f)
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return float(calendar.timegm(time.strptime(s, fmt))) + frac
        except ValueError:
            pass
    raise Refusal(f"time {s!r} is not 'YYYY-MM-DDTHH:MM:SSZ'")


def fee_formula(shares: Decimal, price: Decimal, rate: Decimal = FEE_RATE_DEFAULT) -> Decimal:
    """docs trading/fees.md: fee = C x rate x p x (1 - p), rounded to 5 decimals."""
    return (D(shares) * D(rate) * D(price) * (1 - D(price))).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def table_hash(tables) -> str:
    return hashlib.sha256(canon(tables).encode()).hexdigest()


CONFIG_HASHED = ("tables", "ref", "sources", "require_cross_check", "max_rps_per_site", "T_utc", "rehearsal")


def config_hash(cfg: dict) -> str:
    """sha256 over everything that decides what is sent: the tables, the reference (release date, month, previous
    Fed upper bound), the sources and parsers, the cross-check switch, the rate cap and T (review L6)."""
    sources = [{k: v for k, v in s.items() if not str(k).startswith("_")} for s in cfg.get("sources") or []]
    return hashlib.sha256(canon({k: (sources if k == "sources" else cfg.get(k)) for k in CONFIG_HASHED}).encode()).hexdigest()


def code_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def acquire_lock(path: Path, held_by: str = "another exp_release.py session is running"):
    """Exclusive lock held for the life of the process (released on exit, crash or kill)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    f = open(path, "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        raise Refusal(f"{held_by} (lock {path}); one session at a time") from None
    return f


def check_ticket(x) -> Decimal:
    try:
        t = D(x)
    except InvalidOperation:
        raise Refusal("--ticket must be a USD amount") from None
    if not t.is_finite() or t != t.quantize(Decimal("0.01")):
        raise Refusal("--ticket must be a USD amount with at most 2 decimals")
    if t > TICKET_MAX:
        raise Refusal(f"--ticket {t} > {TICKET_MAX}: the ticket can be lowered, never raised")
    if t < TICKET_MIN:
        raise Refusal(f"--ticket {t} < {TICKET_MIN}: below the smallest ticket (5 shares at 0.95)")
    return t


def read_floor() -> Decimal:
    """The balance floor in USD from FLOOR_FILE (one plain non-negative number). Missing/malformed -> Refusal."""
    how = f"write one number of USD into it, e.g. `mkdir -p {FLOOR_FILE.parent} && echo 36 > {FLOOR_FILE}`"
    try:
        if not FLOOR_FILE.exists():
            raise Refusal(f"balance floor file {FLOOR_FILE} is missing; no live orders without it; {how}")
        if not FLOOR_FILE.is_file():
            raise Refusal(f"balance floor file {FLOOR_FILE} is not a regular file; no live orders; {how}")
        text = FLOOR_FILE.read_text(encoding="ascii")
    except Refusal:
        raise
    except Exception as e:  # noqa: BLE001
        raise Refusal(f"balance floor file {FLOOR_FILE} is not readable ({type(e).__name__}); {how}") from None
    s = text.strip()
    if not FLOOR_RE.fullmatch(s):
        raise Refusal(f"balance floor file {FLOOR_FILE} must hold one plain non-negative number, got "
                      f"{scrub(s[:40])!r}; {how}")
    return Decimal(s)


def check_floor(balance: Decimal, need: Decimal, floor: Decimal) -> None:
    after = D(balance) - D(need)
    if after < D(floor):
        raise Refusal(f"balance floor: free {D(balance):.2f} - release budget {D(need):.2f} = {after:.2f} USD "
                      f"< floor {D(floor)} USD ({FLOOR_FILE})")


# ============================================================================= text normalisation and parsers
DASHES = {"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
          " ": " ", " ": " ", " ": " "}


def norm_text(body: bytes | str) -> str:
    """HTML or text -> one line of plain text: scripts/styles/comments dropped, tags -> spaces, entities decoded,
    dashes/minus/non-breaking spaces unified, whitespace collapsed."""
    t = body.decode("utf-8", errors="replace") if isinstance(body, (bytes, bytearray)) else body
    t = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", t)
    t = re.sub(r"(?s)<!--.*?-->", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    for k, v in DASHES.items():
        t = t.replace(k, v)
    return re.sub(r"\s+", " ", t).strip()


def frac_to_dec(s: str) -> Decimal | None:
    """'3-1/2' -> 3.5, '4' -> 4, '1/4' -> 0.25, '3-3/4' -> 3.75 (Fed statement notation)."""
    s = s.strip()
    m = re.fullmatch(r"(\d+)(?:-(\d)/(\d))?", s)
    if m:
        v = Decimal(m.group(1))
        if m.group(2):
            v += Decimal(m.group(2)) / Decimal(m.group(3))
        return v
    m = re.fullmatch(r"(\d)/(\d)", s)
    if m:
        return Decimal(m.group(1)) / Decimal(m.group(2))
    return None


def month_name(word: str) -> str | None:
    w = word.strip(".").lower()
    for m in MONTHS:
        if w == m.lower() or (len(w) >= 3 and m.lower().startswith(w)) or (w == "sept" and m == "September"):
            return m
    return None


def norm_date(s: str) -> str:
    """'December 1, 2026' / 'Dec. 1 2026' -> 'December 1, 2026'."""
    m = re.fullmatch(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", s.strip())
    if not m or not month_name(m.group(1)):
        return s.strip()
    return f"{month_name(m.group(1))} {int(m.group(2))}, {m.group(3)}"


UP = r"increased|rose|edged up|ticked up|advanced|climbed|was up"
DOWN = r"decreased|declined|fell|edged down|ticked down|dropped|was down"
FLAT = (r"was unchanged|were unchanged|was flat|held steady|was little changed|were little changed|little changed|"
        r"changed little|was essentially unchanged")


def signed_value(verb: str, num: str | None) -> tuple[Decimal | None, str]:
    v = verb.lower()
    if re.fullmatch(FLAT, v):
        if num is None:
            return Decimal("0.0"), "unchanged"
        return D(num), "flat verb with a number"
    if num is None:
        return None, f"verb {verb!r} without a number"
    n = D(num.replace(",", "").replace("+", ""))
    if re.fullmatch(DOWN, v):
        return -abs(n), ""
    return abs(n), ""


def embargo_date(text: str) -> str | None:
    m = re.search(r"embargoed until\s+\d{1,2}:\d{2}\s*[ap]\.?\s?m\.?\s*\((?:ET|EST|EDT)\),?\s*(?:[A-Z][a-z]+day,?\s*)?"
                  r"([A-Z][a-z]+\.?\s+\d{1,2},?\s+\d{4})", text)
    return norm_date(m.group(1)) if m else None


def ref_year(ref: dict | None) -> int | None:
    """Year of the reference month: ref['year'], else from the release date (a reference month later in the
    calendar than the release month belongs to the year before)."""
    ref = ref or {}
    if ref.get("year"):
        return int(ref["year"])
    m = re.fullmatch(r"([A-Za-z]+) \d{1,2}, (\d{4})", norm_date(str(ref.get("release_date") or "")))
    want = ref.get("month")
    if not m or want not in MONTHS or not month_name(m.group(1)):
        return None
    y = int(m.group(2))
    return y - 1 if MONTHS.index(want) > MONTHS.index(month_name(m.group(1))) else y


def month_back(month: str, year: int, k: int) -> tuple[str, int]:
    i = MONTHS.index(month) - k
    return MONTHS[i % 12], year + (i // 12)


def header_months_years(blk: str) -> tuple[list[str], list[tuple[int, bool]]]:
    """Column header of a fixed-width or HTML table: month names in order, and years in order with a '(p)' flag
    (months and years may sit on separate lines in the fixed-width text)."""
    mons = [month_name(w) for w in re.findall(r"\b([A-Z][a-z]{2,8})\.?(?=[\s|(),\-]|\d|$)", blk)]
    years = [(int(y), bool(p)) for y, p in re.findall(r"\b(20\d\d)\s*(\([pP]\))?", blk)]
    return [x for x in mons if x], years


def header_block(t: str, end: int, marker: str, maxlen: int = 3000) -> str | None:
    """Text between the last `marker` before position `end` and `end` (the table's title and column header)."""
    i = t.rfind(marker, max(0, end - maxlen), end)
    return t[i + len(marker):end] if i >= 0 else None


def _res(parser: str) -> dict:
    return {"parser": parser, "values": {}, "problems": [], "notes": [], "release_date": None, "ref_month": None,
            "is_new": False, "exact": False}


def _finish(r: dict, cfg_ref: dict | None, required: list[str]) -> dict:
    """is_new: the release date and reference month are the configured ones. exact: is_new, every required value
    present with its exact format and no problem recorded."""
    want_date = (cfg_ref or {}).get("release_date")
    want_month = (cfg_ref or {}).get("month")
    date_ok = want_date is None or (r["release_date"] is not None and norm_date(want_date) == r["release_date"])
    month_ok = want_month is None or r["ref_month"] == want_month
    if want_date and not date_ok:
        r["notes"].append(f"release date {r['release_date']!r} is not {want_date!r}: not this release")
    if want_month and not month_ok:
        r["notes"].append(f"reference month {r['ref_month']!r} is not {want_month!r}: not this release")
    r["is_new"] = bool(date_ok and month_ok and (r["release_date"] or r["ref_month"]))
    missing = [q for q in required if q not in r["values"]]
    if missing:
        r["problems"].append(f"missing: {', '.join(missing)}")
    r["exact"] = bool(r["is_new"] and not r["problems"])
    return r


def _one_value(r: dict, quantity: str, found: list[tuple[str, Decimal]], unit: str, snippet: str) -> None:
    """Every occurrence must agree; record the value with its unit."""
    vals = {str(v) for _, v in found}
    if len(vals) > 1:
        r["problems"].append(f"{quantity}: {len(found)} headline matches disagree {sorted(vals)}")
        return
    r["values"][quantity] = {"value": str(found[0][1]), "unit": unit, "text": snippet[:240]}


def parse_fed_statement(body, ref: dict | None = None) -> dict:
    """FOMC statement page (federalreserve.gov/newsevents/pressreleases/monetaryYYYYMMDDa.htm), both the pre-June-2026
    and the June-2026 layout. Value: change of the UPPER bound of the target range in bps versus ref['prev_upper']."""
    r = _res("fed_statement")
    t = norm_text(body)
    rx = re.compile(r"decided to (maintain|raise|lower|increase|reduce|decrease) the target range for the federal "
                    r"funds rate(?: by ([0-9/\- ]+?) percentage points?)? (?:to|at) (\d+(?:-\d/\d)?|\d/\d) to "
                    r"(\d+(?:-\d/\d)?|\d/\d) percent")
    hits = list(rx.finditer(t))
    # the statement header nearest before the decision sentence (a sidebar link to an earlier statement placed above
    # the header must not decide the date); without a decision sentence, the first header on the page
    dates = list(re.finditer(r"([A-Z][a-z]+ \d{1,2}, \d{4})\s+Federal Reserve issues FOMC statement", t))
    before = [d for d in dates if hits and d.start() < hits[0].start()]
    m = before[-1] if before else (dates[0] if dates else None)
    r["release_date"] = norm_date(m.group(1)) if m else None
    if not hits:
        r["problems"].append("no 'decided to ... the target range for the federal funds rate ... percent' sentence")
        return _finish(r, ref, ["fomc_upper_change_bps"])
    keys = {(h.group(1), h.group(2), h.group(3), h.group(4)) for h in hits}
    if len(keys) > 1:
        r["problems"].append(f"{len(hits)} decision sentences disagree")
        return _finish(r, ref, ["fomc_upper_change_bps"])
    h = hits[0]
    lo, hi = frac_to_dec(h.group(3)), frac_to_dec(h.group(4))
    r["target_range"] = [S(lo), S(hi)]
    r["action"] = h.group(1)
    if lo is None or hi is None or hi - lo != Decimal("0.25"):
        r["problems"].append(f"target range {h.group(3)} to {h.group(4)} is not a 25 bp range")
    prev = (ref or {}).get("prev_upper")
    if prev is None:
        r["notes"].append("no previous upper bound configured: change not computed")
        return _finish(r, ref, [])
    change = (hi - D(prev)) * 100 if hi is not None else None
    act = h.group(1)
    if change is not None:
        if act == "maintain" and change != 0:
            r["problems"].append(f"'maintain' but the upper bound moved from {prev} to {hi}")
        if act in ("raise", "increase") and change <= 0:
            r["problems"].append(f"'{act}' but the upper bound did not rise ({prev} -> {hi})")
        if act in ("lower", "reduce", "decrease") and change >= 0:
            r["problems"].append(f"'{act}' but the upper bound did not fall ({prev} -> {hi})")
        if h.group(2):
            by = frac_to_dec(h.group(2).strip())
            if by is None or by * 100 != abs(change):
                r["problems"].append(f"'by {h.group(2)} percentage point' does not equal the move {change} bps")
        val = change.quantize(Decimal("1")) if change == change.to_integral_value() else change.normalize()
        r["values"]["fomc_upper_change_bps"] = {"value": str(val), "unit": "25", "text": h.group(0)[:240]}
    return _finish(r, ref, ["fomc_upper_change_bps"])


def _sentence_from(t: str, start: int, limit: int = 600) -> str:
    end = t.find("reported today", start)
    if end < 0 or end - start > limit:
        end = min(len(t), start + limit)
    return t[start:end]


def _table_row_at(t: str, label: str, n: int, num: str) -> tuple[list[str] | None, int]:
    """First row 'label ..... v1 v2 ... vn' (dot leaders or pipes optional: an HTML table loses them; prose never
    has n bare numbers in a row after these labels) and the position where the row starts."""
    rx = re.compile(re.escape(label) + r"\s*(?:\.{2,}|\|)?[\s.|]*((?:" + num + r"[\s|]+){" + str(n - 1) + r"}" + num + r")(?![\d,.])")
    m = rx.search(t)
    if not m:
        return None, -1
    return re.findall(num, m.group(1)), m.start()


def _table_row(t: str, label: str, n: int, num: str) -> list[str] | None:
    return _table_row_at(t, label, n, num)[0]


def cpi_columns_ok(t: str, row_start: int, want: str | None) -> tuple[bool, str]:
    """CPI Table A: seven consecutive monthly columns ending with the reference month, then the 12-month column
    ending with the reference month (column 7 = the month, column 8 = 12 months). Anything else: unverified."""
    blk = header_block(t, row_start, "Table A.")
    if want not in MONTHS or blk is None:
        return False, "Table A header not found before the 'All items' row: column order unverified"
    mons, _ = header_months_years(blk)
    i = MONTHS.index(want)
    exp = [MONTHS[(i - 6 + k) % 12] for k in range(7)] + [want]
    if mons[:8] != exp:
        return False, f"Table A columns {mons[:9]} are not {exp}: column order unverified, cross-check not done"
    return True, ""


def empsit_columns_ok(t: str, row_start: int, marker: str, want: str | None, year: int | None) -> tuple[bool, str]:
    """Employment Situation Summary table A / B: columns [month a year ago, month - 2, month - 1, month]."""
    blk = header_block(t, row_start, marker)
    if want not in MONTHS or year is None or blk is None:
        return False, f"{marker} header not found (or reference month/year unknown): column order unverified"
    exp = [(want, year - 1), month_back(want, year, 2), month_back(want, year, 1), (want, year)]
    mons, years = header_months_years(blk)
    got = list(zip(mons[:4], [y for y, _ in years[:4]]))
    if got != exp:
        return False, f"{marker} columns {got} are not {exp}: column order unverified, cross-check not done"
    return True, ""


def jolts_columns_ok(t: str, row_start: int, want: str | None, year: int | None) -> tuple[bool, str]:
    """JOLTS Table A levels: [month a year ago, previous month, month(p)]; the value is taken from column 3 only
    when the header says so (the reviewer's M3: another column order can round to the same headline)."""
    blk = header_block(t, row_start, "Table A.")
    if want not in MONTHS or year is None or blk is None:
        return False, "Table A header not found (or reference month/year unknown): column order unverified, value not taken"
    prev_m, prev_y = month_back(want, year, 1)
    mons, years = header_months_years(blk)
    exp_m, exp_y = [want, prev_m, want], [(year - 1, False), (prev_y, False), (year, True)]
    if mons[:3] != exp_m or years[:3] != exp_y:
        return False, (f"Table A level columns {mons[:6]} {[f'{y}' + ('(p)' if p else '') for y, p in years[:6]]} are "
                       f"not [{want} {year - 1}, {prev_m} {prev_y}, {want} {year}(p)]: column order unverified, "
                       f"value not taken")
    return True, ""


def parse_bls_cpi(body, ref: dict | None = None) -> dict:
    """BLS 'Consumer Price Index' news release text (bls.gov/news.release/cpi.nr0.htm; documented layout, see
    EXP-RELEASE.md). Values: cpi_mom_sa, cpi_yoy_nsa, core_mom_sa, core_yoy_nsa, one decimal, percent."""
    r = _res("bls_cpi")
    t = norm_text(body)
    r["release_date"] = embargo_date(t)
    M = "(" + "|".join(MONTHS) + ")"
    V = rf"({UP}|{DOWN}|{FLAT})"
    want = (ref or {}).get("month")
    # headline all items, seasonally adjusted, one month
    a = [(m.group(0), m.group(1), m.group(2), m.group(3)) for m in re.finditer(
        rf"Consumer Price Index for All Urban Consumers \(CPI-U\) {V}(?: (-?\d+(?:\.\d+)?) percent)? on a seasonally "
        rf"adjusted basis (?:in|for) {M}", t)]
    a += [(m.group(0), m.group(1), None, m.group(2)) for m in re.finditer(
        rf"Consumer Price Index for All Urban Consumers \(CPI-U\) ({FLAT}) in {M} on a seasonally adjusted basis", t)]
    found = []
    for snip, verb, num, mon in a:
        r["ref_month"] = mon if mon == want else (r["ref_month"] or mon)
        if num is not None and not re.fullmatch(r"\d\.\d", num):
            r["problems"].append(f"cpi_mom_sa: {num!r} is not one decimal")
            continue
        v, why = signed_value(verb, num)
        if v is None:
            r["problems"].append(f"cpi_mom_sa: {why}")
            continue
        if want and mon != want:
            continue
        found.append((snip, v.quantize(Decimal("0.1"))))
    if found:
        _one_value(r, "cpi_mom_sa", found, "0.1", found[0][0])
    # all items, 12 months, not seasonally adjusted
    b = [(m.group(0), m.group(1), m.group(2), None) for m in re.finditer(
        rf"Over the (?:last|past) 12 months, the all items index {V} (-?\d+(?:\.\d+)?) percent before seasonal "
        rf"adjustment", t)]
    b += [(m.group(0), m.group(1), m.group(2), m.group(3)) for m in re.finditer(
        rf"The all items index {V} (-?\d+(?:\.\d+)?) percent for the 12 months ending {M}", t)]
    found = []
    for snip, verb, num, mon in b:
        if not re.fullmatch(r"\d\.\d", num):
            r["problems"].append(f"cpi_yoy_nsa: {num!r} is not one decimal")
            continue
        if mon and want and mon != want:
            continue
        v, _ = signed_value(verb, num)
        found.append((snip, v.quantize(Decimal("0.1"))))
    if found:
        _one_value(r, "cpi_yoy_nsa", found, "0.1", found[0][0])
    # core, one month (seasonally adjusted)
    c = [(m.group(0), m.group(1), m.group(2), m.group(3)) for m in re.finditer(
        rf"The index for all items less food and energy {V}(?: (-?\d+(?:\.\d+)?) percent)? in {M}", t)]
    found = []
    for snip, verb, num, mon in c:
        if num is not None and not re.fullmatch(r"\d\.\d", num):
            r["problems"].append(f"core_mom_sa: {num!r} is not one decimal")
            continue
        v, why = signed_value(verb, num)
        if v is None:
            r["problems"].append(f"core_mom_sa: {why}")
            continue
        if want and mon != want:
            continue
        found.append((snip, v.quantize(Decimal("0.1"))))
    if found:
        _one_value(r, "core_mom_sa", found, "0.1", found[0][0])
    # core, 12 months
    d = [(m.group(0), m.group(1), m.group(2), m.group(3)) for m in re.finditer(
        rf"(?:The all items less food and energy index|The index for all items less food and energy) {V} "
        rf"(-?\d+(?:\.\d+)?) percent (?:over the (?:last|past) 12 months|for the 12 months ending {M})", t)]
    found = []
    for snip, verb, num, mon in d:
        if not re.fullmatch(r"\d\.\d", num):
            r["problems"].append(f"core_yoy_nsa: {num!r} is not one decimal")
            continue
        if mon and want and mon != want:
            continue
        v, _ = signed_value(verb, num)
        found.append((snip, v.quantize(Decimal("0.1"))))
    if found:
        _one_value(r, "core_yoy_nsa", found, "0.1", found[0][0])
    # Table A cross-check (7 monthly SA columns + the unadjusted 12-month column)
    num = r"-?\d+\.\d"
    _, first_row = _table_row_at(t, "All items", 8, num)
    cols_ok, cols_why = cpi_columns_ok(t, first_row, want) if first_row >= 0 else (False, "")
    for label, qm, qy in (("All items", "cpi_mom_sa", "cpi_yoy_nsa"),
                          ("All items less food and energy", "core_mom_sa", "core_yoy_nsa")):
        row = _table_row(t, label, 8, num)
        if row is None:
            r["notes"].append(f"Table A row {label!r} not recognised (cross-check unavailable)")
            r.setdefault("cross_check", {})[label] = None
            continue
        if not cols_ok:
            r["notes"].append(f"Table A row {label!r}: {cols_why}")
            r.setdefault("cross_check", {})[label] = None
            continue
        agree = True
        for q, v in ((qm, row[6]), (qy, row[7])):
            if q in r["values"] and D(r["values"][q]["value"]) != D(v):
                r["problems"].append(f"{q}: headline {r['values'][q]['value']} but Table A {label!r} shows {v}")
                agree = False
        r.setdefault("cross_check", {})[label] = "agrees" if agree else "DISAGREES"
    return _finish(r, ref, (ref or {}).get("required") or ["cpi_mom_sa", "cpi_yoy_nsa", "core_mom_sa", "core_yoy_nsa"])


def parse_bls_empsit(body, ref: dict | None = None) -> dict:
    """BLS 'The Employment Situation' news release text (bls.gov/news.release/empsit.nr0.htm; documented layout).
    Values: payrolls_change_k (thousands, signed, exact) and unemployment_rate (percent, one decimal)."""
    r = _res("bls_empsit")
    t = norm_text(body)
    r["release_date"] = embargo_date(t)
    want = (ref or {}).get("month")
    M = "(" + "|".join(MONTHS) + ")"
    V = rf"({UP}|{DOWN}|{FLAT}|showed little change)"
    NUMK = r"[+-]?\d{1,3}(?:,\d{3})+"
    hits = []
    for h in re.finditer(rf"Total nonfarm payroll employment {V}(?: by)? ?(?:\(({NUMK})\)|({NUMK}))? in {M}"
                         rf"(?: \(({NUMK})\))?", t):
        num_before = h.group(2) or h.group(3)
        num_after = h.group(5)                    # 'changed little in August (+22,000)'
        if num_before and num_after:
            r["problems"].append("payrolls_change_k: two numbers in the headline")
        hits.append((h, h.group(1), num_before or num_after, h.group(4)))
    pay, rate = [], []
    for h, verb, num, mon in hits:
        r["ref_month"] = mon if mon == want else (r["ref_month"] or mon)
        if want and mon != want:
            continue
        if num is None:
            r["problems"].append(f"payrolls_change_k: '{verb}' without a number")
        else:
            digits = num.replace(",", "").replace("+", "")
            if not digits.lstrip("-").endswith("000"):
                r["problems"].append(f"payrolls_change_k: {num!r} is not a whole number of thousands")
            else:
                n = Decimal(digits) / 1000
                if re.fullmatch(DOWN, verb) and n > 0:
                    n = -n
                if re.fullmatch(UP, verb) and n < 0:
                    r["problems"].append(f"payrolls_change_k: verb '{verb}' with negative {num}")
                pay.append((h.group(0), n.quantize(Decimal("1"))))
        sent = _sentence_from(t, h.start())
        mu = re.search(rf"the unemployment rate ({UP}|{DOWN}) to (\d+(?:\.\d+)?) percent", sent)
        mf = re.search(r"the unemployment rate (?:was unchanged|was little changed|changed little|held steady|"
                       r"remained|was essentially unchanged|held|was) at (\d+(?:\.\d+)?) percent", sent)
        # 'the unemployment rate, at 4.6 percent, changed little' (Dec 2025) and 'the unemployment rate was 4.4 percent'
        mc = re.search(rf"the unemployment rate, at (\d+(?:\.\d+)?) percent, (?:{FLAT}|{UP}|{DOWN})", sent)
        mw = re.search(r"the unemployment rate (?:was|remained|stood) (\d+(?:\.\d+)?) percent", sent)
        mm = mu or mf or mc or mw
        if mm:
            num = mm.group(mm.lastindex)
            if not re.fullmatch(r"\d\.\d", num):
                r["problems"].append(f"unemployment_rate: {num!r} is not one decimal")
            else:
                rate.append((mm.group(0), D(num)))
    if pay:
        _one_value(r, "payrolls_change_k", pay, "1", pay[0][0])
    if rate:
        _one_value(r, "unemployment_rate", rate, "0.1", rate[0][0])
    # Summary tables (cross-check; required when the config says so): household 'Unemployment rate' row,
    # establishment 'Total nonfarm' row; the column header must say [month a year ago, month-2, month-1, month]
    year = ref_year(ref)
    row, at = _table_row_at(t, "Unemployment rate", 4, r"\d+\.\d")
    if row is not None:
        ok_cols, why_cols = empsit_columns_ok(t, at, "Summary table A", want, year)
        if not ok_cols:
            r["notes"].append(why_cols)
            row = None
    if row is not None and "unemployment_rate" in r["values"]:
        ok = D(row[3]) == D(r["values"]["unemployment_rate"]["value"])
        r.setdefault("cross_check", {})["Unemployment rate"] = "agrees" if ok else f"DISAGREES (table {row})"
        if not ok:
            r["problems"].append(f"unemployment_rate: headline {r['values']['unemployment_rate']['value']} but "
                                 f"Summary table A shows {row[3]}")
    else:
        r.setdefault("cross_check", {})["Unemployment rate"] = None
        r["notes"].append("Summary table A row 'Unemployment rate' not recognised (cross-check unavailable)")
    row, at = _table_row_at(t, "Total nonfarm", 4, r"-?\d{1,3}(?:,\d{3})*")
    if row is not None:
        ok_cols, why_cols = empsit_columns_ok(t, at, "Summary table B", want, year)
        if not ok_cols:
            r["notes"].append(why_cols)
            row = None
    if row is not None and "payrolls_change_k" in r["values"]:
        ok = D(row[3].replace(",", "")) == D(r["values"]["payrolls_change_k"]["value"])
        r.setdefault("cross_check", {})["Total nonfarm"] = "agrees" if ok else f"DISAGREES (table {row})"
        if not ok:
            r["problems"].append(f"payrolls_change_k: headline {r['values']['payrolls_change_k']['value']} but "
                                 f"Summary table B shows {row[3]}")
    else:
        r.setdefault("cross_check", {})["Total nonfarm"] = None
        r["notes"].append("Summary table B row 'Total nonfarm' not recognised (cross-check unavailable)")
    return _finish(r, ref, (ref or {}).get("required") or ["payrolls_change_k", "unemployment_rate"])


def parse_bls_jolts(body, ref: dict | None = None) -> dict:
    """BLS 'Job Openings and Labor Turnover' news release text (bls.gov/news.release/jolts.nr0.htm; documented
    layout). Value: jolts_openings_k, seasonally adjusted total nonfarm job openings in THOUSANDS from Table A (the
    market resolves on thousands). Without the table only the headline millions (unit 100 thousand) is known, which
    the mapping then treats as within rounding distance of a 0.1M boundary (skipped)."""
    r = _res("bls_jolts")
    t = norm_text(body)
    r["release_date"] = embargo_date(t)
    want = (ref or {}).get("month")
    M = "(" + "|".join(MONTHS) + ")"
    title = re.search(r"JOB OPENINGS AND LABOR TURNOVER\s*-+\s*([A-Z]+)\s+(\d{4})", t)
    if title:
        r["title_month"] = month_name(title.group(1))
    V = rf"({UP}|{DOWN}|{FLAT}|unchanged)"
    hits = list(re.finditer(rf"(?:The number of job openings|Job openings) (?:was |were )?{V}(?: by (?:\d[\d,]*|\d+\.\d million))? "
                            rf"(?:at|to) (\d+(?:\.\d+)?) million (?:on the last business day of|in) {M}", t))
    head = []
    for h in hits:
        mon = h.group(3)
        r["ref_month"] = mon if mon == want else (r["ref_month"] or mon)
        if want and mon != want:
            continue
        if not re.fullmatch(r"\d+\.\d", h.group(2)):
            r["problems"].append(f"jolts headline {h.group(2)!r} million is not one decimal")
            continue
        head.append((h.group(0), D(h.group(2))))
    if not hits and r.get("title_month"):
        r["ref_month"] = r["title_month"]          # headline wording not recognised: the title names the month
        r["notes"].append("no headline sentence recognised; reference month taken from the title")
    if title and r.get("title_month") and r["ref_month"] and r["title_month"] != r["ref_month"]:
        r["problems"].append(f"title month {r['title_month']} differs from headline month {r['ref_month']}")
    m = re.search(r"JOB OPENINGS\s*\|?\s*Total\s*(?:\.{2,}|\|)?[\s.|]*(\d{1,2},\d{3})[\s|]+(\d{1,2},\d{3})[\s|]+"
                  r"(\d{1,2},\d{3})(?![\d,])", t)
    cols_ok, cols_why = jolts_columns_ok(t, m.start(), want, ref_year(ref)) if m else (False, "")
    if m and not cols_ok:
        r.setdefault("cross_check", {})["Table A Total"] = None
        r["problems"].append(cols_why)
    elif m:
        level = Decimal(m.group(3).replace(",", ""))
        r.setdefault("cross_check", {})["Table A Total"] = m.group(0)[:160]
        if head:
            hm = {str(v) for _, v in head}
            rounded = (level / 1000).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            if len(hm) != 1 or D(hm.pop()) != rounded:
                r["problems"].append(f"Table A total {level} thousand does not round to the headline "
                                     f"{[str(v) for _, v in head]} million")
            else:
                r["values"]["jolts_openings_k"] = {"value": str(level), "unit": "1", "text": m.group(0)[:200]}
        else:
            r["problems"].append("Table A found but no headline sentence for the reference month")
    else:
        r.setdefault("cross_check", {})["Table A Total"] = None
        r["notes"].append("Table A 'Total' job openings row not recognised: only the rounded headline is known")
        if head:
            vals = {str(v) for _, v in head}
            if len(vals) == 1:
                r["values"]["jolts_openings_k"] = {"value": str(D(vals.pop()) * 1000), "unit": "100",
                                                   "text": head[0][0][:200]}
            else:
                r["problems"].append(f"headline matches disagree {sorted(vals)}")
    return _finish(r, ref, ["jolts_openings_k"])


PARSERS = {"fed_statement": parse_fed_statement, "bls_cpi": parse_bls_cpi, "bls_empsit": parse_bls_empsit,
           "bls_jolts": parse_bls_jolts}


# ============================================================================= buckets and mapping
def _bound(x):
    return None if x is None else D(x)


def contains(b: dict, x: Decimal) -> bool:
    lo, hi = _bound(b["lo"]), _bound(b["hi"])
    if lo is not None and (x < lo or (x == lo and not b["lo_incl"])):
        return False
    if hi is not None and (x > hi or (x == hi and not b["hi_incl"])):
        return False
    return True


def validate_table(tb: dict) -> None:
    """The buckets must partition the value line: range tables contiguous [lo, hi) from -inf to +inf; point tables
    every grid value (step = unit) exactly once from the lower tail to the upper tail. Raises Refusal."""
    bs = tb["buckets"]
    unit = D(tb["unit"])
    if not bs:
        raise Refusal(f"table {tb.get('key')}: no buckets")
    if len({b["yes_token"] for b in bs}) != len(bs) or len({b["condition_id"] for b in bs}) != len(bs):
        raise Refusal(f"table {tb.get('key')}: duplicate token or condition id")
    if bs[0]["lo"] is not None or bs[-1]["hi"] is not None:
        raise Refusal(f"table {tb.get('key')}: first bucket must be open below and last open above")
    for a, b in zip(bs, bs[1:]):
        if tb["kind"] == "range":
            if a["hi"] is None or b["lo"] is None or D(a["hi"]) != D(b["lo"]) or a["hi_incl"] or not b["lo_incl"]:
                raise Refusal(f"table {tb.get('key')}: gap or overlap between {a['label']!r} and {b['label']!r}")
        else:
            if a["hi"] is None or b["lo"] is None or not a["hi_incl"] or not b["lo_incl"] or D(b["lo"]) - D(a["hi"]) != unit:
                raise Refusal(f"table {tb.get('key')}: grid gap or overlap between {a['label']!r} and {b['label']!r}")
    for b in bs:
        if b["lo"] is not None and b["hi"] is not None and D(b["lo"]) > D(b["hi"]):
            raise Refusal(f"table {tb.get('key')}: empty bucket {b['label']!r}")
        if tb["kind"] == "point" and b["lo"] is not None and b["hi"] is not None and D(b["lo"]) != D(b["hi"]):
            raise Refusal(f"table {tb.get('key')}: point bucket {b['label']!r} is a range")


def map_value(tb: dict, value, unit) -> tuple[dict | None, str]:
    """(bucket, '') or (None, reason). The parsed value carries the unit it was printed in. If that unit is coarser
    than the market's resolution unit, the true value lies in [v - u/2, v + u/2]; a range table adds a guard band of
    half its resolution unit (a value printed exactly on a boundary, e.g. 7,300 thousand, is skipped even though the
    rules send it to the higher bracket). The whole interval must sit inside ONE bucket."""
    v, u, ru = D(value), D(unit), D(tb["unit"])
    if u < ru:
        return None, f"value printed to {u} but the market resolves on {ru}: format mismatch"
    if u == ru and (v / ru) != (v / ru).to_integral_value():
        return None, f"value {v} is not a multiple of the resolution unit {ru}: not an exact match"
    half = u / 2 if u > ru else Decimal(0)
    guard = D(tb.get("guard") or (ru / 2 if tb["kind"] == "range" else 0))
    lo, hi = v - half - guard, v + half + guard
    inside = [b for b in tb["buckets"] if contains(b, lo) and contains(b, hi)]
    if len(inside) == 1:
        return inside[0], ""
    touched = [b["label"] for b in tb["buckets"] if contains(b, lo) or contains(b, hi) or
               (_bound(b["lo"]) is not None and lo <= _bound(b["lo"]) <= hi)]
    return None, (f"value {v} (interval {lo}..{hi}) touches {touched}: within rounding distance of a bucket "
                  f"boundary, skipped")


# ----------------------------------------------------------------------------- bucket labels -> intervals
NUM = r"-?\d+(?:\.\d+)?"


def _clean(s: str) -> str:
    for k, v in DASHES.items():
        s = s.replace(k, v)
    return re.sub(r"\s+", " ", s.strip())


def bucket_interval(label_kind: str, label: str, question: str) -> dict:
    """Bucket interval from the market's own title and question, both must agree. Range buckets 'X to Y' are
    [X, Y) because the rules say a value exactly between two brackets resolves to the higher bracket."""
    L, Q = _clean(label), _clean(question)

    def r_(lo, hi):
        return {"lo": S(lo), "lo_incl": lo is not None, "hi": S(hi), "hi_incl": False}

    def p_(lo, hi):
        return {"lo": S(lo), "lo_incl": lo is not None, "hi": S(hi), "hi_incl": hi is not None}

    if label_kind == "millions_range":            # JOLTS, thousands of openings (7.2M -> 7200)
        class _K:
            def __rmul__(self, x):
                y = x * 1000
                return y.quantize(Decimal(1)) if y == y.to_integral_value() else y
        k = _K()
        if m := re.fullmatch(rf"<\s*({NUM})M", L):
            iv, qrx = r_(None, D(m.group(1)) * k), rf"below {re.escape(m.group(1))}M"
        elif m := re.fullmatch(rf"({NUM})M\s*(?:to|-)\s*({NUM})M", L):
            iv, qrx = r_(D(m.group(1)) * k, D(m.group(2)) * k), rf"between {re.escape(m.group(1))}M and {re.escape(m.group(2))}M"
        elif m := re.fullmatch(rf"({NUM})M\+", L):
            iv, qrx = r_(D(m.group(1)) * k, None), rf"(?:at least|or more|above) {re.escape(m.group(1))}M|{re.escape(m.group(1))}M or more"
        else:
            raise Refusal(f"label {label!r} is not a JOLTS bracket")
    elif label_kind == "k_range":                 # payrolls, thousands of jobs
        def ab(x):
            return re.escape(str(abs(D(x))))
        if m := re.fullmatch(rf"<\s*({NUM})k", L):
            x = m.group(1)
            iv = r_(None, D(x))
            qrx = rf"less than {re.escape(x)}k" if D(x) >= 0 else rf"lose more than {ab(x)}k"
        elif m := re.fullmatch(rf"({NUM})k?\s*(?:to|-)\s*({NUM})k?", L):
            lo_, hi_ = m.group(1), m.group(2)
            iv = r_(D(lo_), D(hi_))
            if D(hi_) <= 0:
                qrx = rf"lose between {ab(hi_)}k? and {ab(lo_)}k"
            elif D(lo_) >= 0:
                qrx = rf"add between {re.escape(lo_)}k? and {re.escape(hi_)}k"
            else:
                raise Refusal(f"label {label!r}: a bracket across zero is not supported")
        elif m := re.fullmatch(rf"({NUM})k\+", L):
            iv, qrx = r_(D(m.group(1)), None), rf"(?:at least|more than) {re.escape(m.group(1))}k|{re.escape(m.group(1))}k or more"
        else:
            raise Refusal(f"label {label!r} is not a payrolls bracket")
    elif label_kind == "pct_point":               # one-decimal percent buckets
        # two question styles: "be 0.3%" / "be 0.3% or lower" (2026-11 events) and "increase by 0.3%" /
        # "decrease by 0.3% or more" / "stay flat (0.0%)" (earlier events); either must state the same bucket
        def mv(x, tail):
            x = D(x)
            if x > 0:
                return rf"increase by {re.escape(str(x))}%{tail}"
            if x < 0:
                return rf"decrease by {re.escape(str(-x))}%{tail}"
            return r"stay flat \(0\.0%\)" + tail
        if m := re.fullmatch(rf"(?:≤|<=)\s*({NUM})%", L):
            x = m.group(1)
            old_style = (rf"decrease by {re.escape(str(-D(x)))}% or more" if D(x) < 0 else
                         r"stay flat \(0\.0%\) or decrease" if D(x) == 0 else rf"increase by {re.escape(x)}% or less")
            iv, qrx = p_(None, D(x)), rf"{re.escape(x)}% or (?:lower|less)|≤\s*{re.escape(x)}%|{old_style}"
        elif m := re.fullmatch(rf"(?:≥|>=)\s*({NUM})%", L) or re.fullmatch(rf"({NUM})%\+", L):
            x = m.group(1)
            old_style = rf"increase by {re.escape(x)}% or more" if D(x) > 0 else r"(?!x)x"
            iv, qrx = p_(D(x), None), rf"{re.escape(x)}% or (?:higher|more)|≥\s*{re.escape(x)}%|{old_style}"
        elif m := re.fullmatch(rf"({NUM})%", L):
            x = m.group(1)
            iv, qrx = p_(D(x), D(x)), rf"be {re.escape(x)}%(?: in| \?|\?)|{mv(x, r'(?: in|\?)')}"
        else:
            raise Refusal(f"label {label!r} is not a one-decimal percent bucket")
        for x in (iv["lo"], iv["hi"]):
            if x is not None and not re.fullmatch(r"-?\d+\.\d", x):
                raise Refusal(f"label {label!r}: bound {x} is not one decimal")
    elif label_kind == "fed_bps":                 # change of the upper bound in bps
        table = {"50+ bps decrease": (p_(None, D(-50)), r"decrease interest rates by 50\+ bps"),
                 "25 bps decrease": (p_(D(-25), D(-25)), r"decrease interest rates by 25 bps"),
                 "No change": (p_(D(0), D(0)), r"no change in Fed interest rates"),
                 "25 bps increase": (p_(D(25), D(25)), r"increase interest rates by 25 bps"),
                 "25+ bps increase": (p_(D(25), None), r"increase interest rates by 25\+ bps"),
                 "50+ bps increase": (p_(D(50), None), r"increase interest rates by 50\+ bps")}
        if L not in table:
            raise Refusal(f"label {label!r} is not a Fed decision bucket")
        iv, qrx = table[L]
    else:
        raise Refusal(f"unknown label kind {label_kind}")
    if not re.search(qrx, Q, flags=re.IGNORECASE):
        raise Refusal(f"question {question!r} does not state the bucket of its title {label!r}")
    return iv


KIND_OF = {"millions_range": ("range", "1"), "k_range": ("range", "1"), "pct_point": ("point", "0.1"),
           "fed_bps": ("point", "25")}
RULE_CLAUSE = {"range": r"exactly between two brackets[^.]*higher",
               "point": r"one decimal|rounded up to the nearest 25"}


def build_table(event: dict, key: str, quantity: str, label_kind: str, extra: dict | None = None,
                require_open: bool = True) -> dict:
    """Mapping table of one gamma event (as returned by GET /events?slug=)."""
    kind, unit = KIND_OF[label_kind]
    rows = []
    for m in event.get("markets") or []:
        if require_open and (m.get("closed") or not m.get("acceptingOrders")):
            raise Refusal(f"{m.get('slug')}: market closed or not accepting orders")
        desc = m.get("description") or ""
        clause = re.search(RULE_CLAUSE[kind], desc, flags=re.IGNORECASE | re.S)
        if not clause:
            raise Refusal(f"{m.get('slug')}: rules text lacks the clause the {kind} table relies on "
                          f"({RULE_CLAUSE[kind]!r}); not mapped")
        outcomes = json.loads(m.get("outcomes") or "[]")
        toks = json.loads(m.get("clobTokenIds") or "[]")
        if outcomes != ["Yes", "No"] or len(toks) != 2:
            raise Refusal(f"{m.get('slug')}: outcomes {outcomes} are not Yes/No")
        iv = bucket_interval(label_kind, m.get("groupItemTitle") or "", m.get("question") or "")
        fee = (m.get("feeSchedule") or {}).get("rate")
        rows.append({"label": m.get("groupItemTitle"), "question": m.get("question"), "market_slug": m.get("slug"),
                     "condition_id": m.get("conditionId"), "yes_token": toks[0], "no_token": toks[1], **iv,
                     "tick": S(m.get("orderPriceMinTickSize")), "min_size": S(m.get("orderMinSize")),
                     "neg_risk": bool(m.get("negRisk")), "seconds_delay": int(m.get("secondsDelay") or 0),
                     "fee_rate": S(fee if fee is not None else FEE_RATE_DEFAULT),
                     "rules_sha256": hashlib.sha256(desc.encode()).hexdigest(),
                     "rules_clause": re.sub(r"\s+", " ", clause.group(0))[:200]})

    def sort_key(b):
        return (D(b["lo"]) if b["lo"] is not None else Decimal("-1e18"))
    rows.sort(key=sort_key)
    tb = {"key": key, "quantity": quantity, "event_slug": event.get("slug"), "event_id": str(event.get("id")),
          "event_title": event.get("title"), "kind": kind, "unit": unit, "label_kind": label_kind,
          "guard": S(D(unit) / 2) if kind == "range" else "0", "tie_rule": "higher bracket" if kind == "range" else None,
          "buckets": rows, **(extra or {})}
    validate_table(tb)
    return tb


# ============================================================================= release specs (December 2026)
SPECS = {
    "jolts-2026-10": {
        "title": "JOLTS, October 2026 (BLS)", "T_utc": "2026-12-01T15:00:00Z",
        "ref": {"month": "October", "year": 2026, "release_date": "December 1, 2026"},
        "sources": [{"name": "BLS JOLTS news release (text)", "url": "https://www.bls.gov/news.release/jolts.nr0.htm",
                     "parser": "bls_jolts", "bust": False}],
        "require_cross_check": True,
        "tables": [{"key": "openings", "quantity": "jolts_openings_k", "slug": "jolts-job-openings-october-2026",
                    "label_kind": "millions_range"}]},
    "empsit-2026-11": {
        "title": "Employment Situation, November 2026 (BLS)", "T_utc": "2026-12-04T13:30:00Z",
        "ref": {"month": "November", "year": 2026, "release_date": "December 4, 2026"},
        "sources": [{"name": "BLS Employment Situation news release (text)",
                     "url": "https://www.bls.gov/news.release/empsit.nr0.htm", "parser": "bls_empsit", "bust": False}],
        "require_cross_check": True,      # L7: Summary-table cross-check with column header check
        "tables": [{"key": "unemployment", "quantity": "unemployment_rate", "slug": "november-unemployment-rate-2026",
                    "label_kind": "pct_point"},
                   {"key": "payrolls", "quantity": "payrolls_change_k", "slug": "how-many-jobs-added-in-november-2026",
                    "label_kind": "k_range"}]},
    "fomc-2026-12": {
        "title": "FOMC statement, 9 December 2026 (Federal Reserve)", "T_utc": "2026-12-09T19:00:00Z",
        "ref": {"release_date": "December 9, 2026", "prev_upper": "4",
                "prev_upper_source": "FOMC statement of October 28, 2026: target range 3-3/4 to 4 percent "
                                     "(fixtures/fomc/monetary20261028a.htm)"},
        "sources": [{"name": "Fed statement page (URL known in advance; 404 until published)",
                     "url": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm",
                     "parser": "fed_statement", "bust": True}],
        "require_cross_check": False,
        "tables": [{"key": "decision", "quantity": "fomc_upper_change_bps",
                    "slug": "fed-decision-in-december-20260729232808632", "label_kind": "fed_bps"}]},
    "cpi-2026-11": {
        "title": "Consumer Price Index, November 2026 (BLS)", "T_utc": "2026-12-10T13:30:00Z",
        "ref": {"month": "November", "year": 2026, "release_date": "December 10, 2026"},
        "sources": [{"name": "BLS CPI news release (text)", "url": "https://www.bls.gov/news.release/cpi.nr0.htm",
                     "parser": "bls_cpi", "bust": False}],
        "require_cross_check": True,      # L7: Table A cross-check with column header check
        "tables": [{"key": "cpi_mom", "quantity": "cpi_mom_sa", "slug": "november-inflation-us-monthly",
                    "label_kind": "pct_point"},
                   {"key": "cpi_yoy", "quantity": "cpi_yoy_nsa", "slug": "november-inflation-us-annual",
                    "label_kind": "pct_point"},
                   {"key": "core_mom", "quantity": "core_mom_sa", "slug": "core-cpi-mom-november-2026",
                    "label_kind": "pct_point"},
                   {"key": "core_yoy", "quantity": "core_yoy_nsa", "slug": "core-cpi-yoy-november-2026",
                    "label_kind": "pct_point"}]},
}


def http_get_json(url: str, params: dict | None = None, timeout: float = 20.0):
    import httpx
    r = httpx.get(url, params=params, timeout=timeout, headers={"User-Agent": "pm-pilot-exprelease/1.0",
                                                                "Accept-Encoding": "gzip"})
    r.raise_for_status()
    return r.json()


def gamma_event(slug: str) -> dict:
    es = http_get_json(f"{GAMMA}/events", {"slug": slug})
    if not es:
        raise Refusal(f"gamma event {slug!r} not found")
    return es[0]


def make_config(spec_id: str, spec: dict, events: dict, now: float) -> dict:
    tables = []
    for t in spec["tables"]:
        tables.append(build_table(events[t["slug"]], t["key"], t["quantity"], t["label_kind"]))
    cfg = {"id": spec_id, "title": spec["title"], "T_utc": spec["T_utc"], "ref": spec["ref"],
           "sources": spec["sources"], "max_rps_per_site": MAX_RPS_PER_SITE, "user_agent": BROWSER_UA,
           "require_cross_check": spec.get("require_cross_check", False), "tables": tables,
           "frozen_utc": utc(now), "frozen_by": VERSION, "table_sha256": table_hash(tables)}
    cfg["config_sha256"] = config_hash(cfg)
    return cfg


def cmd_freeze(a) -> int:
    ids = list(SPECS) if a.all else [a.spec]
    for sid in ids:
        if sid not in SPECS:
            raise Refusal(f"unknown spec {sid!r}; known: {', '.join(SPECS)}")
        spec = SPECS[sid]
        now = time.time()
        if now >= parse_utc(spec["T_utc"]) - 600:
            raise Refusal(f"{sid}: less than 10 minutes before T; a table is frozen before T, not at it")
        events = {t["slug"]: gamma_event(t["slug"]) for t in spec["tables"]}
        if sid.startswith("fomc"):
            fx = FIXTURES_DIR / "fomc" / "monetary20261028a.htm"
            if fx.exists():
                pr = parse_fed_statement(fx.read_bytes(), {"release_date": "October 28, 2026"})
                if pr.get("target_range", [None, None])[1] != spec["ref"]["prev_upper"]:
                    raise Refusal(f"previous upper bound {spec['ref']['prev_upper']} does not match the saved "
                                  f"October statement ({pr.get('target_range')})")
        cfg = make_config(sid, spec, events, now)
        path = RELEASES_DIR / f"{sid}.json"
        RELEASES_DIR.mkdir(parents=True, exist_ok=True)
        if path.exists() and not a.force:
            raise Refusal(f"{path} exists; a frozen table is not overwritten (use --force before T to re-freeze)")
        path.write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        out(f"  {sid}: {len(cfg['tables'])} table(s), "
            f"{sum(len(t['buckets']) for t in cfg['tables'])} buckets, sha256 {cfg['table_sha256'][:16]}..  -> {path}")
        for t in cfg["tables"]:
            out(f"    {t['key']}: {t['event_slug']} ({t['kind']}, unit {t['unit']}, guard {t['guard']})")
            for b in t["buckets"]:
                lo = ("[" if b["lo_incl"] else "(") + (b["lo"] or "-inf")
                hi = (b["hi"] or "+inf") + ("]" if b["hi_incl"] else ")")
                out(f"      {b['label']:<18} {lo}, {hi}   yes ..{b['yes_token'][-8:]}  tick {b['tick']}")
    return 0


# ============================================================================= config loading and checks
def load_config(path: str, now: float | None = None, live: bool = False) -> dict:
    p = Path(path)
    if not p.exists():
        raise Refusal(f"config {p} not found")
    cfg = json.loads(p.read_text(encoding="utf-8"))
    for k in ("id", "T_utc", "ref", "sources", "tables", "table_sha256", "frozen_utc"):
        if k not in cfg:
            raise Refusal(f"config {p}: missing {k!r}")
    if table_hash(cfg["tables"]) != cfg["table_sha256"]:
        raise Refusal(f"config {p}: mapping table hash mismatch (edited after freezing?); nothing runs")
    if "config_sha256" in cfg and config_hash(cfg) != cfg["config_sha256"]:
        raise Refusal(f"config {p}: config hash mismatch (reference, sources, cross-check switch, rate or T edited "
                      f"after freezing?); nothing runs")
    if live and "config_sha256" not in cfg:
        raise Refusal(f"config {p}: no config_sha256 (frozen by an older version); re-freeze before a live run")
    T = parse_utc(cfg["T_utc"])
    if parse_utc(cfg["frozen_utc"]) >= T:
        raise Refusal(f"config {p}: table frozen at {cfg['frozen_utc']}, not before T {cfg['T_utc']}")
    if live and parse_utc(cfg["frozen_utc"]) > T - 600:
        raise Refusal(f"config {p}: table frozen at {cfg['frozen_utc']}, less than 10 minutes before T; live needs a "
                      f"table frozen at least 10 minutes before T (as `freeze` enforces)")
    for tb in cfg["tables"]:
        validate_table(tb)
        if tb["quantity"] not in {q for q in ALL_QUANTITIES}:
            raise Refusal(f"config {p}: unknown quantity {tb['quantity']}")
    if not cfg["sources"]:
        raise Refusal(f"config {p}: no source")
    for s in cfg["sources"]:
        if s["parser"] not in PARSERS:
            raise Refusal(f"config {p}: unknown parser {s['parser']}")
    if float(cfg.get("max_rps_per_site", MAX_RPS_PER_SITE)) > MAX_RPS_PER_SITE:
        raise Refusal(f"config {p}: max_rps_per_site above {MAX_RPS_PER_SITE}")
    if live and cfg.get("rehearsal"):
        raise Refusal(f"config {p} is a rehearsal config; never live")
    if live:
        if len([1 for t in cfg["tables"]]) > MAX_ORDERS_PER_RELEASE:
            out(f"  note: {len(cfg['tables'])} tables; at most {MAX_ORDERS_PER_RELEASE} orders will be sent")
        for s in cfg["sources"]:
            if not s["url"].startswith("https://"):
                raise Refusal(f"config {p}: live sources must be https (got {s['url']})")
            if s["parser"].startswith("bls_"):            # review L7: BLS parsers unverified on real pages
                if not cfg.get("require_cross_check"):
                    raise Refusal(f"config {p}: a BLS source in live mode needs require_cross_check true "
                                  f"(table cross-check with a verified column header)")
                good, why = real_bls_verified(s["parser"])
                if not good:
                    raise Refusal(f"config {p}: parser {s['parser']} not verified on the real BLS pages ({why}); "
                                  f"no live orders (EXP-RELEASE.md, precondition 2)")
    cfg["_T"] = T
    cfg["_path"] = str(p)
    return cfg


ALL_QUANTITIES = ["jolts_openings_k", "payrolls_change_k", "unemployment_rate", "cpi_mom_sa", "cpi_yoy_nsa",
                  "core_mom_sa", "core_yoy_nsa", "fomc_upper_change_bps"]


BLS_PARSER_PREFIX = {"bls_jolts": "jolts", "bls_empsit": "empsit", "bls_cpi": "cpi"}


def check_real_bls(fn: str, e: dict) -> tuple[bool, dict, dict]:
    """One saved real BLS release against fixtures/bls/expected.json: exact parse, the expected first-print values
    or brackets, and (all values present) a cross-check that agrees with a verified column header."""
    parser = {"jolts": parse_bls_jolts, "empsit": parse_bls_empsit, "cpi": parse_bls_cpi}[fn.split("_")[0]]
    pr = parser((FIXTURES_DIR / "bls" / fn).read_bytes(), {"month": e["month"], "release_date": e["release_date"]})
    got = {k: v["value"] for k, v in pr["values"].items()}
    good = pr["exact"] and all(D(got.get(k, "nan")) == D(v) for k, v in (e.get("values") or {}).items())
    for k, (lo, hi) in (e.get("ranges") or {}).items():
        x = got.get(k)
        good = good and x is not None and D(x) >= D(lo) and (hi is None or D(x) < D(hi))
    cc = pr.get("cross_check") or {}
    good = good and bool(cc) and all(v is not None and not str(v).startswith("DISAGREES") for v in cc.values())
    return bool(good), got, pr


def real_bls_verified(parser_name: str) -> tuple[bool, str]:
    """Live gate (review L7): every real release of this parser listed in expected.json is saved and passes."""
    manifest = FIXTURES_DIR / "bls" / "expected.json"
    prefix = BLS_PARSER_PREFIX.get(parser_name)
    if prefix is None or not manifest.exists():
        return False, "fixtures/bls/expected.json missing"
    exp = {k: v for k, v in json.loads(manifest.read_text()).items() if not k.startswith("_") and k.startswith(prefix + "_")}
    if not exp:
        return False, f"no {prefix} entries in expected.json"
    bad = []
    for fn, e in exp.items():
        if not (FIXTURES_DIR / "bls" / fn).exists():
            bad.append(f"{fn} not saved")
            continue
        try:
            good, _, _ = check_real_bls(fn, e)
        except Exception as ex:  # noqa: BLE001
            good = False
            bad.append(f"{fn}: {type(ex).__name__}")
            continue
        if not good:
            bad.append(f"{fn} does not pass")
    return (not bad), "; ".join(bad)


def parse_ref(cfg: dict) -> dict:
    ref = dict(cfg["ref"])
    ref["required"] = sorted({t["quantity"] for t in cfg["tables"]})
    return ref


# ============================================================================= the decision (pure, tested offline)
def decide(cfg: dict, parse: dict, det: dict, mode: str, ticket: Decimal, ledger: dict | None = None) -> dict:
    """Which orders to send for a detection. `det`: {'late_s': detection - T on the exchange clock (late bound),
    'offset_unc': clock offset uncertainty in s}. Returns {'send': bool, 'orders': [...], 'skipped': [...],
    'refusals': [...]}. In paper mode the same gates are evaluated and reported as 'would send'."""
    res = {"send": False, "orders": [], "skipped": [], "refusals": []}
    ticket = check_ticket(ticket)
    if not parse.get("is_new"):
        res["refusals"].append("document is not the configured release (date or reference month)")
        return res
    if not parse.get("exact"):
        res["refusals"].append(f"parse not exact: {parse.get('problems')}")
    if cfg.get("require_cross_check"):
        cc = parse.get("cross_check") or {}
        if not cc or any(v is None or str(v).startswith("DISAGREES") for v in cc.values()):
            res["refusals"].append(f"cross-check against the release table required but {cc}")
    late = det.get("late_s")
    if late is None or D(str(round(late, 3))) > MAX_DETECT_LATE_S:
        res["refusals"].append(f"detection at T{'+' if (late or 0) >= 0 else ''}{late if late is None else round(late, 3)} s "
                               f"(exchange clock, late bound) is later than T+{MAX_DETECT_LATE_S} s")
    unc = det.get("offset_unc")
    if unc is None or unc > MAX_OFFSET_UNCERTAINTY_S:
        res["refusals"].append(f"clock offset uncertainty {unc} s > {MAX_OFFSET_UNCERTAINTY_S} s")
    cs = det.get("clock_step_s")
    if cs is None or abs(cs) > MAX_CLOCK_STEP_S:
        res["refusals"].append(f"wall clock vs monotonic clock since the offset measurement: step {cs} s "
                               f"(unknown or > {MAX_CLOCK_STEP_S} s): the offset no longer applies")
    led = ledger or {}
    if led.get("halt"):
        res["refusals"].append(f"halt: {led['halt']}")
    spent = Decimal(0)
    used_markets = set(led.get("markets") or ())
    for tb in cfg["tables"]:
        v = (parse.get("values") or {}).get(tb["quantity"])
        if v is None:
            res["skipped"].append({"table": tb["key"], "why": f"{tb['quantity']} not parsed"})
            continue
        b, why = map_value(tb, v["value"], v["unit"])
        if b is None:
            res["skipped"].append({"table": tb["key"], "value": v["value"], "why": why})
            continue
        if b["condition_id"] in used_markets:
            res["skipped"].append({"table": tb["key"], "bucket": b["label"], "why": "one order per market: already used"})
            continue
        if len(res["orders"]) >= MAX_ORDERS_PER_RELEASE:
            res["skipped"].append({"table": tb["key"], "bucket": b["label"], "why": f"cap {MAX_ORDERS_PER_RELEASE} orders"})
            continue
        if spent + ticket > MAX_USD_PER_RELEASE:
            res["skipped"].append({"table": tb["key"], "bucket": b["label"], "why": f"cap {MAX_USD_PER_RELEASE} USD"})
            continue
        used_markets.add(b["condition_id"])
        spent += ticket
        res["orders"].append({"table": tb["key"], "quantity": tb["quantity"], "value": v["value"], "unit": v["unit"],
                              "bucket": b["label"], "condition_id": b["condition_id"], "token": b["yes_token"],
                              "tick": b["tick"], "min_size": b["min_size"], "fee_rate": b["fee_rate"],
                              "neg_risk": b["neg_risk"], "seconds_delay": b["seconds_delay"], "usd": str(ticket),
                              "limit": str(LIMIT)})
    res["send"] = bool(res["orders"]) and not res["refusals"]
    return res


def guard_signed(signed, token: str, ticket: Decimal) -> tuple[Decimal, Decimal]:
    """Last check on the signed order itself. Returns (spend in pUSD, implied price). Raises Refusal."""
    spend = smoke.guard_signed_buy(signed, ticket)          # side BUY and maker amount <= ticket
    if str(signed.order_type) != "FAK":
        raise Refusal(f"signed order type {signed.order_type} is not FAK; not posted")
    if bool(signed.post_only):
        raise Refusal("signed FAK is post-only; not posted")
    if str(signed.token_id) != str(token):
        raise Refusal("signed token differs from the mapped token; not posted")
    if int(signed.expiration or 0) != 0:
        raise Refusal("a FAK order carries no expiration; not posted")
    shares = D(signed.taker_amount) / smoke.USDC_UNIT
    if shares <= 0:
        raise Refusal("signed order buys no shares; not posted")
    implied = spend / shares
    if implied > HARD_MAX_LIMIT + Decimal("0.0001"):
        raise Refusal(f"signed price {implied:.6f} above the limit {HARD_MAX_LIMIT}; not posted")
    return spend, implied


def paper_fill(asks: list, limit: Decimal, usd: Decimal, min_size: Decimal, rate: Decimal) -> dict:
    """Walk the asks (ascending) while price <= limit until `usd` is spent; fee per level."""
    left, shares, cost, fee, levels = D(usd), Decimal(0), Decimal(0), Decimal(0), []
    for p, s in asks:
        p, s = D(p), D(s)
        if p > limit or left <= 0:
            break
        take = min(s, (left / p).quantize(Decimal("0.0001"), rounding=ROUND_DOWN))
        if take <= 0:
            break
        shares += take
        cost += take * p
        fee += fee_formula(take, p, rate)
        left -= take * p
        levels.append([str(p), str(take)])
    filled = shares >= D(min_size)
    return {"filled": filled, "shares": str(shares if filled else 0),
            "avg_price": S((cost / shares).quantize(Decimal("0.000001")) if filled and shares else None),
            "cost": str(cost.quantize(Decimal("0.000001")) if filled else 0), "fee": str(fee if filled else 0),
            "levels": levels, "reason": "" if filled else f"fillable {shares} < market minimum {min_size}"}


LATENCY_PROBES_S = (0.5, 1.0, 1.5)        # order-entry latencies at which the would-be fill is also computed (S2)


def latency_fills(books_by_t: list, od: dict, recv: float, T: float) -> list[dict]:
    """Would-be fill against the once-a-second book snapshot nearest to detection + latency (+ taker delay)."""
    tok = od["token"]
    snaps = [(bk[tok]["t"], bk[tok]) for _, bk in books_by_t if tok in bk]
    delay = int(od.get("seconds_delay") or 0)
    res = []
    for lat in LATENCY_PROBES_S:
        target = recv + lat + delay
        if not snaps:
            res.append({"latency_s": lat, "book": None, "fill": None, "why": "no book snapshot recorded"})
            continue
        t, b = min(snaps, key=lambda z: abs(z[0] - target))
        pf = paper_fill(b["asks"], LIMIT, D(od["usd"]), D(od.get("min_size") or 5), D(od.get("fee_rate") or FEE_RATE_DEFAULT))
        res.append({"latency_s": lat, "target_dt": round(target - T, 3), "book_dt": round(t - T, 3),
                    "miss_s": round(t - target, 3), "best_ask": S(b["asks"][0][0]) if b["asks"] else None,
                    "ask_size": S(b["asks"][0][1]) if b["asks"] else None, "fill": pf})
    return res


# ----------------------------------------------------------------------------- live ledger (across releases)
def live_record_files() -> list[str]:
    return sorted(glob.glob(str(OUT_DIR / "exp-release-*.live.jsonl")))


def read_jsonl(path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                raise Refusal(f"record {path} line {i} is not valid JSON; fix it before any live run") from None
    return rows


def build_ledger(rows: list[dict]) -> dict:
    """Orders posted live and their resolutions -> realised loss, halt reason, used markets. Worst case unless the
    exchange proved a zero match (review L1): an 'intent' row without a later post row (killed during the post,
    L3), an 'unknown' outcome, or an 'accepted' order without a proven zero fill count as the full ticket spent."""
    orders, res = {}, {}
    for r in rows:
        if r.get("type") == "post" and r.get("live"):
            prev = orders.get(r["condition_id"]) or {}
            keep = {k: prev[k] for k in ("filled_shares", "cost", "fee") if k in prev}
            orders[r["condition_id"]] = {**r, **keep}          # the final post row overrides the intent
        elif r.get("type") == "fill" and r.get("live"):
            orders.setdefault(r["condition_id"], {}).update({"filled_shares": r.get("shares"), "cost": r.get("cost"),
                                                             "fee": r.get("fee")})
        elif r.get("type") == "resolution":
            res[r["condition_id"]] = r

    def dec0(x):
        try:
            return D(x) if x not in (None, "", "None") else Decimal(0)
        except InvalidOperation:
            return Decimal(0)

    loss, halt, unresolved, wrong = Decimal(0), None, [], []
    for cid, o in orders.items():
        status = o.get("outcome")
        filled = dec0(o.get("filled_shares"))
        making = dec0(o.get("making"))                       # USD matched, from the post response
        if status in ("rejected", "refused") and filled == 0:
            continue                                          # never reached the book
        making_known = o.get("making") not in (None, "", "None")
        proven_zero = (status == "accepted" and o.get("filled_shares") is not None and filled == 0 and making_known
                       and making == 0 and "delay" not in str(o.get("status") or "").lower())
        exposed = filled > 0 or status in ("unknown", "intent", None) or (status == "accepted" and not proven_zero)
        rr = res.get(cid)
        if rr is None or rr.get("yes_won") is None:
            unresolved.append(cid)
            continue
        if not exposed:
            continue
        uncertain = filled == 0                               # exposed without a fill row showing shares
        cost = max(dec0(o.get("cost")), making, dec0(o.get("usd")) if uncertain else Decimal(0))
        fee = dec0(o.get("fee"))
        if not rr["yes_won"]:
            wrong.append(cid)
            loss += cost + fee
        elif filled > 0:
            loss -= filled - cost - fee            # a win reduces the realised loss (only a proven fill)
    loss = max(loss, Decimal(0))
    if wrong:
        halt = f"fill in a bucket that did not resolve Yes ({len(wrong)} market(s))"
    elif loss >= STOP_LOSS_USD:
        halt = f"realised losses {loss} >= {STOP_LOSS_USD} USD"
    return {"loss": loss, "halt": halt, "unresolved": unresolved, "markets": set(orders), "n_orders": len(orders)}


# ============================================================================= real environment (network)
class SourcePoller:
    """One official source: keep-alive client, browser-like UA, conditional requests, optional cache busting."""

    def __init__(self, src: dict, ua: str):
        import httpx
        self.src = src
        self.url = src["url"]
        self.host = re.sub(r"^https?://([^/]+).*$", r"\1", self.url)
        self.etag = None
        self.lastmod = None
        self.n = 0
        self.client = httpx.Client(timeout=httpx.Timeout(3.0, connect=3.0), follow_redirects=False, http2=False,
                                   headers={"User-Agent": ua, "Accept": "text/html,application/xhtml+xml,"
                                            "application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"})

    def fetch(self) -> dict:
        self.n += 1
        url = self.url
        if self.src.get("bust"):
            url += ("&" if "?" in url else "?") + f"_={int(time.time() * 1000)}{random.randrange(1000)}"
        hdr = {}
        if self.src.get("conditional", True):
            if self.etag:
                hdr["If-None-Match"] = self.etag
            if self.lastmod:
                hdr["If-Modified-Since"] = self.lastmod
        t0 = time.time()
        try:
            r = self.client.get(url, headers=hdr)
            body = r.content
            code = r.status_code
            h = {k.lower(): v for k, v in r.headers.items()
                 if k.lower() in ("etag", "last-modified", "age", "cache-control", "cf-cache-status", "x-cache", "date",
                                  "retry-after")}
        except Exception as e:  # noqa: BLE001
            return {"sent": t0, "recv": time.time(), "recv_mono": time.monotonic(), "code": f"ERR {type(e).__name__}",
                    "body": b"", "hdr": {}}
        t1, m1 = time.time(), time.monotonic()
        if code == 200:
            self.etag = h.get("etag") or self.etag
            self.lastmod = h.get("last-modified") or self.lastmod
        return {"sent": t0, "recv": t1, "recv_mono": m1, "code": code, "body": body, "hdr": h}

    def close(self):
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass


class RealEnv:
    def __init__(self, client, live: bool):
        import httpx
        self.c = client
        self.live = live
        self.http = httpx.Client(timeout=httpx.Timeout(5.0, connect=5.0),
                                 headers={"User-Agent": "pm-pilot-exprelease/1.0", "Accept-Encoding": "gzip"})
        self.lock = threading.Lock()

    def wall(self) -> float:
        return time.time()

    def mono(self) -> float:
        return time.monotonic()

    def sleep(self, s: float) -> None:
        time.sleep(max(0.0, s))

    def close(self):
        for c in (self.http, self.c):
            try:
                c.close()
            except Exception:  # noqa: BLE001
                pass

    def poller(self, src: dict, ua: str) -> SourcePoller:
        return SourcePoller(src, ua)

    def time_samples(self, n: int = 12, gap: float = 0.08) -> list[tuple[float, float, int]]:
        """(sent, received, server second) from GET /time (integer seconds)."""
        res = []
        for _ in range(n):
            t0 = time.time()
            try:
                r = self.http.get(f"{CLOB}/time")
                t1 = time.time()
                j = r.json()
                s = int(j if not isinstance(j, dict) else j.get("time"))
                res.append((t0, t1, s))
            except Exception:  # noqa: BLE001
                pass
            time.sleep(gap)
        return res

    def books(self, tokens: list[str]) -> dict:
        res = {}
        for i in range(0, len(tokens), BOOKS_CHUNK):
            r = self.http.post(f"{CLOB}/books", json=[{"token_id": t} for t in tokens[i:i + BOOKS_CHUNK]])
            t = time.time()
            r.raise_for_status()
            for b in r.json():
                asks = sorted(((D(x["price"]), D(x["size"])) for x in b.get("asks", [])), key=lambda z: z[0])
                bids = sorted(((D(x["price"]), D(x["size"])) for x in b.get("bids", [])), key=lambda z: -z[0])
                res[str(b["asset_id"])] = {"t": t, "asks": asks, "bids": bids, "ts": b.get("timestamp"),
                                           "min_size": b.get("min_order_size")}
        return res

    def trades(self, cond: str, start: int | None = None, limit: int = 500) -> list[dict]:
        p = {"condition": cond, "limit": limit}
        if start:
            p["start"] = start
        r = self.http.get(f"{DATA}/trades", params=p)
        r.raise_for_status()
        j = r.json()
        rows = j.get("data", j) if isinstance(j, dict) else j
        res = []
        for x in rows or []:
            res.append({"token": str(x.get("token_id") or x.get("asset")), "outcome": x.get("outcome"),
                        "side": x.get("side"), "price": str(x.get("price")), "size": str(x.get("size")),
                        "ts": int(x.get("timestamp")),
                        "k": hashlib.sha1(f"{x.get('transaction_hash')}|{x.get('token_id')}|{x.get('price')}|"
                                          f"{x.get('size')}|{x.get('side')}".encode()).hexdigest()[:12]})
        return res

    def gamma_event(self, slug: str) -> dict:
        r = self.http.get(f"{GAMMA}/events", params={"slug": slug})
        r.raise_for_status()
        es = r.json()
        if not es:
            raise Refusal(f"gamma event {slug} not found")
        return es[0]

    def resolutions(self, conds: list[str]) -> dict:
        """condition id -> True (Yes won) / False (No won) / None (not resolved)."""
        res = {}
        for i in range(0, len(conds), 20):
            r = self.http.get(f"{GAMMA}/markets", params=[("condition_ids", c) for c in conds[i:i + 20]] +
                              [("closed", "true"), ("limit", "50")])
            r.raise_for_status()
            for m in r.json():
                px = json.loads(m.get("outcomePrices") or "[]")
                yes = None
                if m.get("closed") and len(px) == 2:
                    if D(px[0]) >= Decimal("0.99") and D(px[1]) <= Decimal("0.01"):
                        yes = True
                    elif D(px[1]) >= Decimal("0.99") and D(px[0]) <= Decimal("0.01"):
                        yes = False
                res[m.get("conditionId")] = yes
        for c in conds:
            res.setdefault(c, None)
        return res

    def geoblock(self) -> dict:
        r = self.http.get(smoke.GEOBLOCK_URL, timeout=15)
        r.raise_for_status()
        g = r.json()
        res = {"blocked": g.get("blocked"), "country": g.get("country")}
        try:
            smoke.geoblock_or_refuse()
            res["urllib_blocked"] = False
        except Refusal:
            res["urllib_blocked"] = True
        return res

    # --- signing and the account
    def prepare(self, b: dict) -> None:
        if self.live:
            smoke.market_info(self.c, b["yes_token"])              # warm the SDK metadata cache before T
        else:
            register_offline_market(self.c, (b["yes_token"], b["no_token"]), b["condition_id"], D(b["tick"]),
                                    D(b["fee_rate"]), b["neg_risk"])

    def sign(self, token: str, usd: Decimal):
        return self.c.create_market_order(asset_id=token, side="BUY", amount=usd, max_price=LIMIT, order_type="FAK")

    def post(self, signed) -> dict:
        if not self.live:
            raise Refusal("internal: post called in paper mode")
        from polymarket.errors import RequestRejectedError
        try:
            r = self.c.post_order(signed)
        except RequestRejectedError as e:
            if 400 <= int(e.status) < 500 and int(e.status) not in (408, 429):
                return {"ok": False, "code": str(getattr(e, "code", "") or f"HTTP {e.status}"), "message": str(e)}
            raise
        if r.ok:
            return {"ok": True, "order_id": str(r.order_id), "status": str(r.status), "making": str(r.making_amount),
                    "taking": str(r.taking_amount)}
        return {"ok": False, "code": str(r.code), "message": str(r.message)}

    def my_fills(self, token: str, since: float) -> list[dict]:
        res = []
        for t in self.c.list_account_trades(asset_id=token, after=str(int(since) - 5)).iter_items():
            if t.trader_side != "TAKER" or t.side != "BUY":
                continue
            if str(t.status).upper().split(".")[-1] == "FAILED":
                continue
            res.append({"price": str(t.price), "size": str(t.size), "status": str(t.status)})
        return res

    def balance(self) -> Decimal:
        return Decimal(self.c.get_balance_allowance(asset_type="COLLATERAL").balance) / smoke.USDC_UNIT

    def approvals_ok(self):
        try:
            return bool(self.c.get_trading_approvals_state().is_fully_approved)
        except Exception:  # noqa: BLE001
            return None

    def closed_only(self) -> bool:
        return bool(self.c.get_closed_only_mode())


def register_offline_market(client, tokens, cond, tick: Decimal, rate: Decimal, neg_risk: bool) -> None:
    from polymarket._internal.actions.orders.market_data import MarketInfo, PlatformFeeInfo
    ctx = client._ctx  # noqa: SLF001
    info = MarketInfo(fee_info=PlatformFeeInfo(rate=D(rate), exponent=Decimal(1)), neg_risk=bool(neg_risk),
                      tick_size=D(tick), token_ids=frozenset(tokens))
    for t in tokens:
        ctx.order_metadata._conditions.set(t, cond)  # noqa: SLF001
    ctx.order_metadata._markets.set(cond, info)  # noqa: SLF001


def offset_from_samples(samples: list[tuple[float, float, int]]) -> dict:
    """Clock offset local - exchange from integer-second GET /time answers. Each answer s received in [sent, recv]
    bounds the offset to (sent - s - 1, recv - s]; the bounds of all samples are intersected."""
    if not samples:
        return {"offset": None, "unc": None, "n": 0}
    lo = max(t0 - s - 1 for t0, _, s in samples)
    hi = min(t1 - s for _, t1, s in samples)
    rtt = sorted(t1 - t0 for t0, t1, _ in samples)[len(samples) // 2]
    if hi < lo:                                      # inconsistent (server clock stepped, or noise): widen
        return {"offset": round((lo + hi) / 2, 4), "unc": round(abs(hi - lo) / 2 + 0.5, 4), "n": len(samples),
                "rtt_median": round(rtt, 4), "note": "inconsistent samples"}
    return {"offset": round((lo + hi) / 2, 4), "unc": round((hi - lo) / 2, 4), "lo": round(lo, 4), "hi": round(hi, 4),
            "n": len(samples), "rtt_median": round(rtt, 4)}


# ============================================================================= the session
class Recorder:
    def __init__(self, path: Path, T: float):
        self.path = path
        self.T = T
        self.lock = threading.Lock()
        self.rows: list[dict] = []
        path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, typ: str, sync: bool = False, **kw) -> dict:
        now = time.time()
        rec = {"type": typ, "t": round(now, 4), "dt": round(now - self.T, 4), **kw}
        line = scrub(json.dumps(rec, sort_keys=True, default=str))
        with self.lock:
            self.rows.append(json.loads(line))
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
                f.flush()
                if sync:
                    os.fsync(f.fileno())
        return rec


def book_view(bk: dict | None, depth: int = 5) -> dict | None:
    if not bk:
        return None
    asks, bids = bk["asks"], bk["bids"]
    return {"best_ask": S(asks[0][0]) if asks else None, "ask_size": S(asks[0][1]) if asks else None,
            "best_bid": S(bids[0][0]) if bids else None, "bid_size": S(bids[0][1]) if bids else None,
            "asks": [[str(p), str(s)] for p, s in asks[:depth]], "t": round(bk["t"], 4), "ts": bk.get("ts")}


class Session:
    def __init__(self, cfg: dict, env, live: bool, ticket: Decimal, rec: Recorder, ledger: dict | None,
                 wait: bool = True):
        self.cfg, self.env, self.live, self.ticket, self.rec = cfg, env, live, ticket, rec
        self.ledger = ledger or {}
        self.T = cfg["_T"]
        self.wait = wait
        self.ref = parse_ref(cfg)
        self.detected = threading.Event()
        self.stop = threading.Event()
        self.det: dict | None = None
        self.offset: dict = {"offset": None, "unc": None}
        self.signed: dict = {}
        self.decision: dict | None = None
        self.posts: list[dict] = []
        self.ua = cfg.get("user_agent") or BROWSER_UA
        self.books_by_t: list[tuple[float, dict]] = []
        self.geo_ok_at: float | None = None
        self.anchor: tuple[float, float] | None = None     # (wall, monotonic) when the preflight offset was taken
        self._claim = threading.Lock()                      # one detection per session, even with several sources
        self._claimed = False
        self.fresh: dict = {}

    def looks_new(self, pr: dict) -> bool:
        """'A new document appeared': the parser says it is this release, OR its release date (embargo line /
        statement header, the most robust field) is the configured one (review M2). Sending still needs is_new
        and an exact parse in decide()."""
        want = self.ref.get("release_date")
        return bool(pr["is_new"] or (want and pr.get("release_date") == norm_date(want)))

    # --- timeline helpers
    def sleep_until(self, t: float, label: str = "") -> None:
        while True:
            left = t - self.env.wall()
            if left <= 0:
                return
            if left > 60:
                out(f"  waiting {left / 60:.1f} min until {label or utc(t)}")
                self.env.sleep(min(left - 59, 300))
            else:
                self.env.sleep(min(left, 0.5))

    def run(self) -> int:
        T = self.T
        now = self.env.wall()
        if now > T + 5:
            raise Refusal(f"T {self.cfg['T_utc']} is in the past")
        if self.live and now > T - LIVE_MIN_LEAD_S:
            raise Refusal(f"live run started {T - now:.0f} s before T; at least {LIVE_MIN_LEAD_S} s are needed")
        self.rec("session", sync=True, version=VERSION, code_sha256=code_sha256(), mode="live" if self.live else "paper",
                 release=self.cfg["id"], T_utc=self.cfg["T_utc"], table_sha256=self.cfg["table_sha256"],
                 frozen_utc=self.cfg["frozen_utc"], ticket=str(self.ticket), sources=[s["url"] for s in self.cfg["sources"]],
                 rehearsal=bool(self.cfg.get("rehearsal")))
        if self.wait:
            self.sleep_until(T - START_BEFORE_S, "T - 60 s")
        self.preflight()
        threads = [threading.Thread(target=self.book_loop, daemon=True)]
        sites: dict[str, list[dict]] = {}
        for s in self.cfg["sources"]:
            sites.setdefault(re.sub(r"^https?://([^/]+).*$", r"\1", s["url"]), []).append(s)
        for host, srcs in sites.items():
            for s in srcs:
                threads.append(threading.Thread(target=self.poll_loop, args=(s, len(srcs)), daemon=True))
        for th in threads:
            th.start()
        while not self.detected.is_set() and self.env.wall() < T + STOP_AFTER_S:
            self.env.sleep(0.05)
        if self.detected.is_set():
            self.after_detection()
        else:
            out(f"  no detection by T+{STOP_AFTER_S} s")
            self.rec("no_detection", sync=True, until=STOP_AFTER_S)
        self.stop.set()
        for th in threads:
            th.join(timeout=10)
        self.summary()
        return 0

    # --- before T
    def preflight(self) -> None:
        env, T = self.env, self.T
        out(f"  preflight at T{env.wall() - T:+.1f} s")
        # the live market list still matches the frozen table
        problems = []
        for tb in self.cfg["tables"]:
            try:
                ev = env.gamma_event(tb["event_slug"])
                live_m = {m.get("conditionId"): m for m in ev.get("markets") or []}
                for b in tb["buckets"]:
                    m = live_m.get(b["condition_id"])
                    if m is None:
                        problems.append(f"{tb['key']}/{b['label']}: market no longer in the event")
                        continue
                    toks = json.loads(m.get("clobTokenIds") or "[]")
                    if toks[:1] != [b["yes_token"]]:
                        problems.append(f"{tb['key']}/{b['label']}: Yes token changed")
                    if m.get("closed") or not m.get("acceptingOrders"):
                        problems.append(f"{tb['key']}/{b['label']}: closed or not accepting orders")
                    if (m.get("groupItemTitle") or "") != b["label"] or (m.get("question") or "") != b["question"]:
                        problems.append(f"{tb['key']}/{b['label']}: title or question changed since freezing")
                    if int(m.get("secondsDelay") or 0) != b["seconds_delay"]:
                        problems.append(f"{tb['key']}/{b['label']}: taker delay changed")
                    if b.get("rules_sha256") and hashlib.sha256((m.get("description") or "").encode()).hexdigest() \
                            != b["rules_sha256"]:
                        problems.append(f"{tb['key']}/{b['label']}: rules text changed since freezing")
            except Refusal:
                raise
            except Exception as e:  # noqa: BLE001
                problems.append(f"{tb['key']}: gamma check failed ({type(e).__name__})")
        self.rec("market_check", sync=True, problems=problems)
        if problems:
            out(f"  market check: {len(problems)} problem(s): {problems[:4]}")
            if self.live:
                raise Refusal(f"live market list differs from the frozen table: {problems[:3]}")
        else:
            out("  market check: frozen table matches the live market list")
        self.measure_offset("preflight")
        # baseline of every source: status, hash and what the parser sees in it
        for s in self.cfg["sources"]:
            p = env.poller(s, self.ua)
            try:
                r = p.fetch()
            finally:
                p.close()
            body = r["body"]
            pr = PARSERS[s["parser"]](body, self.ref) if r["code"] == 200 and body else None
            self.rec("baseline", sync=True, url=s["url"], code=r["code"], len=len(body),
                     h=hashlib.sha256(body).hexdigest()[:16] if body else None, hdr=r["hdr"],
                     ttfb=round(r["recv"] - r["sent"], 4),
                     parse=None if pr is None else {k: pr[k] for k in ("is_new", "release_date", "ref_month", "exact")})
            s["_baseline"] = hashlib.sha256(body).hexdigest() if body else None
            msg = f"  baseline {s['url']}: HTTP {r['code']}, {len(body)} bytes, {r['recv'] - r['sent']:.3f} s"
            if pr is not None:
                msg += f", parser sees release date {pr['release_date']} month {pr['ref_month']}"
            out(msg)
            if r["code"] not in (200, 304, 404):
                out(f"  WARNING: the source answers HTTP {r['code']} to this machine: the detector cannot see it "
                    f"(BLS answered 403 to scripted clients from the lab sandbox)")
            if pr is not None and self.looks_new(pr):
                out("  WARNING: the baseline already looks like the NEW release: started after publication; "
                    "no detection time can be measured and nothing is sent")
                s["_already_new"] = True
        # pre-sign one order per bucket (paper: offline throwaway key; live: the account key)
        n = 0
        for tb in self.cfg["tables"]:
            for b in tb["buckets"]:
                try:
                    env.prepare(b)
                    sg = env.sign(b["yes_token"], self.ticket)
                    spend, implied = guard_signed(sg, b["yes_token"], self.ticket)
                    self.signed[b["yes_token"]] = (sg, spend, implied)
                    n += 1
                except Refusal as e:
                    self.rec("sign_refused", bucket=b["label"], table=tb["key"], why=str(e))
                except Exception as e:  # noqa: BLE001
                    self.rec("sign_error", bucket=b["label"], table=tb["key"], why=f"{type(e).__name__}: {e}"[:200])
        self.rec("presigned", n=n, of=sum(len(t["buckets"]) for t in self.cfg["tables"]),
                 limit=str(LIMIT), usd=str(self.ticket), posted=False)
        out(f"  pre-signed {n} FAK BUY orders at limit {LIMIT} for {self.ticket} USD each "
            f"({'posted only if mapped, live' if self.live else 'never posted: paper'})")
        if self.live:
            g = env.geoblock()
            self.rec("geoblock", **g)
            if g.get("blocked") is not False or g.get("urllib_blocked") is not False:
                raise Refusal(f"geoblock: blocked={g.get('blocked')} country={g.get('country')}; nothing sent")
            self.geo_ok_at = env.wall()
            if env.closed_only():
                raise Refusal("account is in closed-only mode")
            if env.approvals_ok() is False:
                raise Refusal("trading approvals incomplete (post_order does not repair them)")
            floor = read_floor()
            need = min(MAX_USD_PER_RELEASE, self.ticket * min(MAX_ORDERS_PER_RELEASE, len(self.cfg["tables"])))
            bal = env.balance()
            check_floor(bal, need, floor)
            self.rec("floor_ok", balance=str(bal), need=str(need), floor=str(floor))

    def measure_offset(self, when: str) -> dict:
        o = offset_from_samples(self.env.time_samples())
        if when == "preflight":
            self.anchor = (self.env.wall(), self.env.mono())
        self.rec("offset", when=when, **o)
        out(f"  clock offset ({when}): local - exchange = {o.get('offset')} s +- {o.get('unc')} s "
            f"({o.get('n')} GET /time, median round trip {o.get('rtt_median')} s)")
        if when == "preflight":
            self.offset = o
        return o

    # --- books once a second
    def book_loop(self) -> None:
        T = self.T
        toks = [b["yes_token"] for tb in self.cfg["tables"] for b in tb["buckets"]]
        label = {b["yes_token"]: f"{tb['key']}/{b['label']}" for tb in self.cfg["tables"] for b in tb["buckets"]}
        while not self.stop.is_set() and self.env.wall() < T + BOOKS_TO_S:
            if self.env.wall() < T + BOOKS_FROM_S:
                self.env.sleep(0.2)
                continue
            t0 = self.env.wall()
            try:
                bk = self.env.books(toks)
                self.books_by_t.append((t0, bk))
                self.rec("books", sent_dt=round(t0 - T, 4),
                         books={label[k]: {"a": S(v["asks"][0][0]) if v["asks"] else None,
                                           "as": S(v["asks"][0][1]) if v["asks"] else None,
                                           "b": S(v["bids"][0][0]) if v["bids"] else None,
                                           "ts": v.get("ts")} for k, v in bk.items() if k in label})
            except Exception as e:  # noqa: BLE001
                self.rec("books_error", why=f"{type(e).__name__}"[:80])
            self.env.sleep(max(0.0, 1.0 - (self.env.wall() - t0)))

    # --- the detector
    def poll_loop(self, src: dict, n_on_site: int) -> None:
        T, env = self.T, self.env
        rps = min(float(self.cfg.get("max_rps_per_site", MAX_RPS_PER_SITE)), MAX_RPS_PER_SITE)
        fast_gap = n_on_site / rps
        slow_gap = max(1.0 * n_on_site, fast_gap)
        p = env.poller(src, self.ua)
        seen = {src.get("_baseline")}
        parser = PARSERS[src["parser"]]
        n_bad = 0
        try:
            while not self.detected.is_set() and not self.stop.is_set():
                now = env.wall()
                if now >= T + STOP_AFTER_S:
                    break
                r = p.fetch()
                body = r["body"]
                h = hashlib.sha256(body).hexdigest() if body else None
                row = {"url": src["url"], "sent_dt": round(r["sent"] - T, 4), "recv_dt": round(r["recv"] - T, 4),
                       "code": r["code"], "len": len(body), "h": h[:16] if h else None,
                       "age": r["hdr"].get("age"), "cache": r["hdr"].get("cf-cache-status") or r["hdr"].get("x-cache")}
                if r["code"] == 200 and body and h not in seen:
                    seen.add(h)
                    t_parse0 = time.time()
                    pr = parser(body, self.ref)
                    new = self.looks_new(pr)
                    row.update({"changed": True, "parse_ms": round((time.time() - t_parse0) * 1000, 2),
                                "is_new": pr["is_new"], "looks_new": new, "release_date": pr["release_date"],
                                "ref_month": pr["ref_month"]})
                    if new and not src.get("_already_new") and not self.detected.is_set():
                        self.rec("poll", **row)
                        self.on_detection(src, r, pr, body)
                        break
                    if new and src.get("_already_new"):
                        row["note"] = "baseline was already the new release"
                self.rec("poll", **row)
                # politeness (review M1): back off on 403 / 429 / 503, honour Retry-After, give up after five 403
                if r["code"] in (403, 429, 503):
                    n_bad += 1
                    ra = str(r["hdr"].get("retry-after") or "").strip()
                    wait = max(float(ra) if ra.isdigit() else 0.0, min(30.0, 2.0 ** n_bad))
                    if r["code"] == 403 and n_bad >= 5:
                        self.rec("source_refused", sync=True, url=src["url"], n=n_bad)
                        out(f"  {src['url']}: HTTP 403 x{n_bad}; polling of this source stopped (the site refuses "
                            f"this machine)")
                        break
                    self.rec("backoff", url=src["url"], code=r["code"], n=n_bad, wait_s=wait, retry_after=ra or None)
                    self._sleep_unless_stopped(wait)
                    continue
                n_bad = 0
                gap = fast_gap if env.wall() >= T + FAST_FROM_S else slow_gap
                env.sleep(max(0.0, gap - (env.wall() - r["sent"])))
        finally:
            p.close()

    def _sleep_unless_stopped(self, s: float) -> None:
        end = self.env.wall() + s
        while not self.stop.is_set() and not self.detected.is_set():
            left = end - self.env.wall()
            if left <= 0:
                return
            self.env.sleep(min(left, 0.5))

    def on_detection(self, src: dict, r: dict, pr: dict, body: bytes) -> None:
        """Fast path: parse is done; map, decide, and (live) post. Everything slow happens afterwards."""
        with self._claim:                         # review L4: two sources can change within the same moment
            if self._claimed:
                self.rec("late_duplicate", url=src["url"], recv_dt=round(r["recv"] - self.T, 4))
                return
            self._claimed = True
        T = self.T
        off = self.offset
        o, unc = off.get("offset"), off.get("unc")
        recv = r["recv"]
        # review L5: the offset was measured about a minute ago; a wall-clock step since then shifts every time
        step = None
        if self.anchor is not None and r.get("recv_mono") is not None:
            step = round((recv - self.anchor[0]) - (r["recv_mono"] - self.anchor[1]), 4)
        det = {"recv_local_dt": round(recv - T, 4), "sent_local_dt": round(r["sent"] - T, 4),
               "offset": o, "offset_unc": unc,
               "exch_dt": None if o is None else round(recv - o - T, 4),
               "late_s": None if o is None else round(recv - (off.get("lo", o - (unc or 0))) - T, 4),
               "early_s": None if o is None else round(recv - (off.get("hi", o + (unc or 0))) - T, 4),
               "clock_step_s": step}
        self.det = det
        dec = decide(self.cfg, pr, det, "live" if self.live else "paper", self.ticket, self.ledger)
        self.decision = dec
        t_dec = time.time()
        posted = []
        fresh = {}
        for od in dec["orders"]:                  # signed again now: the pre-signed copy only proved signing works
            t0 = time.time()
            try:
                sg = self.env.sign(od["token"], D(od["usd"]))
                spend, implied = guard_signed(sg, od["token"], D(od["usd"]))
                fresh[od["token"]] = (sg, spend, implied, round((time.time() - t0) * 1000, 2))
            except Exception as e:  # noqa: BLE001
                fresh[od["token"]] = (None, None, None, f"{type(e).__name__}: {e}"[:160])
        self.fresh = fresh
        if self.live and dec["send"]:
            for od in dec["orders"]:
                posted.append(self.post_one(od))
        self.detected.set()
        snap = OUT_DIR / "captured"
        saved = None
        try:
            snap.mkdir(parents=True, exist_ok=True)
            saved = snap / f"{self.cfg['id']}-{hashlib.sha256(body).hexdigest()[:12]}.htm"
            saved.write_bytes(body)
        except Exception:  # noqa: BLE001
            saved = None
        self.rec("detection", sync=True, url=src["url"], **det, decide_ms=round((t_dec - recv) * 1000, 2),
                 parse={k: pr.get(k) for k in ("parser", "values", "problems", "notes", "release_date", "ref_month",
                                                "is_new", "exact", "cross_check", "target_range", "action")},
                 decision={"send": dec["send"], "would_send": bool(dec["orders"]) and not dec["refusals"],
                           "orders": [{k: x[k] for k in ("table", "quantity", "value", "unit", "bucket", "condition_id",
                                                         "token", "usd", "limit")} for x in dec["orders"]],
                           "skipped": dec["skipped"], "refusals": dec["refusals"]},
                 saved_body=saved.name if saved else None)
        out(f"  DETECTED at local T{det['recv_local_dt']:+.3f} s, exchange clock T{det['exch_dt']:+.3f} s "
            f"(+-{unc}) from {src['url']}" if det["exch_dt"] is not None else
            f"  DETECTED at local T{det['recv_local_dt']:+.3f} s (no clock offset) from {src['url']}")
        out(f"    parsed: {{{', '.join(f'{k}: {v['value']} (unit {v['unit']})' for k, v in pr['values'].items())}}} "
            f"exact={pr['exact']} problems={pr['problems']}")
        for od in dec["orders"]:
            out(f"    mapped {od['table']}: {od['value']} -> bucket {od['bucket']!r} (yes ..{od['token'][-8:]})")
        for sk in dec["skipped"]:
            out(f"    skipped {sk}")
        for rf in dec["refusals"]:
            out(f"    REFUSAL: {rf}")
        if self.live:
            out(f"    LIVE: {sum(1 for p in posted if p.get('outcome') == 'accepted')} order(s) accepted, "
                f"{sum(1 for p in posted if p.get('outcome') != 'accepted')} refused/rejected/unknown")
        else:
            out(f"    paper: would send {len(dec['orders']) if not dec['refusals'] else 0} order(s); nothing posted")

    def post_one(self, od: dict) -> dict:
        """Live only. One attempt per market, never a retry."""
        rec = {"live": True, "condition_id": od["condition_id"], "token": od["token"], "bucket": od["bucket"],
               "table": od["table"], "usd": od["usd"], "limit": od["limit"]}
        try:
            if STOP_FILE.exists():
                raise Refusal(f"STOP file present ({STOP_FILE})")
            if self.geo_ok_at is None or self.env.wall() - self.geo_ok_at > 900:
                raise Refusal("no geoblock check in the last 15 minutes")
            if od["token"] not in self.fresh:
                raise Refusal("no signed order for this token")
            sg, spend, implied, sign_ms = self.fresh[od["token"]]
            if sg is None:
                raise Refusal(f"signing at detection failed: {sign_ms}")
            guard_signed(sg, od["token"], D(od["usd"]))
            off = self.offset
            lo = off.get("lo", None if off.get("offset") is None else off["offset"] - (off.get("unc") or 0))
            late_now = None if lo is None else self.env.wall() - lo - self.T
            if late_now is None or D(str(round(late_now, 3))) > POST_DEADLINE_S:
                raise Refusal(f"post deadline: now T+{late_now} s (exchange clock, late bound) is later than "
                              f"T+{POST_DEADLINE_S} s")
            rec["sign_ms"] = sign_ms
            # review L3: a durable intent BEFORE the request leaves the machine; a kill after it leaves a trace that
            # the ledger counts as an uncertain (exposed) order
            self.rec("post", sync=True, **rec, outcome="intent")
            t0 = time.time()
            try:
                resp = self.env.post(sg)
            except KeyboardInterrupt:
                rec.update({"outcome": "unknown", "why": "interrupted during the post"})
                self.rec("post", sync=True, **rec)
                self.posts.append(rec)
                raise
            rec.update({"post_ms": round((time.time() - t0) * 1000, 2), "sent_dt": round(t0 - self.T, 4)})
            if resp.get("ok"):
                rec.update({"outcome": "accepted", "order_id": resp.get("order_id"), "status": resp.get("status"),
                            "making": resp.get("making"), "taking": resp.get("taking")})
            else:
                rec.update({"outcome": "rejected", "code": resp.get("code"), "message": str(resp.get("message"))[:200]})
        except Refusal as e:
            rec.update({"outcome": "refused", "why": str(e)})
        except Exception as e:  # noqa: BLE001
            rec.update({"outcome": "unknown", "why": f"{type(e).__name__}: {e}"[:200]})   # never retried
        self.rec("post", sync=True, **rec)
        self.posts.append(rec)
        return rec

    # --- after detection (slow path)
    def after_detection(self) -> None:
        T, env = self.T, self.env
        dec = self.decision or {"orders": []}
        tokens = [o["token"] for o in dec["orders"]]
        if not tokens:                            # nothing mapped: still watch the tape of every market of the tables
            tokens = []
        try:
            t0 = env.wall()
            bk = env.books(tokens) if tokens else {}
            self.rec("winner_books", sync=True, sent_dt=round(t0 - T, 4), rtt=round(env.wall() - t0, 4),
                     books={k: book_view(v) for k, v in bk.items()})
        except Exception as e:  # noqa: BLE001
            bk = {}
            self.rec("winner_books_error", why=f"{type(e).__name__}")
        for od in dec["orders"]:
            b = bk.get(od["token"])
            sg = (getattr(self, "fresh", {}) or {}).get(od["token"]) or self.signed.get(od["token"])
            delay = int(od.get("seconds_delay") or 0)
            if delay > 0:
                env.sleep(delay)
                try:
                    b = env.books([od["token"]]).get(od["token"]) or b
                except Exception:  # noqa: BLE001
                    pass
            pf = paper_fill(b["asks"], LIMIT, D(od["usd"]), D(od["min_size"] or 5), D(od["fee_rate"])) if b else None
            self.rec("paper_fill", table=od["table"], bucket=od["bucket"], condition_id=od["condition_id"],
                     token=od["token"], taker_delay_s=delay, book=book_view(b),
                     signed=None if not sg or sg[0] is None else {"side": "BUY", "type": "FAK", "limit": str(LIMIT),
                                                 "spend": str(sg[1]), "implied_price": f"{sg[2]:.6f}",
                                                 "signed_at_detection_ms": sg[3] if len(sg) > 3 else None,
                                                 "posted": bool(self.live and any(p.get("token") == od["token"] for p in self.posts))},
                     fill=pf)
            if b:
                out(f"    {od['table']}/{od['bucket']}: best ask {book_view(b)['best_ask']} x {book_view(b)['ask_size']} "
                    f"-> would-be fill {pf['shares']} sh @ {pf['avg_price']} (fee {pf['fee']})")
        self.measure_offset("after detection")
        # tape of the mapped markets for 120 s (public data API, block times)
        conds = [o["condition_id"] for o in dec["orders"]]
        if not conds:
            conds = [b["condition_id"] for tb in self.cfg["tables"] for b in tb["buckets"]][:8]
        seen = set()
        end = env.wall() + TAPE_FOR_S
        while env.wall() < end and not self.stop.is_set():
            t0 = env.wall()
            for c in conds:
                try:
                    rows = [x for x in env.trades(c, start=int(T) - 60) if x["k"] not in seen and x["ts"] >= T - 60]
                except Exception as e:  # noqa: BLE001
                    self.rec("tape_error", condition_id=c, why=f"{type(e).__name__}")
                    continue
                for x in rows:
                    seen.add(x["k"])
                if rows:
                    self.rec("tape", condition_id=c, polled_dt=round(t0 - T, 3), rows=rows)
            env.sleep(max(0.0, TAPE_EVERY_S - (env.wall() - t0)))
        # would-be fills after an order-entry latency of 0.5 / 1.0 / 1.5 s (books of every bucket, once a second)
        if self.det is not None:
            recv = self.det["recv_local_dt"] + T
            for od in dec["orders"]:
                self.rec("latency_fill", table=od["table"], bucket=od["bucket"], condition_id=od["condition_id"],
                         token=od["token"], fills=latency_fills(list(self.books_by_t), od, recv, T))
        if self.live:
            for p in self.posts:
                if p.get("outcome") in ("accepted", "unknown"):
                    try:
                        fills = env.my_fills(p["token"], T - 5)
                        sh = sum((D(f["size"]) for f in fills), Decimal(0))
                        cost = sum((D(f["size"]) * D(f["price"]) for f in fills), Decimal(0))
                        fee = sum((fee_formula(D(f["size"]), D(f["price"])) for f in fills), Decimal(0))
                        self.rec("fill", sync=True, live=True, condition_id=p["condition_id"], token=p["token"],
                                 shares=str(sh), cost=str(cost), fee=str(fee), n=len(fills))
                    except Exception as e:  # noqa: BLE001
                        self.rec("fill_unknown", live=True, condition_id=p["condition_id"], why=f"{type(e).__name__}")

    def summary(self) -> None:
        self.rec("end", sync=True, detected=self.det is not None, det=self.det,
                 orders=len((self.decision or {}).get("orders", [])), posted=len(self.posts))
        out(f"  record: {self.rec.path}")


def records_path(cfg: dict, live: bool) -> Path:
    return OUT_DIR / f"exp-release-{cfg['id']}.{'live' if live else 'paper'}.jsonl"


def cmd_run(a) -> int:
    if a.live and a.record:                    # review L2: a live record outside out/ escapes the ledger
        raise Refusal("--record is for paper and rehearsal runs only; live records always go to out/ (the ledger "
                      "reads exp-release-*.live.jsonl there)")
    ticket = check_ticket(a.ticket)
    cfg = load_config(a.config, live=a.live)
    lock = acquire_lock(LOCK_FILE)
    bids_lock = None
    try:
        if STOP_FILE.exists():
            raise Refusal(f"STOP file present ({STOP_FILE}); remove it to start")
        ledger = None
        if a.live:
            bids_lock = acquire_lock(BIDS_LOCK_FILE, "a live exp_fav.py or exp_bids.py session is running; never two "
                                                     "live programs on one account")
            if HALT_FILE.exists():
                raise Refusal(f"halt file present ({HALT_FILE}): permanent stop")
            rows = [r for p in live_record_files() for r in read_jsonl(p)]
            ledger = build_ledger(rows)
            if ledger["halt"]:
                HALT_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                HALT_FILE.write_text(f"{utc(time.time())} {ledger['halt']}\n")
                raise Refusal(f"permanent stop: {ledger['halt']} (halt file written)")
            if ledger["unresolved"]:
                raise Refusal(f"{len(ledger['unresolved'])} earlier live order(s) not resolved yet; run "
                              f"`report --fetch` on the earlier release first")
            read_floor()
            key = smoke.load_private_key()
            client = smoke.live_client(key, smoke.wallet_env())
        else:
            from eth_account import Account
            key = "0x" + Account.create().key.hex().removeprefix("0x")
            out.add_secret(key)
            client = smoke.offline_client(key, None)
            out("  paper: public data only; the would-be orders are signed with a throwaway in-memory key")
        out.add_secret(str(client.wallet))
        out.add_secret(str(client.signer))
        path = records_path(cfg, a.live)
        if a.record:
            path = Path(a.record)
        out(f"  release {cfg['id']} T {cfg['T_utc']}  mode {'LIVE' if a.live else 'paper'}  ticket {ticket} USD  "
            f"table sha256 {cfg['table_sha256'][:16]}.. OK")
        env = RealEnv(client, a.live)
        try:
            s = Session(cfg, env, a.live, ticket, Recorder(path, cfg["_T"]), ledger, wait=not a.no_wait)
            try:
                return s.run()
            except KeyboardInterrupt:
                out("  interrupted (Ctrl+C). FAK orders never rest; nothing is left on the book.")
                return 130
        finally:
            env.close()
    finally:
        if bids_lock is not None:
            bids_lock.close()
        lock.close()


# ============================================================================= report
def stale_ahead(late_s, fs: dict | None, T: float):
    """True/False: our detection (late bound) before the earliest possible match time of the first stale print;
    None when there is no stale print (no race to win) or no clock offset (review S1)."""
    if fs is None or late_s is None:
        return None
    return late_s < fs["ts"] - BLOCK_LAG_MAX_S - T


def offsets_disagree(offs: list[dict]) -> str | None:
    """The offset intervals [offset - unc, offset + unc] measured before and after detection must overlap (L5)."""
    iv = [(o.get("when"), o["offset"] - o["unc"], o["offset"] + o["unc"]) for o in offs
          if o.get("offset") is not None and o.get("unc") is not None]
    for i in range(len(iv)):
        for j in range(i + 1, len(iv)):
            if iv[i][2] < iv[j][1] or iv[j][2] < iv[i][1]:
                return (f"clock offset intervals do not overlap: {iv[i][0]} [{iv[i][1]:.3f}, {iv[i][2]:.3f}] vs "
                        f"{iv[j][0]} [{iv[j][1]:.3f}, {iv[j][2]:.3f}] s")
    return None


def first_stale(rows: list[dict], yes_token: str, T: float) -> dict | None:
    """Earliest print after T at a Yes-equivalent price below 0.95 in the winner's market."""
    best = None
    for x in rows:
        if x["ts"] < T:
            continue
        p = D(x["price"])
        yes_px = p if x["token"] == yes_token else 1 - p
        if yes_px < STALE_MAX and (best is None or x["ts"] < best["ts"]):
            best = {**x, "yes_price": str(yes_px)}
    return best


def cmd_report(a) -> int:
    cfg = load_config(a.config)
    T = cfg["_T"]
    path = Path(a.record) if a.record else records_path(cfg, a.live)
    if not path.exists():
        raise Refusal(f"record {path} not found")
    rows = read_jsonl(path)
    sess = next((r for r in rows if r["type"] == "session"), {})
    det = next((r for r in rows if r["type"] == "detection"), None)
    offs = [r for r in rows if r["type"] == "offset"]
    base = [r for r in rows if r["type"] == "baseline"]
    polls = [r for r in rows if r["type"] == "poll"]
    tape = {}
    for r in rows:
        if r["type"] == "tape":
            tape.setdefault(r["condition_id"], []).extend(r["rows"])
    fills = [r for r in rows if r["type"] == "paper_fill"]
    lat_rows = [r for r in rows if r["type"] == "latency_fill"]
    fetched = {}
    if a.fetch:
        env = RealEnv(None, False)
        conds = [b["condition_id"] for tb in cfg["tables"] for b in tb["buckets"]]
        winners = [o["condition_id"] for o in (det or {}).get("decision", {}).get("orders", [])]
        for c in winners:
            try:
                tape[c] = env.trades(c, start=int(T) - 60, limit=1000)
            except Exception as e:  # noqa: BLE001
                out(f"  tape fetch failed for ..{c[-8:]}: {type(e).__name__}")
        try:
            fetched["resolutions"] = env.resolutions(conds)
        except Exception as e:  # noqa: BLE001
            out(f"  resolution fetch failed: {type(e).__name__}")
        env.close()
    lines = []
    P = lines.append
    P(f"Report {cfg['id']} ({cfg.get('title')}), mode {sess.get('mode')}, record {path.name}")
    P(f"T = {cfg['T_utc']}; table sha256 {cfg['table_sha256'][:16]}.. frozen {cfg['frozen_utc']}; "
      f"code {str(sess.get('code_sha256'))[:12]}..; rehearsal={bool(cfg.get('rehearsal'))}")
    for o in offs:
        P(f"clock offset ({o.get('when')}): local - exchange {o.get('offset')} s +- {o.get('unc')} s, "
          f"{o.get('n')} samples, median round trip {o.get('rtt_median')} s")
    clash = offsets_disagree(offs)
    if clash:
        P(f"WARNING: {clash}: the clock stepped or drifted during the session; detection times are unreliable")
    for b in base:
        P(f"baseline {b['url']}: HTTP {b['code']}, {b['len']} bytes, ttfb {b.get('ttfb')} s, parse {b.get('parse')}")
    codes = {}
    for p in polls:
        codes[str(p["code"])] = codes.get(str(p["code"]), 0) + 1
    if polls:
        rtts = sorted(p["recv_dt"] - p["sent_dt"] for p in polls)
        P(f"polls: {len(polls)} requests, HTTP codes {codes}, response time median {rtts[len(rtts) // 2]:.3f} s, "
          f"max {rtts[-1]:.3f} s; first {polls[0]['sent_dt']:+.2f} s, last {polls[-1]['sent_dt']:+.2f} s after T")
    summ = {"release": cfg["id"], "mode": sess.get("mode"), "detected": det is not None, "offset_clash": clash}
    if det is None:
        P("NO DETECTION: the new document was not seen before T+180 s (see the poll codes above).")
    else:
        e = det.get("exch_dt")
        P(f"detection: local receive T{det['recv_local_dt']:+.3f} s; exchange clock T{e:+.3f} s "
          f"(late bound T{det.get('late_s'):+.3f}, early bound T{det.get('early_s'):+.3f}, offset +-{det.get('offset_unc')} s); "
          f"request sent at T{det['sent_local_dt']:+.3f} s; map+decide {det.get('decide_ms')} ms"
          if e is not None else f"detection: local receive T{det['recv_local_dt']:+.3f} s (no offset)")
        pr = det["parse"]
        P(f"parsed ({pr['parser']}): " + ", ".join(f"{k} = {v['value']} (unit {v['unit']})" for k, v in pr["values"].items())
          + f"; release date {pr['release_date']}, month {pr['ref_month']}, exact={pr['exact']}")
        if pr.get("problems"):
            P(f"  parse problems: {pr['problems']}")
        if pr.get("cross_check"):
            P(f"  cross-check: {pr['cross_check']}")
        dd = det["decision"]
        paper = sess.get("mode") != "live"
        P(f"decision: {('would send (paper, nothing posted)' if paper else 'SENT') if dd['send'] else 'NOTHING SENT'}; "
          f"refusals {dd['refusals'] or 'none'}")
        if cfg.get("rehearsal"):
            P("  REHEARSAL: the document came from a local test server; books, asks and the would-be fill are those of "
              "the real market at that moment and say nothing about a real release")
        for sk in dd["skipped"]:
            P(f"  skipped: {sk}")
        summ.update({"det_local_s": det["recv_local_dt"], "det_exch_s": e, "det_late_s": det.get("late_s"),
                     "offset_unc": det.get("offset_unc"), "values": {k: v["value"] for k, v in pr["values"].items()},
                     "exact": pr["exact"], "markets": []})
        res = fetched.get("resolutions") or {}
        for od in dd["orders"]:
            pf = next((f for f in fills if f["condition_id"] == od["condition_id"]), None)
            book = (pf or {}).get("book") or {}
            fill = (pf or {}).get("fill") or {}
            fs = first_stale(tape.get(od["condition_id"], []), od["token"], T)
            yes = res.get(od["condition_id"])
            net = None
            if fill.get("filled"):
                sh, cost, fee = D(fill["shares"]), D(fill["cost"]), D(fill["fee"])
                net_if_yes = (sh - cost - fee).quantize(Decimal("0.0001"))
                net = net_if_yes if yes is not False else (-cost - fee).quantize(Decimal("0.0001"))
            stale_match = None if fs is None else fs["ts"] - BLOCK_LAG_S - T
            ahead = stale_ahead(det.get("late_s") if e is not None else None, fs, T)
            P(f"market {od['table']}: value {od['value']} -> bucket {od['bucket']!r}")
            P(f"  ask at detection: {book.get('best_ask')} x {book.get('ask_size')} (book read at "
              f"T{(book.get('t') or T) - T:+.3f} s); top asks {book.get('asks')}")
            P(f"  first stale print (Yes-equivalent < 0.95) after T: " +
              ("none on the tape" if fs is None else
               f"block T+{fs['ts'] - T:.0f} s (match about T{stale_match:+.1f} s, earliest T{fs['ts'] - BLOCK_LAG_MAX_S - T:+.2f} s) "
               f"at {fs['yes_price']} x {fs['size']}") +
              (f"; our detection ahead of it: {ahead}" if fs is not None else
               " -> no stale print (no race); not counted as ahead"))
            P(f"  would-be FAK BUY {od['usd']} USD at <= {od['limit']}: " +
              (f"{fill['shares']} sh @ {fill['avg_price']}, fee {fill['fee']}, net if Yes "
               f"{(D(fill['shares']) - D(fill['cost']) - D(fill['fee'])).quantize(Decimal('0.0001'))} USD"
               if fill.get("filled") else f"no fill ({fill.get('reason')})"))
            lf = next((x for x in lat_rows if x["condition_id"] == od["condition_id"]), None)
            for x in (lf or {}).get("fills") or []:
                f2 = x.get("fill") or {}
                P(f"  after {x['latency_s']} s order entry (book at T{x['book_dt']:+.2f} s, {x['miss_s']:+.2f} s from target): "
                  f"ask {x.get('best_ask')} x {x.get('ask_size')} -> " +
                  (f"{f2['shares']} sh @ {f2['avg_price']}, fee {f2['fee']}, net if Yes "
                   f"{(D(f2['shares']) - D(f2['cost']) - D(f2['fee'])).quantize(Decimal('0.0001'))} USD"
                   if f2.get("filled") else f"no fill ({f2.get('reason') or x.get('why')})")
                  if "book_dt" in x else f"  after {x['latency_s']} s: {x.get('why')}")
            P(f"  resolution: " + ("not fetched (run report --fetch after the market resolves)" if not res else
                                   ("not resolved yet" if yes is None else ("YES - mapped bucket correct" if yes else
                                                                            "NO - WRONG BUCKET"))))
            summ["markets"].append({"table": od["table"], "bucket": od["bucket"], "ask": book.get("best_ask"),
                                    "ask_size": book.get("ask_size"), "first_stale_block_dt": None if fs is None else fs["ts"] - T,
                                    "ahead_of_first_stale": ahead, "fill": fill, "net": S(net), "resolved_yes": yes,
                                    "latency_fills": [{"latency_s": x["latency_s"], "fill": x.get("fill")}
                                                      for x in (lf or {}).get("fills") or []]})
        pass_time = e is not None and det.get("late_s") is not None and det["late_s"] <= 0.6
        raced = [m["ahead_of_first_stale"] for m in summ["markets"] if m["first_stale_block_dt"] is not None]
        pass_ahead = all(raced) if raced else None          # a market without a stale print had no race (S1)
        summ["markets_without_stale_print"] = sum(1 for m in summ["markets"] if m["first_stale_block_dt"] is None)
        ys = [m["resolved_yes"] for m in summ["markets"]]
        pass_yes = None if (not ys or any(y is None for y in ys)) else all(ys)
        summ.update({"pass_time_0p6": pass_time, "pass_ahead": pass_ahead, "pass_resolved_yes": pass_yes})
        P(f"pass rule pieces: detection <= T+0.6 s (late bound): {pass_time}; ahead of the first stale print: "
          f"{pass_ahead if pass_ahead is not None else 'n/a (no stale print: no race)'}"
          f" ({summ['markets_without_stale_print']} mapped market(s) without a stale print); "
          f"mapped bucket(s) resolved Yes: {pass_yes}")
    if fetched.get("resolutions"):
        P("resolutions of all buckets: " + ", ".join(
            f"{tb['key']}/{b['label']}={'Y' if fetched['resolutions'].get(b['condition_id']) else ('N' if fetched['resolutions'].get(b['condition_id']) is False else '?')}"
            for tb in cfg["tables"] for b in tb["buckets"]))
        if sess.get("mode") == "live":
            rec = Recorder(path, T)
            for c, y in fetched["resolutions"].items():
                rec("resolution", condition_id=c, yes_won=y)
    text = "\n".join(lines)
    for ln in lines:
        out(ln)
    rp = path.with_suffix(".report.txt")
    rp.write_text(scrub(text) + "\n", encoding="utf-8")
    path.with_suffix(".report.json").write_text(scrub(json.dumps(summ, indent=1, default=str)) + "\n", encoding="utf-8")
    out(f"  report written: {rp}")
    return 0


# ============================================================================= history (earlier months)
HISTORY = [
    # (release type, month, gamma event slug, quantity, label kind, value source)
    ("JOLTS", "July 2026", "jolts-job-openings-july-2026", "jolts_openings_k", "millions_range", ("bls", "JTS000000000000000JOL", 2026, 7)),
    ("JOLTS", "August 2026", "jolts-job-openings-august-2026", "jolts_openings_k", "millions_range", ("bls", "JTS000000000000000JOL", 2026, 8)),
    ("JOLTS", "September 2026", "jolts-job-openings-september-2026", "jolts_openings_k", "millions_range", ("bls", "JTS000000000000000JOL", 2026, 9)),
    ("EMP rate", "August 2026", "august-unemployment-rate-1786116586124", "unemployment_rate", "pct_point", ("bls", "LNS14000000", 2026, 8)),
    ("EMP rate", "September 2026", "september-unemployment-rate-2026", "unemployment_rate", "pct_point", ("bls", "LNS14000000", 2026, 9)),
    ("EMP rate", "October 2026", "october-unemployment-rate-2026", "unemployment_rate", "pct_point", ("bls", "LNS14000000", 2026, 10)),
    ("EMP payrolls", "August 2026", "how-many-jobs-added-in-august-1786116586124", "payrolls_change_k", "k_range", ("bls_diff", "CES0000000001", 2026, 8)),
    ("EMP payrolls", "September 2026", "how-many-jobs-added-in-september-2026", "payrolls_change_k", "k_range", ("bls_diff", "CES0000000001", 2026, 9)),
    ("EMP payrolls", "October 2026", "how-many-jobs-added-in-october-2026", "payrolls_change_k", "k_range", ("bls_diff", "CES0000000001", 2026, 10)),
    ("CPI m/m", "August 2026", "august-inflation-us-monthly-1786474662954", "cpi_mom_sa", "pct_point", ("bls_pct1", "CUSR0000SA0", 2026, 8)),
    ("CPI m/m", "September 2026", "september-inflation-us-monthly", "cpi_mom_sa", "pct_point", ("bls_pct1", "CUSR0000SA0", 2026, 9)),
    ("CPI m/m", "October 2026", "october-inflation-us-monthly", "cpi_mom_sa", "pct_point", ("bls_pct1", "CUSR0000SA0", 2026, 10)),
    ("CPI y/y", "August 2026", "august-inflation-us-annual-1786474662954", "cpi_yoy_nsa", "pct_point", ("bls_pct12", "CUUR0000SA0", 2026, 8)),
    ("CPI y/y", "September 2026", "september-inflation-us-annual", "cpi_yoy_nsa", "pct_point", ("bls_pct12", "CUUR0000SA0", 2026, 9)),
    ("CPI y/y", "October 2026", "october-inflation-us-annual", "cpi_yoy_nsa", "pct_point", ("bls_pct12", "CUUR0000SA0", 2026, 10)),
    ("core m/m", "August 2026", "core-cpi-mom-august-2026-1786474662954", "core_mom_sa", "pct_point", ("bls_pct1", "CUSR0000SA0L1E", 2026, 8)),
    ("core m/m", "September 2026", "core-cpi-mom-september-2026", "core_mom_sa", "pct_point", ("bls_pct1", "CUSR0000SA0L1E", 2026, 9)),
    ("core m/m", "October 2026", "core-cpi-mom-october-2026", "core_mom_sa", "pct_point", ("bls_pct1", "CUSR0000SA0L1E", 2026, 10)),
    ("core y/y", "August 2026", "core-cpi-yoy-august-2026-1786474662954", "core_yoy_nsa", "pct_point", ("bls_pct12", "CUUR0000SA0L1E", 2026, 8)),
    ("core y/y", "September 2026", "core-cpi-yoy-september-2026", "core_yoy_nsa", "pct_point", ("bls_pct12", "CUUR0000SA0L1E", 2026, 9)),
    ("core y/y", "October 2026", "core-cpi-yoy-october-2026", "core_yoy_nsa", "pct_point", ("bls_pct12", "CUUR0000SA0L1E", 2026, 10)),
    ("FOMC", "June 17, 2026", "fed-decision-in-june-825", "fomc_upper_change_bps", "fed_bps", ("fed", "monetary20260617a.htm", "June 17, 2026", "3.75")),
    ("FOMC", "July 29, 2026", "fed-decision-in-july-181", "fomc_upper_change_bps", "fed_bps", ("fed", "monetary20260729a.htm", "July 29, 2026", "3.75")),
    ("FOMC", "September 16, 2026", "fed-decision-in-september-762", "fomc_upper_change_bps", "fed_bps", ("fed", "monetary20260916a.htm", "September 16, 2026", "3.75")),
    ("FOMC", "October 28, 2026", "fed-decision-in-october-20260617190323537", "fomc_upper_change_bps", "fed_bps", ("fed", "monetary20261028a.htm", "October 28, 2026", "4")),
]
# Months whose current data.bls.gov value is a revised vintage (not the first print the market resolved on):
# JOLTS levels are revised the next month, payroll levels in each of the next two months. Seasonally adjusted CPI
# indexes and the unemployment rate are revised only once a year (with January data) and the NSA CPI never.
REVISED_VINTAGE = {("JOLTS", "July 2026"), ("JOLTS", "August 2026"), ("EMP payrolls", "August 2026"),
                   ("EMP payrolls", "September 2026")}
# Real release documents saved on a residential connection go to fixtures/bls/ with these names (see EXP-RELEASE.md).
BLS_ARCHIVE = {("JOLTS", "July 2026"): "jolts_09012026.htm", ("JOLTS", "August 2026"): "jolts_09292026.htm",
               ("JOLTS", "September 2026"): "jolts_11032026.htm",
               ("EMP", "August 2026"): "empsit_09042026.htm", ("EMP", "September 2026"): "empsit_10022026.htm",
               ("EMP", "October 2026"): "empsit_11062026.htm",
               ("CPI", "August 2026"): "cpi_09112026.htm", ("CPI", "September 2026"): "cpi_10142026.htm",
               ("CPI", "October 2026"): "cpi_11102026.htm"}
BLS_RELEASE_DATE = {"jolts_09012026.htm": "September 1, 2026", "jolts_09292026.htm": "September 29, 2026",
                    "jolts_11032026.htm": "November 3, 2026", "empsit_09042026.htm": "September 4, 2026",
                    "empsit_10022026.htm": "October 2, 2026", "empsit_11062026.htm": "November 6, 2026",
                    "cpi_09112026.htm": "September 11, 2026", "cpi_10142026.htm": "October 14, 2026",
                    "cpi_11102026.htm": "November 10, 2026"}


def bls_series(series: str) -> dict:
    """Saved data.bls.gov/timeseries/<series> page -> {(year, month): Decimal} (P flags dropped, X skipped)."""
    p = FIXTURES_DIR / "bls_series" / f"{series}.html"
    t = p.read_text(encoding="utf-8", errors="replace")
    res = {}
    for m in re.finditer(r'<TH scope="row">(\d{4})</TH>(.*?)</TR>', t, flags=re.S | re.I):
        y = int(m.group(1))
        cells = re.findall(r"<TD>(.*?)</TD>", m.group(2), flags=re.S | re.I)
        for i, c in enumerate(cells[:12]):
            c = re.sub(r"<[^>]+>", "", c).replace("&nbsp;", "").strip()
            mm = re.match(r"^(-?\d+(?:\.\d+)?)", c)
            if mm:
                res[(y, i + 1)] = Decimal(mm.group(1))
    extracted = re.search(r"Data extracted on:\s*([^<]+)", t)
    res["_extracted"] = extracted.group(1).strip() if extracted else None
    return res


def history_value(src: tuple) -> tuple[Decimal | None, str, str]:
    """(value, unit, how) from the saved BLS series pages (agency data, current vintage) or the saved Fed statement."""
    kind = src[0]
    if kind == "fed":
        body = (FIXTURES_DIR / "fomc" / src[1]).read_bytes()
        pr = parse_fed_statement(body, {"release_date": src[2], "prev_upper": src[3]})
        v = pr["values"].get("fomc_upper_change_bps")
        how = f"parser on the real statement {src[1]}: {pr.get('action')} {pr.get('target_range')} exact={pr['exact']}"
        return (D(v["value"]) if v and pr["exact"] else None), "25", how
    s = bls_series(src[1])
    y, mth = src[2], src[3]
    if kind == "bls":
        v = s.get((y, mth))
        unit = "1" if src[1].startswith("JTS") else "0.1"
        return v, unit, f"data.bls.gov {src[1]} {y}-{mth:02d} = {v} (extracted {s['_extracted']})"
    if kind == "bls_diff":
        a, b = s.get((y, mth)), s.get((y, mth - 1))
        v = None if a is None or b is None else a - b
        return v, "1", f"data.bls.gov {src[1]} level {y}-{mth:02d} {a} - {b} = {v} (CURRENT vintage)"
    if kind in ("bls_pct1", "bls_pct12"):
        a = s.get((y, mth))
        b = s.get((y, mth - 1)) if kind == "bls_pct1" else s.get((y - 1, mth))
        if a is None or b is None:
            return None, "0.1", f"data.bls.gov {src[1]}: index missing"
        raw = (a / b - 1) * 100
        v = raw.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        near = abs(raw - (raw * 10).to_integral_value(rounding=ROUND_DOWN) / 10 - Decimal("0.05")) < Decimal("0.01")
        return v, "0.1", (f"data.bls.gov {src[1]} index {a} / {b}: {raw:.4f}% -> {v}"
                          + (" (within 0.01 of a rounding edge)" if near else ""))
    return None, "", "unknown source"


def cmd_history(a) -> int:
    out("Earlier months: mapping the value through a table built from the market's own text, compared with the "
        "bucket that resolved Yes (gamma outcomePrices). Values: Fed = this program's parser on the real statement "
        "page; BLS = the release parser on a real saved release where fixtures/bls/ has it, otherwise the agency's "
        "data page (data.bls.gov, current vintage: equals the first print only where no revision happened).")
    n_ok = n_bad = n_na = 0
    for typ, month, slug, q, lk, src in HISTORY:
        fp = (typ, month) not in REVISED_VINTAGE
        try:
            ev = gamma_event(slug)
            tb = build_table(ev, typ, q, lk, require_open=False)
        except Exception as e:  # noqa: BLE001
            out(f"  {typ:<12} {month:<18} {slug}: table not built ({str(e)[:120]})")
            n_na += 1
            continue
        winners = []
        for m in ev.get("markets") or []:
            px = json.loads(m.get("outcomePrices") or "[]")
            if m.get("closed") and px and D(px[0]) >= Decimal("0.99"):
                winners.append(m.get("groupItemTitle"))
        real = None
        key = ({"JOLTS": "JOLTS", "EMP": "EMP", "CPI": "CPI", "core": "CPI"}.get(typ.split()[0], typ), month)
        fx = BLS_ARCHIVE.get(key)
        if fx and (FIXTURES_DIR / "bls" / fx).exists():
            parser = {"JOLTS": parse_bls_jolts, "EMP": parse_bls_empsit, "CPI": parse_bls_cpi}[key[0]]
            pr = parser((FIXTURES_DIR / "bls" / fx).read_bytes(),
                        {"month": month.split()[0], "release_date": BLS_RELEASE_DATE[fx], "required": [q]})
            vv = pr["values"].get(q)
            real = (D(vv["value"]) if vv else None, vv["unit"] if vv else "", f"parser on real release {fx}: exact={pr['exact']} {pr['problems']}")
        v, unit, how = real if real else history_value(src)
        if v is None:
            out(f"  {typ:<12} {month:<18} value unavailable ({how}); resolved Yes: {winners}")
            n_na += 1
            continue
        b, why = map_value(tb, v, unit)
        got = b["label"] if b else None
        verdict = "MATCH" if got and winners == [got] else ("SKIPPED" if got is None else "MISMATCH")
        if not fp and not real:
            verdict = f"NOT A CHECK (revised vintage; {'would match' if verdict == 'MATCH' else 'differs: the revision moved the bucket'})"
        if verdict == "MATCH":
            n_ok += 1
        elif verdict == "MISMATCH" and (fp or real):
            n_bad += 1
        else:
            n_na += 1
        out(f"  {typ:<12} {month:<18} value {v} -> {got!r:<16} resolved Yes {winners}  {verdict}"
            + (f" ({why})" if why else "") + f"\n      source: {how}")
    out(f"history: {n_ok} match, {n_bad} mismatch, {n_na} not checkable/skipped")
    return 0


# ============================================================================= rehearsal config
def cmd_make_rehearsal(a) -> int:
    """A rehearsal copy of a frozen config: same mapping table (real tokens, so books and tape are real), the source
    replaced by a local test server URL, a new T and the reference of the document the server will swap in.
    Marked rehearsal=true: load_config refuses it in live mode."""
    base = load_config(a.base)
    T = parse_utc(a.T)
    cfg = {k: v for k, v in base.items() if not k.startswith("_")}
    cfg["id"] = a.id
    cfg["title"] = f"REHEARSAL of {base['id']} against {a.url}"
    cfg["T_utc"] = utc(T)[:19] + "Z"
    cfg["rehearsal"] = True
    ref = dict(base["ref"])
    if a.release_date:
        ref["release_date"] = a.release_date
    if a.month:
        ref["month"] = a.month
    if a.prev_upper:
        ref["prev_upper"] = a.prev_upper
    cfg["ref"] = ref
    cfg["sources"] = [dict(base["sources"][0], url=a.url, name="local test server (rehearsal)")]
    cfg["frozen_utc"] = utc(time.time())[:19] + "Z"
    cfg["rehearsal_of"] = {"config": base["id"], "table_sha256": base["table_sha256"]}
    cfg["config_sha256"] = config_hash(cfg)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    out(f"  rehearsal config {a.out}: T {cfg['T_utc']}, source {a.url}, table sha256 {cfg['table_sha256'][:16]}.. "
        f"(same table as {base['id']})")
    return 0


# ============================================================================= local test server (rehearsal)
def cmd_testserver(a) -> int:
    """Serve one path: the 'before' document (or 404) until --switch-at, then the 'after' document. ETag and
    Last-Modified are sent and conditional requests are answered with 304, like a real web server."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    switch = parse_utc(a.switch_at)
    before = None if a.before == "404" else Path(a.before).read_bytes()
    after = Path(a.after).read_bytes()
    lm_before = "Mon, 02 Nov 2026 13:30:00 GMT"
    lm_after = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(switch))
    log = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):  # noqa: N802
            now = time.time()
            body, lm = (after, lm_after) if now >= switch else (before, lm_before)
            if body is None:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                log.append((now, 404))
                return
            et = '"' + hashlib.sha1(body).hexdigest()[:16] + '"'
            if self.headers.get("If-None-Match") == et:
                self.send_response(304)
                self.send_header("ETag", et)
                self.end_headers()
                log.append((now, 304))
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("ETag", et)
            self.send_header("Last-Modified", lm)
            self.send_header("Cache-Control", "no-cache, no-store")
            self.end_headers()
            self.wfile.write(body)
            log.append((now, 200))

    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    out(f"  test server on http://127.0.0.1:{a.port}/ : {'404' if before is None else a.before} until "
        f"{utc(switch)}, then {a.after}; stops at switch + {a.linger} s")
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        while time.time() < switch + a.linger:
            time.sleep(0.2)
    finally:
        srv.shutdown()
    first_after = next((t for t, c in log if t >= switch), None)
    out(f"  served {len(log)} requests; switch at {utc(switch)}; first request after the switch at "
        f"{utc(first_after) if first_after else '-'}")
    return 0


# ============================================================================= selftest
def synthetic_bls(kind: str, month: str, year: int, release: str, **v) -> str:
    """SYNTHETIC fixtures in the documented BLS news-release layout (embargo line, title, headline sentences, a
    fixed-width Table A in <pre>). Not real releases: they test the parser logic only. Real releases saved on a
    residential connection go to fixtures/bls/ and are checked by `history` and the selftest."""
    emb = f"Transmission of material in this release is embargoed until 8:30 a.m. (ET) {v.get('dow', 'Friday')}, {release}"

    def ab(m):
        return {"May": "May", "June": "June", "July": "July", "September": "Sept."}.get(m, m[:3] + ".")
    if kind == "cpi":
        mom, yoy, cmom, cyoy = v["mom"], v["yoy"], v["cmom"], v["cyoy"]
        def verb(x):
            return "was unchanged" if D(x) == 0 else ("increased" if D(x) > 0 else "declined")
        head = (f"The Consumer Price Index for All Urban Consumers (CPI-U) {verb(mom)}"
                + ("" if D(mom) == 0 else f" {abs(D(mom))} percent") +
                f" on a seasonally adjusted basis in {month}, after rising {v.get('prev', '0.4')} percent in "
                f"{v.get('prevmonth', 'October')}, the U.S. Bureau of Labor Statistics reported today. Over the last "
                f"12 months, the all items index increased {yoy} percent before seasonal adjustment.")
        core = (f"The index for all items less food and energy {'rose' if D(cmom) > 0 else verb(cmom)}"
                + ("" if D(cmom) == 0 else f" {abs(D(cmom))} percent") + f" in {month}. "
                f"The all items less food and energy index rose {cyoy} percent over the last 12 months.")
        ta = v.get("table", True)
        cols = [month_back(month, year, k) for k in range(6, -1, -1)]
        hdr = v.get("cpi_header") or (
            "                                    Seasonally adjusted changes from preceding month       Un-\n"
            "                                    " + "  ".join(f"{ab(m):>5}" for m, _ in cols) + f"   adjusted 12-mos. ended {ab(month)}\n"
            "                                    " + "  ".join(f"{y:>5}" for _, y in cols) + f"   {year}\n")
        tbl = ("" if not ta else
               "Table A. Percent changes in CPI for All Urban Consumers (CPI-U): U.S. city average\n" + hdr +
               "All items.........................|    0.2  |   -0.1  |    0.2  |    0.1  |    0.3  |    0.2  |"
               f"   {v.get('tmom', mom):>4}  |   {v.get('tyoy', yoy)}\n"
               "Food..............................|    0.2  |    0.0  |    0.1  |    0.3  |    0.3  |    0.0  |    0.5  |    3.2\n"
               "All items less food and energy....|    0.2  |    0.1  |    0.2  |    0.1  |    0.2  |    0.3  |"
               f"   {cmom:>4}  |   {cyoy}\n")
        title = f"CONSUMER PRICE INDEX - {month.upper()} {year}"
        return f"<html><body><pre>{emb}\n\n{title}\n\n{head}\n\n{core}\n\n{v.get('extra', '')}\n{tbl}</pre></body></html>"
    if kind == "empsit":
        pay, rate = v["pay"], v["rate"]
        pv = int(pay)
        if pv > 0:
            p = f"rose by {pv * 1000:,}"
        elif pv < 0:
            p = f"declined by {-pv * 1000:,}"
        else:
            p = "changed little (+0,000)"
        head = (f"Total nonfarm payroll employment {p} in {month}, and the unemployment rate "
                f"{v.get('rverb', 'changed little at')} {rate} percent, the U.S. Bureau of Labor Statistics reported today.")
        if v.get("rate_phrase"):
            head = (f"Total nonfarm payroll employment {p} in {month}, and {v['rate_phrase'].format(rate=rate)}, "
                    f"the U.S. Bureau of Labor Statistics reported today.")
        rev = (f"The change in total nonfarm payroll employment for {v.get('prevmonth', 'October')} was revised up by "
               f"31,000, from +88,000 to +119,000.")
        (m2, y2), (m1, y1) = month_back(month, year, 2), month_back(month, year, 1)
        hdr = v.get("emp_header") or (f"Category | {ab(month)} {year - 1} | {ab(m2)} {y2} | {ab(m1)} {y1} | {ab(month)} {year} | "
                                      f"Change from: {ab(m1)} {y1}-{ab(month)} {year}\n")
        tbl = ("HOUSEHOLD DATA Summary table A. Household data, seasonally adjusted\n" + hdr +
               f"Unemployment rate..................|    4.0  |    4.1  |    4.2  |   {v.get('trate', rate)}\n"
               "ESTABLISHMENT DATA Summary table B. Establishment data, seasonally adjusted\n" + hdr +
               f"Total nonfarm......................|     72  |     88  |    119  |   {v.get('tpay', pay)}\n") if v.get("table", True) else ""
        title = f"THE EMPLOYMENT SITUATION - {month.upper()} {year}"
        return f"<html><body><pre>{emb}\n\n{title}\n\n{head}\n\n{rev}\n\n{tbl}</pre></body></html>"
    if kind == "jolts":
        lvl = int(v["level"])
        mill = (Decimal(lvl) / 1000).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        head = (f"The number of job openings {v.get('jverb', 'was little changed')} at {v.get('head', mill)} million on "
                f"the last business day of {month}, the U.S. Bureau of Labor Statistics reported today.")
        (pm, py) = month_back(month, year, 1)
        hdr = {"ok": (f"Industry                      {ab(month):>7}  {ab(pm):>7}  {ab(month):>7}      {ab(month)} {ab(pm)} {ab(month)}\n"
                      f"                              {year - 1:>7}  {py:>7}  {year:>4}(p)      {year - 1} {py} {year}(p)\n"),
               "current_first": (f"Industry                      {ab(month):>7}  {ab(pm):>7}  {ab(month):>7}\n"
                                 f"                              {year:>4}(p)  {py:>7}  {year - 1:>7}\n"),
               "none": ""}[v.get("header", "ok")]
        row = v.get("row") or f"7,744     7,523     {lvl:,}"
        tbl = ("Table A. Job openings, hires, and total separations by industry, seasonally adjusted\n" + hdr +
               "JOB OPENINGS\n"
               f"Total.........................     {row}       4.6   4.4   4.5\n"
               "  Total private.................   6,812     6,640     6,701       4.7   4.5   4.6\n") if v.get("table", True) else ""
        emb = emb.replace("8:30 a.m.", "10:00 a.m.")
        title = f"JOB OPENINGS AND LABOR TURNOVER -- {v.get('title_month', month).upper()} {year}"
        return f"<html><body><pre>{emb}\n\n{title}\n\n{head}\n\n{tbl}</pre></body></html>"
    raise ValueError(kind)


def _fake_table(kind: str) -> dict:
    """Synthetic tables of the December shapes for the mapping and cap checks."""
    def bk(label, lo, lo_i, hi, hi_i, i):
        return {"label": label, "question": label, "market_slug": f"m{i}", "condition_id": f"0x{i:064x}",
                "yes_token": str(10**70 + 2 * i), "no_token": str(10**70 + 2 * i + 1), "lo": lo, "lo_incl": lo_i,
                "hi": hi, "hi_incl": hi_i, "tick": "0.01", "min_size": "5", "neg_risk": True, "seconds_delay": 0,
                "fee_rate": "0.01"}
    if kind == "jolts":
        edges = ["7200", "7300", "7400", "7500", "7600", "7700", "7800"]
        bs = [bk("<7.2M", None, False, "7200", False, 1)]
        for i, (a, b) in enumerate(zip(edges, edges[1:]), 2):
            bs.append(bk(f"{a}-{b}", a, True, b, False, i))
        bs.append(bk("7.8M+", "7800", True, None, False, 9))
        return {"key": "openings", "quantity": "jolts_openings_k", "kind": "range", "unit": "1", "guard": "0.5", "buckets": bs}
    if kind == "rate":
        bs = [bk("≤3.8%", None, False, "3.8", True, 21)]
        for i, x in enumerate(["3.9", "4.0", "4.1", "4.2", "4.3", "4.4", "4.5"], 22):
            bs.append(bk(f"{x}%", x, True, x, True, i))
        bs.append(bk("≥4.6%", "4.6", True, None, False, 30))
        return {"key": "unemployment", "quantity": "unemployment_rate", "kind": "point", "unit": "0.1", "guard": "0", "buckets": bs}
    if kind == "pay":
        edges = ["25", "50", "75", "100", "125", "150"]
        bs = [bk("<25k", None, False, "25", False, 41)]
        for i, (a, b) in enumerate(zip(edges, edges[1:]), 42):
            bs.append(bk(f"{a}k to {b}k", a, True, b, False, i))
        bs.append(bk("150k+", "150", True, None, False, 48))
        return {"key": "payrolls", "quantity": "payrolls_change_k", "kind": "range", "unit": "1", "guard": "0.5", "buckets": bs}
    if kind == "fed":
        bs = [bk("50+ bps decrease", None, False, "-50", True, 51), bk("25 bps decrease", "-25", True, "-25", True, 52),
              bk("No change", "0", True, "0", True, 53), bk("25 bps increase", "25", True, "25", True, 54),
              bk("50+ bps increase", "50", True, None, False, 55)]
        return {"key": "decision", "quantity": "fomc_upper_change_bps", "kind": "point", "unit": "25", "guard": "0", "buckets": bs}
    if kind.startswith("cpi"):
        q = kind.split(":")[1]
        bs = [bk("≤-0.3%", None, False, "-0.3", True, 61)]
        for i, x in enumerate(["-0.2", "-0.1", "0.0", "0.1", "0.2", "0.3", "0.4", "0.5"], 62):
            bs.append(bk(f"{x}%", x, True, x, True, i + 100 * len(q)))
        bs.append(bk("≥0.6%", "0.6", True, None, False, 70 + 100 * len(q)))
        for j, b in enumerate(bs):
            b["condition_id"] = f"0x{hash((q, j)) & (2**200 - 1):064x}"
            b["yes_token"] = str(10**70 + 1000 * len(q) + 2 * j + 7 * sum(map(ord, q)))
            b["no_token"] = str(int(b["yes_token"]) + 1)
        return {"key": q, "quantity": q, "kind": "point", "unit": "0.1", "guard": "0", "buckets": bs}
    raise ValueError(kind)


def cmd_selftest(a) -> int:
    import tempfile
    global OUT_DIR, STOP_FILE, HALT_FILE, LOCK_FILE, BIDS_LOCK_FILE, FLOOR_FILE
    for var in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        os.environ[var] = "http://127.0.0.1:9"                 # no network for this process
    os.environ.pop("NO_PROXY", None)
    os.environ.pop("no_proxy", None)
    from eth_account import Account

    ok = True
    n = 0

    def check(name, fn, expect_refusal):
        nonlocal ok, n
        n += 1
        try:
            r = fn()
            passed = not expect_refusal
            out(f"  [{'PASS' if passed else 'FAIL'}] {name}: returned {str(r)[:160]}")
        except Refusal as e:
            passed = expect_refusal
            out(f"  [{'PASS' if passed else 'FAIL'}] {name}: refused: {str(e)[:200]}")
        ok &= passed

    def expect(name, cond, detail=""):
        nonlocal ok, n
        n += 1
        out(f"  [{'PASS' if cond else 'FAIL'}] {name}{': ' + str(detail)[:220] if detail != '' else ''}")
        ok &= bool(cond)

    tmp = Path(tempfile.mkdtemp(prefix="pm-release-selftest-"))
    os.chmod(tmp, 0o700)
    saved = (OUT_DIR, STOP_FILE, HALT_FILE, LOCK_FILE, BIDS_LOCK_FILE, FLOOR_FILE)
    OUT_DIR, STOP_FILE, HALT_FILE, LOCK_FILE = tmp / "out", tmp / "STOP", tmp / "HALT", tmp / "exp_release.lock"
    BIDS_LOCK_FILE, FLOOR_FILE = tmp / "exp_bids.live.lock", tmp / "FLOOR"
    out.log_path = tmp / "selftest.log"
    key = "0x" + Account.create().key.hex().removeprefix("0x")
    out.add_secret(key)
    out("selftest: offline (network disabled for this process), throwaway key, temp folder for records and locks")
    try:
        # ---------------------------------------------------------------- 1. Fed parser on REAL statements
        out("-- 1. Fed statement parser on real archived statements (fixtures/fomc, federalreserve.gov, saved 2026-11-30)")
        fed_cases = [("monetary20251210a.htm", "December 10, 2025", "3.75", "-25", "3.5", "3.75"),
                     ("monetary20260128a.htm", "January 28, 2026", "3.75", "0", "3.5", "3.75"),
                     ("monetary20260318a.htm", "March 18, 2026", "3.75", "0", "3.5", "3.75"),
                     ("monetary20260429a.htm", "April 29, 2026", "3.75", "0", "3.5", "3.75"),
                     ("monetary20260617a.htm", "June 17, 2026", "3.75", "0", "3.5", "3.75"),
                     ("monetary20260729a.htm", "July 29, 2026", "3.75", "0", "3.5", "3.75"),
                     ("monetary20260916a.htm", "September 16, 2026", "3.75", "25", "3.75", "4"),
                     ("monetary20261028a.htm", "October 28, 2026", "4", "0", "3.75", "4")]
        fedt = _fake_table("fed")
        for fn, date, prev, chg, lo, hi in fed_cases:
            p = FIXTURES_DIR / "fomc" / fn
            if not p.exists():
                expect(f"fixture {fn} present", False, "missing")
                continue
            if fn == "monetary20251210a.htm":
                prev = "4"
            pr = parse_fed_statement(p.read_bytes(), {"release_date": date, "prev_upper": prev})
            v = pr["values"].get("fomc_upper_change_bps", {}).get("value")
            b, _ = map_value(fedt, v, "25") if v is not None else (None, "")
            rng = [D(x) for x in pr.get("target_range") or []]
            expect(f"{fn}: date {pr['release_date']}, range {pr.get('target_range')}, change {v} bps -> "
                   f"{b['label'] if b else None}",
                   pr["exact"] and v is not None and D(v) == D(chg) and rng == [D(lo), D(hi)], pr["problems"] or "")
        p = FIXTURES_DIR / "fomc" / "monetary20261028a.htm"
        if p.exists():
            pr = parse_fed_statement(p.read_bytes(), {"release_date": "December 9, 2026", "prev_upper": "4"})
            expect("previous (October) statement fetched on 9 December is NOT a detection", not pr["is_new"] and not pr["exact"],
                   pr["notes"])
            raw = p.read_bytes()
            body = raw.replace(b"at 3-3/4 to 4 percent", b"at 3-3/4 to 4-1/8 percent")
            pr = parse_fed_statement(body, {"release_date": "October 28, 2026", "prev_upper": "4"})
            expect("tampered statement (range 3-3/4 to 4-1/8, not 25 bp) not exact", body != raw and not pr["exact"], pr["problems"])
            pr = parse_fed_statement(raw.replace(b"decided to maintain", b"decided to raise"),
                                     {"release_date": "October 28, 2026", "prev_upper": "4"})
            expect("tampered statement ('raise' with an unchanged range) not exact", not pr["exact"], pr["problems"])
            pr = parse_fed_statement(p.read_bytes(), {"release_date": "October 28, 2026", "prev_upper": "3.75"})
            expect("'maintain' with a different previous bound is a contradiction -> not exact", not pr["exact"], pr["problems"])
            side = re.sub(rb"(<body[^>]*>)", rb"\1<a href='x'>September 16, 2026 Federal Reserve issues FOMC statement</a>",
                          raw, count=1)
            pr = parse_fed_statement(side, {"release_date": "October 28, 2026", "prev_upper": "4"})
            expect("S8: a sidebar link to the September statement above the header -> date still October 28, exact",
                   side != raw and pr["release_date"] == "October 28, 2026" and pr["exact"], (pr["release_date"], pr["problems"]))
        dec_ok = {"late_s": 0.3, "offset_unc": 0.1, "clock_step_s": 0.0}
        b, why = map_value(fedt, "-12.5", "25")
        expect("Fed change of 12.5 bps (not a multiple of 25) -> no bucket", b is None, why)

        # ---------------------------------------------------------------- 2. BLS parsers on synthetic layout fixtures
        out("-- 2. BLS parsers on SYNTHETIC fixtures in the documented layout (no real BLS page reachable from here)")
        ref_c = {"month": "November", "release_date": "December 10, 2026"}
        c1 = synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6", cmom="0.2", cyoy="2.7",
                           dow="Thursday")
        pr = parse_bls_cpi(c1, ref_c)
        expect("CPI new release: 4 values, exact, Table A agrees",
               pr["exact"] and {k: v["value"] for k, v in pr["values"].items()} ==
               {"cpi_mom_sa": "0.3", "cpi_yoy_nsa": "3.6", "core_mom_sa": "0.2", "core_yoy_nsa": "2.7"},
               {k: v["value"] for k, v in pr["values"].items()})
        expect("CPI: the 'after rising 0.4 percent in October' revision is not taken", pr["values"]["cpi_mom_sa"]["value"] == "0.3")
        c0 = synthetic_bls("cpi", "October", 2026, "November 10, 2026", mom="0.4", yoy="3.7", cmom="0.3", cyoy="2.6",
                           prevmonth="September", dow="Tuesday",
                           extra="The November 2026 Consumer Price Index is scheduled to be released on Thursday, December 10, 2026, at 8:30 a.m. (ET).")
        pr = parse_bls_cpi(c0, ref_c)
        expect("CPI previous release (mentions the next release date) is NOT new", not pr["is_new"] and not pr["exact"], pr["notes"])
        pr = parse_bls_cpi(synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="-0.1", yoy="3.4",
                                         cmom="0.0", cyoy="2.7", tmom="-0.1"), ref_c)
        expect("CPI negative m/m and unchanged core parsed with signs", pr["exact"] and pr["values"]["cpi_mom_sa"]["value"] == "-0.1"
               and pr["values"]["core_mom_sa"]["value"] == "0.0", {k: v["value"] for k, v in pr["values"].items()})
        pr = parse_bls_cpi(synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6",
                                         cmom="0.2", cyoy="2.7", tmom="0.4"), ref_c)
        expect("CPI headline 0.3 vs Table A 0.4 -> not exact (nothing sent)", not pr["exact"], pr["problems"])
        pr = parse_bls_cpi(synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6",
                                         cmom="0.2", cyoy="2.7").replace("increased 0.3 percent", "increased 0.25 percent"), ref_c)
        expect("CPI value with two decimals -> format mismatch, not exact", not pr["exact"], pr["problems"])
        pr = parse_bls_cpi(synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6",
                                         cmom="0.2", cyoy="2.7", table=False), ref_c)
        expect("CPI without Table A: headline values still exact, cross-check marked unavailable",
               pr["exact"] and all(v is None for v in pr.get("cross_check", {}).values()), pr.get("cross_check"))
        ref_e = {"month": "November", "release_date": "December 4, 2026"}
        e1 = synthetic_bls("empsit", "November", 2026, "December 4, 2026", pay="64", rate="4.3", rverb="rose to")
        pr = parse_bls_empsit(e1, ref_e)
        expect("Employment: payrolls 64, rate 4.3, exact; the revision sentence for October not taken",
               pr["exact"] and pr["values"]["payrolls_change_k"]["value"] == "64" and pr["values"]["unemployment_rate"]["value"] == "4.3",
               {k: v["value"] for k, v in pr["values"].items()})
        e2 = e1.replace("Total nonfarm payroll employment rose by 64,000 in November",
                        "Total nonfarm payroll employment changed little in November (+64,000)")
        pr = parse_bls_empsit(e2, ref_e)
        expect("Employment: 'changed little in November (+64,000)' wording -> 64", e2 != e1 and pr["exact"] and
               pr["values"]["payrolls_change_k"]["value"] == "64", {k: v["value"] for k, v in pr["values"].items()})
        pr = parse_bls_empsit(e1.replace("rose by 64,000", "changed little"), ref_e)
        expect("Employment: 'changed little' without a number -> not exact", not pr["exact"], pr["problems"])
        e3 = re.sub(r"<pre>|</pre>", "", e1).replace("..................|", "</td><td>").replace("......................|", "</td><td>")
        pr = parse_bls_empsit("<table><tr><td>" + e3 + "</td></tr></table>", ref_e)
        expect("Employment in an HTML-table rendering (no dot leaders) still parsed and cross-checked", pr["exact"]
               and all(v == "agrees" for v in pr["cross_check"].values()), pr.get("cross_check"))
        pr = parse_bls_empsit(synthetic_bls("empsit", "November", 2026, "December 4, 2026", pay="-32", rate="4.4"), ref_e)
        expect("Employment: negative payrolls parsed as -32", pr["exact"] and pr["values"]["payrolls_change_k"]["value"] == "-32",
               {k: v["value"] for k, v in pr["values"].items()})
        pr = parse_bls_empsit(synthetic_bls("empsit", "October", 2026, "November 6, 2026", pay="119", rate="4.1"), ref_e)
        expect("Employment previous release is NOT new", not pr["is_new"], pr["notes"])
        pr = parse_bls_empsit(synthetic_bls("empsit", "November", 2026, "December 4, 2026", pay="64", rate="4.3", trate="4.2"), ref_e)
        expect("Employment headline 4.3 vs Summary table 4.2 -> not exact", not pr["exact"], pr["problems"])
        ref_j = {"month": "October", "release_date": "December 1, 2026"}
        j1 = synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670", dow="Tuesday")
        pr = parse_bls_jolts(j1, ref_j)
        expect("JOLTS: Table A total 7,670 thousand, headline 7.7 million, exact",
               pr["exact"] and pr["values"]["jolts_openings_k"] == {**pr["values"]["jolts_openings_k"], "value": "7670", "unit": "1"},
               pr["values"].get("jolts_openings_k"))
        pr = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670", table=False), ref_j)
        expect("JOLTS without Table A: headline only, unit 100 thousand", pr["values"].get("jolts_openings_k", {}).get("unit") == "100",
               pr["values"].get("jolts_openings_k"))
        jt = _fake_table("jolts")
        b, why = map_value(jt, pr["values"]["jolts_openings_k"]["value"], "100")
        expect("JOLTS headline-only 7.7M -> skipped (spans 7.6-7.7 and 7.7-7.8)", b is None, why)
        pr = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670", head="7.6"), ref_j)
        expect("JOLTS table 7,670 does not round to headline 7.6 -> not exact", not pr["exact"], pr["problems"])
        pr = parse_bls_jolts(synthetic_bls("jolts", "September", 2026, "November 3, 2026", level="7523"), ref_j)
        expect("JOLTS previous release (September) is NOT new", not pr["is_new"], pr["notes"])
        pr = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670", title_month="September"), ref_j)
        expect("JOLTS title month differs from headline month -> not exact", not pr["exact"], pr["problems"])

        # review M3: JOLTS Table A column order must be verified before column 3 is trusted
        jcfg = {"tables": [_fake_table("jolts")], "require_cross_check": True}
        dok = {"late_s": 0.3, "offset_unc": 0.1, "clock_step_s": 0.0}
        jm3 = synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7744", head="7.7", header="current_first",
                            row="7,655     7,523     7,744")
        pr = parse_bls_jolts(jm3, ref_j)
        d = decide(jcfg, pr, dok, "live", TICKET_DEFAULT)
        expect("M3: reviewer's case (columns current-first, 7,655 / 7,523 / 7,744, headline 7.7) -> value not taken, "
               "nothing sent (was: 7744 -> 7.7M to 7.8M, truth 7,655)", not pr["exact"] and "jolts_openings_k" not in pr["values"]
               and not d["send"] and not d["orders"], pr["problems"][:1])
        pr = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7744", head="7.7", header="none",
                                           row="7,655     7,523     7,744"), ref_j)
        expect("M3: Table A without a recognisable column header -> value not taken, not exact", not pr["exact"] and
               "jolts_openings_k" not in pr["values"], pr["problems"][:1])
        pr = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7655", head="7.7"), ref_j)
        expect("M3: header [Oct 2025, Sept 2026, Oct 2026(p)] verified -> 7,655 taken, exact", pr["exact"] and
               pr["values"]["jolts_openings_k"]["value"] == "7655", pr["problems"])
        prj_rehearsal = parse_bls_jolts((RELEASES_DIR / "rehearsal" / "SYNTHETIC-jolts-october-new.htm").read_bytes(), ref_j)
        expect("M3: rehearsal page SYNTHETIC-jolts-october-new.htm carries the header -> 7,612 exact",
               prj_rehearsal["exact"] and prj_rehearsal["values"]["jolts_openings_k"]["value"] == "7612", prj_rehearsal["problems"])
        prj_prev = parse_bls_jolts((RELEASES_DIR / "rehearsal" / "SYNTHETIC-jolts-september-previous.htm").read_bytes(), ref_j)
        expect("M3: rehearsal page SYNTHETIC-jolts-september-previous.htm is not new", not prj_prev["is_new"], prj_prev["notes"])
        # the same idea for CPI Table A and the Employment Summary tables (L7)
        cbad = synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6", cmom="0.2", cyoy="2.7",
                             cpi_header="  Nov.  Oct.  Sept.  Aug.  July  June  May   12-mos. ended Nov.\n")
        pr = parse_bls_cpi(cbad, ref_c)
        expect("CPI Table A columns in reverse order -> cross-check unavailable (None), not 'agrees'",
               all(v is None for v in (pr.get("cross_check") or {}).values()) and pr.get("cross_check"), pr.get("cross_check"))
        pr = parse_bls_cpi(c1, ref_c)
        expect("CPI Table A header [May..Nov 2026, 12-mos. Nov] verified -> both rows agree",
               all(v == "agrees" for v in pr["cross_check"].values()), pr.get("cross_check"))
        ebad = synthetic_bls("empsit", "November", 2026, "December 4, 2026", pay="64", rate="4.3",
                             emp_header="Category | Nov. 2026 | Oct. 2026 | Sept. 2026 | Nov. 2025\n")
        pr = parse_bls_empsit(ebad, ref_e)
        expect("Employment Summary tables with columns current-first -> cross-checks unavailable",
               all(v is None for v in pr["cross_check"].values()), pr.get("cross_check"))
        # review S3: unemployment-rate wordings
        for phrase, want_rate in (("the unemployment rate, at {rate} percent, changed little", "4.6"),
                                  ("the unemployment rate was {rate} percent", "4.4"),
                                  ("the unemployment rate, at {rate} percent, edged up", "4.5")):
            pr = parse_bls_empsit(synthetic_bls("empsit", "November", 2026, "December 4, 2026", pay="64", rate=want_rate,
                                                rate_phrase=phrase), ref_e)
            expect(f"S3: '{phrase.format(rate=want_rate)}' -> rate {want_rate}, exact", pr["exact"] and
                   pr["values"].get("unemployment_rate", {}).get("value") == want_rate, pr["problems"])
        pr = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670",
                                           jverb="were little changed"), ref_j)
        expect("S3: JOLTS 'were little changed' -> exact 7,670", pr["exact"] and pr["values"]["jolts_openings_k"]["value"] == "7670",
               pr["problems"])

        # ---------------------------------------------------------------- 3. real BLS fixtures, if saved
        out("-- 3. real BLS releases in fixtures/bls/ (saved on a residential connection; see EXP-RELEASE.md)")
        manifest = FIXTURES_DIR / "bls" / "expected.json"
        if manifest.exists():
            exp = {k: v for k, v in json.loads(manifest.read_text()).items() if not k.startswith("_")}
            missing = []
            for fn, e in exp.items():
                p = FIXTURES_DIR / "bls" / fn
                if not p.exists():
                    missing.append(fn)
                    continue
                good, got, pr = check_real_bls(fn, e)
                expect(f"real {fn}: {got} exact={pr['exact']} cross-check {pr.get('cross_check')}", good,
                       pr["problems"] + pr["notes"])
            out(f"  SKIP (not saved yet): {', '.join(missing) or 'none'}")
        else:
            out("  SKIP: fixtures/bls/expected.json not present yet (no real BLS release could be fetched from this sandbox)")

        # ---------------------------------------------------------------- 4. mapping edge cases
        out("-- 4. mapping edge cases (synthetic tables of the December shapes)")
        for tb in (_fake_table("jolts"), _fake_table("rate"), _fake_table("pay"), _fake_table("fed"), _fake_table("cpi:cpi_mom_sa")):
            check(f"table {tb['key']} partitions the line", lambda tb=tb: validate_table(tb), False)
        cases = [(jt, "7299", "1", "7200-7300"), (jt, "7300", "1", None), (jt, "7301", "1", "7300-7400"),
                 (jt, "7199", "1", "<7.2M"), (jt, "7200", "1", None), (jt, "7800", "1", None), (jt, "7801", "1", "7.8M+"),
                 (jt, "9000", "1", "7.8M+"), (jt, "7250", "100", None), (jt, "7350.5", "1", None),
                 (_fake_table("pay"), "50", "1", None), (_fake_table("pay"), "49", "1", "25k to 50k"),
                 (_fake_table("pay"), "-32", "1", "<25k"), (_fake_table("pay"), "150", "1", None),
                 (_fake_table("pay"), "151", "1", "150k+"), (_fake_table("pay"), "64", "1000", None),
                 (_fake_table("rate"), "3.8", "0.1", "≤3.8%"), (_fake_table("rate"), "3.9", "0.1", "3.9%"),
                 (_fake_table("rate"), "4.6", "0.1", "≥4.6%"), (_fake_table("rate"), "5.2", "0.1", "≥4.6%"),
                 (_fake_table("rate"), "4.25", "0.01", None), (_fake_table("rate"), "4.3", "1", None),
                 (_fake_table("fed"), "-75", "25", "50+ bps decrease"), (_fake_table("fed"), "0", "25", "No change"),
                 (_fake_table("fed"), "25", "25", "25 bps increase"),
                 (_fake_table("cpi:cpi_mom_sa"), "-0.3", "0.1", "≤-0.3%"), (_fake_table("cpi:cpi_mom_sa"), "0.0", "0.1", "0.0%"),
                 (_fake_table("cpi:cpi_mom_sa"), "0.6", "0.1", "≥0.6%")]
        for tb, v, u, want in cases:
            b, why = map_value(tb, v, u)
            got = b["label"] if b else None
            expect(f"map {tb['key']} {v} (unit {u}) -> {want}", got == want, why or got)
        bad = _fake_table("jolts")
        bad["buckets"][3]["lo"] = "7350"
        check("table with a gap refused", lambda: validate_table(bad), True)
        bad = _fake_table("rate")
        bad["buckets"][2]["lo"] = bad["buckets"][2]["hi"] = "3.9"
        check("table with a duplicated grid value refused", lambda: validate_table(bad), True)
        bad = _fake_table("rate")
        bad["buckets"][1]["yes_token"] = bad["buckets"][2]["yes_token"]
        check("table with a duplicated token refused", lambda: validate_table(bad), True)
        check("label/question disagreement refused",
              lambda: bucket_interval("millions_range", "7.2M to 7.3M", "Will JOLTS Job Openings be between 7.3M and 7.4M in October?"), True)
        check("label '7.2M to 7.3M' -> [7200, 7300)",
              lambda: bucket_interval("millions_range", "7.2M to 7.3M", "Will JOLTS Job Openings be between 7.2M and 7.3M in October?"), False)
        check("label '≥4.6%' -> [4.6, inf)", lambda: bucket_interval("pct_point", "≥4.6%", "Will the November 2026 unemployment rate be ≥4.6%?"), False)
        check("label '0.7%+' -> [0.7, inf)", lambda: bucket_interval("pct_point", "0.7%+", "Will November 2026 Core CPI MoM be 0.7% or higher?"), False)
        check("percent label with two decimals refused", lambda: bucket_interval("pct_point", "0.25%", "Will X be 0.25%?"), True)
        ev = {"slug": "x", "id": 1, "title": "x", "markets": [
            {"groupItemTitle": "<7.2M", "question": "Will JOLTS Job Openings be below 7.2M in October?",
             "description": "no tie clause here", "outcomes": '["Yes", "No"]', "clobTokenIds": '["1", "2"]',
             "acceptingOrders": True, "closed": False, "conditionId": "0x1"}]}
        check("range table without the 'exactly between two brackets -> higher' clause refused",
              lambda: build_table(ev, "k", "jolts_openings_k", "millions_range"), True)

        # ---------------------------------------------------------------- 5. config freezing and hash
        out("-- 5. config: frozen table and its hash")
        cfg = {"id": "selftest", "T_utc": "2026-12-01T15:00:00Z", "ref": {"month": "October", "release_date": "December 1, 2026"},
               "sources": [{"name": "x", "url": "https://example.invalid/x", "parser": "bls_jolts"}],
               "tables": [_fake_table("jolts")], "frozen_utc": "2026-11-30T12:00:00Z", "require_cross_check": True}
        cfg["table_sha256"] = table_hash(cfg["tables"])
        cp = tmp / "cfg.json"
        cp.write_text(json.dumps(cfg))
        check("config with matching hash loads", lambda: load_config(str(cp))["id"], False)
        t2 = json.loads(json.dumps(cfg))
        t2["tables"][0]["buckets"][1]["yes_token"] = t2["tables"][0]["buckets"][2]["yes_token"][:-1] + "9"
        cp2 = tmp / "cfg2.json"
        cp2.write_text(json.dumps(t2))
        check("edited table (hash mismatch) refused", lambda: load_config(str(cp2)), True)
        t3 = dict(cfg, frozen_utc="2026-12-01T15:00:01Z")
        cp3 = tmp / "cfg3.json"
        cp3.write_text(json.dumps(t3))
        check("table frozen after T refused", lambda: load_config(str(cp3)), True)
        t4 = dict(cfg, rehearsal=True)
        cp4 = tmp / "cfg4.json"
        cp4.write_text(json.dumps(t4))
        check("rehearsal config refused in live mode", lambda: load_config(str(cp4), live=True), True)
        t5 = dict(cfg, max_rps_per_site=6)
        cp5 = tmp / "cfg5.json"
        cp5.write_text(json.dumps(t5))
        check("config asking for 6 requests/s per site refused", lambda: load_config(str(cp5)), True)
        cfgl = load_config(str(cp))
        # review L6: the config hash covers the reference, sources, cross-check switch, rate and T
        cfh = dict(cfg)
        cfh["config_sha256"] = config_hash(cfh)
        cph = tmp / "cfg_h.json"
        cph.write_text(json.dumps(cfh))
        check("L6: config with matching config_sha256 loads", lambda: load_config(str(cph))["id"], False)
        for what, edit in (("ref.release_date", lambda c: c["ref"].update(release_date="December 2, 2026")),
                           ("ref.prev_upper", lambda c: c["ref"].update(prev_upper="3.75")),
                           ("source URL", lambda c: c["sources"][0].update(url="https://example.invalid/other")),
                           ("source parser", lambda c: c["sources"][0].update(parser="bls_cpi")),
                           ("require_cross_check off", lambda c: c.update(require_cross_check=False)),
                           ("max_rps_per_site", lambda c: c.update(max_rps_per_site=3.0)),
                           ("T_utc", lambda c: c.update(T_utc="2026-12-01T15:00:05Z"))):
            ce = json.loads(json.dumps(cfh))
            edit(ce)
            cpe = tmp / "cfg_e.json"
            cpe.write_text(json.dumps(ce))
            check(f"L6: {what} edited after freezing -> config hash mismatch, refused", lambda: load_config(str(cpe)), True)
        # a live-valid config (Fed parser: no BLS gate) for the live-path checks below
        cfgF = {"id": "selftest-fed", "T_utc": "2026-12-09T19:00:00Z", "ref": {"release_date": "December 9, 2026", "prev_upper": "4"},
                "sources": [{"name": "x", "url": "https://example.invalid/fed", "parser": "fed_statement"}],
                "tables": [_fake_table("fed")], "frozen_utc": "2026-11-30T12:00:00Z", "require_cross_check": False}
        cfgF["table_sha256"] = table_hash(cfgF["tables"])
        cfgF["config_sha256"] = config_hash(cfgF)
        cpF = tmp / "cfg_fed.json"
        cpF.write_text(json.dumps(cfgF))
        check("live-valid Fed config loads in live mode", lambda: load_config(str(cpF), live=True)["id"], False)
        cnh = {k: v for k, v in cfgF.items() if k != "config_sha256"}
        cpN = tmp / "cfg_nohash.json"
        cpN.write_text(json.dumps(cnh))
        check("L6: live config without config_sha256 refused", lambda: load_config(str(cpN), live=True), True)
        check("L6: the same config without config_sha256 still loads for paper", lambda: load_config(str(cpN))["id"], False)
        # review S6: live needs the table frozen at least 10 minutes before T
        for fz, want_ref in (("2026-12-09T18:59:59Z", True), ("2026-12-09T18:50:01Z", True), ("2026-12-09T18:49:00Z", False)):
            cz = dict(cfgF, frozen_utc=fz)
            cz["config_sha256"] = config_hash(cz)
            cpz = tmp / "cfg_fz.json"
            cpz.write_text(json.dumps(cz))
            check(f"S6: live config frozen at {fz[11:19]} (T 19:00:00) -> {'refused' if want_ref else 'loads'}",
                  lambda: load_config(str(cpz), live=True)["id"], want_ref)
        # review L7: a BLS source in live mode needs require_cross_check and the real pages verified
        cb = dict(cfh, frozen_utc="2026-11-30T12:00:00Z")
        cb["config_sha256"] = config_hash(cb)
        cpb = tmp / "cfg_bls.json"
        cpb.write_text(json.dumps(cb))
        check("L7: BLS JOLTS config in live mode refused (real BLS pages not saved/verified)",
              lambda: load_config(str(cpb), live=True), True)
        expect("L7: real_bls_verified says why", not real_bls_verified("bls_jolts")[0], real_bls_verified("bls_jolts")[1][:150])
        cb2 = dict(cb, require_cross_check=False)
        cb2["config_sha256"] = config_hash(cb2)
        cpb2 = tmp / "cfg_bls2.json"
        cpb2.write_text(json.dumps(cb2))
        check("L7: BLS config with require_cross_check false refused in live mode", lambda: load_config(str(cpb2), live=True), True)

        # ---------------------------------------------------------------- 6. decision gates and caps
        out("-- 6. decision gates and caps (pure function used by the run loop)")
        prj = parse_bls_jolts(j1, parse_ref(cfgl) | ref_j)
        d = decide(cfgl, prj, dec_ok, "live", TICKET_DEFAULT)
        expect("exact JOLTS 7,670 at T+0.3 s -> one order, bucket 7600-7700", d["send"] and len(d["orders"]) == 1
               and d["orders"][0]["bucket"] == "7600-7700", d["orders"][:1] or d["refusals"])
        d = decide(cfgl, prj, {"late_s": 1.51, "offset_unc": 0.1, "clock_step_s": 0.0}, "live", TICKET_DEFAULT)
        expect("detection at T+1.51 s -> nothing sent", not d["send"], d["refusals"])
        d = decide(cfgl, prj, {"late_s": 1.5, "offset_unc": 0.1, "clock_step_s": 0.0}, "live", TICKET_DEFAULT)
        expect("detection at exactly T+1.5 s -> allowed", d["send"], d["refusals"])
        d = decide(cfgl, prj, {"late_s": 0.2, "offset_unc": 0.8, "clock_step_s": 0.0}, "live", TICKET_DEFAULT)
        expect("clock offset uncertain by 0.8 s -> nothing sent", not d["send"], d["refusals"])
        d = decide(cfgl, prj, {"late_s": None, "offset_unc": None}, "live", TICKET_DEFAULT)
        expect("no clock offset -> nothing sent", not d["send"], d["refusals"])
        pr_ne = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670", head="7.6"), ref_j)
        d = decide(cfgl, pr_ne, dec_ok, "live", TICKET_DEFAULT)
        expect("parse not exact -> nothing sent", not d["send"], d["refusals"])
        pr_old = parse_bls_jolts(synthetic_bls("jolts", "September", 2026, "November 3, 2026", level="7523"), ref_j)
        d = decide(cfgl, pr_old, dec_ok, "live", TICKET_DEFAULT)
        expect("previous release -> nothing sent", not d["send"] and not d["orders"], d["refusals"])
        pr_b = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7700"), ref_j)
        d = decide(cfgl, pr_b, dec_ok, "live", TICKET_DEFAULT)
        expect("JOLTS exactly 7,700 (on a boundary) -> skipped, nothing sent", not d["send"] and not d["orders"], d["skipped"])
        pr_h = parse_bls_jolts(synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670", table=False), ref_j)
        d = decide(cfgl, pr_h, dec_ok, "live", TICKET_DEFAULT)
        expect("JOLTS without the table (cross-check required) -> nothing sent", not d["send"], d["refusals"] + [str(d["skipped"])])
        d = decide(cfgl, prj, dec_ok, "live", TICKET_DEFAULT, {"markets": {cfgl["tables"][0]["buckets"][5]["condition_id"]}})
        expect("market already used -> one order per market", not d["orders"], d["skipped"])
        d = decide(cfgl, prj, dec_ok, "live", TICKET_DEFAULT, {"halt": "test halt"})
        expect("halt in the ledger -> nothing sent", not d["send"], d["refusals"])
        check("ticket 10 accepted", lambda: check_ticket("10"), False)
        check("ticket 7.5 accepted (lowered)", lambda: check_ticket("7.5"), False)
        check("ticket 10.01 refused (never raised)", lambda: check_ticket("10.01"), True)
        check("ticket 50 refused", lambda: check_ticket("50"), True)
        check("ticket 4 refused (below 5)", lambda: check_ticket("4"), True)
        check("ticket 5.555 refused (3 decimals)", lambda: check_ticket("5.555"), True)
        # five tables -> at most 4 orders, 40 USD
        cfg5 = json.loads(json.dumps(cfgl))
        cfg5["tables"] = [_fake_table(f"cpi:q{i}") for i in range(5)]
        for i, tb in enumerate(cfg5["tables"]):
            tb["quantity"] = f"q{i}"
        pr5 = {"is_new": True, "exact": True, "problems": [], "cross_check": {"x": "agrees"},
               "values": {f"q{i}": {"value": "0.3", "unit": "0.1"} for i in range(5)}}
        d = decide(cfg5, pr5, dec_ok, "live", TICKET_DEFAULT)
        expect("five mapped markets -> 4 orders (cap), 40 USD", len(d["orders"]) == 4 and
               sum(D(o["usd"]) for o in d["orders"]) == Decimal(40), [s["why"] for s in d["skipped"]])
        cfg5["require_cross_check"] = False

        # ---------------------------------------------------------------- 7. signed-order guard (SDK, offline)
        out("-- 7. final guard on the signed order (official SDK, offline signing with a throwaway key)")
        client = smoke.offline_client(key, None)
        try:
            b0 = cfgl["tables"][0]["buckets"][5]
            register_offline_market(client, (b0["yes_token"], b0["no_token"]), b0["condition_id"], Decimal("0.01"),
                                    Decimal("0.01"), True)
            sg = client.create_market_order(asset_id=b0["yes_token"], side="BUY", amount=TICKET_DEFAULT, max_price=LIMIT,
                                            order_type="FAK")
            check("pre-signed FAK BUY 10 USD at <= 0.95 passes the guard",
                  lambda: [str(x) for x in guard_signed(sg, b0["yes_token"], TICKET_DEFAULT)], False)
            check("same order against a 7.5 USD ticket refused", lambda: guard_signed(sg, b0["yes_token"], Decimal("7.5")), True)
            check("same order for another token refused", lambda: guard_signed(sg, "123", TICKET_DEFAULT), True)
            sg2 = client.create_market_order(asset_id=b0["yes_token"], side="BUY", amount=TICKET_DEFAULT,
                                             max_price=Decimal("0.97"), order_type="FAK")
            check("FAK BUY at limit 0.97 refused", lambda: guard_signed(sg2, b0["yes_token"], TICKET_DEFAULT), True)
            sg3 = client.create_limit_order(asset_id=b0["yes_token"], price=Decimal("0.90"), size=Decimal(10), side="BUY")
            check("GTC limit order refused (not FAK)", lambda: guard_signed(sg3, b0["yes_token"], TICKET_DEFAULT), True)
            sg4 = client.create_market_order(asset_id=b0["yes_token"], side="SELL", shares=Decimal(10), min_price=Decimal("0.5"),
                                             order_type="FAK")
            check("SELL refused", lambda: guard_signed(sg4, b0["yes_token"], TICKET_DEFAULT), True)
        finally:
            client.close()

        # ---------------------------------------------------------------- 8. paper fill and fee
        out("-- 8. paper fill against a recorded book")
        pf = paper_fill([(D("0.62"), D("8")), (D("0.70"), D("5")), (D("0.96"), D("100"))], LIMIT, D("10"), D("5"), D("0.01"))
        expect("fill takes 0.62 x 8 and 0.70 x 5 (all offered), stops before 0.96: 13 sh for 8.46 USD",
               pf["filled"] and D(pf["shares"]) == D(13) and D(pf["cost"]) == D("8.46"), pf)
        pf = paper_fill([(D("0.62"), D("8")), (D("0.70"), D("50"))], LIMIT, D("10"), D("5"), D("0.01"))
        expect("fill stops when the ticket is spent: 8 + 7.2 sh",
               pf["filled"] and D(pf["shares"]) == D(8) + ((D(10) - D("4.96")) / D("0.70")).quantize(Decimal("0.0001"), rounding=ROUND_DOWN), pf)
        pf = paper_fill([(D("0.97"), D("100"))], LIMIT, D("10"), D("5"), D("0.01"))
        expect("only asks above 0.95 -> no fill", not pf["filled"], pf["reason"])
        expect("fee 0.01 x 10 sh x 0.6 x 0.4 = 0.024", fee_formula(D(10), D("0.6")) == D("0.02400"))

        # ---------------------------------------------------------------- 9. ledger, halt, files, locks
        out("-- 9. ledger (stops across releases), STOP, FLOOR, locks")
        c1_, c2_ = "0xaa", "0xbb"
        rows = [{"type": "post", "live": True, "condition_id": c1_, "outcome": "accepted", "usd": "10"},
                {"type": "fill", "live": True, "condition_id": c1_, "shares": "12", "cost": "9.6", "fee": "0.02"},
                {"type": "resolution", "condition_id": c1_, "yes_won": False}]
        L = build_ledger(rows)
        expect("fill in a bucket that resolved No -> permanent stop", L["halt"] is not None, L["halt"])
        rows = []
        for i in range(4):
            c = f"0x{i:02x}"
            rows += [{"type": "post", "live": True, "condition_id": c, "outcome": "accepted", "usd": "10"},
                     {"type": "fill", "live": True, "condition_id": c, "shares": "0", "cost": "0", "fee": "0"},
                     {"type": "resolution", "condition_id": c, "yes_won": True}]
        L = build_ledger(rows)
        expect("four unfilled orders, all resolved -> no stop", L["halt"] is None and not L["unresolved"], L)
        rows = [{"type": "post", "live": True, "condition_id": c2_, "outcome": "unknown", "usd": "10"}]
        L = build_ledger(rows)
        expect("uncertain post outcome counts as open until resolved", L["unresolved"] == [c2_], L["unresolved"])
        rows = [{"type": "post", "live": True, "condition_id": c2_, "outcome": "unknown", "usd": "10"},
                {"type": "resolution", "condition_id": c2_, "yes_won": False}]
        L = build_ledger(rows)
        expect("uncertain post in a losing bucket counts as a wrong fill -> stop", L["halt"] is not None, L["halt"])
        rows = [{"type": "post", "live": True, "condition_id": "0x1", "outcome": "accepted", "usd": "10"},
                {"type": "fill", "live": True, "condition_id": "0x1", "shares": "15", "cost": "14.25", "fee": "0.01"},
                {"type": "resolution", "condition_id": "0x1", "yes_won": True}]
        L = build_ledger(rows)
        expect("winning fill -> no loss, no stop", L["halt"] is None and L["loss"] == 0, L["loss"])
        # review L1: an accepted or unknown order is a worst-case exposure unless the exchange proved a zero match
        cz = "0xcc"
        no = {"type": "resolution", "condition_id": cz, "yes_won": False}
        l1 = [("accepted, fill check failed (fill_unknown)",
               [{"type": "post", "live": True, "condition_id": cz, "outcome": "accepted", "usd": "10", "making": "10"},
                {"type": "fill_unknown", "live": True, "condition_id": cz}, no], True, Decimal("10")),
              ("accepted, fill row shows 0 shares (lagging list)",
               [{"type": "post", "live": True, "condition_id": cz, "outcome": "accepted", "usd": "10", "making": "10"},
                {"type": "fill", "live": True, "condition_id": cz, "shares": "0", "cost": "0", "fee": "0"}, no], True, Decimal("10")),
              ("accepted, no 'making' in the response, fill row 0 shares",
               [{"type": "post", "live": True, "condition_id": cz, "outcome": "accepted", "usd": "10"},
                {"type": "fill", "live": True, "condition_id": cz, "shares": "0", "cost": "0", "fee": "0"}, no], True, Decimal("10")),
              ("unknown, fill row 0 shares (loss was understated as 0)",
               [{"type": "post", "live": True, "condition_id": cz, "outcome": "unknown", "usd": "10"},
                {"type": "fill", "live": True, "condition_id": cz, "shares": "0", "cost": "0", "fee": "0"}, no], True, Decimal("10")),
              ("post intent only (killed during the post)",
               [{"type": "post", "live": True, "condition_id": cz, "outcome": "intent", "usd": "10"}, no], True, Decimal("10")),
              ("accepted, exchange matched 0 and the fill row shows 0 (proven zero)",
               [{"type": "post", "live": True, "condition_id": cz, "outcome": "accepted", "usd": "10", "making": "0",
                 "status": "matched"},
                {"type": "fill", "live": True, "condition_id": cz, "shares": "0", "cost": "0", "fee": "0"}, no], False, Decimal("0")),
              ("rejected by the exchange", [{"type": "post", "live": True, "condition_id": cz, "outcome": "rejected", "usd": "10"}, no],
               False, Decimal("0"))]
        for name, rws, want_halt, want_loss in l1:
            L = build_ledger(rws)
            expect(f"L1: {name} -> halt {'set' if want_halt else 'none'}, loss {want_loss}",
                   (L["halt"] is not None) == want_halt and L["loss"] == want_loss, (L["halt"], L["loss"]))
        L = build_ledger([{"type": "post", "live": True, "condition_id": cz, "outcome": "intent", "usd": "10"},
                          {"type": "post", "live": True, "condition_id": cz, "outcome": "rejected", "usd": "10"}, no])
        expect("L3: a later 'rejected' row overrides the intent -> no exposure", L["halt"] is None and L["loss"] == 0, L)
        expect("STOP_LOSS constant is 30 USD", STOP_LOSS_USD == Decimal(30))
        check("FLOOR missing -> no live orders", read_floor, True)
        FLOOR_FILE.write_text("abc\n")
        check("FLOOR malformed -> no live orders", read_floor, True)
        FLOOR_FILE.write_text("36\n")
        check("FLOOR 36 read", read_floor, False)
        check("balance 70 - budget 40 >= floor 30 passes", lambda: check_floor(D(70), D(40), D(30)), False)
        check("balance 60 - budget 40 < floor 30 refused", lambda: check_floor(D(60), D(40), D(30)), True)
        f1 = acquire_lock(LOCK_FILE)
        check("second exp_release instance refused by the lock", lambda: acquire_lock(LOCK_FILE), True)
        f1.close()
        held = acquire_lock(BIDS_LOCK_FILE)
        ns = argparse.Namespace(config=str(cpF), live=True, ticket="10", no_wait=True, record=None)
        check("live run refused while exp_fav/exp_bids hold the live lock", lambda: cmd_run(ns), True)
        held.close()
        STOP_FILE.write_text("stop\n")
        check("STOP file present -> run refused", lambda: cmd_run(argparse.Namespace(config=str(cp), live=False,
                                                                                    ticket="10", no_wait=True, record=None)), True)
        STOP_FILE.unlink()
        HALT_FILE.write_text("halt\n")
        check("halt file present -> live run refused", lambda: cmd_run(ns), True)
        HALT_FILE.unlink()
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "exp-release-old.live.jsonl").write_text(json.dumps({"type": "post", "live": True, "condition_id": "0x9",
                                                                        "outcome": "accepted", "usd": "10"}) + "\n")
        check("earlier live order unresolved -> live run refused", lambda: cmd_run(ns), True)
        (OUT_DIR / "exp-release-old.live.jsonl").write_text(
            json.dumps({"type": "post", "live": True, "condition_id": "0x9", "outcome": "accepted", "usd": "10"}) + "\n" +
            json.dumps({"type": "fill", "live": True, "condition_id": "0x9", "shares": "11", "cost": "9.9", "fee": "0.01"}) + "\n" +
            json.dumps({"type": "resolution", "condition_id": "0x9", "yes_won": False}) + "\n")
        check("earlier wrong-bucket fill -> live run refused and halt file written", lambda: cmd_run(ns), True)
        expect("halt file now exists", HALT_FILE.exists())
        HALT_FILE.unlink()
        (OUT_DIR / "exp-release-old.live.jsonl").unlink()
        check("live run without a key file refused (geoblock and key come before anything is sent)",
              lambda: cmd_run(ns), True)
        check("L2: run --live --record FILE refused (a live record outside out/ would escape the ledger)",
              lambda: cmd_run(argparse.Namespace(config=str(cpF), live=True, ticket="10", no_wait=True,
                                                 record=str(tmp / "elsewhere.jsonl"))), True)

        # ---------------------------------------------------------------- 10. live session, fake exchange
        out("-- 10. live session path with a fake exchange: posts only what decide() allows, once, no retry")

        fake_client = smoke.offline_client(key, None)
        bq = cfgl["tables"][0]["buckets"][5]
        register_offline_market(fake_client, (bq["yes_token"], bq["no_token"]), bq["condition_id"], Decimal("0.01"),
                                Decimal("0.01"), True)

        class FakeEnv:
            def __init__(self, fail=False, rec_path=None):
                self.posted, self.fail, self.rec_path = [], fail, rec_path
                self.t = cfgl["_T"] - 10
                self.m0 = 1000.0
                self.sleeps, self.intent_seen = [], None

            def sign(self, token, usd):
                return fake_client.create_market_order(asset_id=token, side="BUY", amount=usd, max_price=LIMIT,
                                                       order_type="FAK")

            def wall(self):
                return self.t

            def mono(self):
                return self.m0 + (self.t - (cfgl["_T"] - 10))

            def sleep(self, s):
                self.sleeps.append(s)
                self.t += s

            def post(self, sg):
                if self.rec_path is not None:          # what is on disk at the moment the request would leave
                    last = read_jsonl(self.rec_path)[-1]
                    self.intent_seen = last.get("type") == "post" and last.get("outcome") == "intent"
                self.posted.append(sg)
                if self.fail == "kill":
                    raise KeyboardInterrupt
                if self.fail:
                    raise TimeoutError("network")
                return {"ok": True, "order_id": "o1", "status": "matched", "making": "10", "taking": "12"}

        def mk_sess(fe, live=True, rec=None, cfg_=None):
            ss = Session(cfg_ or cfgl, fe, live, TICKET_DEFAULT, rec or recp, {}, wait=False)
            ss.offset = {"offset": 0.0, "unc": 0.1, "lo": -0.1, "hi": 0.1}
            ss.anchor = (fe.wall(), fe.mono())
            ss.geo_ok_at = fe.t
            return ss

        def mk_r(fe, recv, step=0.0):
            """A poll answer received at local `recv`; `step` = wall-clock step since the anchor."""
            return {"recv": recv, "sent": recv - 0.1, "recv_mono": fe.mono() + (recv - fe.t) - step}

        recp = Recorder(tmp / "fake.jsonl", cfgl["_T"])
        for fail in (False, True):
            fe = FakeEnv(fail)
            sess = mk_sess(fe)
            sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 0.3), prj, j1.encode())
            if not fail:
                expect("fake live detection at T+0.3 s -> exactly one post", len(fe.posted) == 1 and sess.posts[0]["outcome"] == "accepted",
                       sess.posts)
            else:
                expect("uncertain post (timeout) -> recorded 'unknown', not retried", len(fe.posted) == 1 and
                       sess.posts[0]["outcome"] == "unknown", sess.posts)
        fe = FakeEnv()
        sess = mk_sess(fe)
        sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 1.7), prj, j1.encode())
        expect("fake live detection at T+1.7 s -> no post", len(fe.posted) == 0, sess.decision["refusals"])
        fe = FakeEnv()
        sess = mk_sess(fe)
        STOP_FILE.write_text("x")
        sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 0.3), prj, j1.encode())
        expect("STOP file appearing before the post -> refused at the post", len(fe.posted) == 0 and
               sess.posts and sess.posts[0]["outcome"] == "refused", sess.posts)
        STOP_FILE.unlink()
        fe = FakeEnv()
        sess = mk_sess(fe, live=False)
        sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 0.3), prj, j1.encode())
        expect("paper detection -> nothing posted, decision says it would send", len(fe.posted) == 0 and sess.decision["send"],
               sess.decision["orders"][:1])
        # review L3: the intent row is on disk before the request leaves; a kill during the post leaves it
        rp3 = tmp / "out" / "exp-release-l3.live.jsonl"
        rp3.parent.mkdir(parents=True, exist_ok=True)
        rec3 = Recorder(rp3, cfgl["_T"])
        fe = FakeEnv(fail="kill", rec_path=rp3)
        sess = mk_sess(fe, rec=rec3)
        killed = False
        try:
            sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 0.3), prj, j1.encode())
        except KeyboardInterrupt:
            killed = True
        expect("L3: 'intent' row written (fsync) before env.post is called", fe.intent_seen is True, fe.intent_seen)
        rows3 = [r for r in read_jsonl(rp3) if r.get("type") == "post"]
        rows3_intent_only = rows3[:1]                       # as if the process died right after the request left
        L = build_ledger(rows3_intent_only)
        expect("L3: intent without a later post row -> order open (unresolved) in the ledger", killed and
               L["unresolved"] == [bq["condition_id"]], L)
        L = build_ledger(rows3_intent_only + [{"type": "resolution", "condition_id": bq["condition_id"], "yes_won": False}])
        expect("L3: intent only, bucket resolved No -> halt, loss = full ticket 10", L["halt"] is not None and L["loss"] == 10,
               (L["halt"], L["loss"]))
        expect("L3: Ctrl+C during the post -> final row 'unknown' after the intent", [r["outcome"] for r in rows3] ==
               ["intent", "unknown"], [r["outcome"] for r in rows3])
        # review L4: two sources detecting at the same moment -> one decision, one set of posts
        cfg2 = json.loads(json.dumps({k: v for k, v in cfgl.items()}))
        cfg2["sources"] = [dict(cfgl["sources"][0]), dict(cfgl["sources"][0], url="https://example.invalid/mirror")]
        fe = FakeEnv()
        sess = mk_sess(fe, cfg_=cfg2)
        gate = threading.Barrier(2)

        def det_from(src):
            gate.wait()
            sess.on_detection(src, mk_r(fe, cfgl["_T"] + 0.3), prj, j1.encode())
        ths = [threading.Thread(target=det_from, args=(src,)) for src in cfg2["sources"]]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        dup = [r for r in recp.rows if r.get("type") == "late_duplicate"]
        expect("L4: two sources detect simultaneously -> exactly one post, the second detection recorded as duplicate",
               len(fe.posted) == 1 and len(sess.posts) == 1 and len(dup) >= 1, (len(fe.posted), len(dup)))
        # review L5: clock step between the offset measurement and the receive; deadline at the post
        fe = FakeEnv()
        sess = mk_sess(fe)
        sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 0.3, step=0.2), prj, j1.encode())
        expect("L5: wall clock stepped 0.2 s since the offset -> nothing sent", len(fe.posted) == 0 and
               any("monotonic" in x for x in sess.decision["refusals"]), sess.decision["refusals"])
        fe = FakeEnv()
        sess = mk_sess(fe)
        sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 0.3, step=0.04), prj, j1.encode())
        expect("L5: 0.04 s of drift (NTP slew) -> allowed", len(fe.posted) == 1, sess.decision["refusals"])
        fe = FakeEnv()
        sess = mk_sess(fe)
        r_ = mk_r(fe, cfgl["_T"] + 0.3)
        fe.t = cfgl["_T"] + 2.5                              # signing/posting dragged on: now T+2.5 s at the post
        sess.on_detection(cfgl["sources"][0], r_, prj, j1.encode())
        expect("L5: detection at T+0.3 s but the post would leave at T+2.6 s (late bound) -> refused at the post",
               len(fe.posted) == 0 and sess.posts and "deadline" in sess.posts[0].get("why", ""), sess.posts)
        fe = FakeEnv()
        sess = mk_sess(fe)
        sess.anchor = None
        sess.on_detection(cfgl["sources"][0], mk_r(fe, cfgl["_T"] + 0.3), prj, j1.encode())
        expect("L5: no clock anchor -> nothing sent", len(fe.posted) == 0, sess.decision["refusals"])
        expect("L5: report flags offset intervals that do not overlap",
               offsets_disagree([{"when": "preflight", "offset": 0.0, "unc": 0.1},
                                 {"when": "after detection", "offset": 0.35, "unc": 0.1}]) is not None and
               offsets_disagree([{"when": "preflight", "offset": 0.0, "unc": 0.15},
                                 {"when": "after detection", "offset": 0.06, "unc": 0.15}]) is None)
        fake_client.close()

        # ---------------------------------------------------------------- 10b. the detector loop (fake source)
        out("-- 10b. detector loop with a fake source: back-off on 403/429 (M1), detection by release date (M2)")

        class FakePoller:
            def __init__(self, fe, answers):
                self.fe, self.answers, self.n = fe, list(answers), 0

            def fetch(self):
                self.n += 1
                code, body, hdr = self.answers.pop(0) if self.answers else (304, b"", {})
                t = self.fe.wall()
                self.fe.t += 0.01
                return {"sent": t, "recv": t + 0.01, "recv_mono": self.fe.mono(), "code": code, "body": body, "hdr": hdr}

            def close(self):
                pass

        class LoopEnv(FakeEnv):
            def __init__(self, answers):
                super().__init__()
                self.t = cfgl["_T"] - 5
                self.fp = FakePoller(self, answers)

            def poller(self, src, ua):
                return self.fp

        le = LoopEnv([(403, b"", {})] * 8)
        sess = mk_sess(le, live=False)
        sess.poll_loop(dict(cfgl["sources"][0], _baseline=None), 1)
        expect("M1: five HTTP 403 -> polling of the source stops (5 requests, not ~700)", le.fp.n == 5 and
               any(r.get("type") == "source_refused" for r in recp.rows), (le.fp.n, le.sleeps[:6]))
        bo = [r["wait_s"] for r in recp.rows if r.get("type") == "backoff" and r.get("code") == 403][-4:]
        expect("M1: back-off between the 403s is 2, 4, 8, 16 s (30 s of silence, then stop)", bo == [2.0, 4.0, 8.0, 16.0]
               and round(sum(le.sleeps), 1) >= 30.0, (bo, round(sum(le.sleeps), 2)))
        le = LoopEnv([(429, b"", {"retry-after": "3"})] + [(304, b"", {})] * 3)
        sess = mk_sess(le, live=False)
        sess2_src = dict(cfgl["sources"][0], _baseline=None)
        # run only a few polls: stop once the 4 scripted answers are used
        orig_fetch = le.fp.fetch

        def limited_fetch():
            if le.fp.n >= 4:
                sess.stop.set()
            return orig_fetch()
        le.fp.fetch = limited_fetch
        sess.poll_loop(sess2_src, 1)
        bo = [r for r in recp.rows if r.get("type") == "backoff" and r.get("code") == 429]
        expect("M1: HTTP 429 with Retry-After: 3 -> waits 3 s before the next request", bo and bo[-1]["wait_s"] == 3.0
               and round(sum(le.sleeps[:6]), 2) >= 3.0, (bo[-1] if bo else None, le.sleeps[:8]))

        def detect_with(doc, cfg_, label):
            le_ = LoopEnv([(304, b"", {}), (200, doc.encode(), {})])
            ss = mk_sess(le_, live=False, cfg_=cfg_)
            ss.poll_loop(dict(cfg_["sources"][0], _baseline=None), 1)
            return ss, le_

        cfg_e = {"id": "selftest-emp", "_T": cfgl["_T"], "T_utc": cfgl["T_utc"], "ref": {"month": "November", "year": 2026,
                 "release_date": "December 4, 2026"}, "require_cross_check": True,
                 "sources": [{"name": "x", "url": "https://example.invalid/emp", "parser": "bls_empsit"}],
                 "tables": [_fake_table("rate"), _fake_table("pay")], "table_sha256": "x", "frozen_utc": "x"}
        cfg_c = {"id": "selftest-cpi", "_T": cfgl["_T"], "T_utc": cfgl["T_utc"], "ref": {"month": "November", "year": 2026,
                 "release_date": "December 10, 2026"}, "require_cross_check": True,
                 "sources": [{"name": "x", "url": "https://example.invalid/cpi", "parser": "bls_cpi"}],
                 "tables": [_fake_table(f"cpi:{q}") for q in ("cpi_mom_sa", "cpi_yoy_nsa", "core_mom_sa", "core_yoy_nsa")],
                 "table_sha256": "x", "frozen_utc": "x"}
        cfg_j = dict(cfgl)
        # the reviewer's three wordings, plus one JOLTS headline nobody anticipated
        jw = synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670", jverb="were little changed").replace(
            "The number of job openings were", "Job openings were")
        ss, le_ = detect_with(jw, cfg_j, "jolts were")
        expect("M2/S3: 'Job openings were little changed at 7.7 million' -> detection, exact, bucket 7600-7700, paper only",
               ss.det is not None and ss.decision["send"] and ss.decision["orders"][0]["bucket"] == "7600-7700" and not le_.posted,
               (ss.det and ss.det.get("recv_local_dt"), ss.decision and ss.decision["refusals"]))
        jx = synthetic_bls("jolts", "October", 2026, "December 1, 2026", level="7670").replace(
            "The number of job openings was little changed at", "Job openings stood near")
        ss, le_ = detect_with(jx, cfg_j, "jolts stood")
        expect("M2: unrecognised JOLTS headline -> still a detection (release date), exact=False, nothing sent",
               ss.det is not None and not ss.decision["send"] and not le_.posted and
               any("not exact" in x for x in ss.decision["refusals"]), ss.decision and ss.decision["refusals"])
        eo = synthetic_bls("empsit", "November", 2026, "December 4, 2026", pay="64", rate="4.3", rverb="rose to").replace(
            "Total nonfarm payroll employment rose by 64,000 in November",
            "Total nonfarm payroll employment declined by 105,000 in October. Total nonfarm payroll employment rose by "
            "64,000 in November")
        ss, le_ = detect_with(eo, cfg_e, "emp oct first")
        pv = (ss.det or {}) and {k: v["value"] for k, v in parse_bls_empsit(eo, parse_ref(cfg_e))["values"].items()}
        expect("M2: Employment release mentioning October first -> detection, reference month November, payrolls 64 (not -105)",
               ss.det is not None and pv.get("payrolls_change_k") == "64" and not le_.posted, pv)
        cw = synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6", cmom="0.2", cyoy="2.7").replace(
            "The Consumer Price Index for All Urban Consumers (CPI-U) increased", "The CPI-U increased")
        ss, le_ = detect_with(cw, cfg_c, "cpi-u")
        expect("M2: 'The CPI-U increased 0.3 percent ...' -> detection (release date), exact=False, nothing sent",
               ss.det is not None and not ss.decision["send"] and not le_.posted and
               not parse_bls_cpi(cw, parse_ref(cfg_c))["exact"], ss.decision and ss.decision["refusals"])
        old_e = synthetic_bls("empsit", "October", 2026, "November 6, 2026", pay="119", rate="4.1")
        ss, le_ = detect_with(old_e, cfg_e, "emp previous")
        expect("M2: the previous Employment release (other embargo date) is still NOT a detection", ss.det is None, ss.det)
        sep = synthetic_bls("jolts", "September", 2026, "December 1, 2026", level="7523")
        ss, le_ = detect_with(sep, cfg_j, "new date, september headline")
        expect("M2: new embargo date with a September headline -> detection recorded but nothing sent (not this release)",
               ss.det is not None and not ss.decision["send"] and not ss.decision["orders"], ss.decision and ss.decision["refusals"])
        dec_ok_e = dict(dec_ok)
        ct = synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6", cmom="0.2", cyoy="2.7", table=False)
        d = decide(cfg_c, parse_bls_cpi(ct, parse_ref(cfg_c)), dec_ok_e, "live", TICKET_DEFAULT)
        expect("L7: CPI document without Table A, cross-check required -> nothing sent (was: four orders)",
               not d["send"] and any("cross-check" in x for x in d["refusals"]), d["refusals"])
        d = decide(cfg_c, parse_bls_cpi(synthetic_bls("cpi", "November", 2026, "December 10, 2026", mom="0.3", yoy="3.6",
                                                      cmom="0.2", cyoy="2.7"), parse_ref(cfg_c)), dec_ok_e, "live", TICKET_DEFAULT)
        expect("L7: CPI with Table A and a verified header, cross-check required -> four orders", d["send"] and len(d["orders"]) == 4,
               d["refusals"] or [o["bucket"] for o in d["orders"]])
        d = decide(cfg_e, parse_bls_empsit(synthetic_bls("empsit", "November", 2026, "December 4, 2026", pay="64", rate="4.3"),
                                           parse_ref(cfg_e)), dec_ok_e, "live", TICKET_DEFAULT)
        expect("L7: Employment with verified Summary-table headers, cross-check required -> two orders",
               d["send"] and len(d["orders"]) == 2, d["refusals"] or [o["bucket"] for o in d["orders"]])

        # ---------------------------------------------------------------- 11. offset and records
        out("-- 11. clock offset from integer-second answers; records hold no address or key")
        smp = [(100.00, 100.30, 99), (100.40, 100.70, 100), (100.80, 101.10, 100)]
        o = offset_from_samples(smp)
        expect("offset bounds intersect: lo = max(sent - s - 1) = 0.0, hi = min(recv - s) = 0.7, offset 0.35 +- 0.35",
               o["lo"] == 0.0 and o["hi"] == 0.7 and o["offset"] == 0.35 and o["unc"] == 0.35, o)
        recp("test", note="address 0x" + "ab" * 20 + " and key " + key)
        txt = (tmp / "fake.jsonl").read_text()
        expect("record scrubbed of addresses and the key", ("ab" * 20) not in txt and key[2:] not in txt.lower())
        tape_rows = [{"token": "1", "outcome": "Yes", "side": "BUY", "price": "0.97", "size": "5", "ts": 1000},
                     {"token": "2", "outcome": "No", "side": "SELL", "price": "0.20", "size": "5", "ts": 1004},
                     {"token": "1", "outcome": "Yes", "side": "BUY", "price": "0.90", "size": "5", "ts": 1006}]
        fs = first_stale(tape_rows, "1", 999)
        expect("first stale print: a No print at 0.20 = Yes 0.80 at block +5", fs and fs["ts"] == 1004, fs)
        expect("S1: no stale print on the tape -> 'ahead' is None (no race), not True", stale_ahead(0.3, None, 999) is None)
        expect("S1: stale print matched at block +5 s - 3.33 s after T: detection at +0.3 s is ahead, at +1.8 s is not",
               stale_ahead(0.3, fs, 999) is True and stale_ahead(1.8, fs, 999) is False)
        # review S2: would-be fill after an order-entry latency, against the once-a-second book snapshots
        Tq = 5000.0
        bk_t = []
        for k, (ask, size) in enumerate([("0.40", "100"), ("0.42", "50"), ("0.80", "10"), ("0.97", "100")]):
            tq = Tq - 0.2 + k                                 # snapshots at T-0.2, +0.8, +1.8, +2.8 s
            bk_t.append((tq, {"tok": {"t": tq + 0.05, "asks": [(D(ask), D(size))], "bids": []}}))
        lf = latency_fills(bk_t, {"token": "tok", "usd": "10", "min_size": "5", "fee_rate": "0.01", "seconds_delay": 0},
                           Tq + 0.3, Tq)
        expect("S2: detection at T+0.3 s -> fills after 0.5 / 1.0 / 1.5 s use the books nearest T+0.8, T+1.3, T+1.8",
               [x["best_ask"] for x in lf] == ["0.42", "0.42", "0.80"] and lf[2]["fill"]["filled"] and
               D(lf[2]["fill"]["shares"]) == D(10), [(x["latency_s"], x["book_dt"], x["best_ask"], x["fill"]["shares"]) for x in lf])
        leaked = key[2:] in out.log_path.read_text().lower()
        expect("private key absent from the selftest log", not leaked)
    finally:
        OUT_DIR, STOP_FILE, HALT_FILE, LOCK_FILE, BIDS_LOCK_FILE, FLOOR_FILE = saved
    out(f"selftest: {n} checks, {'ALL PASS' if ok else 'FAILURES'}")
    return 0 if ok else 1


# ============================================================================= main
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", required=True)
    r.add_argument("--live", action="store_true", help="post real orders (guarded); default is paper")
    r.add_argument("--ticket", default=str(TICKET_DEFAULT))
    r.add_argument("--no-wait", action="store_true", help="skip the wait until T - 60 s (start the preflight now)")
    r.add_argument("--record", default=None, help="record file, paper/rehearsal only (default "
                                                  "out/exp-release-<id>.<mode>.jsonl; live always uses out/)")
    rp = sub.add_parser("report")
    rp.add_argument("--config", required=True)
    rp.add_argument("--record", default=None)
    rp.add_argument("--live", action="store_true", help="read the live record")
    rp.add_argument("--fetch", action="store_true", help="fetch the full tape of the mapped markets and resolutions")
    f = sub.add_parser("freeze")
    f.add_argument("spec", nargs="?")
    f.add_argument("--all", action="store_true")
    f.add_argument("--force", action="store_true")
    sub.add_parser("history")
    sub.add_parser("selftest")
    mr = sub.add_parser("make-rehearsal")
    mr.add_argument("--base", required=True)
    mr.add_argument("--id", required=True)
    mr.add_argument("--url", required=True)
    mr.add_argument("--T", required=True)
    mr.add_argument("--out", required=True)
    mr.add_argument("--release-date", default=None)
    mr.add_argument("--month", default=None)
    mr.add_argument("--prev-upper", default=None)
    t = sub.add_parser("testserver")
    t.add_argument("--port", type=int, default=8765)
    t.add_argument("--switch-at", required=True)
    t.add_argument("--before", required=True)
    t.add_argument("--after", required=True)
    t.add_argument("--linger", type=float, default=200)
    return p


def main(argv=None) -> int:
    global out
    out = ReleaseOut()
    smoke.out = out
    a = build_parser().parse_args(argv)
    if a.command == "selftest":
        out.log_path = Path(os.devnull)
    out(f"=== exp_release.py {a.command} {'LIVE' if getattr(a, 'live', False) else ''} "
        f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC ({VERSION})")
    try:
        if a.command in ("run", "selftest"):
            smoke.sdk()
        if a.command == "freeze" and not (a.all or a.spec):
            raise Refusal("freeze needs a spec id or --all")
        return {"run": cmd_run, "report": cmd_report, "freeze": cmd_freeze, "history": cmd_history,
                "selftest": cmd_selftest, "testserver": cmd_testserver,
                "make-rehearsal": cmd_make_rehearsal}[a.command](a)
    except Refusal as e:
        out(f"REFUSED: {scrub(e)}")
        return 2
    except Exception as e:  # noqa: BLE001
        out(f"ERROR: {type(e).__name__}: {scrub(e)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
