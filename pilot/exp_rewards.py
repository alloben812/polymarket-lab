#!/usr/bin/env python3
"""Liquidity-rewards measurement with minimum two-sided post-only BUY quotes on Polymarket.

Official Python SDK only (polymarket-client==0.20.1, enforced through smoke.py). Dry-run by default: quotes are
planned and signed locally, nothing authenticated is sent. Real orders only with --live, on the owner's word.

What it measures (pilot/EXP-REWARDS.md): (1) is the listed daily reward paid to a small account that keeps a minimum
two-sided quote inside the reward band; (2) how the credited reward compares with the formula's estimate; (3) how
often such quotes are filled and what a fill costs.

Subcommands
  run       --config experiments/rewards/<name>.json [--live] [--max-minutes N]
            For each market of the config (at most 3, by condition id): checks it from public data (reward list and
            daily rate, minimum size and caps, end date >= 7 days away, not sports / esports / daily temperature,
            two-sided book with adjusted spread <= 2 x band). Then keeps one post-only GTD BUY bid on the Yes token and
            one on the No token, each at half the reward band from the adjusted midpoint (rounded away from it to the
            tick), minimum size; re-quotes when the midpoint moved more than `requote_ticks` ticks, when an order left
            the band or before its GTD life ends, never more often than once in 30 s per market. A side that was
            filled (even partly) is never quoted again in this session. Everything is cancelled at the end time, at a
            stop condition and on exit; a cancel counts only when the exchange confirms it.
  report    [files...] [--dry-run] [--live]   formula estimate per market and UTC day; with --live and the
            operator's key also what the venue credited for those days (authenticated reads only, no orders).
  selftest  offline: throwaway key, fake clock and fake exchange, every cap and refusal.

Hard caps (constants below; no flag or config key changes them):
  only post-only BUY limit orders, GTD, signed expiration <= now + 15 min (effective life ~13 min); never a SELL,
  never a taker order; per order price x size <= 30 pUSD; per market resting <= 55 pUSD; all markets resting
  <= 60 pUSD; filled notional per session <= 60 pUSD, enforced as filled + all resting + new order <= 60 (so it
  holds even if every resting order fills); WORST-CASE LOSS <= 30 pUSD: per market and side, exposure = cost of the
  shares bought on that side + the order resting there (unknown states count as resting and as filled) + the order
  about to be placed there; a market's worst case = the larger side; the session's = the sum over every market
  (retired ones included); checked for every order just before it is signed and for the whole config at the start
  (a market whose minimum quote does not fit is not quoted); loss stop 20 pUSD, also checked before every order
  (filled positions marked every cycle at the adjusted midpoint, or at the token's best bid / 0 when there is no
  midpoint; retired markets with a position keep being read): cancel everything and exit; <= 2,000 order placements per UTC day (all live sessions); session
  <= 50 hours; <= 3 markets; one live session at a time (own lock + the shared exp_bids.py live lock).
  Stops besides the caps: STOP file, geoblock check failing (before the first order and every 30 min), repeated
  API errors (post errors included), a clock jump or a paused loop, local clock > 30 s off the exchange clock (GET
  /time at start and every 30 min), a held position without a book read for 5 min, a pUSD balance below the
  worst-case resting notional. SIGTERM / SIGHUP shut down like Ctrl+C (everything cancelled).

Records: out/exp-rewards-<name>-<YYYYMMDD>.jsonl (live) or .dryrun.jsonl: every placement, order, cancel and fill
with times; once a minute per market the book around the quotes, the adjusted midpoint, the program's own score
estimate by the formula and the others' in-band score. Never a key, an API secret or a wallet address.

Docs used (saved copies in data/pm_docs/, read 2026-12-01): programs_liquidity-rewards.md (scoring, epoch, 1-USD
minimum, earnings endpoints), trading_place-orders.md (GTD expires one minute before the stated expiration;
expiration >= now + 3 min; post-only), trading_manage-orders.md, market-data_market-details.md (reward settings).
Score as implemented by the lab: studies/gaps/rewards_yield_map/s4_build.py and
studies/gaps/weather_rewards_quoting/protocol.md section 4.3.
"""
from __future__ import annotations

import argparse
import fcntl
import glob
import json
import os
import re
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # smoke.py, exp_bids.py sit next to this file
import smoke  # noqa: E402
import exp_bids  # noqa: E402
from smoke import Refusal  # noqa: E402
from exp_bids import ADDRESS_RE, D, _dec, day_of, order_closed, read_records, tilde, utc  # noqa: E402

VERSION = "1.5"                           # 1.1: worst-case cap, N1-N6; 1.2: third review R1-R4 (all live runs)
                                          # 1.3: fourth review F1-F4 (all stop signals ignored in the shutdown, exchange-closed record)
                                          # 1.4: fifth review G1-G4 (SIGINT through the same handler, MATCHED carried in full)
                                          # 1.5: sixth review H1-H3, format guard, wide-book market (addendum 2)

# ----------------------------------------------------------------------------- hard caps
MAX_ORDER_NOTIONAL = Decimal("30")        # price * size of one order, pUSD
MAX_MARKET_RESTING = Decimal("55")        # all resting orders of one market, pUSD
MAX_TOTAL_RESTING = Decimal("60")         # all resting orders of the session, pUSD (was 150)
MAX_SESSION_FILLED = Decimal("60")        # filled notional per session (filled + resting + new <= this) (was 100)
MAX_WORST_CASE_LOSS = Decimal("30")       # sum over markets of max(Yes exposure, No exposure), see worst_case()
LOSS_STOP = Decimal("20")                 # unrealised loss of filled positions at the mark -> stop (was 30)
MAX_WIDE_MARKETS = 1                      # markets of one config with wide_book true (addendum 2: market A only)
MAX_WIDE_MARKET_WORST = Decimal("12")     # wide-book market: worst case (larger side) of its quote, pUSD
ABSENT_READS = 3                          # post-error order judged absent (assumed filled) only after this many
ABSENT_GAP_S = 30                         # open-orders reads without it, each at least this far after the last one
STRAY_EVERY_S = 60                        # open orders of each market read at least this often (strays cancelled)
MAX_DAY_PLACEMENTS = 2000                 # order placements per UTC day, all live sessions
MAX_SESSION_S = 50 * 3600                 # session length
MAX_MARKETS = 3
MIN_DAYS_TO_END = 7                       # market end date at least this far away
MIN_REQUOTE_S = 30                        # at most one placement action per market per 30 s
GTD_SECURITY_S = 60                       # docs: GTD orders expire 60 s before the stated expiration
SDK_MIN_EXPIRATION_S = 180                # docs + SDK: expiration >= now + 3 min
SIGNED_LIFE_S = 840                       # signed expiration = now + 14 min (effective ~13 min by the docs)
MAX_SIGNED_LIFE_S = 900                   # final guard: an order dies by itself within 15 min even if the
                                          # 60-s rule does not hold
REFRESH_AGE_S = 660                       # re-quote an order this old (before its GTD end)
CYCLE_S = 10                              # main loop period
RECORD_EVERY_S = 60                       # book / score record per market
CLOCK_JUMP_S = 5                          # wall clock vs monotonic clock disagreement -> stop
MAX_LOOP_GAP_S = 90                       # loop paused longer than this (sleep, freeze) -> stop
MAX_CONSEC_API_ERRORS = 10                # consecutive failed exchange calls -> stop
MAX_API_ERRORS_10MIN = 30                 # failed exchange calls in 10 minutes -> stop
GEO_EVERY_S = 1800                        # geoblock re-check in a live session
BALANCE_EVERY_S = 300                     # balance check in a live session
REVALIDATE_EVERY_S = 1800                 # reward list / end date / category re-check per market
CANCEL_RETRY_S = 5
STALE_OWN_S = 60                          # own order closed this recently: still taken out of the book (7th review)
MAX_SERVER_OFFSET_S = 30                  # |local clock - exchange clock (GET /time)| above this: refuse / stop
SERVER_TIME_EVERY_S = 1800                # server clock re-check in a live session
MAX_MARK_AGE_S = 300                      # a held position without a fresh book this long -> stop (loss stop blind)
CANCEL_RETRIES = 6
BAND_INNER = (Decimal("0.10"), Decimal("0.90"))   # docs: single-sided scoring only for a midpoint in [0.10, 0.90]
SCORE_C = Decimal(3)                      # docs: scaling factor c = 3.0
CONFIG_KEYS = {"name", "note", "end_utc", "min_daily_rate", "requote_ticks", "markets"}
MARKET_KEYS = {"condition_id", "label", "wide_book"}
SPORTS_TAGS = {"sports", "nba", "nfl", "nhl", "mlb", "soccer", "football", "basketball", "baseball", "hockey",
               "tennis", "ufc", "mma", "boxing", "cricket", "golf", "f1", "formula-1", "rugby", "cycling", "ncaa",
               "cfb", "cbb", "epl", "la-liga", "serie-a", "bundesliga", "ligue-1", "champions-league", "wnba",
               "olympics", "darts", "snooker", "table-tennis", "volleyball", "handball", "motorsport", "nascar",
               "games"}
ESPORTS_TAGS = {"esports", "e-sports", "counter-strike", "cs2", "csgo", "league-of-legends", "lol", "dota",
                "dota-2", "dota2", "valorant", "overwatch", "rocket-league", "call-of-duty", "starcraft",
                "rainbow-six", "mobile-legends", "honor-of-kings", "pubg", "fortnite"}
TEMPERATURE_TAGS = {"temperature", "daily-temperature", "highest-temperature", "lowest-temperature"}
CATEGORY_WORDS = re.compile(r"\b(temperature|°[cf]|esports?|counter-strike|cs2|dota|valorant|league of legends|"
                            r"vs\.?|o/u|spread:|moneyline|nba|wnba|nfl|nhl|mlb|mls|ncaa|ufc|premier league|"
                            r"la liga|serie a|bundesliga|ligue 1|champions league|europa league|world cup|"
                            r"super bowl|stanley cup|world series|grand prix|wimbledon|us open|french open|"
                            r"australian open|ballon d'or|nba finals|playoffs?|march madness)\b", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"placeholder|replace", re.IGNORECASE)
CID_RE = re.compile(r"0x[0-9a-fA-F]{64}")

CLOB_TIME_URL = "https://clob.polymarket.com/time"
CLOB_BOOK_URL = "https://clob.polymarket.com/book"       # public; read only for its `version` (format guard)
GAMMA_MARKETS_URL = "https://gamma-api.polymarket.com/markets"   # createdAt (the SDK model drops it)
HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "out"                                   # selftest points these to a temp dir
STOP_FILE = Path("~/.polymarket-pilot/STOP").expanduser()
LOCK_FILE = Path("~/.polymarket-pilot/exp_rewards.live.lock").expanduser()
BIDS_LOCK_FILE = Path("~/.polymarket-pilot/exp_bids.live.lock").expanduser()   # held by every live runner

out: smoke.Out


def scrub(text) -> str:
    """Text bound for a record or the log: known secrets redacted and no 40-hex address left."""
    return ADDRESS_RE.sub("<address>", out._redact(str(text)))  # noqa: SLF001


def acquire_lock(path: Path, held_by: str):
    """Exclusive lock held for the life of the process (released on exit, crash or kill)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    f = open(path, "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        raise Refusal(f"{held_by} (lock {tilde(path)}); one live session at a time") from None
    return f


class ExpOut(smoke.Out):
    def __init__(self) -> None:
        super().__init__()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        self.log_path = smoke.OUT / f"exp-rewards-{stamp}.log"

    def __call__(self, text: str = "") -> None:
        """As smoke.Out, but a closed terminal (SIGHUP, EIO on print) never stops the shutdown: the log still gets it."""
        try:
            super().__call__(text)
        except OSError:
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            with open(self.log_path, "a", encoding="utf-8") as f:
                for line in self._redact(str(text)).splitlines() or [""]:
                    f.write(f"{ts} {line}\n")


def floor_tick(x: Decimal, tick: Decimal) -> Decimal:
    return (x / tick).to_integral_value(rounding=ROUND_FLOOR) * tick


def ceil_tick(x: Decimal, tick: Decimal) -> Decimal:
    return (x / tick).to_integral_value(rounding=ROUND_CEILING) * tick


def created_iso(s) -> str | None:
    """A Gamma createdAt as an ISO UTC string, or None when absent or not a time."""
    if not isinstance(s, str) or not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(s) -> float:
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?Z", s):
        raise Refusal("config: end_utc must look like 2026-12-03T12:00:00Z (UTC)")
    try:
        return datetime.strptime(s.replace("Z", "+0000") if s.count(":") == 2 else s.replace("Z", ":00+0000"),
                                 "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except ValueError as e:
        raise Refusal(f"config: end_utc is not a valid time: {s!r}") from e


# ----------------------------------------------------------------------------- config
@dataclass
class Config:
    name: str
    end_ts: float
    min_daily_rate: Decimal
    requote_ticks: int
    markets: list[dict]


def parse_config(obj: dict) -> Config:
    if not isinstance(obj, dict):
        raise Refusal("config: top level must be a JSON object")
    extra = set(obj) - CONFIG_KEYS
    if extra:
        raise Refusal(f"config: unknown keys {sorted(extra)} (caps cannot be set in a config)")
    name = obj.get("name")
    if not isinstance(name, str) or not name or not name.replace("-", "").replace("_", "").isalnum() or len(name) > 40:
        raise Refusal("config: name must be 1-40 letters, digits, '-' or '_'")
    end_ts = parse_utc(obj.get("end_utc"))
    rate = _dec(obj.get("min_daily_rate"), "min_daily_rate", 2)
    if rate < 1:
        raise Refusal("config: min_daily_rate must be at least 1 pUSD a day")
    rq = obj.get("requote_ticks")
    if isinstance(rq, bool) or not isinstance(rq, int) or not (1 <= rq <= 20):
        raise Refusal("config: requote_ticks must be an integer 1-20")
    mk = obj.get("markets")
    if not isinstance(mk, list) or not mk:
        raise Refusal("config: markets must be a non-empty list")
    if len(mk) > MAX_MARKETS:
        raise Refusal(f"config: {len(mk)} markets > cap {MAX_MARKETS}")
    markets = []
    for i, m in enumerate(mk):
        if not isinstance(m, dict):
            raise Refusal(f"config: market {i} must be an object")
        extra = set(m) - MARKET_KEYS
        if extra:
            raise Refusal(f"config: market {i}: unknown keys {sorted(extra)}")
        cid = m.get("condition_id")
        if isinstance(cid, str) and PLACEHOLDER_RE.search(cid):
            raise Refusal(f"config: market {i}: condition_id is a placeholder ({cid!r}); put a real condition id "
                          f"(0x + 64 hex) of a market you checked")
        if not isinstance(cid, str) or not CID_RE.fullmatch(cid):
            raise Refusal(f"config: market {i}: condition_id must be 0x followed by 64 hex characters")
        label = m.get("label", f"m{i}")
        if not isinstance(label, str) or len(label) > 40:
            raise Refusal(f"config: market {i}: label must be a short string")
        wide = m.get("wide_book", False)
        if not isinstance(wide, bool):
            raise Refusal(f"config: market {i}: wide_book must be true or false")
        markets.append({"condition_id": cid.lower(), "label": label, "wide_book": wide})
    if len({m["condition_id"] for m in markets}) != len(markets):
        raise Refusal("config: the same condition_id is listed twice")
    if sum(m["wide_book"] for m in markets) > MAX_WIDE_MARKETS:
        raise Refusal(f"config: {sum(m['wide_book'] for m in markets)} markets set wide_book; at most "
                      f"{MAX_WIDE_MARKETS} (hard cap)")
    return Config(name, end_ts, rate, rq, markets)


def load_config(path: str) -> Config:
    p = Path(path)
    if not p.exists():
        raise Refusal(f"config not found: {p.name}")
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Refusal(f"config {p.name} is not valid JSON: {e}") from e
    return parse_config(obj)


# ----------------------------------------------------------------------------- score (pure)
def _w(v: Decimal, s: Decimal) -> Decimal:
    """Docs eq. 1: S(v, s) = ((v - s) / v)^2 (in-game multiplier b = 1 outside games; sports are refused)."""
    return ((v - s) / v) ** 2


def q_min(q1: Decimal, q2: Decimal, mid: Decimal) -> Decimal:
    """Docs eq. 4: two-sided boost; single side counts / c only for a midpoint in [0.10, 0.90]."""
    if BAND_INNER[0] <= mid <= BAND_INNER[1]:
        return max(min(q1, q2), max(q1, q2) / SCORE_C)
    return min(q1, q2)


def comp_bound(q1: Decimal, q2: Decimal, mid: Decimal) -> tuple[Decimal, Decimal]:
    """Others' summed Q_min: (conservative bound C over any split between makers, one-maker value C')."""
    lo, hi = min(q1, q2), max(q1, q2)
    if BAND_INNER[0] <= mid <= BAND_INNER[1]:
        return lo + (hi - lo) / SCORE_C, max(lo, hi / SCORE_C)
    return lo, lo


def levels(side) -> dict:
    agg = defaultdict(Decimal)
    for p, s in side:
        agg[D(p)] += D(s)
    return agg


def _own_list(x) -> list:
    """own_live value: one price, a list of prices (seventh review: live and just-closed own orders), or None."""
    return [] if x is None else (list(x) if isinstance(x, (list, tuple)) else [x])


def analyze(yes_book: dict, no_book: dict, own_live: dict, quotes_live: dict, size: Decimal, msz: Decimal,
            v: Decimal, tick: Decimal, wide: bool = False) -> dict:
    """Everything one cycle needs from the two books.

    yes_book / no_book: {"bids": [(price, size)], "asks": [...]} as read. own_live: {"yes": price or [prices], "no":
    ...} of our orders resting on the exchange or closed less than STALE_OWN_S ago (live mode; subtracted from the Yes book: our No bid at q sits there as an ask at
    1 - q). quotes_live: our quotes counted as live for the score (live: resting; dry-run: virtual). Placement uses the
    book without our orders (lab rule); the score uses the adjusted midpoint including our quotes (lab rule).
    wide (the config's wide-book market only): the refusal of an adjusted spread wider than two bands is waived; every
    other check stays. Our Yes bid is also taken out of the No book's asks (at 1 - q), so that no decision reads it."""
    bids, asks = levels(yes_book.get("bids", ())), levels(yes_book.get("asks", ()))
    own_y, own_n = _own_list(own_live.get("yes")), _own_list(own_live.get("no"))
    for q in own_y:
        if q in bids:
            bids[q] = max(Decimal(0), bids[q] - size)
    for q in own_n:
        if (1 - q) in asks:
            asks[1 - q] = max(Decimal(0), asks[1 - q] - size)
    r = {"ok": False, "why": "", "raw_bid": None, "raw_ask": None, "adj_bid": None, "adj_ask": None, "mid": None,
         "yes_target": None, "no_target": None, "no_best_ask": None}
    rb = [p for p, s in bids.items() if s > 0]
    ra = [p for p, s in asks.items() if s > 0]
    ab = [p for p, s in bids.items() if s >= msz]
    aa = [p for p, s in asks.items() if s >= msz]
    r["raw_bid"], r["raw_ask"] = (max(rb) if rb else None), (min(ra) if ra else None)
    r["adj_bid"], r["adj_ask"] = (max(ab) if ab else None), (min(aa) if aa else None)
    nasks = levels(no_book.get("asks", ()))
    for q in own_y:
        if (1 - q) in nasks:
            nasks[1 - q] = max(Decimal(0), nasks[1 - q] - size)
    nb_asks = [p for p, s in nasks.items() if s > 0]
    r["no_best_ask"] = min(nb_asks) if nb_asks else None
    if r["raw_bid"] is None or r["raw_ask"] is None:
        r["why"] = "book not two-sided"
    elif r["adj_bid"] is None or r["adj_ask"] is None:
        r["why"] = f"no level of at least the minimum size {msz} on one side: adjusted midpoint undefined"
    elif r["adj_ask"] <= r["adj_bid"]:
        r["why"] = "adjusted book crossed"
    elif r["adj_ask"] - r["adj_bid"] > 2 * v and not wide:
        r["why"] = (f"adjusted spread {r['adj_ask'] - r['adj_bid']} > 2 x band {2 * v}: midpoint would be set by "
                    f"stray orders")
    else:
        mid = (r["adj_bid"] + r["adj_ask"]) / 2
        r["mid"] = mid
        yt = floor_tick(mid - v / 2, tick)
        ask_eq = ceil_tick(mid + v / 2, tick)
        nt = 1 - ask_eq
        if yt < tick or nt < tick:
            r["why"] = f"half-band price below one tick (Yes {yt}, No {nt})"
        elif mid - yt >= v or ask_eq - mid >= v:
            r["why"] = "half-band price rounded to the tick falls outside the band"
        elif yt >= r["raw_ask"]:
            r["why"] = f"Yes bid {yt} would cross the best Yes ask {r['raw_ask']}"
        elif nt >= 1 - r["raw_bid"] or (r["no_best_ask"] is not None and nt >= r["no_best_ask"]):
            r["why"] = f"No bid {nt} would cross the best No ask"
        else:
            r["ok"], r["yes_target"], r["no_target"] = True, yt, nt
    # score at this instant (our quotes as live now), lab rule: midpoint with our quotes included
    qy, qn = quotes_live.get("yes"), quotes_live.get("no")
    amb, ama = r["adj_bid"], r["adj_ask"]
    if qy is not None:
        amb = qy if amb is None else max(amb, qy)
    if qn is not None:
        ama = (1 - qn) if ama is None else min(ama, 1 - qn)
    sc = {"score_mid": None, "q1_ours": 0.0, "q2_ours": 0.0, "qmin_ours": 0.0, "q1_others": 0.0, "q2_others": 0.0,
          "c_others": 0.0, "c1_others": 0.0, "share": 0.0, "share_one_maker": 0.0}
    if amb is not None and ama is not None and ama > amb:
        ms = (amb + ama) / 2
        q1c = sum((s * _w(v, ms - p) for p, s in bids.items() if s >= msz and 0 <= ms - p < v), Decimal(0))
        q2c = sum((s * _w(v, p - ms) for p, s in asks.items() if s >= msz and 0 <= p - ms < v), Decimal(0))
        q1u = size * _w(v, ms - qy) if qy is not None and 0 <= ms - qy < v and qy < ama else Decimal(0)
        q2u = size * _w(v, (1 - qn) - ms) if qn is not None and 0 <= (1 - qn) - ms < v and (1 - qn) > amb \
            else Decimal(0)
        qu = q_min(q1u, q2u, ms)
        c, c1 = comp_bound(q1c, q2c, ms)
        sc.update(score_mid=ms, q1_ours=float(q1u), q2_ours=float(q2u), qmin_ours=float(qu), q1_others=float(q1c),
                  q2_others=float(q2c), c_others=float(c), c1_others=float(c1),
                  share=float(qu / (qu + c)) if qu > 0 else 0.0, share_one_maker=float(qu / (qu + c1)) if qu > 0 else 0.0)
    r.update(sc)
    return r


def book_near(book: dict, lo: Decimal, hi: Decimal, n: int = 6) -> dict:
    """Levels of a book between lo and hi (for the minute record)."""
    b = sorted(((D(p), D(s)) for p, s in book.get("bids", ()) if lo <= D(p) <= hi), reverse=True)[:n]
    a = sorted((D(p), D(s)) for p, s in book.get("asks", ()) if lo <= D(p) <= hi)[:n]
    return {"bids": [[str(p), str(s)] for p, s in b], "asks": [[str(p), str(s)] for p, s in a]}


# ----------------------------------------------------------------------------- market checks (public data)
def category_refusal(g: dict) -> str:
    """'' when the market is none of sports / esports / daily temperature, else the reason."""
    tags = {str(t).lower() for t in g.get("tags") or () if str(t).strip()}
    text = f"{g.get('question') or ''} {g.get('slug') or ''}"
    if not tags:
        return "market has no tags in public data: cannot be classified (sports / esports / temperature)"
    if g.get("sports_market_type") or g.get("game_start_time"):
        return "sports market (sports market type or game start time set)"
    if tags & ESPORTS_TAGS:
        return f"esports market (tags {sorted(tags & ESPORTS_TAGS)})"
    if tags & SPORTS_TAGS:
        return f"sports market (tags {sorted(tags & SPORTS_TAGS)})"
    if tags & TEMPERATURE_TAGS or re.search(r"temperature|°\s?[cf]\b", text, re.IGNORECASE):
        return "temperature market"
    m = CATEGORY_WORDS.search(text)
    if m:
        return f"looks like sports / esports / temperature ('{m.group(0)}' in the question or slug)"
    return ""


def signs_v2(token: str) -> bool:
    """The format the client signs for: the SDK's own rule (`is_v2_position_id`, see V2-SIGNING-CHECK.md)."""
    from polymarket._internal.protocol import is_v2_position_id
    return bool(is_v2_position_id(str(token)))


def format_refusal(env, side: str, token: str, retry: bool = False) -> str:
    """'' when the token's signing format agrees with its public book's format, else the refusal with both readings.
    The book is new format iff it reports version "v2"; old-format books leave version out. Any other value, a failed
    read or a reply that is not this token's book: unreadable, refused. retry (the periodic re-check, seventh review):
    an unreadable format is read once more after CANCEL_RETRY_S before the refusal; a mismatch is never retried."""
    sign = "new (v2)" if signs_v2(token) else "old (CTF)"
    for attempt in range(2 if retry else 1):
        if attempt:
            env.sleep(CANCEL_RETRY_S)
        try:
            ver = env.book_version(token)
        except Exception as e:  # noqa: BLE001
            unread = f"format guard: {side} token signs {sign}; book format unreadable ({scrub(type(e).__name__)})"
            continue
        if ver not in ("v2", None):
            unread = f"format guard: {side} token signs {sign}; book format unreadable (version {scrub(repr(ver))[:40]})"
            continue
        break
    else:
        return unread
    book = "new (v2)" if ver == "v2" else "old (no version)"
    if (ver == "v2") != signs_v2(token):
        return f"format guard: {side} token signs {sign} but its book reports {book}"
    return ""


def plan_market(env, cid: str, cfg: Config, now: float, books: bool = True) -> dict:
    """All public checks for one market; returns its plan or raises Refusal with the reason. books=False (the
    periodic re-check inside a session) skips the book checks, which every cycle makes anyway."""
    rw = env.reward_info(cid)
    if rw is None:
        raise Refusal("not on the reward list")
    if rw["rate"] < cfg.min_daily_rate:
        raise Refusal(f"daily reward rate {rw['rate']} < configured minimum {cfg.min_daily_rate}")
    if not rw.get("min_size") or rw["min_size"] <= 0 or not rw.get("max_spread") or rw["max_spread"] <= 0:
        raise Refusal("reward minimum size or band missing")
    g = env.gamma_info(cid)
    if g is None:
        raise Refusal("market not found in public market data")
    if g.get("closed") or not g.get("accepting"):
        raise Refusal("market closed or not accepting orders")
    if g.get("end_ts") is None:
        raise Refusal("market has no end date: cannot check the 7-day rule")
    if g["end_ts"] < now + MIN_DAYS_TO_END * 86400:
        raise Refusal(f"market ends {utc(g['end_ts'])}, within {MIN_DAYS_TO_END} days")
    why = category_refusal(g)
    if why:
        raise Refusal(why)
    yes_tok, no_tok = g["yes_token"], g["no_token"]
    if not yes_tok or not no_tok or yes_tok == no_tok:
        raise Refusal("market tokens unknown")
    for side, tok in (("yes", yes_tok), ("no", no_tok)):          # at the start check and every re-check
        why = format_refusal(env, side, tok, retry=not books)
        if why:
            raise Refusal(why)
    if not books:
        return {"cid": cid, "rate": rw["rate"]}
    yb, nb = env.book(yes_tok), env.book(no_tok)
    tick = D(yb["tick"])
    size = max(D(rw["min_size"]), D(yb.get("min_size") or 0))
    v = D(rw["max_spread"]) / 100
    wide = any(m["condition_id"] == cid and m.get("wide_book") for m in cfg.markets)
    a = analyze(yb, nb, {}, {}, size, D(rw["min_size"]), v, tick, wide=wide)
    if not a["ok"]:
        raise Refusal(a["why"])
    ny, nn = a["yes_target"] * size, a["no_target"] * size
    if wide and max(ny, nn) > MAX_WIDE_MARKET_WORST:
        raise Refusal(f"wide-book market: minimum quote Yes {ny} / No {nn} pUSD, worst case {max(ny, nn)} > "
                      f"{MAX_WIDE_MARKET_WORST} (wide-book cap)")
    if max(ny, nn) > MAX_ORDER_NOTIONAL:      # tested alone (asymmetric prices, pair < 55); check_caps repeats it
        raise Refusal(f"minimum size {size} at {a['yes_target']} / {a['no_target']} gives {max(ny, nn)} pUSD > "
                      f"per-order cap {MAX_ORDER_NOTIONAL}")
    if ny + nn > MAX_MARKET_RESTING:
        raise Refusal(f"two orders {ny} + {nn} pUSD > per-market cap {MAX_MARKET_RESTING}")
    return {"cid": cid, "rate": rw["rate"], "min_size": D(rw["min_size"]), "size": size, "v": v, "tick": tick,
            "yes_token": yes_tok, "no_token": no_tok, "question": g.get("question") or "", "end_ts": g["end_ts"],
            "planned": ny + nn, "analysis": a, "wide_book": wide}


# ----------------------------------------------------------------------------- exchange adapter
class RealEnv(exp_bids.RealEnv):
    """SDK SecureClient (offline client in dry-run, live client with --live). post / cancel / order_state /
    open_orders / balance come from exp_bids.RealEnv (cancel counts only ids the exchange confirms; a definite 4xx
    on post is a rejection, everything else an unknown outcome)."""

    def mono(self) -> float:
        return time.monotonic()

    def reward_info(self, cid: str) -> dict | None:
        today = datetime.now(timezone.utc).date()
        for r in self.c.list_market_rewards(condition_id=cid).iter_items():
            if str(r.condition_id).lower() != cid:
                continue
            rate = Decimal(0)
            for c in r.rewards_config:
                start = c.start_date.date()
                end = c.end_date.date() if c.end_date is not None else None
                if start <= today and (end is None or today <= end):
                    rate += D(c.rate_per_day)
            return {"rate": rate, "min_size": D(r.rewards_min_size or 0), "max_spread": D(r.rewards_max_spread or 0),
                    "tokens": [(str(t.asset_id), t.outcome) for t in r.tokens]}
        return None

    def gamma_info(self, cid: str) -> dict | None:
        for m in self.c.list_markets(condition_ids=[cid], include_tag=True, page_size=5).iter_items():
            if str(m.condition_id or "").lower() != cid:
                continue
            ed = m.state.end_date
            return {"question": m.question, "slug": m.slug, "closed": bool(m.state.closed),
                    "accepting": bool(m.state.accepting_orders), "end_ts": ed.timestamp() if ed else None,
                    "sports_market_type": m.sports.sports_market_type, "game_start_time": m.sports.game_start_time,
                    "tags": [t.slug or "" for t in m.tags] + ([m.category] if m.category else []),
                    "yes_token": str(m.outcomes.yes.token_id or ""), "no_token": str(m.outcomes.no.token_id or "")}
        return None

    def book(self, token: str) -> dict:
        b = self.c.get_order_book(asset_id=token)
        return {"bids": [(D(x.price), D(x.size)) for x in b.bids], "asks": [(D(x.price), D(x.size)) for x in b.asks],
                "tick": D(b.tick_size), "min_size": D(b.min_order_size or smoke.DEFAULT_MIN_SIZE)}

    def book_version(self, token: str):
        """The public book's `version` field ("v2" for the new format; None when absent, the old format). The SDK's
        book model drops the field, so the public GET /book is read here (no authentication)."""
        import httpx
        r = httpx.get(CLOB_BOOK_URL, params={"token_id": str(token)}, timeout=10,
                      headers={"User-Agent": "research-probe/1.0"})
        r.raise_for_status()
        j = r.json()
        if not isinstance(j, dict) or "bids" not in j or "asks" not in j:
            raise ValueError("reply is not an order book")
        if str(j.get("asset_id") or j.get("token_id") or "") != str(token):
            raise ValueError("book of another token")
        return j.get("version")

    def server_offset(self) -> float:
        """Local clock minus the exchange clock, seconds (public GET /time of the CLOB, 1 s resolution)."""
        import httpx
        t0 = time.time()
        r = httpx.get(CLOB_TIME_URL, timeout=10, headers={"User-Agent": "research-probe/1.0"})
        t1 = time.time()
        r.raise_for_status()
        j = r.json()
        server = float(j.get("time") if isinstance(j, dict) else j)
        return (t0 + t1) / 2 - server

    def created_at(self, cid: str) -> str | None:
        """createdAt of the Gamma market record (public GET /markets?condition_ids=..., docs gamma-openapi.yaml:
        an array of Market, createdAt date-time, nullable). Record only, never a check: None when absent."""
        import httpx
        r = httpx.get(GAMMA_MARKETS_URL, params={"condition_ids": cid}, timeout=10,
                      headers={"User-Agent": "research-probe/1.0"})
        r.raise_for_status()
        j = r.json()
        rows = j if isinstance(j, list) else (j.get("data") or []) if isinstance(j, dict) else []
        for row in rows:
            if isinstance(row, dict) and str(row.get("conditionId") or "").lower() == cid:
                return created_iso(row.get("createdAt"))
        return None

    def earnings(self, day: str) -> dict:
        """What the venue credited this account for one UTC day (authenticated reads). Addresses are dropped.

        per_market comes from list_user_earnings_for_day, which in SDK 0.20.1 has no `sponsored` flag and by the other
        window's notes (latency/rewards/earnings_api.md) returns NATIVE rewards only; total is read with
        sponsored=True (native + sponsored). The report labels the columns accordingly."""
        per_market = defaultdict(Decimal)
        for e in self.c.list_user_earnings_for_day(date=day).iter_items():
            per_market[str(e.condition_id).lower()] += D(e.earnings) * D(e.asset_rate or 1)
        total = Decimal(0)
        for t in self.c.get_total_earnings_for_user_for_day(date=day, sponsored=True):
            total += D(t.earnings) * D(t.asset_rate or 1)
        return {"per_market": dict(per_market), "total": total}


# ----------------------------------------------------------------------------- session engine
@dataclass
class Quote:
    key: str
    cid: str
    side: str                      # "yes" or "no": a BUY of that token
    token: str
    price: Decimal
    size: Decimal
    mid_at_place: Decimal
    placed_at: float
    expiration: int
    status: str = "planned"        # dry-run / posted / post-error / rejected
    order_id: str | None = None
    closed: bool = False           # exchange state terminal (or virtual close in dry-run)
    cancelled: bool = False        # exchange confirmed the cancel
    matched: Decimal = Decimal(0)  # shares filled (as read from the exchange)
    absent: bool = False           # post-error and not in open orders: counted as fully filled
    last_state: str = ""
    absent_reads: list = field(default_factory=list)   # times of open-orders reads that did not list it (N2)
    maybe_live: bool = False       # written off at the stop (counted filled) but possibly still resting (R2)
    gone_at: float | None = None   # first cycle that saw it no longer live (the public book may still show it)

    @property
    def notional(self) -> Decimal:
        return self.price * self.size

    @property
    def live(self) -> bool:
        return self.status in ("dry-run", "posted", "post-error") and not self.closed and not self.absent

    def filled_cost(self) -> Decimal:
        if self.absent:
            return self.notional
        return self.matched * self.price


@dataclass
class Mkt:
    cid: str
    label: str
    plan: dict
    quotes: list = field(default_factory=list)             # every quote ever placed in this market
    current: dict = field(default_factory=lambda: {"yes": None, "no": None})
    filled: dict = field(default_factory=lambda: {"yes": False, "no": False})
    last_action: float = -1e18
    last_record: float = -1e18
    last_revalidate: float = 0.0
    last_mid: Decimal | None = None
    mark: dict | None = None       # {"yes": price, "no": price} the loss stop values positions at (see set_mark)
    mark_how: str = ""
    mark_t: float | None = None
    retired: str = ""
    pulled: str = ""
    first_quote_t: float | None = None
    last_skip: str = ""
    last_oo: float = -1e18         # last open-orders read of this market (strays)
    carried: dict = field(default_factory=lambda: {"yes": Decimal(0), "no": Decimal(0)})   # earlier live runs (R1)

    def resting(self) -> Decimal:
        return sum((q.notional for q in self.quotes if q.live), Decimal(0))

    def side_exposure(self, side: str) -> Decimal:
        """What this side can lose: the cost of the shares bought on it plus the order resting on it. A live quote
        (resting, or with an unknown outcome such as a post error not yet found) counts at its full notional, which
        is also the worse reading 'filled in full'; a closed quote at the cost of what it filled; an absent post-error
        quote at its full notional (assumed filled)."""
        return self.carried[side] + sum((q.notional if q.live else q.filled_cost()
                                         for q in self.quotes if q.side == side), Decimal(0))

    def worst_case(self, side: str | None = None, notional: Decimal = Decimal(0)) -> Decimal:
        """max(Yes exposure, No exposure), with `notional` added to `side` (side None: to whichever side is worse).
        If Yes loses, at most the Yes exposure is lost and the No shares cannot lose, and the reverse."""
        y, n = self.side_exposure("yes"), self.side_exposure("no")
        if side == "yes":
            y += notional
        elif side == "no":
            n += notional
        else:
            return max(y, n) + notional
        return max(y, n)

    def token(self, side: str) -> str:
        return self.plan["yes_token"] if side == "yes" else self.plan["no_token"]

    def has_position(self) -> bool:
        return any(q.matched > 0 or q.absent for q in self.quotes)


def closed_terminal(r: dict) -> bool:
    """Sixth review H2: an `order` or `cancel` record is terminal for the cross-run count when closed is true and the
    normalised state is not MATCHED (MATCHED means filled in full; its reported matched size may be stale)."""
    return r.get("closed") is True and str(r.get("state") or "").strip().upper().split(".")[-1] != "MATCHED"


def carried_exposure(paths=None) -> dict:
    """Third review R1: exposure left by EARLIER live runs, which a new run must count (the program never sells, so
    shares bought in an earlier run are still exposed; the worst-case cap covers all live runs together).

    Reads every live record file exp-rewards-*.jsonl (all experiment names; dry-run files are skipped). Per
    (condition id, side): the cost of every `fill` record (assumed fills included), plus, for every `placed` key
    with no terminal record, its full notional (unknown fate = filled in full, the worse reading). Terminal: an
    `order` record with status rejected; an `order` or `cancel` record that closed_terminal() accepts (fourth
    review F3: the exchange reported a terminal status; fifth review G3, sixth review H2: not for state MATCHED,
    whose reported matched size may be stale); an assumed fill; a fill whose total reached the order's size. For a
    non-terminal key the full notional replaces (is not added to) its fill cost.
    Returns {(cid, side): Decimal}."""
    if paths is None:
        paths = sorted(p for p in glob.glob(str(OUT_DIR / "exp-rewards-*.jsonl")) if not p.endswith(".dryrun.jsonl"))
    placed, fills, terminal = {}, defaultdict(Decimal), set()
    for r in read_records(paths):
        if r.get("mode") == "dry-run":
            continue
        t, key = r.get("type"), r.get("key")
        if t == "placed" and key:
            placed[key] = (r.get("cid"), r.get("side"), D(r.get("notional") or 0), D(r.get("size") or 0))
        elif t == "fill":
            if r.get("cid") and r.get("side") in ("yes", "no"):
                fills[(key, r["cid"], r["side"])] += D(r.get("cost") or 0)
            if str(r.get("how") or "").startswith("assumed"):
                terminal.add(key)
            elif key in placed and D(r.get("total") or 0) >= placed[key][3] > 0:
                terminal.add(key)
        elif t == "order" and (r.get("status") == "rejected" or closed_terminal(r)):
            terminal.add(key)               # G3: MATCHED means filled in full; terminal only by fills reaching the size
        elif t == "cancel" and closed_terminal(r):
            terminal.add(key)               # H2: the same rule for cancel records
    res: dict = defaultdict(Decimal)
    by_key = defaultdict(Decimal)
    for (key, cid, side), c in fills.items():
        res[(cid, side)] += c
        by_key[key] += c
    for key, (cid, side, notional, _size) in placed.items():
        if key not in terminal and side in ("yes", "no"):
            res[(cid, side)] += max(Decimal(0), notional - by_key.get(key, Decimal(0)))
    return dict(res)


def carried_worst(carried: dict, skip=()) -> Decimal:
    """Sum over the markets in `carried` (except `skip`) of max(Yes carried, No carried)."""
    cids = {c for c, _ in carried} - set(skip)
    return sum((max(carried.get((c, "yes"), Decimal(0)), carried.get((c, "no"), Decimal(0))) for c in cids),
               Decimal(0))


def wide_history(name: str, paths=None) -> dict:
    """Seventh review (major): the wide-book rules hold across all live runs of one experiment name (one session of
    the protocol may span several runs). Reads the earlier live records of `name` and returns
    {"wide_cids": cids named as the wide-book market (session-start, accepted market check), "fills": cids with a
    fill record (assumed fills included), "retired": cids with a retire record, "last": {cid: {side: (mid, price)}}
    of the last placed order of each side (the rule (c) reference book)}."""
    if paths is None:
        paths = sorted(p for p in glob.glob(str(OUT_DIR / f"exp-rewards-{name}-*.jsonl"))
                       if not p.endswith(".dryrun.jsonl"))
    h = {"wide_cids": set(), "fills": set(), "retired": set(), "last": defaultdict(dict)}
    for r in read_records(paths):
        if r.get("mode") != "live" or r.get("exp") != name:
            continue
        t, c = r.get("type"), r.get("cid")
        if t == "session-start":
            h["wide_cids"] |= {m.get("cid") for m in r.get("markets") or () if m.get("wide_book") and m.get("cid")}
            if r.get("wide_book_cid"):
                h["wide_cids"].add(r["wide_book_cid"])
        elif t == "market-check" and r.get("verdict") == "accepted" and r.get("wide_book") and c:
            h["wide_cids"].add(c)
        elif t == "fill" and c:
            h["fills"].add(c)
        elif t == "retire" and c:
            h["retired"].add(c)
        elif t == "placed" and c and r.get("side") in ("yes", "no") and r.get("mid") is not None:
            h["last"][c][r["side"]] = (D(r["mid"]), D(r["price"]))
    h["last"] = dict(h["last"])
    return h


def wide_history_refusal(cid: str, h: dict, carried: dict) -> str:
    """'' when the wide-book market `cid` may be quoted in this run, else the reason (seventh review, major)."""
    cy, cn = carried.get((cid, "yes"), Decimal(0)), carried.get((cid, "no"), Decimal(0))
    if cid in h["fills"]:
        return "wide-book market: an earlier live run of this experiment had a fill here; no re-entry (addendum 2)"
    if cid in h["retired"]:
        return "wide-book market: an earlier live run of this experiment retired it; retired for the whole session"
    if cy or cn:
        return (f"wide-book market: earlier live runs carry exposure here (Yes {cy} / No {cn} pUSD); no re-entry on "
                f"a filled side (addendum 2)")
    return ""


class Session:
    def __init__(self, cfg: Config, env, live: bool, plans: list[dict], end_ts: float, carried: dict | None = None):
        self.cfg, self.env, self.live = cfg, env, live
        self.session = uuid.uuid4().hex[:12]
        self.markets = [Mkt(p["cid"], p["label"], p) for p in plans]
        self.start = env.now()
        self.end_ts = min(end_ts, self.start + MAX_SESSION_S)
        self.stopping = False
        self.stop_reason = ""
        self.geo_at = None
        self.balance_at = None
        self.last_wall = self.last_mono = None
        self.api_fail_consec = 0
        self.api_fail_times: list[float] = []
        self.day_counts: dict[str, int] = {}
        self.cycles = 0
        self.time_at = None
        self.stray_seen: set = set()
        # R1: exposure of earlier live runs. Markets of this run carry theirs on their sides; every other market
        # (not in the config, or refused at planning) is a constant term of the session worst case.
        self.carried = dict(carried or {})
        for m in self.markets:
            m.carried = {sd: self.carried.get((m.cid, sd), Decimal(0)) for sd in ("yes", "no")}
        self.carried_other = carried_worst(self.carried, skip=[m.cid for m in self.markets])
        for m in self.markets:
            m.last_revalidate = self.start
            mid0 = (m.plan.get("analysis") or {}).get("mid")
            if mid0 is not None:
                m.mark, m.mark_how, m.mark_t = {"yes": mid0, "no": 1 - mid0}, "midpoint at the start check", self.start

    # -- plumbing
    def path(self, ts: float) -> Path:
        suffix = ".jsonl" if self.live else ".dryrun.jsonl"
        return OUT_DIR / f"exp-rewards-{self.cfg.name}-{day_of(ts).replace('-', '')}{suffix}"

    def rec(self, kind: str, **kw) -> dict:
        t = self.env.now()
        line = {"type": kind, "exp": self.cfg.name, "session": self.session,
                "mode": "live" if self.live else "dry-run", "t": round(t, 3), "utc": utc(t), "day": day_of(t)}
        for k, v in kw.items():
            line[k] = str(v) if isinstance(v, Decimal) else v
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        with open(self.path(t), "a", encoding="utf-8") as f:
            f.write(scrub(json.dumps(line, sort_keys=True)) + "\n")
            if self.live and kind in ("placed", "order", "fill"):
                f.flush()
                os.fsync(f.fileno())
        return line

    def api_failed(self, e: BaseException, what: str = "API error") -> None:
        """Count one failed exchange call (both counters) and stop at either threshold. Every failure path uses it:
        api(), post errors, the periodic market re-check."""
        now = self.env.now()
        self.api_fail_consec += 1
        self.api_fail_times = [t for t in self.api_fail_times if t > now - 600] + [now]
        out(f"    {what}: {scrub(type(e).__name__ + ': ' + str(e))[:200]}")
        if self.api_fail_consec >= MAX_CONSEC_API_ERRORS:
            self.begin_stop(f"{self.api_fail_consec} exchange calls failed in a row")
        elif len(self.api_fail_times) >= MAX_API_ERRORS_10MIN:
            self.begin_stop(f"{len(self.api_fail_times)} exchange calls failed in 10 minutes")

    def api(self, fn, *args):
        """One exchange call; failures are counted (repeated failures stop the session) and re-raised."""
        try:
            r = fn(*args)
        except Refusal:
            raise
        except Exception as e:  # noqa: BLE001
            self.api_failed(e)
            raise
        self.api_fail_consec = 0
        return r

    def day_placements(self, day: str) -> int:
        """Placements on a UTC day: live = every live exp-rewards file (all sessions; one live session at a time,
        so files are read once per day and counted in memory after that); dry-run = this session only."""
        if day not in self.day_counts:
            n = 0
            if self.live:
                for p in glob.glob(str(OUT_DIR / "exp-rewards-*.jsonl")):
                    if p.endswith(".dryrun.jsonl"):
                        continue
                    n += sum(1 for r in read_records([p]) if r.get("type") == "placed" and r.get("day") == day)
            self.day_counts[day] = n
        return self.day_counts[day]

    def all_quotes(self):
        return [q for m in self.markets for q in m.quotes]

    def total_resting(self) -> Decimal:
        return sum((m.resting() for m in self.markets), Decimal(0))

    def session_filled(self) -> Decimal:
        return sum((q.filled_cost() for q in self.all_quotes()), Decimal(0))

    def set_mark(self, m: Mkt, a: dict, yb: dict, nb: dict) -> None:
        """Prices the loss stop values this market's positions at, from the books just read.

        Adjusted midpoint defined (two-sided book, size-adjusted spread <= 2 x band): Yes at the midpoint, No at
        1 - midpoint. Otherwise (one side of the book gone, as in a crash, or a spread too wide for a midpoint): each
        token at its own best bid (what selling would get), 0 when it has none. Never the last known midpoint.
        Our own live BUY on a token is taken out of that token's bids."""
        now = self.env.now()
        if a["mid"] is not None and not m.plan.get("wide_book"):     # wide book: its midpoint is no trading price
            m.mark, m.mark_how = {"yes": a["mid"], "no": 1 - a["mid"]}, "adjusted midpoint"
        else:
            mk = {}
            for side, book in (("yes", yb), ("no", nb)):
                bids = levels(book.get("bids", ()))
                q = m.current.get(side)
                if q is not None and q.live and q.order_id and q.price in bids:
                    bids[q.price] = max(Decimal(0), bids[q.price] - (q.size - q.matched))
                live_bids = [p for p, z in bids.items() if z > 0]
                mk[side] = max(live_bids) if live_bids else Decimal(0)
            why = a["why"] or ("wide book: its midpoint is no price" if m.plan.get("wide_book") else "no midpoint")
            m.mark, m.mark_how = mk, f"best bid of each token ({why})"
        m.mark_t = now

    def positions(self) -> dict:
        """Per market and side: shares, cost, mark (set_mark: adjusted midpoint, else the token's best bid or 0),
        value. A market never marked counts at 0."""
        res = {}
        for m in self.markets:
            for side in ("yes", "no"):
                qs = [q for q in m.quotes if q.side == side and (q.matched > 0 or q.absent)]
                if not qs:
                    continue
                sh = sum((q.size if q.absent else q.matched for q in qs), Decimal(0))
                cost = sum((q.filled_cost() for q in qs), Decimal(0))
                mark = Decimal(0) if m.mark is None else m.mark[side]
                res[(m.cid, side)] = {"label": m.label, "shares": sh, "cost": cost, "mark": mark, "value": sh * mark,
                                      "mark_how": m.mark_how or "never marked: 0"}
        return res

    def unrealised(self) -> Decimal:
        return sum((p["value"] - p["cost"] for p in self.positions().values()), Decimal(0))

    def worst_case(self, m: Mkt | None = None, side: str | None = None, notional: Decimal = Decimal(0)) -> Decimal:
        """Session worst case: sum over EVERY market of the session (retired ones included) of max(Yes exposure,
        No exposure); with `notional` added on `side` of market `m` (the order about to be placed)."""
        tot = self.carried_other + sum((x.worst_case() for x in self.markets if x is not m), Decimal(0))
        if m is not None:
            tot += m.worst_case(side, notional)
        return tot

    # -- caps
    def check_caps(self, m: Mkt, notional: Decimal, side: str | None = None) -> None:
        """Every cap that applies before one order is sent (the last step before signing). Raises Refusal.
        side None (unit tests): the new order is put on whichever side gives the larger worst case."""
        now = self.env.now()
        if self.stopping:
            raise Refusal(f"session is stopping ({self.stop_reason})")
        if STOP_FILE.exists():
            raise Refusal(f"STOP file present ({tilde(STOP_FILE)}): no new orders")
        if now >= self.end_ts:
            raise Refusal("session end time reached")
        # Redundant with end_ts = min(end_ts, start + MAX_SESSION_S) in __init__ (that line is the one that holds and
        # is tested); kept as a second guard. Do not remove __init__'s cap thinking this one covers it.
        if now - self.start > MAX_SESSION_S:
            raise Refusal(f"session longer than {MAX_SESSION_S // 3600} h")
        if notional > MAX_ORDER_NOTIONAL:
            raise Refusal(f"order notional {notional} > per-order cap {MAX_ORDER_NOTIONAL}")
        if m.resting() + notional > MAX_MARKET_RESTING:
            raise Refusal(f"market resting {m.resting()} + {notional} > per-market cap {MAX_MARKET_RESTING}")
        tr = self.total_resting()
        if tr + notional > MAX_TOTAL_RESTING:
            raise Refusal(f"all markets resting {tr} + {notional} > cap {MAX_TOTAL_RESTING}")
        f = self.session_filled()
        if f + tr + notional > MAX_SESSION_FILLED:
            raise Refusal(f"session filled {f} + resting {tr} + {notional} > filled cap {MAX_SESSION_FILLED} "
                          f"(would be exceeded if everything resting filled)")
        wc = self.worst_case(m, side, notional)
        if wc > MAX_WORST_CASE_LOSS:
            raise Refusal(f"worst-case cap: session worst case would be {wc} pUSD > {MAX_WORST_CASE_LOSS} "
                          f"(this market {m.worst_case(side, notional)} with the new {notional}, other markets "
                          f"{wc - m.worst_case(side, notional)}); the minimum quote does not fit into what is left")
        if m.plan.get("wide_book"):           # addendum 2: the wide-book market's own caps, before every order
            if m.filled["yes"] or m.filled["no"] or m.retired:
                raise Refusal("wide-book market: a side was filled or the market is retired; no further order in it")
            if m.worst_case(side, notional) > MAX_WIDE_MARKET_WORST:
                raise Refusal(f"wide-book cap: this market's worst case would be {m.worst_case(side, notional)} "
                              f"pUSD > {MAX_WIDE_MARKET_WORST}")
        loss = -self.unrealised()            # review N3: the loss stop is checked before any new order too
        if loss >= LOSS_STOP:
            raise Refusal(f"loss stop: filled positions at the mark are {loss:.2f} pUSD below cost (cap {LOSS_STOP})")
        n = self.day_placements(day_of(now))
        if n + 1 > MAX_DAY_PLACEMENTS:
            raise Refusal(f"{n} placements already today (UTC); cap {MAX_DAY_PLACEMENTS}")

    def guard_signed(self, signed, token: str, planned: Decimal, expiration: int, now: float) -> Decimal:
        """Final check on the signed order itself: BUY, spend <= min(cap, planned), post-only, GTD, token, life."""
        spend = smoke.guard_signed_buy(signed, min(MAX_ORDER_NOTIONAL, planned))
        if not signed.post_only:
            raise Refusal("internal: signed order is not post-only; not posted")
        if str(signed.token_id) != str(token):
            raise Refusal("internal: signed order token differs from the planned token; not posted")
        # order_type is checked too, but the expiration equality below is what actually rejects a GTC order (expiration
        # 0); both stay. Do not remove the equality check thinking this one covers it.
        if int(signed.expiration) <= 0 or str(signed.order_type) != "GTD":
            raise Refusal("internal: signed order is not GTD; not posted")
        if int(signed.expiration) != int(expiration):
            raise Refusal("internal: signed expiration differs from the planned one; not posted")
        if int(signed.expiration) > now + MAX_SIGNED_LIFE_S:
            raise Refusal(f"internal: signed expiration more than {MAX_SIGNED_LIFE_S} s ahead; not posted")
        return spend

    # -- orders
    def place(self, m: Mkt, side: str, price: Decimal, mid: Decimal) -> Quote | None:
        env = self.env
        size = m.plan["size"]
        notional = price * size
        now = env.now()
        q = Quote(uuid.uuid4().hex[:16], m.cid, side, m.token(side), price, size, mid, now, 0)
        try:
            self.check_caps(m, notional, side)
        except Refusal as e:
            key = f"{side}:{str(e).split(':')[0]}"
            if m.last_skip != key:            # once per side and kind of refusal, not every 30 s
                m.last_skip = key
                out(f"    {m.label} {side}: not placed: {e}")
                self.rec("skip", cid=m.cid, side=side, price=price, size=size, reason=scrub(e),
                         worst_case=self.worst_case(), worst_case_cap=MAX_WORST_CASE_LOSS)
            if "STOP" in str(e) or "today" in str(e) or "end time" in str(e) or str(e).startswith("loss stop"):
                self.begin_stop(str(e))
            elif "filled cap" in str(e) and self.session_filled() + notional > MAX_SESSION_FILLED:
                self.begin_stop(f"session filled cap reached: filled {self.session_filled()} pUSD")
            return None
        if self.live and self.geo_at is None:
            smoke.geoblock_or_refuse()                     # raises Refusal: the whole session stops
            self.geo_at = now
        expiration = int(now) + SIGNED_LIFE_S
        q.expiration = expiration
        try:
            signed = env.sign(q.token, price, size, expiration)
        except Exception as e:  # noqa: BLE001  (SDK input checks: tick, size)
            out(f"    {m.label} {side}: SDK refused to build the order: {scrub(e)}")
            self.rec("skip", cid=m.cid, side=side, price=price, size=size,
                     reason=scrub(f"SDK refused: {type(e).__name__}: {e}"))
            return None
        self.guard_signed(signed, q.token, notional, expiration, now)       # Refusal stops the session
        day = day_of(now)
        m.last_skip = ""
        if m.first_quote_t is None:
            m.first_quote_t = now
            cr = m.plan.get("created_at")
            age = round((now - datetime.fromisoformat(cr.replace("Z", "+00:00")).timestamp()) / 3600, 2) if cr else None
            m.plan["age_h_first_quote"] = age
            self.rec("first-quote", cid=m.cid, label=m.label, created_at=cr, age_h=age)
        self.rec("placed", key=q.key, cid=m.cid, label=m.label, side=side, token=q.token, price=price, size=size,
                 notional=notional, mid=mid, expiration=expiration,          # BEFORE posting: worst-case accounting
                 worst_case=self.worst_case(m, side, notional))
        self.day_counts[day] = self.day_placements(day) + 1
        m.quotes.append(q)
        m.current[side] = q
        if not self.live:
            q.status = "dry-run"
            out(f"    DRY {m.label}: BUY {size} {side.upper()} @ {price} = {notional} pUSD (adj. mid {mid}), "
                f"exp {utc(expiration)}; NOT posted")
            self.rec("order", key=q.key, cid=m.cid, side=side, status="dry-run")
            return q
        # third review R3: unknown outcome BEFORE the post, so that a stop signal (KeyboardInterrupt) arriving while
        # the POST is in flight leaves a quote that is counted in full, looked for in open orders and reported
        q.status = "post-error"
        try:
            r = env.post(signed)
        except Exception as e:  # noqa: BLE001  network error / 5xx / 429: the order may or may not rest
            q.status = "post-error"
            out(f"    POST ERROR {m.label} {side}: {scrub(type(e).__name__ + ': ' + str(e))[:200]}; counted as "
                f"resting until found in open orders, as fully filled if absent")
            self.rec("order", key=q.key, cid=m.cid, side=side, status="post-error",
                     reason=scrub(f"{type(e).__name__}: {e}"))
            self.api_failed(e, "post error counted")
            return q
        if r["ok"]:
            q.status, q.order_id = "posted", r["order_id"]
            out(f"    POSTED {m.label}: BUY {size} {side.upper()} @ {price} = {notional} pUSD id {q.order_id} "
                f"(adj. mid {mid}), GTD {utc(expiration)}")
            self.rec("order", key=q.key, cid=m.cid, side=side, status="posted", order_id=q.order_id,
                     exchange_status=str(r.get("status")))
        else:
            q.status, q.closed = "rejected", True
            reason = scrub(f"{r.get('code')}: {r.get('message')}")
            out(f"    REJECTED {m.label} {side}: {reason}")
            self.rec("order", key=q.key, cid=m.cid, side=side, status="rejected", reason=reason)
            m.current[side] = None
            self.api_fail_times = [t for t in self.api_fail_times if t > now - 600] + [now]   # repeated rejections
            if len(self.api_fail_times) >= MAX_API_ERRORS_10MIN:                               # stop like API errors
                self.begin_stop(f"{len(self.api_fail_times)} exchange calls failed or were rejected in 10 minutes")
        return q

    def note_fill(self, m: Mkt, q: Quote, matched: Decimal, how: str) -> None:
        if matched > q.matched:
            delta = matched - q.matched
            q.matched = matched
            out(f"    FILL {m.label} {q.side.upper()}: {delta} sh @ {q.price} (total {q.matched} of {q.size}); "
                f"this side is not quoted again in this session")
            self.rec("fill", key=q.key, cid=m.cid, side=q.side, price=q.price, shares=delta, total=q.matched,
                     cost=delta * q.price, order_id=q.order_id, how=how, mid=m.last_mid)
        if q.matched > 0 and not m.filled[q.side]:
            m.filled[q.side] = True

    def refresh_state(self, m: Mkt, q: Quote) -> None:
        st = self.api(self.env.order_state, q.order_id)
        q.last_state = str(st["status"])
        q.closed = order_closed(st["status"])
        self.note_fill(m, q, D(st["size_matched"]), "state")

    def close_quotes(self, m: Mkt, qs: list, when: str) -> list:
        """Cancel quotes not known closed, then read each one's state. Returns the ones still live or unknown."""
        todo = [q for q in qs if q.live]
        if not todo:
            return []
        if not self.live:
            for q in todo:
                q.closed = q.cancelled = True
                self.rec("cancel", key=q.key, cid=m.cid, side=q.side, when=when, confirmed=True, state="dry-run")
                if m.current.get(q.side) is q:
                    m.current[q.side] = None
            return []
        ids = [q.order_id for q in todo if q.order_id]
        done = set()
        if ids:
            try:
                done = set(self.api(self.env.cancel, ids))
            except Exception:  # noqa: BLE001
                done = set()
        left = []
        for q in todo:
            if q.order_id is None:          # post-error: not cancellable by id; found or written off in reconcile
                left.append(q)
                continue
            if q.order_id in done:
                q.cancelled = True
            try:
                self.refresh_state(m, q)
                state = f"state {q.last_state}, matched {q.matched}"
            except Exception as e:  # noqa: BLE001
                state = scrub(f"state read failed ({type(e).__name__})")
            self.rec("cancel", key=q.key, cid=m.cid, side=q.side, when=when, confirmed=q.order_id in done,
                     state=q.last_state, matched=q.matched, closed=q.closed)
            out(f"    {when}: cancel {m.label} {q.side.upper()} @ {q.price}: "
                f"{'confirmed' if q.order_id in done else 'NOT confirmed'}; {state}; "
                f"{'closed' if q.closed else 'STILL LIVE or unknown: counted as resting'}")
            if q.closed and m.current.get(q.side) is q:
                m.current[q.side] = None
            if not q.closed:
                left.append(q)
        return left

    def reconcile(self, m: Mkt, final: bool = False) -> None:
        """Post-error quotes (may rest without an id) and, at the end, every open order on this market's tokens.

        Found post-error order (same token, price, size) -> its id is taken. Not found on ABSENT_READS reads, each at
        least ABSENT_GAP_S after the previous one (review N2: the exchange may list a stored order late) -> counted
        as fully filled and that side is never quoted again; until then it counts as resting (and so as filled in
        the worst case). In the final reconcile nothing is written off: shutdown reads again in every retry and writes off after the last one (third review R2). Any other open order
        on the market's tokens is cancelled whenever it is seen (one runner per account); open orders are read at
        least every STRAY_EVERY_S, every cycle while an outcome is unknown, and in every shutdown attempt."""
        unknown = [q for q in m.quotes if q.status == "post-error" and not q.absent and not q.order_id]
        now = self.env.now()
        if not self.live or (not unknown and not final and now - m.last_oo < STRAY_EVERY_S):
            return
        try:
            found = self.api(self.env.open_orders, m.cid)
        except Exception:  # noqa: BLE001
            out(f"    {m.label}: open orders unreadable; {len(unknown)} order(s) with unknown outcome stay counted")
            return
        m.last_oo = now
        known = {q.order_id for q in m.quotes if q.order_id}
        toks = {m.plan["yes_token"], m.plan["no_token"]}
        stray = []
        for o in found:
            if o["token"] not in toks or o["id"] in known:
                continue
            q = next((x for x in unknown if not x.order_id and x.token == o["token"] and x.price == D(o["price"])
                      and x.size == D(o["size"])), None)
            if q is None:
                stray.append(o)
                continue
            q.order_id, q.status = o["id"], "posted"
            known.add(o["id"])
            out(f"    {m.label} {q.side.upper()}: post-error order found resting, id taken")
            self.rec("adopted", key=q.key, cid=m.cid, side=q.side, order_id=q.order_id)
        for q in unknown:
            if not q.order_id:
                if not q.absent_reads or now - q.absent_reads[-1] >= ABSENT_GAP_S:
                    q.absent_reads.append(now)
                if len(q.absent_reads) < ABSENT_READS or final:
                    continue                # not listed (yet): stays counted as resting, read again (R2: at the
                                            # stop never written off here; shutdown does it after every retry)
                self.write_off(m, q, "assumed (post error, not in open orders)")
        if stray:
            ids = [o["id"] for o in stray]
            try:
                done = set(self.api(self.env.cancel, ids))
            except Exception:  # noqa: BLE001
                done = set()
            for o in stray:
                conf = o["id"] in done
                if (o["id"], conf) in self.stray_seen:      # review N6: one record per order and outcome
                    continue
                self.stray_seen.add((o["id"], conf))
                out(f"    {m.label}: other open order on this market's tokens (BUY {o['size']} @ {o['price']}): "
                    f"cancel {'confirmed' if conf else 'NOT confirmed: cancel it on polymarket.com'}")
                self.rec("stray", cid=m.cid, order_id=o["id"], confirmed=conf)

    # -- cycle
    def write_off(self, m: Mkt, q: Quote, how: str, maybe_live: bool = False) -> None:
        """A post-error order not found in open orders: counted as fully filled, its side never quoted again."""
        q.absent, q.maybe_live = True, maybe_live
        m.filled[q.side] = True
        if m.current.get(q.side) is q:
            m.current[q.side] = None
        out(f"    {m.label} {q.side.upper()}: post-error order not in open orders: counted as fully filled"
            + ("; it may still rest on the exchange" if maybe_live else ", side not quoted again"))
        self.rec("fill", key=q.key, cid=m.cid, side=q.side, price=q.price, shares=q.size, total=q.size,
                 cost=q.notional, order_id=None, how=how, mid=m.last_mid, maybe_live=maybe_live)

    def cycle_market(self, m: Mkt) -> None:
        env, p = self.env, m.plan
        now = env.now()
        if m.retired:
            self.reconcile(m)                          # review N1: a post-error order here is found and cancelled
            self.close_quotes(m, m.quotes, "retired")
            if m.has_position():                       # the loss stop keeps watching what is held
                self.mark_from_books(m)
            return
        # 1. state of resting quotes (fills), post-error reconciliation
        for q in [x for x in m.quotes if x.live and x.order_id and self.live]:
            try:
                self.refresh_state(m, q)
            except Exception:  # noqa: BLE001
                continue
            if q.closed:                    # F3: closed by the exchange (GTD expiry, full fill, exchange cancel); only
                                            # a terminal status sets closed (order_closed), so this cannot hide a live order
                self.rec("order", key=q.key, cid=m.cid, side=q.side, status="closed-by-exchange", closed=True,
                         state=q.last_state, matched=q.matched)
            if q.closed and m.current.get(q.side) is q:
                m.current[q.side] = None
            if q.matched > 0 and not q.closed:
                self.close_quotes(m, [q], "after fill")
        self.reconcile(m)
        if self.stopping or self.wide_fill_retire(m):
            return
        # 2. periodic re-check of the market's public facts
        if now - m.last_revalidate >= REVALIDATE_EVERY_S:
            m.last_revalidate = now
            try:
                fresh = plan_market(env, m.cid, self.cfg, now, books=False)
                if fresh["rate"] != p["rate"]:
                    out(f"  {m.label}: daily rate now {fresh['rate']} (was {p['rate']})")
                    p["rate"] = fresh["rate"]
            except Refusal as e:
                m.retired = scrub(e)
                out(f"  {m.label}: no longer qualifies ({m.retired}); its quotes are cancelled, no new ones")
                self.rec("retire", cid=m.cid, reason=m.retired)
                self.close_quotes(m, m.quotes, "retired")
                if m.has_position():
                    self.mark_from_books(m)
                return
            except Exception as e:  # noqa: BLE001
                self.api_failed(e, f"{m.label}: re-check failed")
                out(f"  {m.label}: re-check failed ({scrub(type(e).__name__)}); tried again next cycle")
                m.last_revalidate = now - REVALIDATE_EVERY_S + 60
        # 3. books and analysis
        try:
            yb = self.api(env.book, p["yes_token"])
            nb = self.api(env.book, p["no_token"])
        except Exception:  # noqa: BLE001
            return
        own = self.own_prices(m, now)
        ql = {s: q.price for s in ("yes", "no") if (q := m.current.get(s)) is not None and q.live}
        a = analyze(yb, nb, own, ql, p["size"], p["min_size"], p["v"], D(yb.get("tick") or p["tick"]),
                    wide=bool(p.get("wide_book")))
        if a["mid"] is not None:
            m.last_mid = a["mid"]
        elif a["raw_bid"] is not None and a["raw_ask"] is not None:
            m.last_mid = (a["raw_bid"] + a["raw_ask"]) / 2
        self.set_mark(m, a, yb, nb)                    # loss-stop marks: never the stale last_mid
        # 4. minute record: book around the quotes, adjusted midpoint, our score estimate, others' score
        if now - m.last_record >= RECORD_EVERY_S:
            m.last_record = now
            v = p["v"]
            centre = a["score_mid"] if a["score_mid"] is not None else (m.last_mid or Decimal("0.5"))
            est = p["rate"] / 1440 * Decimal(str(a["share"]))
            adj_spread = (a["adj_ask"] - a["adj_bid"]) if a["adj_bid"] is not None and a["adj_ask"] is not None \
                else None
            in_band = "both" if a["q1_ours"] > 0 and a["q2_ours"] > 0 else \
                ("one" if a["q1_ours"] > 0 or a["q2_ours"] > 0 else "none")
            self.rec("book", cid=m.cid, label=m.label, rate=p["rate"], band=v, min_size=p["min_size"],
                     size=p["size"], raw_bid=a["raw_bid"], raw_ask=a["raw_ask"], adj_bid=a["adj_bid"],
                     adj_ask=a["adj_ask"], adj_spread=adj_spread, adj_mid=a["mid"], score_mid=a["score_mid"],
                     no_best_ask=a["no_best_ask"], own_score=a["qmin_ours"], others_score=a["c_others"],
                     in_band=in_band, worst_case=self.worst_case(),
                     quotable=a["ok"], why=a["why"], yes_quote=ql.get("yes"), no_quote=ql.get("no"),
                     filled_yes=m.filled["yes"], filled_no=m.filled["no"],
                     q1_ours=a["q1_ours"], q2_ours=a["q2_ours"], qmin_ours=a["qmin_ours"],
                     q1_others=a["q1_others"], q2_others=a["q2_others"], c_others=a["c_others"],
                     c1_others=a["c1_others"], share=a["share"], share_one_maker=a["share_one_maker"],
                     est_minute=est.quantize(Decimal("0.000001")),
                     book=book_near(yb, centre - 2 * v, centre + 2 * v))
        # 5. quoting
        if not a["ok"]:
            if any(q is not None and q.live for q in m.current.values()):
                out(f"  {m.label}: not quotable now ({a['why']}); quotes pulled")
                self.close_quotes(m, [q for q in m.current.values() if q is not None], "pull")
            if m.pulled != a["why"]:
                m.pulled = a["why"]
                self.rec("pull", cid=m.cid, reason=a["why"])
            return
        m.pulled = ""
        tick = D(yb.get("tick") or p["tick"])
        if p.get("wide_book") and self.wide_moved(m, a):
            return
        need = {}
        for side in ("yes", "no"):
            if m.filled[side]:
                continue
            q = m.current.get(side)
            target = a["yes_target"] if side == "yes" else a["no_target"]
            if q is None or not q.live:
                need[side] = "no quote"
                continue
            dist = (a["mid"] - q.price) if side == "yes" else ((1 - q.price) - a["mid"])
            if abs(a["mid"] - q.mid_at_place) > self.cfg.requote_ticks * tick:
                need[side] = f"midpoint moved {q.mid_at_place} -> {a['mid']}"
            elif not (0 <= dist < p["v"]):
                need[side] = f"left the band (distance {dist})"
            elif now - q.placed_at >= REFRESH_AGE_S:
                need[side] = "GTD life ending"
            elif q.price != target and q.status == "post-error":
                need[side] = "post-error order at an old price"
        if not need or now - m.last_action < MIN_REQUOTE_S:
            return
        m.last_action = now
        for side, why in need.items():
            q = m.current.get(side)
            if q is not None and q.live:
                left = self.close_quotes(m, [q], f"re-quote ({why})")
                if left or m.filled[side]:
                    if self.wide_fill_retire(m):
                        return
                    continue                # not confirmed closed (never two orders on one side) or just filled
            if self.stopping or self.wide_fill_retire(m):
                return
            target = a["yes_target"] if side == "yes" else a["no_target"]
            self.place(m, side, target, a["mid"])

    def own_prices(self, m: Mkt, now: float) -> dict:
        """Seventh review: our orders to take out of the public book. Every own order with an id that is live, or
        in the wide-book market, that stopped being live less than STALE_OWN_S ago (a just-cancelled order the public
        book may still show is the best level there and would move the midpoint; elsewhere it is not the touch, and
        taking it out of a book that no longer shows it would understate the others). Live mode only."""
        own: dict = {"yes": [], "no": []}
        if not self.live:
            return own
        for q in m.quotes:
            if not q.order_id or q.status not in ("posted", "post-error"):
                continue
            if q.live:
                q.gone_at = None
            elif q.gone_at is None:
                q.gone_at = now
            if q.live or (m.plan.get("wide_book") and now - q.gone_at < STALE_OWN_S):
                own[q.side].append(q.price)
        return own

    def wide_retire(self, m: Mkt, why: str) -> None:
        m.retired = scrub(why)
        out(f"  {m.label}: wide-book market retired ({m.retired}); its quotes are cancelled, no new ones")
        self.rec("retire", cid=m.cid, reason=m.retired, wide_book=True)
        self.close_quotes(m, m.quotes, "retired (wide book)")
        if m.has_position():
            self.mark_from_books(m)

    def wide_fill_retire(self, m: Mkt) -> bool:
        """Addendum 2 (b): in the wide-book market a fill on one side, even partial, cancels the other side (the
        retired branch repeats the cancel until it is confirmed) and retires the market for the rest of the session."""
        if not m.plan.get("wide_book") or m.retired or not (m.filled["yes"] or m.filled["no"]):
            return False
        sd = "Yes" if m.filled["yes"] else "No"
        self.wide_retire(m, f"{sd} filled in the wide-book market: other side cancelled, no further order")
        return True

    def wide_moved(self, m: Mkt, a: dict) -> bool:
        """Addendum 2 (c): a re-quote in the wide-book market moves a price by at most one band; a larger move of
        the others' midpoint (or of a target price) since the last quote of a side retires the market."""
        v = m.plan["v"]
        for side in ("yes", "no"):
            last = next((q for q in reversed(m.quotes) if q.side == side and q.status != "rejected"), None)
            if last is not None:
                ref_mid, ref_price = last.mid_at_place, last.price
            elif side in (m.plan.get("wide_ref") or {}):          # seventh review: last order of an earlier run
                ref_mid, ref_price = m.plan["wide_ref"][side]
            else:
                continue
            target = a["yes_target"] if side == "yes" else a["no_target"]
            if abs(a["mid"] - ref_mid) > v or abs(target - ref_price) > v:
                self.wide_retire(m, f"others' midpoint moved {ref_mid} -> {a['mid']} ({side} price "
                                    f"{ref_price} -> {target}), more than one band {v}: the book it was chosen "
                                    f"for is gone")
                return True
        return False

    def mark_from_books(self, m: Mkt) -> None:
        """Books of a market that is no longer quoted but holds a position: refresh its loss-stop marks."""
        p = m.plan
        try:
            yb = self.api(self.env.book, p["yes_token"])
            nb = self.api(self.env.book, p["no_token"])
        except Exception:  # noqa: BLE001
            return
        now = self.env.now()
        own = self.own_prices(m, now)
        a = analyze(yb, nb, own, {}, p["size"], p["min_size"], p["v"], D(yb.get("tick") or p["tick"]))
        if a["mid"] is not None:
            m.last_mid = a["mid"]
        self.set_mark(m, a, yb, nb)
        if now - m.last_record >= RECORD_EVERY_S:       # seventh review: sale values after a fill (addendum 2 report)
            m.last_record = now
            nbids = levels(nb.get("bids", ()))
            for q in own["no"]:
                if q in nbids:
                    nbids[q] = max(Decimal(0), nbids[q] - p["size"])
            nbb = [x for x, sz in nbids.items() if sz > 0]
            self.rec("mark", cid=m.cid, label=m.label, yes_best_bid=a["raw_bid"], no_best_bid=max(nbb) if nbb else None,
                     mark_yes=(m.mark or {}).get("yes"), mark_no=(m.mark or {}).get("no"), mark_how=m.mark_how,
                     filled_yes=sum((q.matched for q in m.quotes if q.side == "yes"), Decimal(0)),
                     filled_no=sum((q.matched for q in m.quotes if q.side == "no"), Decimal(0)),
                     wide_book=bool(p.get("wide_book")))

    def check_marks(self) -> None:
        """Loss stop (every cycle) and its blind spot: a held position whose books could not be read for too long."""
        loss = -self.unrealised()
        if loss >= LOSS_STOP:
            self.begin_stop(f"loss stop: filled positions at the mark are {loss:.2f} pUSD below cost (cap {LOSS_STOP})")
            return
        now = self.env.now()
        for m in self.markets:
            if m.has_position() and (m.mark_t is None or now - m.mark_t > MAX_MARK_AGE_S):
                self.begin_stop(f"{m.label}: position held but no book read for more than {MAX_MARK_AGE_S} s "
                                f"(the loss stop cannot value it)")
                return

    def check_server_clock(self, force: bool = False) -> None:
        """|local - exchange clock| <= MAX_SERVER_OFFSET_S (the GTD life is signed by the local clock). Live only.
        At start (force): unreadable or too far -> Refusal. In the session: too far -> stop; unreadable -> counted
        as an API error and retried next cycle."""
        now = self.env.now()
        if not self.live or (not force and self.time_at is not None and now - self.time_at < SERVER_TIME_EVERY_S):
            return
        try:
            off = float(self.env.server_offset())
        except Exception as e:  # noqa: BLE001
            if force:
                raise Refusal(f"exchange clock unreadable ({scrub(type(e).__name__)}): the 15-minute order life "
                              f"cannot be checked") from None
            self.api_failed(e, "server clock check failed")
            return
        self.time_at = now
        self.rec("clock", offset_s=round(off, 3))
        if abs(off) > MAX_SERVER_OFFSET_S:
            why = (f"local clock is {off:+.0f} s off the exchange clock (limit {MAX_SERVER_OFFSET_S} s): orders "
                   f"could live longer than 15 minutes; fix the system clock")
            if force:
                raise Refusal(why)
            self.begin_stop(why)

    def check_clock(self) -> None:
        now, mono = self.env.now(), self.env.mono()
        if self.last_wall is not None:
            dw, dm = now - self.last_wall, mono - self.last_mono
            if abs(dw - dm) > CLOCK_JUMP_S:
                self.begin_stop(f"clock jumped by {dw - dm:+.1f} s")
            elif dm > MAX_LOOP_GAP_S:
                self.begin_stop(f"loop paused {dm:.0f} s (sleep or freeze)")
        self.last_wall, self.last_mono = now, mono

    def required_balance(self) -> Decimal:
        planned = Decimal(0)
        for m in self.markets:
            if m.retired:
                continue
            a = m.plan["analysis"]
            for side, price in (("yes", a["yes_target"]), ("no", a["no_target"])):
                if not m.filled[side] and price is not None:
                    planned += price * m.plan["size"]
        return max(self.total_resting(), planned)

    def periodic_checks(self) -> None:
        now = self.env.now()
        if not self.live:
            return
        if self.geo_at is not None and now - self.geo_at >= GEO_EVERY_S:
            try:
                smoke.geoblock_or_refuse()
                self.geo_at = now
            except Refusal as e:
                self.begin_stop(f"geoblock check failed: {e}")
                return
        if self.balance_at is None or now - self.balance_at >= BALANCE_EVERY_S:
            self.balance_at = now
            try:
                bal = self.api(self.env.balance)
            except Exception:  # noqa: BLE001
                return
            need = self.required_balance()
            if bal < need:
                self.begin_stop(f"pUSD balance {bal} < worst-case resting notional {need}")

    def run(self) -> int:
        self.check_server_clock(force=True)            # Refusal before the first order
        out(f"  session {self.session}: {len(self.markets)} market(s), until {utc(self.end_ts)}")
        self.rec("session-start", end_utc=utc(self.end_ts), version=VERSION, worst_case_cap=MAX_WORST_CASE_LOSS,
                 markets=[
            {"cid": m.cid, "label": m.label, "rate": str(m.plan["rate"]), "band": str(m.plan["v"]),
             "min_size": str(m.plan["min_size"]), "size": str(m.plan["size"]), "end_utc": utc(m.plan["end_ts"]),
             "created_at": m.plan.get("created_at"), "wide_book": bool(m.plan.get("wide_book"))}
            for m in self.markets],
                 wide_book_market=next((m.label for m in self.markets if m.plan.get("wide_book")), None),
                 wide_book_cid=next((m.cid for m in self.markets if m.plan.get("wide_book")), None),
                 wide_market_worst_cap=MAX_WIDE_MARKET_WORST)
        while not self.stopping:
            self.cycles += 1
            self.check_clock()
            if not self.stopping and STOP_FILE.exists():
                self.begin_stop(f"STOP file {tilde(STOP_FILE)}")
            if not self.stopping and self.env.now() >= self.end_ts:
                self.begin_stop("configured end time reached")
            if not self.stopping:
                self.check_server_clock()
            if not self.stopping:
                self.periodic_checks()
            for m in self.markets:
                if self.stopping:
                    break
                self.cycle_market(m)
                if not self.stopping:
                    self.check_marks()
            if self.stopping:
                break
            self.env.sleep(CYCLE_S)
        self.shutdown()
        return 0

    def begin_stop(self, why: str) -> None:
        if self.stopping:
            return
        self.stopping, self.stop_reason = True, why
        out(f"  STOPPING: {why}. No new orders; every resting order is cancelled.")
        self.rec("stop", reason=scrub(why))

    def shutdown(self) -> None:
        """Cancel everything with confirmation (retried), find unknown orders, report the filled positions."""
        ignore_stop_signals()                          # N4, F1: no Ctrl+C, SIGTERM or SIGHUP can cut the cancels short
        if not self.stopping:
            self.begin_stop("session end")
        for attempt in range(CANCEL_RETRIES):
            left = []
            for m in self.markets:
                # reconcile FIRST in every attempt: a post-error order found resting gets its id here and is then
                # cancelled by close_quotes in the same attempt (an order adopted after the last cancel would stay
                # live, unattended, until GTD); other open orders on the market's tokens are cancelled here too
                self.reconcile(m, final=True)
                left += self.close_quotes(m, m.quotes, "stop" if attempt == 0 else f"stop retry {attempt}")
            if not left:
                break
            self.env.sleep(CANCEL_RETRY_S)
        # R2: a post-error order still not listed after every retry is counted as filled for the records, but it may
        # rest on the exchange (listed late): it is named below with its GTD time like any unconfirmed order
        for m in self.markets:
            for q in m.quotes:
                if q.status == "post-error" and q.live and not q.order_id:
                    self.write_off(m, q, "assumed (post error, not listed at the stop; may still rest)",
                                   maybe_live=True)
        left = [q for q in self.all_quotes() if q.live or q.maybe_live]
        if left:
            out(f"  {len(left)} order(s) NOT confirmed closed: they expire by GTD by "
                f"{utc(max(q.expiration for q in left))} at the latest; check open orders on polymarket.com")
            for q in left:
                out(f"    {q.side.upper()} BUY {q.size} @ {q.price} ({q.cid[:12]}...): "
                    f"{'post error, never listed' if q.maybe_live else 'cancel not confirmed'}; GTD {utc(q.expiration)}")
        pos = self.positions()
        rows = [{"cid": cid, "label": p["label"], "side": side, "shares": str(p["shares"]), "cost": str(p["cost"]),
                 "mark": str(p["mark"]), "mark_how": p["mark_how"], "value": str(p["value"]),
                 "pnl_at_mid": str(p["value"] - p["cost"])}
                for (cid, side), p in pos.items()]
        self.rec("session-end", reason=scrub(self.stop_reason), positions=rows,
                 filled_cost=self.session_filled(), unrealised=self.unrealised(),
                 placements=sum(1 for q in self.all_quotes()), still_live=[q.key for q in left])
        out(f"  session {self.session} done ({self.stop_reason}); placements {len(self.all_quotes())}, "
            f"filled cost {self.session_filled()} pUSD, value at mid - cost {self.unrealised():.2f} pUSD")
        for r in rows:
            out(f"    position {r['label']} {r['side'].upper()}: {r['shares']} sh, cost {r['cost']}, mark {r['mark']}"
                f" -> {r['pnl_at_mid']} pUSD (not sold by this program)")
        out(f"  records in {tilde(OUT_DIR)}")


# ----------------------------------------------------------------------------- run command
def cmd_run(a) -> int:
    locks = []
    try:
        return _cmd_run(a, locks)
    finally:
        for lk in locks:
            lk.close()                       # releases the live locks (process exit does too)


def _cmd_run(a, locks: list) -> int:
    cfg = load_config(a.config)
    now = time.time() if getattr(a, "_env", None) is None else a._env.now()
    end_ts = cfg.end_ts
    if end_ts <= now + 60:
        raise Refusal(f"config end_utc {utc(end_ts)} is not in the future")
    if end_ts > now + MAX_SESSION_S:
        raise Refusal(f"config end_utc {utc(end_ts)} is more than {MAX_SESSION_S // 3600} h away (session cap)")
    if a.max_minutes is not None:
        if a.max_minutes < 1:
            raise Refusal("--max-minutes must be at least 1")
        end_ts = min(end_ts, now + 60 * a.max_minutes)
    out(f"  experiment {cfg.name}: {len(cfg.markets)} market(s), until {utc(end_ts)}, min daily rate "
        f"{cfg.min_daily_rate}, re-quote after {cfg.requote_ticks} tick(s)")
    if STOP_FILE.exists():
        raise Refusal(f"STOP file present ({tilde(STOP_FILE)}); remove it to start")
    wallet = smoke.wallet_env()
    env = getattr(a, "_env", None)
    client = None
    if a.live:
        locks.append(acquire_lock(LOCK_FILE, "another live exp_rewards.py session is running"))
        locks.append(acquire_lock(BIDS_LOCK_FILE, "another live runner (exp_bids / exp_fav / exp_release) is running"))
        if env is None:
            key = smoke.load_private_key()
            smoke.geoblock_or_refuse()
            client = smoke.live_client(key, wallet)
    elif env is None:
        try:
            key = smoke.load_private_key()
            out("  dry-run: your key file is used only to sign locally; nothing is sent")
        except Refusal:
            from eth_account import Account
            key = "0x" + Account.create().key.hex().removeprefix("0x")
            out.add_secret(key)
            out("  dry-run: no usable key file, signing with a throwaway in-memory key")
        try:
            smoke.geoblock_or_refuse()
        except Refusal as e:
            out(f"  dry-run: geoblock would refuse a live run here ({e})")
        client = smoke.offline_client(key, wallet)
    if client is not None:
        out.add_secret(str(client.wallet))
        out.add_secret(str(client.signer))
        out(f"  wallet type {client.wallet_type} (addresses are not printed)")
        env = RealEnv(client, a.live)
    try:
        if a.live:
            open_found = []
            for mk in cfg.markets:
                open_found += env.open_orders(mk["condition_id"])
            if open_found:
                raise Refusal(f"{len(open_found)} open order(s) of this account already rest in the configured "
                              f"markets; cancel them on polymarket.com first")
        # third review R1: the worst-case cap covers ALL live runs of the measurement together. Exposure left by earlier
        # live runs (fills, and placed orders of unknown fate counted as filled in full) is carried into this run.
        carried = carried_exposure() if a.live else {}
        carried_tot = carried_worst(carried)
        if carried:
            out(f"  earlier live runs: carried worst case {carried_tot} pUSD of the {MAX_WORST_CASE_LOSS} cap "
                f"(over {len({c for c, _ in carried})} market(s)); this run may use {MAX_WORST_CASE_LOSS - carried_tot}")
            for (c, sd), v in sorted(carried.items()):
                if v:
                    out(f"    carried {c[:12]}... {sd.upper()}: {v} pUSD")
        if carried_tot >= MAX_WORST_CASE_LOSS:
            raise Refusal(f"worst-case cap: earlier live runs already carry a worst case of {carried_tot} pUSD "
                          f">= cap {MAX_WORST_CASE_LOSS}; not starting (the cap covers all live runs together)")
        # seventh review (major): the wide-book rules across runs of the same experiment name
        hist = wide_history(cfg.name) if a.live else {"wide_cids": set(), "fills": set(), "retired": set(), "last": {}}
        wide_cfg = [mk["condition_id"] for mk in cfg.markets if mk.get("wide_book")]
        other = sorted(hist["wide_cids"] - set(wide_cfg))
        if wide_cfg and other:
            raise Refusal(f"config: an earlier live run of experiment {cfg.name} named another wide-book market "
                          f"({other[0][:12]}...); at most {MAX_WIDE_MARKETS} wide-book market per session (hard cap)")
        plans, total, worst = [], Decimal(0), carried_tot
        for mk in cfg.markets:
            cid = mk["condition_id"]
            if mk.get("wide_book"):
                why = wide_history_refusal(cid, hist, carried)
                if why:
                    out(f"  market {mk['label']} ({cid[:12]}...): REFUSED: {why}")
                    _rec_check(cfg, a.live, mk, "refused", why)
                    continue
            try:
                p = plan_market(env, cid, cfg, env.now())
                if p.get("wide_book") and hist["last"].get(cid):
                    p["wide_ref"] = hist["last"][cid]             # rule (c): the book of the earlier runs
                    an_, v_ = p["analysis"], p["v"]
                    for sd_, (mid_, price_) in p["wide_ref"].items():
                        tgt_ = an_["yes_target"] if sd_ == "yes" else an_["no_target"]
                        if abs(an_["mid"] - mid_) > v_ or abs(tgt_ - price_) > v_:
                            raise Refusal(f"wide-book market: others' midpoint moved {mid_} -> {an_['mid']} since "
                                          f"the last order of an earlier run ({sd_} price {price_} -> {tgt_}), more "
                                          f"than one band {v_}: the book it was chosen for is gone")
            except Refusal as e:
                out(f"  market {mk['label']} ({cid[:12]}...): REFUSED: {e}")
                _rec_check(cfg, a.live, mk, "refused", scrub(e))
                continue
            except Exception as e:  # noqa: BLE001
                out(f"  market {mk['label']}: check failed ({scrub(type(e).__name__)}): not quoted")
                _rec_check(cfg, a.live, mk, "refused", scrub(f"check failed: {type(e).__name__}"))
                continue
            an = p["analysis"]
            cy, cn = carried.get((cid, "yes"), Decimal(0)), carried.get((cid, "no"), Decimal(0))
            # one side can lose at most its order plus what earlier runs bought on it; the market's carried worst case
            # is already in `worst`, so only the increase is added
            wm = max(cy + an["yes_target"] * p["size"], cn + an["no_target"] * p["size"]) - max(cy, cn)
            if worst + wm > MAX_WORST_CASE_LOSS:
                why = (f"worst-case cap: minimum quote Yes {an['yes_target'] * p['size']} / No "
                       f"{an['no_target'] * p['size']} pUSD (carried from earlier runs Yes {cy} / No {cn}) adds {wm} "
                       f"to the worst case; with the carried and already accepted markets ({worst}) the session's "
                       f"worst case would be {worst + wm} > {MAX_WORST_CASE_LOSS} pUSD; not quoted")
                out(f"  market {mk['label']}: REFUSED: {why}")
                _rec_check(cfg, a.live, mk, "refused", why, worst_case_market=str(wm), worst_case_before=str(worst))
                continue
            # second guard: with the worst-case check above it cannot bind at planning (resting <= 2 x worst case)
            room = min(MAX_TOTAL_RESTING, MAX_SESSION_FILLED)
            if total + p["planned"] > room:
                why = (f"its {p['planned']} pUSD would put the planned resting {total + p['planned']} over "
                       f"{room} pUSD (resting cap {MAX_TOTAL_RESTING}; filled cap {MAX_SESSION_FILLED} counts "
                       f"resting orders as if filled)")
                out(f"  market {mk['label']}: REFUSED: {why}")
                _rec_check(cfg, a.live, mk, "refused", why)
                continue
            worst += wm
            total += p["planned"]
            p["label"] = mk["label"]
            try:
                p["created_at"] = created_iso(env.created_at(cid))   # record only (market age), never a check
            except Exception as e:  # noqa: BLE001
                p["created_at"] = None
                out(f"  market {mk['label']}: createdAt unreadable ({scrub(type(e).__name__)}); age not recorded")
            plans.append(p)
            out(f"  market {mk['label']}: OK: rate {p['rate']}/day, band {p['v']}, min size {p['min_size']}, "
                f"adj. mid {an['mid']}, plan BUY {p['size']} YES @ {an['yes_target']} + NO @ {an['no_target']} "
                f"= {p['planned']} pUSD; worst case {wm} (session {worst} of {MAX_WORST_CASE_LOSS}); created "
                f"{p['created_at'] or 'unknown'}; ends {utc(p['end_ts'])}"
                + (f"; WIDE-BOOK market (worst case cap {MAX_WIDE_MARKET_WORST})" if p.get("wide_book") else ""))
            _rec_check(cfg, a.live, mk, "accepted", "", rate=str(p["rate"]), band=str(p["v"]),
                       size=str(p["size"]), planned=str(p["planned"]), worst_case_market=str(wm),
                       worst_case_session=str(worst), created_at=p["created_at"], version=VERSION)
        if not plans:
            raise Refusal("no market passed the checks; nothing to quote")
        if total > MAX_TOTAL_RESTING:
            raise Refusal(f"internal: planned resting {total} > cap {MAX_TOTAL_RESTING}")
        if worst > MAX_WORST_CASE_LOSS:
            raise Refusal(f"internal: planned worst case {worst} > cap {MAX_WORST_CASE_LOSS}")
        out(f"  planned worst case {worst} pUSD at the current prices (cap {MAX_WORST_CASE_LOSS}); every order is "
            f"checked against the cap before it is signed")
        if a.live:
            bal = env.balance()
            out(f"  pUSD balance {bal}; worst-case resting {total}")
            if bal < total:
                raise Refusal(f"balance {bal} pUSD < worst-case resting notional {total}; not starting")
        s = Session(cfg, env, a.live, plans, end_ts, carried=carried)
        if s.worst_case() != carried_tot:
            raise Refusal(f"internal: session carried worst case {s.worst_case()} != planned {carried_tot}")
        a._session = s
        restore = install_stop_signals()
        try:
            return s.run()
        except KeyboardInterrupt:
            ignore_stop_signals()            # R4 nit, F1: before begin_stop writes a record, not after
            s.begin_stop("interrupted (Ctrl+C, SIGTERM or SIGHUP)")
            s.shutdown()
            return 130
        except BaseException as e:
            ignore_stop_signals()            # F1: a first SIGTERM/SIGHUP here would otherwise cut the shutdown short
            s.begin_stop(f"error: {type(e).__name__}: {e}")
            s.shutdown()
            raise
    finally:
        if "restore" in locals():
            restore()
        if client is not None:
            client.close()


def install_stop_signals():
    """SIGTERM (kill) and SIGHUP (terminal closed) end the session like Ctrl+C: everything is cancelled before exit.
    The first such signal (Ctrl+C included, fifth review G1) raises KeyboardInterrupt; further ones are ignored so
    they cannot cut the shutdown short. A failure of the handler's own print never replaces the KeyboardInterrupt
    (sixth review H1).
    Returns a function that restores the previous handlers. Main thread only (signal module rule)."""
    import signal
    import threading
    if threading.current_thread() is not threading.main_thread():
        return lambda: None
    sigs = [signal.SIGTERM] + ([signal.SIGHUP] if hasattr(signal, "SIGHUP") else [])
    old = {sg: signal.getsignal(sg) for sg in sigs + [signal.SIGINT]}   # SIGINT: shutdown ignores it (N4)

    def handler(signum, frame):
        for sg in sigs + [signal.SIGINT]:
            signal.signal(sg, signal.SIG_IGN)
        try:                             # H1: an exception from out() must not replace KeyboardInterrupt
            out(f"  signal {signal.Signals(signum).name}: stopping, every resting order is cancelled")
        except BaseException:  # noqa: BLE001
            pass
        raise KeyboardInterrupt

    for sg in sigs + [signal.SIGINT]:    # G1: a first Ctrl+C also ignores all three before KeyboardInterrupt is raised
        signal.signal(sg, handler)

    def restore():
        for sg, h in old.items():
            signal.signal(sg, h)
    return restore


def ignore_stop_signals() -> None:
    """From the start of the shutdown on, Ctrl+C, SIGTERM and SIGHUP are ignored together (main thread only; fourth
    review F1: after a Ctrl+C the SIGTERM/SIGHUP handler was still armed); install_stop_signals' restore() puts all
    three previous handlers back after the shutdown."""
    import signal
    import threading
    if threading.current_thread() is threading.main_thread():
        for sg in [signal.SIGINT, signal.SIGTERM] + ([signal.SIGHUP] if hasattr(signal, "SIGHUP") else []):
            signal.signal(sg, signal.SIG_IGN)


def _rec_check(cfg: Config, live: bool, mk: dict, verdict: str, reason: str, **kw) -> None:
    t = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / f"exp-rewards-{cfg.name}-{day_of(t).replace('-', '')}{'.jsonl' if live else '.dryrun.jsonl'}"
    line = {"type": "market-check", "exp": cfg.name, "mode": "live" if live else "dry-run", "t": round(t, 3),
            "utc": utc(t), "day": day_of(t), "cid": mk["condition_id"], "label": mk["label"], "verdict": verdict,
            "reason": reason, "wide_book": bool(mk.get("wide_book")), **kw}
    with open(p, "a", encoding="utf-8") as f:
        f.write(scrub(json.dumps(line, sort_keys=True)) + "\n")


# ----------------------------------------------------------------------------- report
def cmd_report(a) -> int:
    if a.files:
        paths = a.files
    else:
        pat = "exp-rewards-*.dryrun.jsonl" if a.dry_run else "exp-rewards-*.jsonl"
        paths = sorted(p for p in glob.glob(str(OUT_DIR / pat)) if a.dry_run == p.endswith(".dryrun.jsonl"))
    if not paths:
        out("  no record files found")
        return 0
    rows = read_records(paths)
    est = defaultdict(lambda: defaultdict(Decimal))
    labels, fills_of, age_of = {}, defaultdict(list), {}
    for r in rows:
        k = (r.get("day"), r.get("cid"))
        if r.get("type") == "book":
            labels[r["cid"]] = r.get("label") or r["cid"][:10]
            s = est[k]
            s["minutes"] += 1
            s["est"] += D(r.get("est_minute") or 0)
            if r.get("yes_quote") is not None or r.get("no_quote") is not None:
                s["quoted"] += 1
            ib = r.get("in_band") or ("both" if (r.get("q1_ours") or 0) > 0 and (r.get("q2_ours") or 0) > 0 else
                                      "one" if (r.get("q1_ours") or 0) > 0 or (r.get("q2_ours") or 0) > 0 else "none")
            s["band_" + ib] += 1
        elif r.get("type") == "placed":
            est[k]["placed"] += 1
        elif r.get("type") == "fill":
            est[k]["fills"] += 1
            est[k]["fill_cost"] += D(r.get("cost") or 0)
            fills_of[k].append(f"{str(r.get('side')).upper()} {r.get('shares')} @ {r.get('price')}"
                               + (" (assumed)" if "assumed" in str(r.get("how")) else ""))
        elif r.get("type") == "first-quote" and r.get("cid") not in age_of:
            age_of[r["cid"]] = r.get("age_h")
    ends = [r for r in rows if r.get("type") == "session-end"]
    stops = [r.get("reason") for r in rows if r.get("type") == "stop"]
    wide = {r["cid"]: r.get("label") or r["cid"][:10] for r in rows
            if r.get("type") == "market-check" and r.get("wide_book") is True and r.get("cid")}
    for r in rows:
        if r.get("type") == "session-start":
            wide.update({x["cid"]: x.get("label") for x in r.get("markets") or () if x.get("wide_book") is True})
    credited, totals = {}, {}
    if a.live:
        env = getattr(a, "_env", None)
        client = None
        if env is None:
            key = smoke.load_private_key()
            client = smoke.live_client(key, smoke.wallet_env())
            out.add_secret(str(client.wallet))
            out.add_secret(str(client.signer))
            env = RealEnv(client, True)
        try:
            for day in sorted({d for d, _ in est if d}):
                try:
                    e = env.earnings(day)
                except Exception as ex:  # noqa: BLE001
                    out(f"  {day}: earnings read failed ({scrub(type(ex).__name__)})")
                    continue
                totals[day] = e["total"]
                for cid, v in e["per_market"].items():
                    credited[(day, cid)] = v
        finally:
            if client is not None:
                client.close()
    today = day_of(time.time())
    out(f"  files {len(paths)}; sessions ended {len(ends)}; stops: {stops or '-'}")
    out(f"  wide-book market (addendum 2, worst case cap {MAX_WIDE_MARKET_WORST} pUSD): "
        + ("; ".join(f"{lb} ({c[:12]}...)" for c, lb in sorted(wide.items())) if wide else "none"))
    out("\nPer market and UTC day. min = minutes recorded; quoted = minutes with at least one quote live; band 2/1/0 =")
    out("minutes with our quotes in the reward band on both sides / one side / none; estimate = sum over recorded")
    out("minutes of rate/1440 x our share by the formula (bound C for the others, all reward configs in force; a minute")
    out("without a record counts 0); credited = venue per-market earnings x asset rate (--live only), NATIVE rewards")
    out("only (the per-market endpoint has no sponsored flag): in a sponsored market it can look low; compare the day")
    out("totals below, which include both; age = market age in hours at the first quote (Gamma createdAt):")
    out(f"  {'day':10} {'market':20} {'min':>5} {'quoted':>6} {'band2':>5} {'band1':>5} {'band0':>5} {'placed':>6} "
        f"{'fills':>5} {'fill cost':>9} {'estimate':>9} {'cred.nat':>9} {'age h':>7}")
    for (day, cid), s in sorted(est.items(), key=lambda x: (x[0][0] or "", x[0][1] or "")):
        if not cid:
            continue
        cr = credited.get((day, cid))
        crs = "n/a" if not a.live else (f"{cr:.4f}" if cr is not None else "0/none")
        flag = " (day not over)" if day == today else ""
        age = age_of.get(cid)
        out(f"  {day:10} {labels.get(cid, cid[:10])[:20]:20} {int(s['minutes']):>5} {int(s['quoted']):>6} "
            f"{int(s['band_both']):>5} {int(s['band_one']):>5} {int(s['band_none']):>5} {int(s['placed']):>6} "
            f"{int(s['fills']):>5} {s['fill_cost']:>9.2f} {s['est']:>9.4f} {crs:>9} "
            f"{('-' if age is None else f'{float(age):.1f}'):>7}{flag}{' [wide book]' if cid in wide else ''}")
        if fills_of.get((day, cid)):
            out(f"      fills: {'; '.join(fills_of[(day, cid)])}")
    if a.live:
        out("\nVenue daily totals (all markets of the account, native + sponsored) vs the estimate summed over markets:")
        for day, t in sorted(totals.items()):
            day_est = sum((s["est"] for (d, _), s in est.items() if d == day), Decimal(0))
            out(f"  {day}: credited {t:.4f}  estimate {day_est:.4f}  (payout minimum 1 USD per the docs)")
        other = {k: v for k, v in credited.items() if k not in est}
        if other:
            out(f"  credited in markets this program did not quote: {len(other)} row(s), "
                f"{sum(other.values()):.4f} in total (other activity of the account)")
    return 0


# ----------------------------------------------------------------------------- selftest
class FakeEnv:
    """Fake clock and exchange. Books follow a scripted Yes midpoint; our resting orders appear in both books
    (mirrored); fills, cancel failures, post errors and API errors are scripted per test."""

    def __init__(self, client, live: bool, t0: float, markets: dict, balance="500"):
        self.c, self.live, self.t, self.m = client, live, t0, 1000.0
        self.mk = markets                      # cid -> spec dict
        self.bal = D(balance)
        self.posted, self.cancel_log, self.state_reads = [], [], 0
        self.orders = {}                       # id -> dict(token, price, size, exp, t, status, matched)
        self.fill_rules = []                   # (cid, side, after_s, shares)
        self.cancel_fails = False
        self.book_fails = False
        self.oo_fails = False                  # open_orders raises
        self.offset = 0.0                      # local - server clock, seconds
        self.calls = 0
        for cid, s in markets.items():
            _register(client, (s["yes"], s["no"]), cid)

    # clock
    def now(self):
        return self.t

    def mono(self):
        return self.m

    def sleep(self, s):
        s = max(s, 0.001)
        self.t += s
        self.m += s
        self.tick()

    def tick(self):
        """Apply scripted fills to live orders."""
        for oid, o in self.orders.items():
            if o["status"] != "LIVE":
                continue
            for cid, side, after, shares in self.fill_rules:
                s = self.mk[cid]
                if o["token"] == s[side] and self.t >= o["t"] + after and o["matched"] < min(shares, o["size"]):
                    o["matched"] = min(D(shares), o["size"])
                    if o["matched"] >= o["size"]:
                        o["status"] = "MATCHED"

    # public data
    def spec_of(self, token):
        for cid, s in self.mk.items():
            if token in (s["yes"], s["no"]):
                return cid, s
        raise KeyError(token)

    def reward_info(self, cid):
        s = self.mk.get(cid)
        if s is None or not s.get("listed", True) or (s.get("listed_fn") and not s["listed_fn"](self.t)):
            return None
        return {"rate": D(s.get("rate", "50")), "min_size": D(s.get("min_size", "20")),
                "max_spread": D(s.get("max_spread", "3.5")), "tokens": [(s["yes"], "Yes"), (s["no"], "No")]}

    def gamma_info(self, cid):
        s = self.mk.get(cid)
        if s is None:
            return None
        return {"question": s.get("question", "Will X happen by 2027?"), "slug": s.get("slug", "will-x-happen"),
                "closed": False, "accepting": True, "end_ts": self.t + s.get("end_days", 60) * 86400,
                "sports_market_type": s.get("smt"), "game_start_time": None, "tags": s.get("tags", ["politics"]),
                "yes_token": s["yes"], "no_token": s["no"]}

    def mid_of(self, s):
        f = s.get("mid_fn")
        return D(f(self.t)) if f else D(s.get("mid", "0.50"))

    def book(self, token):
        self.calls += 1
        if self.book_fails:
            raise ConnectionError("simulated book failure")
        cid, s = self.spec_of(token)
        mid, hs = self.mid_of(s), D(s.get("half_spread", "0.01"))
        tick = Decimal("0.01")
        shape = s["shape_fn"](self.t) if s.get("shape_fn") else "normal"
        if s.get("one_sided"):
            bids, asks = [(floor_tick(mid - hs, tick), D(200))], []
        elif shape == "asks_only":                      # crash: Yes bids gone, asks left at the midpoint
            bids, asks = [], [(mid, D(200))]
        else:
            bids = [(floor_tick(mid - hs, tick), D(s.get("lvl", 200))), (floor_tick(mid - hs, tick) - tick * 3, D(300))]
            asks = [(ceil_tick(mid + hs, tick), D(s.get("lvl", 200))), (ceil_tick(mid + hs, tick) + tick * 3, D(300))]
        bids, asks = [tuple(x) for x in bids], [tuple(x) for x in asks]
        for o in self.orders.values():                  # our resting orders in the Yes book (mirrored for No)
            if o["status"] != "LIVE":
                continue
            if o["token"] == s["yes"]:
                bids.append((o["price"], o["size"] - o["matched"]))
            elif o["token"] == s["no"]:
                asks.append((1 - o["price"], o["size"] - o["matched"]))
        if token == s["yes"]:
            return {"bids": bids, "asks": asks, "tick": tick, "min_size": D(5)}
        return {"bids": [(1 - p, z) for p, z in asks], "asks": [(1 - p, z) for p, z in bids], "tick": tick,
                "min_size": D(5)}

    def book_version(self, token):
        cid, s = self.spec_of(token)
        v = s.get("book_version", "auto")
        if v == "fail":
            raise ConnectionError("simulated book format failure")
        if v == "auto":
            return "v2" if signs_v2(token) else None
        return v

    # orders
    def sign(self, token, price, size, expiration):
        return self.c.create_limit_order(asset_id=token, price=price, size=size, side="BUY", post_only=True,
                                         expiration=expiration)

    def post(self, signed):
        if not self.live:
            raise Refusal("internal: post called in dry-run")
        oid = "0x" + uuid.uuid4().hex * 2
        n_live = sum(1 for o in self.orders.values() if o["status"] == "LIVE" and o["token"] == str(signed.token_id))
        self.max_live_per_token = max(getattr(self, "max_live_per_token", 0), n_live + 1)
        size = Decimal(signed.taker_amount) / smoke.USDC_UNIT
        price = (Decimal(signed.maker_amount) / Decimal(signed.taker_amount)).quantize(Decimal("0.0001"))
        self.orders[oid] = {"token": str(signed.token_id), "price": price, "size": size,
                            "exp": int(signed.expiration), "t": self.t, "status": "LIVE", "matched": Decimal(0)}
        self.posted.append((oid, str(signed.token_id), price, size, int(signed.expiration), self.t, signed.side,
                            bool(signed.post_only)))
        return {"ok": True, "order_id": oid, "status": "live"}

    def cancel(self, ids):
        self.cancel_log.extend((self.t, i) for i in ids)
        if self.cancel_fails:
            return []
        done = []
        for i in ids:
            o = self.orders.get(i)
            if o and o["status"] == "LIVE":
                o["status"] = "CANCELED"
                done.append(i)
        return done

    def order_state(self, oid):
        self.state_reads += 1
        o = self.orders[oid]
        return {"status": o["status"], "size_matched": o["matched"]}

    def server_offset(self):
        return self.offset

    def created_at(self, cid):
        return self.mk[cid].get("created_at")

    def open_orders(self, cid):
        if self.oo_fails:
            raise ConnectionError("simulated open-orders failure")
        s = self.mk[cid]
        return [{"id": i, "token": o["token"], "price": o["price"], "size": o["size"], "status": "LIVE"}
                for i, o in self.orders.items() if o["status"] == "LIVE" and o["token"] in (s["yes"], s["no"])]

    def balance(self):
        return self.bal

    def live_orders(self):
        return [o for o in self.orders.values() if o["status"] == "LIVE"]


def _register(client, tokens, cond):
    from polymarket._internal.actions.orders.market_data import MarketInfo, PlatformFeeInfo
    ctx = client._ctx  # noqa: SLF001
    info = MarketInfo(fee_info=PlatformFeeInfo(rate=Decimal("0.05"), exponent=Decimal(1)), neg_risk=False,
                      tick_size=Decimal("0.01"), token_ids=frozenset(tokens))
    for t in tokens:
        ctx.order_metadata._conditions.set(t, cond)  # noqa: SLF001
    ctx.order_metadata._markets.set(cond, info)  # noqa: SLF001


def cmd_selftest(a) -> int:  # noqa: C901
    import contextlib
    import io
    import tempfile
    import urllib.request

    global OUT_DIR, STOP_FILE, LOCK_FILE, BIDS_LOCK_FILE
    for var in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        os.environ[var] = "http://127.0.0.1:9"
    os.environ.pop("NO_PROXY", None)
    os.environ.pop("no_proxy", None)
    from eth_account import Account

    ok = True
    n_checks = [0]

    def check(name, fn, expect_refusal):
        nonlocal ok
        n_checks[0] += 1
        try:
            r = fn()
            passed = not expect_refusal
            out(f"  [{'PASS' if passed else 'FAIL'}] {name}: returned {str(r)[:160]}")
        except Refusal as e:
            passed = expect_refusal
            out(f"  [{'PASS' if passed else 'FAIL'}] {name}: refused: {str(e)[:200]}")
        ok &= passed

    def check_msg(name, fn, part):
        nonlocal ok
        n_checks[0] += 1
        try:
            r = fn()
            out(f"  [FAIL] {name}: returned {r}")
            ok = False
        except Refusal as e:
            passed = part in str(e)
            out(f"  [{'PASS' if passed else 'FAIL'}] {name}: refused: {str(e)[:200]}")
            ok &= passed

    def expect(name, cond, detail=""):
        nonlocal ok
        n_checks[0] += 1
        out(f"  [{'PASS' if cond else 'FAIL'}] {name}{': ' + str(detail)[:220] if detail else ''}")
        ok &= bool(cond)

    tmp = Path(tempfile.mkdtemp(prefix="pm-rewards-selftest-"))
    os.chmod(tmp, 0o700)
    saved = (OUT_DIR, STOP_FILE, LOCK_FILE, BIDS_LOCK_FILE)
    OUT_DIR, STOP_FILE = tmp / "out", tmp / "STOP"
    LOCK_FILE, BIDS_LOCK_FILE = tmp / "locks" / "exp_rewards.live.lock", tmp / "locks" / "exp_bids.live.lock"
    old_key = os.environ.get("PM_KEY_FILE")
    os.environ["PM_KEY_FILE"] = str(tmp / "missing-key")
    acct = Account.create()
    key = "0x" + acct.key.hex().removeprefix("0x")
    out.add_secret(key)
    real_urlopen = urllib.request.urlopen
    client = None
    T0 = 1_800_000_000.0
    out("selftest: throwaway key, fake clock, fake exchange; records in a temp dir")
    try:
        # ------------------------------------------------------------------ config
        ex = HERE / "experiments" / "rewards" / "rewards-example.json"
        check("shipped example config refused while its condition ids are placeholders",
              lambda: load_config(str(ex)), True)
        exobj = json.loads(ex.read_text())
        real_ids = ["0x" + f"{i + 1:02x}" * 32 for i in range(4)]

        def cfg_obj(**over):
            c = json.loads(json.dumps(exobj))
            for i, m in enumerate(c["markets"]):
                m["condition_id"] = real_ids[i]
            c["end_utc"] = utc(T0 + 24 * 3600)
            c.update(over)
            return c
        check("example with real-looking ids parses", lambda: (lambda c: f"{c.name}, {len(c.markets)} markets")(
            parse_config(cfg_obj())), False)
        check("unknown config key max_order_notional refused", lambda: parse_config(cfg_obj(max_order_notional=100)),
              True)
        check("4 markets > cap 3 refused", lambda: parse_config(cfg_obj(markets=[
            {"condition_id": c, "label": f"m{i}"} for i, c in enumerate(real_ids)])), True)
        check("same condition id twice refused", lambda: parse_config(cfg_obj(markets=[
            {"condition_id": real_ids[0]}, {"condition_id": real_ids[0]}])), True)
        check("malformed condition id refused", lambda: parse_config(cfg_obj(markets=[{"condition_id": "0x1234"}])),
              True)
        check("unknown market key (side) refused", lambda: parse_config(cfg_obj(markets=[
            {"condition_id": real_ids[0], "side": "SELL"}])), True)
        check("min_daily_rate 0.5 refused", lambda: parse_config(cfg_obj(min_daily_rate=0.5)), True)
        check("requote_ticks 0 refused", lambda: parse_config(cfg_obj(requote_ticks=0)), True)
        check("end_utc not a UTC time refused", lambda: parse_config(cfg_obj(end_utc="tomorrow")), True)

        def parse_flags(argv):
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    build_parser().parse_args(argv)
                return "parsed"
            except SystemExit:
                raise Refusal("argparse rejected the flag") from None
        check("flag --max-notional does not exist", lambda: parse_flags(["run", "--config", "x", "--max-notional",
                                                                         "100"]), True)
        check("flag --side does not exist", lambda: parse_flags(["run", "--config", "x", "--side", "SELL"]), True)

        # ------------------------------------------------------------------ score formula
        v = Decimal("0.03")
        q1 = 100 * _w(v, Decimal("0.01")) + 200 * _w(v, Decimal("0.02")) + 100 * _w(v, Decimal("0.01"))
        expect("score: docs worked example Q_one = (2/3)^2*100 + (1/3)^2*200 + (2/3)^2*100 = 111.11",
               abs(q1 - Decimal("111.1111")) < Decimal("0.001"), f"{q1:.4f}")
        expect("score: Q_min single side counts / 3 for a midpoint in [0.10, 0.90], not outside",
               q_min(Decimal(9), Decimal(0), Decimal("0.5")) == 3 and q_min(Decimal(9), Decimal(0), Decimal("0.95")) == 0)
        c, c1 = comp_bound(Decimal(30), Decimal(0), Decimal("0.5"))
        expect("score: others' bound C = min + |diff|/3 = 10, one-maker C' = max(min, max/3) = 10",
               c == 10 and c1 == 10, f"{c} {c1}")
        bk = {"bids": [(Decimal("0.49"), Decimal(100)), (Decimal("0.45"), Decimal(5))],
              "asks": [(Decimal("0.51"), Decimal(100))]}
        nbk = {"bids": [(Decimal("0.49"), Decimal(100))], "asks": [(Decimal("0.51"), Decimal(100))]}
        an = analyze(bk, nbk, {}, {}, Decimal(20), Decimal(20), Decimal("0.035"), Decimal("0.01"))
        expect("placement: adj. mid 0.50, band 3.5c -> Yes bid 0.48, No bid 0.48 (Yes ask 0.52), rounded away",
               an["ok"] and an["mid"] == Decimal("0.50") and an["yes_target"] == Decimal("0.48")
               and an["no_target"] == Decimal("0.48"), f"{an['mid']} {an['yes_target']} {an['no_target']}")
        an2 = analyze(bk, nbk, {}, {"yes": Decimal("0.48"), "no": Decimal("0.48")}, Decimal(20), Decimal(20),
                      Decimal("0.035"), Decimal("0.01"))
        w_ = (Decimal("0.035") - Decimal("0.02")) / Decimal("0.035")
        expect("score: our two quotes at 2c: Q_min = 20 x (1.5/3.5)^2 = 3.67; others C from 100 @ 1c each side",
               abs(Decimal(str(an2["qmin_ours"])) - 20 * w_ ** 2) < Decimal("0.001") and an2["c_others"] > 0
               and 0 < an2["share"] < 1, f"qmin {an2['qmin_ours']:.4f} C {an2['c_others']:.2f} share {an2['share']:.4f}")
        an3 = analyze({"bids": [(Decimal("0.49"), Decimal(100))], "asks": [(Decimal("0.51"), Decimal(100)),
                                                                           (Decimal("0.52"), Decimal(20))]},
                      nbk, {"no": Decimal("0.48")}, {}, Decimal(20), Decimal(20), Decimal("0.035"), Decimal("0.01"))
        expect("own order subtracted: our No bid 0.48 (= Yes ask 0.52, size 20) is not counted as others' depth",
               an3["q2_others"] == an["q2_others"], f"{an3['q2_others']} vs {an['q2_others']}")
        # review minor 2: crossing refusals. Adjusted 0.44 / 0.51 (mid 0.475, Yes target 0.45) with a small Yes ask
        # (5 < min size 20) at 0.45: the Yes bid would cross it.
        P = Decimal
        anx = analyze({"bids": [(P("0.44"), P(100))], "asks": [(P("0.45"), P(5)), (P("0.51"), P(100))]},
                      {"bids": [], "asks": [(P("0.56"), P(100))]}, {}, {}, P(20), P(20), P("0.035"), P("0.01"))
        expect("crossing: Yes bid 0.45 at a small Yes ask 0.45 -> refused (Yes cross check)",
               not anx["ok"] and "Yes bid" in anx["why"] and "cross" in anx["why"], anx["why"])
        # Adjusted 0.49 / 0.56 (mid 0.525, No target 0.45) with a small Yes bid 0.55 (= No ask 0.45)
        anx = analyze({"bids": [(P("0.55"), P(5)), (P("0.49"), P(100))], "asks": [(P("0.56"), P(100))]},
                      {"bids": [], "asks": []}, {}, {}, P(20), P(20), P("0.035"), P("0.01"))   # N5: empty No book
        expect("crossing: No bid 0.45 at a small Yes bid 0.55 (No ask 0.45) -> refused (No cross check, Yes book)",
               not anx["ok"] and "No bid" in anx["why"], anx["why"])
        anx = analyze({"bids": [(P("0.49"), P(100))], "asks": [(P("0.56"), P(100))]},
                      {"bids": [], "asks": [(P("0.45"), P(3))]}, {}, {}, P(20), P(20), P("0.035"), P("0.01"))
        expect("crossing: No bid 0.45 at a small ask 0.45 in the No book -> refused (No cross check, No book)",
               not anx["ok"] and "No bid" in anx["why"], anx["why"])

        # ------------------------------------------------------------------ market checks
        client = smoke.offline_client(key, None)
        addrs = [str(client.wallet).lower(), str(client.signer).lower()]
        out.add_secret(str(client.wallet))
        out.add_secret(str(client.signer))
        cfg = parse_config(cfg_obj())

        def tok(i, side):
            return str(10 ** 30 * (3 if side == "yes" else 4) + i)

        def spec(i, **kw):
            d = {"yes": tok(i, "yes"), "no": tok(i, "no"), "rate": "50", "min_size": "20", "max_spread": "3.5"}
            d.update(kw)
            return d

        def pm(**kw):
            cid = "0x" + "77" * 32
            env = FakeEnv(client, False, T0, {cid: spec(90, **kw)})
            return plan_market(env, cid, cfg, T0)
        check("market accepted: rate 50, min size 20, mid 0.50", lambda: pm()["planned"], False)
        check("market not on the reward list refused", lambda: pm(listed=False), True)
        check("rate 10 < configured minimum 20 refused", lambda: pm(rate="10"), True)
        check("min size 70 x 0.48 = 33.60 > per-order cap 30 refused", lambda: pm(min_size="70"), True)
        check("min size 60 at mid 0.50: 2 x 28.80 = 57.60 > per-market cap 55 refused", lambda: pm(min_size="60"), True)
        check_msg("min size 42 at mid 0.75: Yes 42 x 0.73 = 30.66 > per-order cap 30, pair 40.32 < 55 -> refused by "
                  "the per-order check alone", lambda: pm(min_size="42", mid="0.75"), "per-order cap")
        check_msg("market with no tags in public data refused (cannot be classified)", lambda: pm(tags=[]),
                  "no tags")
        check("sports future with non-sports tags: 'NBA Finals' in the question refused",
              lambda: pm(question="Will the Lakers win the 2027 NBA Finals?", tags=["culture"]), True)
        check("sports future: 'La Liga' in the question refused",
              lambda: pm(question="Will Real Madrid win La Liga 2026-27?", tags=["europe"]), True)
        check("min size 57 at mid 0.50: 2 x 27.36 = 54.72 accepted", lambda: pm(min_size="57")["planned"], False)
        check("market ending in 6 days refused", lambda: pm(end_days=6), True)
        check("sports market type set refused", lambda: pm(smt="moneyline"), True)
        check("esports tag refused", lambda: pm(tags=["esports", "dota-2"]), True)
        check_msg("N5: sports tags alone (neutral question) refused by the tag rule",
                  lambda: pm(tags=["sports", "nba"], question="Will X happen by 2027?"), "sports market (tags")
        check("daily temperature market refused", lambda: pm(question="Highest temperature in Seoul on Dec 3?",
                                                          tags=["weather"]), True)
        check("other weather market (not temperature) accepted", lambda: pm(question="Will NYC get 10 inches of snow "
                                                                            "in January?", tags=["weather"])["planned"],
              False)
        check("one-sided book refused", lambda: pm(one_sided=True), True)
        check("adjusted spread 0.10 > 2 x band 0.07 refused (stray-order midpoint)", lambda: pm(half_spread="0.05"),
              True)
        check("touch levels below the minimum size: adjusted spread from deeper levels 0.08 > 0.07 -> refused",
              lambda: pm(lvl=10), True)
        check("no level of minimum size at all: adjusted midpoint undefined -> refused",
              lambda: pm(min_size="400"), True)

        def run_cfg(env, live, markets, minutes=None, end_h=24, wide=(), **over):
            c = cfg_obj(markets=[{"condition_id": c, "label": f"mk{i}", **({"wide_book": True} if i in wide else {})}
                                 for i, c in enumerate(markets)],
                        end_utc=utc(env.now() + end_h * 3600), **over)
            f = tmp / f"cfg-{uuid.uuid4().hex[:6]}.json"
            f.write_text(json.dumps(c))
            ns = argparse.Namespace(config=str(f), live=live, max_minutes=minutes, _env=env)
            r = cmd_run(ns)
            return getattr(ns, "_session", None), r

        def clean():
            for f in OUT_DIR.glob("*"):
                f.unlink()

        def recs(kind=None):
            rows = read_records(sorted(OUT_DIR.glob("*.jsonl")))
            return [r for r in rows if kind is None or r.get("type") == kind]

        cid = "0x" + "ab" * 32
        cid2 = "0x" + "cd" * 32

        # worst-case cap at planning
        clean()
        cids = ["0x" + f"{i:02x}" * 32 for i in (0xa1, 0xa2, 0xa3)]
        s3, _ = run_cfg(FakeEnv(client, False, T0, {c: spec(i, min_size="47") for i, c in enumerate(cids)}), False,
                        cids, minutes=3)
        mc = recs("market-check")
        expect("planning: 3 markets, minimum quotes 47 x 0.48 = 22.56 a side (worst case 22.56 each): first accepted; "
               "second and third refused by the worst-case cap (22.56 + 22.56 = 45.12 > 30), numbers in the record",
               len(s3.markets) == 1 and [r["verdict"] for r in mc] == ["accepted", "refused", "refused"]
               and all("worst-case cap" in r["reason"] and "45.12" in r["reason"] for r in mc[1:]),
               f"markets {len(s3.markets)}; {[r['reason'][:60] for r in mc]}")
        clean()
        s3, _ = run_cfg(FakeEnv(client, False, T0, {c: spec(i, created_at="2026-11-26T16:05:13.11064Z")
                                                    for i, c in enumerate(cids)}), False, cids, minutes=3)
        pl = recs("placed")
        fq = recs("first-quote")
        expect("planning: 3 markets, minimum quotes 9.60 a side: worst case 3 x 9.60 = 28.80 <= 30, all three quoted; "
               "no placed order with a session worst case above 30",
               len(s3.markets) == 3 and pl and max(D(r["worst_case"]) for r in pl) <= MAX_WORST_CASE_LOSS,
               f"markets {len(s3.markets)}, max worst case {max((D(r['worst_case']) for r in pl), default=None)}")
        expect("market age: createdAt recorded and age in hours at the first quote, once per market",
               len(fq) == 3 and all(r["created_at"] == "2026-11-26T16:05:13Z" for r in fq)
               and abs(fq[0]["age_h"] - round((T0 - datetime(2026, 11, 26, 16, 5, 13, tzinfo=timezone.utc).timestamp())
                                              / 3600, 2)) < 0.01, json.dumps(fq[:1]))
        bk_ = recs("book")
        expect("minute record: adjusted spread, band, own score, others' in-band score, in-band sides",
               bk_ and all(k in bk_[-1] for k in ("adj_spread", "band", "own_score", "others_score", "in_band"))
               and bk_[-1]["adj_spread"] == "0.02" and bk_[-1]["in_band"] == "both", json.dumps(bk_[-1])[:200])
        check("end_utc more than 50 h away refused",
              lambda: run_cfg(FakeEnv(client, False, T0, {cid: spec(1)}), False, [cid], end_h=51), True)
        # third review R4: asymmetric prices (the guide's example), so that max(Yes, No) and the full wm are pinned
        pa, pb = "0x" + "a7" * 32, "0x" + "b7" * 32
        clean()
        s3, _ = run_cfg(FakeEnv(client, False, T0, {pa: spec(40, min_size="20"),
                                                     pb: spec(41, min_size="30", mid="0.30")}), False, [pa, pb],
                        minutes=1)
        mc = recs("market-check")
        expect("planning, guide example: A mid 0.50 size 20 (9.60 a side) + B mid 0.30 size 30 (Yes 8.40, No 20.40: "
               "the No side counts) = 30.00 -> both accepted",
               len(s3.markets) == 2 and [r["verdict"] for r in mc] == ["accepted", "accepted"]
               and mc[-1]["worst_case_session"] == "30.00", str([(r["verdict"], r.get("worst_case_session")) for r in mc]))
        clean()
        s3, _ = run_cfg(FakeEnv(client, False, T0, {pa: spec(40, min_size="21"),
                                                     pb: spec(41, min_size="30", mid="0.30")}), False, [pa, pb],
                        minutes=1)
        mc = recs("market-check")
        expect("planning: A size 21 (10.08) + B's No side 20.40 = 30.48 > 30 -> B refused (only the No side is over: "
               "with Yes 8.40 it would fit)",
               len(s3.markets) == 1 and mc[-1]["verdict"] == "refused" and "30.48" in mc[-1]["reason"],
               str([(r["verdict"], r["reason"][:80]) for r in mc]))

        # ------------------------------------------------------------------ dry-run session
        clean()
        env = FakeEnv(client, False, T0, {cid: spec(1, mid_fn=lambda t: "0.50" if t < T0 + 300 else "0.56")})
        s, _ = run_cfg(env, False, [cid], minutes=10)
        placed = recs("placed")
        books = recs("book")
        expect("dry-run: nothing posted; both sides planned at 0.48 / 0.48 first",
               not env.posted and len(placed) >= 2 and {(r["side"], r["price"]) for r in placed[:2]} ==
               {("yes", "0.48"), ("no", "0.48")}, json.dumps([(r["side"], r["price"]) for r in placed[:4]]))
        expect("dry-run: re-quoted after the midpoint moved 0.50 -> 0.56 (Yes 0.54, No 0.42)",
               any(r["side"] == "yes" and r["price"] == "0.54" for r in placed)
               and any(r["side"] == "no" and r["price"] == "0.42" for r in placed),
               json.dumps([(r["side"], r["price"]) for r in placed]))
        expect("dry-run: one book/score record per minute with estimate, others' score and the book",
               9 <= len(books) <= 11 and all("est_minute" in r and "c_others" in r and r["book"]["bids"] for r in books)
               and D(books[1]["est_minute"]) > 0, f"{len(books)} records, est {books[1].get('est_minute')}")
        expect("dry-run: session ends at the end time with every quote cancelled",
               s.stop_reason == "configured end time reached" and not any(q.live for q in s.all_quotes()))

        # ------------------------------------------------------------------ live session basics
        urllib.request.urlopen = lambda *x, **k: _Resp(b'{"blocked": false, "country": "RS"}')
        clean()
        env = FakeEnv(client, True, T0, {cid: spec(1, mid_fn=lambda t: "0.50" if (t - T0) % 40 < 20 else "0.53")})
        s, _ = run_cfg(env, True, [cid], minutes=30)
        expect("live (fake): every order is a post-only BUY", env.posted and all(p[6] == "BUY" and p[7]
                                                                                   for p in env.posted))
        expect("live (fake): GTD expiration = placement + 840 s (<= 15 min)",
               all(p[4] - int(p[5]) == SIGNED_LIFE_S for p in env.posted),
               str(sorted({p[4] - int(p[5]) for p in env.posted})))
        times = defaultdict(list)
        for p in env.posted:
            times[p[1]].append(p[5])
        gaps = [b - a for ts in times.values() for a, b in zip(ts, ts[1:])]
        expect("live (fake): midpoint flips every 20 s -> re-quotes, never sooner than 30 s per market",
               gaps and min(gaps) >= MIN_REQUOTE_S and len(env.posted) > 4, f"{len(env.posted)} posts, min gap "
               f"{min(gaps) if gaps else None}")
        expect("live (fake): never two live orders on one token (cancel confirmed before the new one); none left",
               env.max_live_per_token == 1 and s.total_resting() == 0 and not env.live_orders(),
               f"max live per token {env.max_live_per_token}")
        clean()
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=40)
        per_tok = defaultdict(list)
        for p in env.posted:
            per_tok[p[1]].append(p[5])
        expect("live (fake): steady midpoint -> each order refreshed after 660 s, before its GTD end",
               all(len(v_) >= 3 and all(660 <= b - a <= 700 for a, b in zip(v_, v_[1:])) for v_ in per_tok.values()),
               str({k[-3:]: [int(b - a) for a, b in zip(v_, v_[1:])] for k, v_ in per_tok.items()}))

        # ------------------------------------------------------------------ fills
        clean()
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        env.fill_rules = [(cid, "yes", 120, 20)]
        s, _ = run_cfg(env, True, [cid], minutes=30)
        yes_posts = [p for p in env.posted if p[1] == tok(1, "yes")]
        no_posts = [p for p in env.posted if p[1] == tok(1, "no")]
        fills = recs("fill")
        end = recs("session-end")[-1]
        expect("fill on Yes: recorded with time and cost; Yes never quoted again; No still quoted",
               len(yes_posts) == 1 and len(no_posts) >= 2 and len(fills) == 1 and fills[0]["side"] == "yes"
               and D(fills[0]["cost"]) == Decimal("9.60"), f"yes posts {len(yes_posts)} no posts {len(no_posts)}")
        expect("fill: position reported at the end, not sold (no SELL ever signed)",
               end["positions"] and end["positions"][0]["side"] == "yes" and end["positions"][0]["shares"] == "20"
               and all(p[6] == "BUY" for p in env.posted), json.dumps(end["positions"]))
        clean()
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        env.fill_rules = [(cid, "no", 100, 7)]
        s, _ = run_cfg(env, True, [cid], minutes=20)
        no_posts = [p for p in env.posted if p[1] == tok(1, "no")]
        no_ids = [p[0] for p in no_posts]
        expect("partial fill (7 of 20) on No: remainder cancelled at once, No side not re-armed",
               len(no_posts) == 1 and any(i == no_ids[0] for _, i in env.cancel_log)
               and env.orders[no_ids[0]]["status"] == "CANCELED"
               and min(t for t, i in env.cancel_log if i == no_ids[0]) <= T0 + 100 + 2 * CYCLE_S,
               f"no posts {len(no_posts)}")

        # loss stop
        clean()
        lcid = "0x" + "ef" * 32
        env = FakeEnv(client, True, T0, {lcid: spec(2, min_size="57", mid_fn=lambda t: "0.50" if t < T0 + 200
                                                     else "0.15")})
        env.fill_rules = [(lcid, "yes", 50, 57)]
        s, _ = run_cfg(env, True, [lcid], minutes=60)
        expect("loss stop: Yes 57 sh @ 0.48 (27.36) marked at mid 0.15 -> loss 18.81 < 20: no stop yet",
               "loss stop" not in s.stop_reason, s.stop_reason)
        clean()
        lcid2 = "0x" + "e1" * 32

        def drop(t):
            return "0.50" if t < T0 + 200 else "0.05"
        env = FakeEnv(client, True, T0, {lcid: spec(2, min_size="30", mid_fn=drop),
                                         lcid2: spec(3, min_size="30", mid_fn=drop)})
        env.fill_rules = [(lcid, "yes", 50, 30), (lcid2, "yes", 50, 30)]
        s, _ = run_cfg(env, True, [lcid, lcid2], minutes=60)
        expect("loss stop: Yes filled in 2 markets (2 x 14.40), midpoint falls to 0.05 -> loss 25.80 >= 20 (and < 30, "
               "the old stop): cancel all and exit", "loss stop" in s.stop_reason and "25.80" in s.stop_reason
               and len(s.markets) == 2 and not env.live_orders()
               and env.t < T0 + 300, f"{s.stop_reason} at +{env.t - T0:.0f} s")
        # review M2 / S2: same fills, then the Yes books lose their bids (asks only at 0.03): no midpoint
        clean()

        def crash_mid(t):
            return "0.50" if t < T0 + 200 else "0.03"

        def crash_shape(t):
            return "normal" if t < T0 + 200 else "asks_only"
        env = FakeEnv(client, True, T0, {lcid: spec(2, min_size="30", mid_fn=crash_mid, shape_fn=crash_shape),
                                         lcid2: spec(3, min_size="30", mid_fn=crash_mid, shape_fn=crash_shape)})
        env.fill_rules = [(lcid, "yes", 50, 30), (lcid2, "yes", 50, 30)]
        s, _ = run_cfg(env, True, [lcid, lcid2], minutes=60)
        end = recs("session-end")[-1]
        expect("S2: Yes books become asks-only at 0.03 -> marked at the Yes best bid (none: 0), not the old "
               "midpoint 0.50 -> loss stop, everything cancelled",
               "loss stop" in s.stop_reason and not env.live_orders() and env.t < T0 + 260
               and all("best bid" in r["mark_how"] and r["mark"] == "0" for r in end["positions"]),
               f"{s.stop_reason} at +{env.t - T0:.0f} s; {[r['mark_how'] for r in end['positions']]}")
        # S3: same fills, both markets retired at the 30-min re-check (off the reward list), then price falls
        clean()

        def late_drop(t):
            return "0.50" if t < T0 + 1900 else "0.05"
        env = FakeEnv(client, True, T0, {lcid: spec(2, min_size="30", mid_fn=late_drop,
                                                    listed_fn=lambda t: t < T0 + 1700),
                                         lcid2: spec(3, min_size="30", mid_fn=late_drop,
                                                     listed_fn=lambda t: t < T0 + 1700)})
        env.fill_rules = [(lcid, "yes", 50, 30), (lcid2, "yes", 50, 30)]
        s, _ = run_cfg(env, True, [lcid, lcid2], minutes=60)
        expect("S3: both markets retired at the re-check, then the midpoint falls to 0.05 -> retired markets' books "
               "still read for the held positions -> loss stop (25.80 >= 20)",
               len(recs("retire")) == 2 and "loss stop" in s.stop_reason and T0 + 1900 <= env.t < T0 + 1960
               and not env.live_orders(), f"retired {len(recs('retire'))}; {s.stop_reason} at +{env.t - T0:.0f} s")
        # held position with no fresh mark for > MAX_MARK_AGE_S -> stop
        sm = Session(cfg, FakeEnv(client, True, T0, {}), True, [], T0 + 3600)
        mm = Mkt(cid, "held", {"size": Decimal(20)})
        mm.quotes = [Quote("km", cid, "yes", "1", Decimal("0.48"), Decimal(20), Decimal("0.5"), T0, 0,
                           status="posted", closed=True, matched=Decimal(20))]
        mm.mark, mm.mark_how, mm.mark_t = {"yes": Decimal("0.5"), "no": Decimal("0.5")}, "adjusted midpoint", T0
        sm.markets = [mm]
        sm.env.t = T0 + MAX_MARK_AGE_S
        sm.check_marks()
        ok_before = not sm.stopping
        sm.env.t = T0 + MAX_MARK_AGE_S + 1
        sm.check_marks()
        expect(f"held position: mark {MAX_MARK_AGE_S} s old -> no stop; older -> stop (loss stop cannot value it)",
               ok_before and sm.stopping and "no book read" in sm.stop_reason, sm.stop_reason)

        # caps on constructed states. check_caps order: per-order, per-market, all resting, filled, worst case, loss
        # stop, daily placements; each refusal names its cap, so a removed or raised check changes the message.
        P = Decimal

        def qq(k, c, side, price, size, **kw):
            return Quote(k, c, side, "1" if side == "yes" else "2", P(price), P(size), P("0.5"), T0, 0, **kw)

        def filled_q(k, c, side, price, size):
            return qq(k, c, side, price, size, status="posted", closed=True, matched=P(size))
        half = {"yes": P("0.5"), "no": P("0.5")}
        s_ = Session(cfg, FakeEnv(client, True, T0, {}), True, [], T0 + 3600)
        m_, m2_ = Mkt(cid, "x", {"size": P(20)}), Mkt(cid2, "y", {"size": P(20)})
        m_.mark = m2_.mark = half
        m_.quotes = [qq("r1", cid, "yes", "0.50", 54, status="posted")]                       # resting 27
        s_.markets = [m_]
        check_msg("per-order cap: 30.01 refused", lambda: s_.check_caps(Mkt("c9", "r", {}), P("30.01")),
                  "per-order cap")
        check_msg("per-market cap: resting 27 + 28.01 > 55 refused", lambda: s_.check_caps(m_, P("28.01"), "no"),
                  "per-market cap")
        m_.quotes.append(qq("r2", cid, "no", "0.50", 54, status="posted"))                    # resting 54
        s_.markets = [m_, m2_]
        check_msg("all-markets resting cap 60: resting 54 + new 6.01 = 60.01 refused",
                  lambda: s_.check_caps(m2_, P("6.01"), "yes"), "all markets resting")
        # filled cap 60: Yes 15 / No 15 bought in m_, Yes 15 / No 12.50 in m2_: filled 57.50, worst case 15 + 15 = 30
        m_.quotes = [filled_q("f1", cid, "yes", "0.50", 30), filled_q("f2", cid, "no", "0.50", 30)]
        m2_.quotes = [filled_q("f3", cid2, "yes", "0.50", 30), filled_q("f4", cid2, "no", "0.50", 25)]
        check("filled cap: filled 57.50 + new No 2.50 = 60 (worst case exactly 30) accepted",
              lambda: s_.check_caps(m2_, P("2.50"), "no"), False)
        check_msg("filled cap: filled 57.50 + new 2.51 = 60.01 > 60 refused",
                  lambda: s_.check_caps(m2_, P("2.51"), "no"), "filled cap")
        m_.quotes = [qq("f5", cid, "yes", "0.50", 54, status="posted"), qq("f6", cid, "no", "0.50", 54, status="posted")]
        m2_.quotes = [filled_q("f7", cid2, "yes", "0.50", 2)]
        check_msg("filled cap counts resting as if filled: filled 1 + resting 54 + new 5.50 = 60.50 > 60 refused",
                  lambda: s_.check_caps(m2_, P("5.50"), "no"), "filled cap")
        # worst-case cap 30
        m_.quotes = [filled_q("w1", cid, "yes", "0.50", 50)]                                    # Yes bought for 25
        s_.markets = [m_]
        check("worst case: Yes bought for 25 + a new No order of 25 in the same market -> max(25, 25) = 25 accepted "
              "(if Yes loses, the No shares cannot)", lambda: s_.check_caps(m_, P("25"), "no"), False)
        check("worst case: Yes 25 + new Yes 5.00 = 30 accepted", lambda: s_.check_caps(m_, P("5"), "yes"), False)
        check_msg("worst case: Yes 25 + new Yes 5.01 = 30.01 > 30 refused", lambda: s_.check_caps(m_, P("5.01"), "yes"),
                  "worst-case cap")
        m3_ = Mkt("0x" + "3c" * 32, "z", {"size": P(20)})
        m_.quotes = [filled_q("w2", cid, "yes", "0.40", 40)]                                    # 16, then retired
        m_.retired, m_.mark = "not on the reward list", {"yes": P("0.40"), "no": P("0.60")}
        m2_.quotes = [qq("w3", cid2, "no", "0.50", 20, status="post-error")]                   # unknown outcome: 10
        s_.markets = [m_, m2_, m3_]
        expect("worst case: a post-error order with unknown outcome counts in full (resting and, worse, filled)",
               m2_.worst_case() == 10 and s_.worst_case() == 26, f"{m2_.worst_case()} / {s_.worst_case()}")
        check("worst case: retired market's Yes 16 + other market's unknown order 10 + new 4.00 in a third = 30 accepted",
              lambda: s_.check_caps(m3_, P("4"), "yes"), False)
        check_msg("worst case: ... + new 4.01 = 30.01 refused (retired market and unknown order both counted)",
                  lambda: s_.check_caps(m3_, P("4.01"), "yes"), "worst-case cap")
        # N3: the loss stop is checked before every new order
        s_.markets = [m_, m3_]
        m_.mark = {"yes": P("0"), "no": P("1")}                                                # Yes 40 sh: loss 16
        check("loss stop before an order: loss 16 < 20 -> accepted", lambda: s_.check_caps(m3_, P("1"), "yes"), False)
        m_.quotes = [filled_q("w4", cid, "yes", "0.50", 40)]                                    # cost 20, mark 0
        check_msg("loss stop before an order (review N3): loss 20.00 >= 20 -> refused",
                  lambda: s_.check_caps(m3_, P("1"), "yes"), "loss stop")
        sn3 = Session(cfg, FakeEnv(client, False, T0, {}), False, [], T0 + 3600)
        mn3 = Mkt(cid2, "n3", {"size": P(20), "yes_token": "1", "no_token": "2"})
        sn3.markets = [m_, mn3]
        expect("R4/N3: place() refused by the loss stop begins the stop itself, nothing placed",
               sn3.place(mn3, "yes", P("0.05"), P("0.5")) is None and sn3.stopping
               and sn3.stop_reason.startswith("loss stop") and not mn3.quotes, sn3.stop_reason)
        m_.retired = ""
        s_.markets = []
        STOP_FILE.write_text("")
        check("STOP file -> order refused", lambda: s_.check_caps(Mkt("c5", "v", {}), P("1")), True)
        STOP_FILE.unlink()
        s_.env.t = T0 + 3601
        check("end time passed -> order refused", lambda: s_.check_caps(Mkt("c6", "u", {}), P("1")), True)

        # daily placement cap from earlier files
        clean()
        d0 = day_of(T0)
        with open(OUT_DIR / f"exp-rewards-old-{d0.replace('-', '')}.jsonl", "w") as f:
            for i in range(MAX_DAY_PLACEMENTS):
                f.write(json.dumps({"type": "placed", "day": d0, "key": f"k{i}"}) + "\n")
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=5)
        expect("2,000 placements already today (live files) -> nothing posted, session stops",
               not env.posted and "placements already today" in s.stop_reason, s.stop_reason)
        clean()
        s_.day_counts = {d0: MAX_DAY_PLACEMENTS - 1}
        s_.env.t, s_.markets = T0, []
        check("1,999 placements today -> one more accepted",
              lambda: s_.check_caps(Mkt("c7", "t", {}), Decimal("1")), False)
        s_.day_counts = {d0: MAX_DAY_PLACEMENTS}
        check("2,000 placements today -> refused", lambda: s_.check_caps(Mkt("c8", "s", {}), Decimal("1")), True)

        # session length: constant cap on the engine itself
        s4 = Session(cfg, FakeEnv(client, False, T0, {}), False, [], T0 + 10 * 86400)
        expect("session end is capped at start + 50 h whatever end time is passed",
               s4.end_ts == T0 + MAX_SESSION_S, utc(s4.end_ts))

        # ------------------------------------------------------------------ stop conditions
        clean()

        class StopMid(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 200 and not STOP_FILE.exists():
                    STOP_FILE.write_text("")
        env = StopMid(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=30)
        STOP_FILE.unlink()
        expect("STOP file mid-session: all resting orders cancelled at once, no order after it, exit",
               "STOP" in s.stop_reason and not env.live_orders() and all(p[5] < T0 + 200 for p in env.posted)
               and max(t for t, _ in env.cancel_log) < T0 + 200 + CYCLE_S + 1, s.stop_reason)
        STOP_FILE.write_text("")
        check("STOP file present at start -> refused",
              lambda: run_cfg(FakeEnv(client, True, T0, {cid: spec(1)}), True, [cid], minutes=5), True)
        STOP_FILE.unlink()

        clean()
        urllib.request.urlopen = lambda *x, **k: _Resp(b'{"blocked": true, "country": "US"}')
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        check("geoblock blocked -> session refused before the first post",
              lambda: run_cfg(env, True, [cid], minutes=5), True)
        expect("  ... nothing posted", not env.posted)
        urllib.request.urlopen = real_urlopen                 # network dead in the selftest: check fails
        check("geoblock unreachable -> refused", smoke.geoblock_or_refuse, True)
        clean()

        class GeoLater(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + GEO_EVERY_S - 30:
                    urllib.request.urlopen = lambda *x, **k: _Resp(b'{"blocked": true, "country": "US"}')
        urllib.request.urlopen = lambda *x, **k: _Resp(b'{"blocked": false, "country": "RS"}')
        env = GeoLater(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=60)
        expect("geoblock turns blocked mid-session (30-min re-check) -> stop, everything cancelled",
               "geoblock" in s.stop_reason and not env.live_orders(), s.stop_reason)
        urllib.request.urlopen = lambda *x, **k: _Resp(b'{"blocked": false, "country": "RS"}')

        clean()

        class ApiDown(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 150:
                    self.book_fails = True
        env = ApiDown(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=30)
        expect("repeated API errors (book reads fail) -> stop, orders cancelled",
               "exchange calls failed" in s.stop_reason and not env.live_orders(), s.stop_reason)
        clean()

        class AllDown(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 150:
                    self.book_fails = True
                    self.cancel_fails = True

            def order_state(self, oid):
                if self.t >= T0 + 150:
                    raise ConnectionError("simulated")
                return super().order_state(oid)
        env = AllDown(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=30)
        expect("every exchange call failing -> stop after 10 in a row; orders reported not confirmed closed",
               "failed in a row" in s.stop_reason and len(env.live_orders()) == 2, s.stop_reason)

        clean()

        class Jump(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if T0 + 120 <= self.t < T0 + 131:
                    self.t += 3600                    # wall clock jumps, monotonic does not
        env = Jump(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=600)
        expect("clock jump of +3600 s -> stop, orders cancelled", "clock jumped" in s.stop_reason
               and not env.live_orders(), s.stop_reason)
        clean()

        class Pause(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if T0 + 120 <= self.t < T0 + 131:
                    self.t += 600
                    self.m += 600                     # machine asleep: both clocks move
        env = Pause(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=600)
        expect("loop paused 600 s (sleep) -> stop", "paused" in s.stop_reason and not env.live_orders(),
               s.stop_reason)

        clean()
        env = FakeEnv(client, True, T0, {cid: spec(1)}, balance="19.00")
        check("balance 19.00 < worst-case resting 19.20 -> refused at start",
              lambda: run_cfg(env, True, [cid], minutes=5), True)
        clean()

        class BalDrop(FakeEnv):
            def balance(self):
                return D("500") if self.t < T0 + 200 else D("5")
        env = BalDrop(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=30)
        expect("balance falls below the resting notional mid-session -> stop", "balance" in s.stop_reason
               and not env.live_orders(), s.stop_reason)

        # review minor 1: local vs exchange clock
        clean()
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        env.offset = 600.0
        check_msg("local clock 600 s off the exchange clock -> refused before the first order",
                  lambda: run_cfg(env, True, [cid], minutes=5), "exchange clock")
        expect("  ... nothing posted", not env.posted)
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        env.offset = -30.0
        s, _ = run_cfg(env, True, [cid], minutes=3)
        expect("clock offset -30 s (at the limit) accepted", env.posted and "clock" not in s.stop_reason,
               s.stop_reason)

        class TimeDown(FakeEnv):
            def server_offset(self):
                raise ConnectionError("simulated")
        env = TimeDown(client, True, T0, {cid: spec(1)})
        check_msg("exchange clock unreadable at the start -> refused", lambda: run_cfg(env, True, [cid], minutes=5),
                  "clock unreadable")
        clean()

        class Drift(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 100:
                    self.offset = 45.0
        env = Drift(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=60)
        expect("clock offset grows to +45 s mid-session -> stop at the 30-min re-check, everything cancelled",
               "exchange clock" in s.stop_reason and not env.live_orders()
               and T0 + SERVER_TIME_EVERY_S <= env.t < T0 + SERVER_TIME_EVERY_S + 60, s.stop_reason)

        # review minor 7: SIGTERM (kill) and SIGHUP (terminal closed) shut down like Ctrl+C
        import signal as _signal
        for sig in (_signal.SIGTERM, _signal.SIGHUP):
            clean()

            class Killed(FakeEnv):
                def sleep(self, s, _sig=sig):
                    super().sleep(s)
                    if self.t >= T0 + 100 and not getattr(self, "sent", False):
                        self.sent = True
                        os.kill(os.getpid(), _sig)
            before = _signal.getsignal(sig)
            env = Killed(client, True, T0, {cid: spec(1)})
            s, r = run_cfg(env, True, [cid], minutes=30)
            expect(f"{_signal.Signals(sig).name} mid-session -> shutdown: every order cancelled, exit code 130, "
                   f"handler restored", r == 130 and env.posted and not env.live_orders()
                   and "SIGTERM" in s.stop_reason and _signal.getsignal(sig) == before, f"{s.stop_reason} rc {r}")
        # third review R4: the SIGTERM/SIGHUP handler itself ignores SIGINT from the moment it fires
        sigint_before = _signal.getsignal(_signal.SIGINT)
        rst = install_stop_signals()
        h_after = None
        try:
            os.kill(os.getpid(), _signal.SIGTERM)
            time.sleep(0.05)
        except KeyboardInterrupt:
            h_after = _signal.getsignal(_signal.SIGINT)
        finally:
            rst()
        expect("R4: SIGTERM handler: SIGINT ignored as soon as it fires (before any shutdown code); restored after",
               h_after == _signal.SIG_IGN and _signal.getsignal(_signal.SIGINT) == sigint_before, str(h_after))

        # cancel never confirmed: no second order on the side, stays counted as resting
        clean()

        class CancelNoop(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 100:
                    self.cancel_fails = True
        env = CancelNoop(client, True, T0, {cid: spec(1, mid_fn=lambda t: "0.50" if t < T0 + 150 else "0.56")})
        s, _ = run_cfg(env, True, [cid], minutes=10)
        expect("cancel never confirmed after a midpoint move: no new order placed (never 2 per side), "
               "reported STILL LIVE, counted as resting",
               len(env.posted) == 2 and len(env.live_orders()) == 2 and s.total_resting() == Decimal("19.20"),
               f"posts {len(env.posted)}, live {len(env.live_orders())}, resting {s.total_resting()}")

        # post errors: adopted when found, written off as filled when absent; 4xx rejected
        clean()

        class PostErrRests(FakeEnv):
            def post(self, signed):
                FakeEnv.post(self, signed)                 # the exchange got it
                raise TimeoutError("read timed out after the request was sent")
        env = PostErrRests(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=3)
        expect("post error, order rests: found in open orders, id taken, cancelled at the end",
               len(recs("adopted")) == 2 and not env.live_orders() and not recs("fill"),
               f"adopted {len(recs('adopted'))}")
        clean()

        class PostErrGone(FakeEnv):
            def post(self, signed):
                raise TimeoutError("read timed out")
        env = PostErrGone(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=5)
        f_ = recs("fill")
        expect("post error, order absent: counted as fully filled (worst case), side never re-armed",
               len(f_) == 2 and all("assumed" in r["how"] for r in f_) and s.session_filled() == Decimal("19.20"),
               f"fills {len(f_)}, filled {s.session_filled()}")
        expect("post errors feed the 10-minute error window like other API errors (review minor 5)",
               len(s.api_fail_times) == 2, f"{len(s.api_fail_times)} in the window")
        clean()

        # review M1 / S1: post times out after the exchange stored the order; open_orders (and books) fail until
        # the session stops on 10 errors in a row; the API is back during the shutdown retries
        class S1(PostErrRests):
            def __init__(self, *x, **k):
                super().__init__(*x, **k)
                self.down = False

            def sleep(self, s):
                super().sleep(s)
                if s == CANCEL_RETRY_S:
                    self.down, self.book_fails, self.oo_fails = False, False, False   # API back during shutdown
                elif self.t >= T0 + 5 and not self.down and self.t < T0 + 100:
                    self.down, self.book_fails, self.oo_fails = True, True, True
        env = S1(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=30)
        ad = recs("adopted")
        expect("S1: post errors, open orders unreadable until the stop (10 in a row); adopted in the shutdown "
               "retries AND cancelled: no live order after exit",
               "in a row" in s.stop_reason and len(ad) == 2 and not env.live_orders()
               and all(q.cancelled for q in s.all_quotes()),
               f"{s.stop_reason}; adopted {len(ad)}, live after exit {len(env.live_orders())}")
        clean()

        class S1b(PostErrRests):                        # open orders unreadable until a STOP file; then fine
            def open_orders(self, c):
                if T0 + 1 <= self.t < T0 + 100:          # the live start check at T0 still works
                    raise ConnectionError("simulated")
                return super().open_orders(c)

            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 100 and not STOP_FILE.exists():
                    STOP_FILE.write_text("")
        env = S1b(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=30)
        STOP_FILE.unlink()
        expect("S1b: post-error orders first found by the final reconcile are cancelled before exit",
               "STOP" in s.stop_reason and len(recs("adopted")) == 2 and not env.live_orders(),
               f"live after exit {len(env.live_orders())}")
        clean()
        from polymarket.errors import RequestRejectedError

        class _PostStub:
            def post_order(self, signed):
                raise RequestRejectedError(f"order crosses book (maker {client.wallet})", status=400,
                                           code="INVALID_ORDER")

        class Rej(FakeEnv):
            def post(self, signed):
                return RealEnv(_PostStub(), True).post(signed)
        env = Rej(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=2)
        o_ = [r for r in recs("order") if r["status"] == "rejected"]
        expect("HTTP 400 rejection: recorded rejected, not counted, wallet redacted in the record",
               o_ and s.session_filled() == 0 and s.total_resting() == 0
               and all(x[2:] not in json.dumps(o_).lower() for x in addrs), o_[0]["reason"] if o_ else "")

        clean()
        env = Rej(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=20)
        expect("rejections repeated (30 in 10 min) -> stop like API errors, long before the end time",
               "rejected in 10 minutes" in s.stop_reason and env.t < T0 + 600, f"{s.stop_reason} at +{env.t - T0:.0f} s")
        clean()

        class Stray(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if T0 + 60 <= self.t < T0 + 61:
                    self.orders["0x" + "22" * 32] = {"token": tok(1, "no"), "price": D("0.20"), "size": D(20),
                                                     "exp": 0, "t": self.t, "status": "LIVE", "matched": D(0)}
        env = Stray(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=5)
        sid = "0x" + "22" * 32
        expect("another open order appears on the market's tokens: cancelled within a minute, in the session, not only "
               "at the end (review N2; one runner per account)",
               env.orders[sid]["status"] == "CANCELED" and len(recs("stray")) == 1 and not env.live_orders()
               and min(t for t, i in env.cancel_log if i == sid) < T0 + 130,
               f"cancelled at +{min((t for t, i in env.cancel_log if i == sid), default=0) - T0:.0f} s")
        clean()

        class StrayStuck(Stray):                        # the stray's cancel is never confirmed
            def cancel(self, ids):
                self.tries = getattr(self, "tries", 0) + (sid in ids)
                return FakeEnv.cancel(self, [i for i in ids if i != sid])
        env = StrayStuck(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=5)
        expect("stray whose cancel is never confirmed: tried every minute and at the shutdown (5 tries), recorded once "
               "(review N6)", len(recs("stray")) == 1 and getattr(env, "tries", 0) >= 5,
               f"records {len(recs('stray'))}, cancel tries {getattr(env, 'tries', 0)}")

        # worst-case cap at run time: two markets, the second market's order refused
        clean()
        wc1, wc2 = "0x" + "d1" * 32, "0x" + "d2" * 32
        env = FakeEnv(client, True, T0, {wc1: spec(20, min_size="30"),
                                         wc2: spec(21, min_size="30",
                                                   mid_fn=lambda t: "0.50" if t < T0 + 100 else "0.62")})
        s, _ = run_cfg(env, True, [wc1, wc2], minutes=10)
        sk = [r for r in recs("skip") if "worst-case cap" in r["reason"]]
        pl = recs("placed")
        expect("two markets, worst case 14.40 + 14.40 = 28.80 at the start; market 2's midpoint moves to 0.62: its new "
               "Yes order 30 x 0.60 = 18.00 would make the session's worst case 32.40 > 30 -> not placed, said in the "
               "record; its No order (10.80) is placed; no placed order ever had a worst case above 30",
               len(s.markets) == 2 and sk and all(r["cid"] == wc2 and r["side"] == "yes" for r in sk)
               and "32.40" in sk[0]["reason"]
               and not any(r["cid"] == wc2 and r["side"] == "yes" and r["price"] == "0.60" for r in pl)
               and any(r["cid"] == wc2 and r["side"] == "no" and r["price"] == "0.36" for r in pl)
               and max(D(r["worst_case"]) for r in pl) <= MAX_WORST_CASE_LOSS and not env.live_orders(),
               f"skips {len(sk)}: {sk[0]['reason'][:120] if sk else ''}")

        # review N1: post-error orders placed just before the market is retired, open orders unreadable in that cycle
        clean()

        class N1(FakeEnv):
            def post(self, signed):
                r = FakeEnv.post(self, signed)
                if self.t >= T0 + 1780:
                    raise TimeoutError("read timed out after the request was sent")
                return r

            def open_orders(self, c):
                if T0 + 1795 <= self.t < T0 + 1805:
                    raise ConnectionError("simulated")
                return super().open_orders(c)
        env = N1(client, True, T0, {cid: spec(1, mid_fn=lambda t: "0.50" if t < T0 + 1785 else "0.54",
                                              listed_fn=lambda t: t < T0 + 1795)})
        s, _ = run_cfg(env, True, [cid], minutes=40)
        ad = recs("adopted")
        ct = [t for t, i in env.cancel_log if i in {r["order_id"] for r in ad}]
        expect("N1: post-error orders of a market retired in the same minute are found by the retired market's "
               "reconcile and cancelled within a minute, not left until the shutdown",
               len(recs("retire")) == 1 and len(ad) == 2 and ct and max(ct) < T0 + 1840 and env.t >= T0 + 2390
               and not env.live_orders(), f"adopted {len(ad)}, cancelled at {[int(t - T0) for t in ct]}")

        # review N2: the exchange stores the order but lists it only 25 s later
        clean()

        class LateList(FakeEnv):
            def post(self, signed):
                FakeEnv.post(self, signed)
                raise TimeoutError("read timed out after the request was sent")

            def open_orders(self, c):
                return [o for o in super().open_orders(c) if self.t - self.orders[o["id"]]["t"] >= 25]
        env = LateList(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=3)
        expect("N2: post-error order listed only 25 s late: not written off as filled on the first read; adopted, "
               "cancelled at the end, no assumed fill",
               len(recs("adopted")) == 2 and not recs("fill") and s.session_filled() == 0 and not env.live_orders(),
               f"adopted {len(recs('adopted'))}, fills {len(recs('fill'))}")

        # third review R4: the N2 spacing is pinned (listed 40 s late: 3 reads 10 s apart would write it off)
        clean()

        class LateList40(LateList):
            def open_orders(self, c):
                return [o for o in FakeEnv.open_orders(self, c) if self.t - self.orders[o["id"]]["t"] >= 40]
        env = LateList40(client, True, T0, {cid: spec(1)})
        s, _ = run_cfg(env, True, [cid], minutes=3)
        expect("R4/N2: post-error order listed 40 s late: reads counted only 30 s apart (ABSENT_GAP_S), so it is "
               "adopted, not written off by three reads 10 s apart",
               len(recs("adopted")) == 2 and not recs("fill") and not env.live_orders(),
               f"adopted {len(recs('adopted'))}, fills {len(recs('fill'))}")

        # third review R2: at the stop, a post-error order listed only after 120 s is not written off after one read
        clean()

        class LateList120(LateList):
            def open_orders(self, c):
                self.oo_reads = getattr(self, "oo_reads", 0) + 1
                return [o for o in FakeEnv.open_orders(self, c) if self.t - self.orders[o["id"]]["t"] >= 120]
        env = LateList120(client, True, T0, {cid: spec(1)})
        s, r = run_cfg(env, True, [cid], minutes=1)
        se = recs("session-end")[-1]
        fl = recs("fill")
        expect("R2: post-error orders still unlisted at the stop: open orders read in every shutdown retry, then "
               "counted as filled (record says it may still rest) and named as NOT confirmed closed in the session end",
               len(se["still_live"]) == 2 and len(fl) == 2 and all(f_.get("maybe_live") for f_ in fl)
               and env.oo_reads >= CANCEL_RETRIES and s.worst_case() == P("9.60"),
               f"still_live {len(se['still_live'])}, fills {len(fl)}, open-orders reads {env.oo_reads}")

        # third review R3 (+ R4 nit): a stop signal while the POST is in flight
        clean()
        import signal as _sig

        class IntPost(LateList120):
            def post(self, signed):
                FakeEnv.post(self, signed)
                self.interrupted = True
                raise KeyboardInterrupt

            def now(self):
                if getattr(self, "interrupted", False) and not hasattr(self, "sigint_at_stop"):
                    self.sigint_at_stop = _sig.getsignal(_sig.SIGINT)
                return self.t
        env = IntPost(client, True, T0, {cid: spec(1)})
        s, r = run_cfg(env, True, [cid], minutes=5)
        se = recs("session-end")[-1]
        expect("R3: KeyboardInterrupt during the POST: the quote counts as unknown (worst case 20 x 0.48 = 9.60, not 0), open "
               "orders are read for it, and the session end names it as NOT confirmed closed; rc 130",
               r == 130 and len(se["still_live"]) == 1 and s.worst_case() == P("9.60") and env.oo_reads >= 1,
               f"rc {r}, still_live {se['still_live']}, worst {s.worst_case()}")
        expect("R4 nit: after the interrupt, Ctrl+C is ignored before begin_stop writes its record",
               getattr(env, "sigint_at_stop", None) == _sig.SIG_IGN, str(getattr(env, "sigint_at_stop", None)))

        # third review R1: the worst-case cap covers all live runs together
        clean()
        cr = OUT_DIR / "exp-rewards-zz-20270101.jsonl"
        cx = "0x" + "e1" * 32
        lines = [
            {"type": "placed", "mode": "live", "key": "k1", "cid": cx, "side": "yes", "notional": "10", "size": "20"},
            {"type": "order", "mode": "live", "key": "k1", "status": "posted"},                    # fate unknown: 10
            {"type": "placed", "mode": "live", "key": "k2", "cid": cx, "side": "no", "notional": "9", "size": "20"},
            {"type": "order", "mode": "live", "key": "k2", "status": "rejected"},                  # terminal: 0
            {"type": "placed", "mode": "live", "key": "k3", "cid": cx, "side": "no", "notional": "8", "size": "20"},
            {"type": "fill", "mode": "live", "key": "k3", "cid": cx, "side": "no", "cost": "3", "total": "7"},
            {"type": "cancel", "mode": "live", "key": "k3", "closed": True},                       # filled 3
            {"type": "placed", "mode": "live", "key": "k4", "cid": cx, "side": "yes", "notional": "5", "size": "10"},
            {"type": "fill", "mode": "live", "key": "k4", "cid": cx, "side": "yes", "cost": "2", "total": "4"},
        ]                                                                                         # k4 open: 5 in all
        cx2 = "0x" + "e2" * 32
        lines += [                                                                                # fourth review F2, F3
            {"type": "placed", "mode": "live", "key": "k5", "cid": cx2, "side": "no", "notional": "10", "size": "20"},
            {"type": "order", "mode": "live", "key": "k5", "status": "posted"},
            {"type": "cancel", "mode": "live", "key": "k5", "closed": False},                     # not confirmed: 10
            {"type": "placed", "mode": "live", "key": "k6", "cid": cx2, "side": "yes", "notional": "9", "size": "20"},
            {"type": "fill", "mode": "live", "key": "k6", "cid": cx2, "side": "yes", "cost": "4", "total": "8"},
            {"type": "order", "mode": "live", "key": "k6", "status": "closed-by-exchange", "closed": True},  # filled 4
        ]
        cr.write_text("".join(json.dumps(x) + "\n" for x in lines))
        (OUT_DIR / "exp-rewards-zz-20270101.dryrun.jsonl").write_text(json.dumps(
            {"type": "fill", "mode": "dry-run", "key": "d", "cid": cx, "side": "yes", "cost": "50"}) + "\n")
        ce = carried_exposure()
        expect("R1: carried exposure from earlier live records: unknown-fate order in full (10), partly filled open "
               "order in full (5, not 2 + 5), rejected 0, filled-then-cancelled at its fill cost (3); dry-run ignored",
               ce.get((cx, "yes")) == 15 and ce.get((cx, "no")) == 3, str(ce))
        expect("F2: a placed order (notional 10) whose cancel record says closed false is carried at 10 on its side",
               ce.get((cx2, "no")) == 10, str(ce.get((cx2, "no"))))
        expect("F3: an order closed by the exchange (`order` record, closed true) after filling 4 is carried at 4, not 9",
               ce.get((cx2, "yes")) == 4 and carried_worst(ce) == 15 + 10, str(ce.get((cx2, "yes"))))
        clean()
        r1a, r1b = "0x" + "f1" * 32, "0x" + "f2" * 32
        env = FakeEnv(client, True, T0, {r1a: spec(30, min_size="30")})
        env.fill_rules.append((r1a, "yes", 15, 30))
        s1, _ = run_cfg(env, True, [r1a], minutes=5)
        env2 = FakeEnv(client, True, T0 + 600, {r1a: spec(30, min_size="30",
                                                          mid_fn=lambda t: "0.50" if t < T0 + 700 else "0.55")})
        s2, _ = run_cfg(env2, True, [r1a], minutes=10)
        sk = [r for r in recs("skip") if r.get("session") == s2.session and "worst-case cap" in r["reason"]]
        pl2 = [r for r in recs("placed") if r.get("session") == s2.session]
        expect("R1: two live runs into one record folder: run 1 bought Yes 14.40; run 2 carries it (worst case 14.40 "
               "at its start), places Yes 14.40 (28.80), then its re-quote Yes 30 x 0.53 = 15.90 is refused because "
               "14.40 carried + 15.90 = 30.30 > 30 (without the carry it would fit)",
               s1.session_filled() == P("14.40") and s2.carried_other == 0 and s2.markets[0].carried["yes"] == P("14.40")
               and sk and "30.30" in sk[0]["reason"]
               and not any(r["side"] == "yes" and r["price"] == "0.53" for r in pl2)
               and max(D(r["worst_case"]) for r in pl2) <= MAX_WORST_CASE_LOSS + 0 and not env2.live_orders(),
               f"run1 filled {s1.session_filled()}, skips {len(sk)}: {sk[0]['reason'][:140] if sk else ''}")
        expect("R1: run 2's placed records include the carried 14.40 in their worst case",
               pl2 and all(D(r["worst_case"]) >= P("14.40") + D(r["notional"]) or r["side"] == "no" for r in pl2),
               str([(r["side"], r["worst_case"]) for r in pl2]))
        env3 = FakeEnv(client, True, T0 + 1800, {r1b: spec(31, min_size="30",
                                                           mid_fn=lambda t: "0.50" if t < T0 + 1900 else "0.55")})
        s3r, _ = run_cfg(env3, True, [r1b], minutes=10)
        sk3 = [r for r in recs("skip") if r.get("session") == s3r.session and "worst-case cap" in r["reason"]]
        expect("R1: run 3 quotes only another market: run 1's Yes 14.40 in the first market (run 2 bought nothing) is a "
               "constant term; run 3's re-quote Yes 30 x 0.53 = 15.90 is refused as 14.40 + 15.90 = 30.30 > 30",
               s3r.carried_other == P("14.40") and not s3r.markets[0].carried["yes"] and sk3
               and "30.30" in sk3[0]["reason"] and not env3.live_orders(),
               f"carried_other {s3r.carried_other}, skips {len(sk3)}")
        clean()
        env = FakeEnv(client, True, T0, {r1a: spec(30, min_size="30"), r1b: spec(31, min_size="30")})
        env.fill_rules += [(r1a, "yes", 15, 30), (r1b, "yes", 15, 30)]
        s1, _ = run_cfg(env, True, [r1a, r1b], minutes=5)
        env2 = FakeEnv(client, True, T0 + 600, {r1b: spec(31, min_size="30"), cid: spec(1, min_size="20")})
        check_msg("R1: run 1 bought Yes 14.40 in each of two markets (28.80); run 2 (one of them plus a new market) is "
                  "refused at the start: every minimum quote would pass 30 with the carried amount",
                  lambda: run_cfg(env2, True, [r1b, cid], minutes=5), "no market passed")
        mcr = [r for r in recs("market-check") if r["verdict"] == "refused" and "worst-case cap" in r["reason"]]
        expect("R1: ... the refusals name the carried amount (28.80 before, market not in the config counted too)",
               len(mcr) == 2 and all(r["worst_case_before"] == "28.80" for r in mcr), str([r["reason"][:90] for r in mcr]))
        clean()

        # review N5: the fallback mark takes our own resting remainder out of the bids
        sm2 = Session(cfg, FakeEnv(client, True, T0, {}), True, [], T0 + 3600)
        mk_ = Mkt(cid, "own", {"size": P(20)})
        qown = Quote("ko", cid, "yes", "1", P("0.48"), P(20), P("0.5"), T0, 0, status="posted", order_id="0x1",
                     matched=P(7))
        mk_.quotes, mk_.current["yes"] = [qown], qown
        sm2.set_mark(mk_, {"mid": None, "why": "book not two-sided"},
                     {"bids": [(P("0.48"), P(13))], "asks": []}, {"bids": [], "asks": []})
        expect("N5: one-sided book, only our own remainder (13 @ 0.48) bids for Yes: marked at 0, not at our own bid",
               mk_.mark["yes"] == 0, str(mk_.mark))

        # review N4: a second Ctrl+C during the shutdown is ignored
        clean()

        class CtrlC2(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 100 and not getattr(self, "sent", False):
                    self.sent = True
                    os.kill(os.getpid(), _signal.SIGINT)          # first Ctrl+C: stop

            def cancel(self, ids):
                if getattr(self, "sent", False) and not getattr(self, "sent2", False):
                    self.sent2 = True
                    os.kill(os.getpid(), _signal.SIGINT)          # second Ctrl+C while the orders are being cancelled
                return super().cancel(ids)
        before = _signal.getsignal(_signal.SIGINT)
        env = CtrlC2(client, True, T0, {cid: spec(1)})
        try:
            s, r = run_cfg(env, True, [cid], minutes=30)
            why = s.stop_reason
        except KeyboardInterrupt:
            r, why = None, "KeyboardInterrupt escaped the shutdown"
        expect("N4: Ctrl+C, then Ctrl+C again during the cancels: the second is ignored, every order cancelled, exit 130, "
               "Ctrl+C handler restored", r == 130 and getattr(env, "sent2", False) and env.posted
               and not env.live_orders() and _signal.getsignal(_signal.SIGINT) == before, f"{why} rc {r}")

        # fourth review F1: Ctrl+C, then SIGHUP or SIGTERM during the cancels (the operator closes the terminal window
        # while "stop retry" runs); and a first SIGTERM during the shutdown of the error branch
        stop_sigs = (_signal.SIGINT, _signal.SIGTERM, _signal.SIGHUP)
        for sig in (_signal.SIGHUP, _signal.SIGTERM):
            clean()

            class CtrlCThen(FakeEnv):
                def sleep(self, s):
                    super().sleep(s)
                    if self.t >= T0 + 100 and not getattr(self, "sent", False):
                        self.sent = True
                        os.kill(os.getpid(), _signal.SIGINT)          # Ctrl+C: stop

                def cancel(self, ids, _sig=sig):
                    if getattr(self, "sent", False) and not getattr(self, "sent2", False):
                        self.sent2 = True
                        os.kill(os.getpid(), _sig)                    # then the second signal, during the cancels
                    return super().cancel(ids)
            before = {sg: _signal.getsignal(sg) for sg in stop_sigs}
            env = CtrlCThen(client, True, T0, {cid: spec(1)})
            try:
                s, r = run_cfg(env, True, [cid], minutes=30)
                why = s.stop_reason
            except KeyboardInterrupt:
                r, why = None, "KeyboardInterrupt escaped the shutdown"
            se_ = recs("session-end")
            expect(f"F1: Ctrl+C, then {_signal.Signals(sig).name} during the cancels: ignored, no live order afterwards, "
                   f"session end written, exit 130, SIGINT/SIGTERM/SIGHUP handlers restored",
                   r == 130 and getattr(env, "sent2", False) and len(env.posted) >= 2 and not env.live_orders()
                   and len(se_) == 1 and all(_signal.getsignal(sg) == before[sg] for sg in stop_sigs),
                   f"{why} rc {r}, live {len(env.live_orders())}")
        clean()

        class Boom(BaseException):
            pass

        class ErrThenTerm(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 100 and not getattr(self, "sent", False):
                    self.sent = True
                    raise Boom("simulated")

            def now(self):
                if getattr(self, "sent", False) and not getattr(self, "sent1", False):
                    self.sent1 = True                                 # first call after the error: begin_stop's record
                    os.kill(os.getpid(), _signal.SIGTERM)             # first SIGTERM, before shutdown() starts
                return self.t

            def cancel(self, ids):
                if getattr(self, "sent", False) and not getattr(self, "sent2", False):
                    self.sent2 = True
                    os.kill(os.getpid(), _signal.SIGHUP)              # and a SIGHUP during the cancels
                return super().cancel(ids)
        before = {sg: _signal.getsignal(sg) for sg in stop_sigs}
        env = ErrThenTerm(client, True, T0, {cid: spec(1)})
        try:
            run_cfg(env, True, [cid], minutes=30)
            why = "no error"
        except Boom:
            why = "Boom re-raised"
        except KeyboardInterrupt:
            why = "KeyboardInterrupt escaped the shutdown"
        expect("F1: error, then a first SIGTERM as the stop is recorded and a SIGHUP during the cancels: both ignored, "
               "no live order afterwards, the error is re-raised, handlers restored",
               why == "Boom re-raised" and getattr(env, "sent1", False) and getattr(env, "sent2", False) and len(env.posted) >= 2
               and not env.live_orders() and len(recs("session-end")) == 1
               and all(_signal.getsignal(sg) == before[sg] for sg in stop_sigs), f"{why}, live {len(env.live_orders())}")

        # fourth review F3: a quote the exchange closes itself (here GTD expiry after a partial fill) gets a terminal
        # `order` record, so a later run carries only what it filled; a quote still live gets none
        clean()

        class Expire(FakeEnv):
            def tick(self):
                super().tick()
                if self.t >= T0 + 100 and not getattr(self, "expired", False):
                    for o in self.orders.values():
                        if o["status"] == "LIVE" and o["token"] == self.mk[cid]["yes"]:
                            o["matched"], o["status"] = Decimal(5), "EXPIRED"
                            self.expired = True
                            break
        env = Expire(client, True, T0, {cid: spec(1)})
        s, r = run_cfg(env, True, [cid], minutes=5)
        oc = [x for x in recs("order") if x.get("closed") is True]
        ce = carried_exposure()
        m0 = s.markets[0]
        expect("F3: Yes quote expired by the exchange after 5 of 20 filled: one `order` record closed-by-exchange "
               "(state EXPIRED), only for it; a later run carries Yes at its fill cost 2.40 (not 9.60), the same as "
               "this run held, No 0",
               getattr(env, "expired", False) and len(oc) == 1 and oc[0]["side"] == "yes" and oc[0]["state"] == "EXPIRED"
               and ce.get((cid, "yes")) == P("2.40") == m0.side_exposure("yes")
               and not ce.get((cid, "no")) and not env.live_orders(),
               f"closed records {[(x['side'], x.get('state')) for x in oc]}, carried {ce}")

        # fifth review G3: MATCHED means filled in full; a stale matched size below the order size must not lower what a
        # later run carries (EXPIRED above keeps its fill cost)
        clean()

        class MatchedStale(FakeEnv):
            def tick(self):
                super().tick()
                if self.t >= T0 + 100 and not getattr(self, "matched_", False):
                    for o in self.orders.values():
                        if o["status"] == "LIVE" and o["token"] == self.mk[cid]["yes"]:
                            o["matched"], o["status"] = Decimal(5), "MATCHED"
                            self.matched_ = True
                            break
        env = MatchedStale(client, True, T0, {cid: spec(1)})
        s, r = run_cfg(env, True, [cid], minutes=5)
        oc = [x for x in recs("order") if x.get("closed") is True]
        ce = carried_exposure()
        expect("G3: Yes quote (notional 9.60) reported MATCHED with matched 5 of 20: a later run carries Yes at 9.60, "
               "not 2.40; No 0",
               getattr(env, "matched_", False) and len(oc) == 1 and oc[0]["state"] == "MATCHED"
               and ce.get((cid, "yes")) == P("9.60") and not ce.get((cid, "no")) and not env.live_orders(),
               f"closed records {[(x['side'], x.get('state')) for x in oc]}, carried {ce}")

        # fifth review G1: a first Ctrl+C goes through the same handler, so SIGTERM and SIGHUP are ignored before the
        # KeyboardInterrupt is raised; restore() puts all three back
        before = {sg: _signal.getsignal(sg) for sg in stop_sigs}
        rst = install_stop_signals()
        h_after = None
        try:
            os.kill(os.getpid(), _signal.SIGINT)
            time.sleep(0.05)
        except KeyboardInterrupt:
            h_after = {sg: _signal.getsignal(sg) for sg in stop_sigs}
        finally:
            rst()
        expect("G1: first Ctrl+C: SIGINT, SIGTERM and SIGHUP all ignored before KeyboardInterrupt is raised; restored after",
               h_after is not None and all(h == _signal.SIG_IGN for h in h_after.values())
               and all(_signal.getsignal(sg) == before[sg] for sg in stop_sigs), str(h_after))

        # fifth review G4: the ignore call at the start of shutdown(): STOP file, then SIGHUP during the cancels
        clean()

        class StopThenHup(FakeEnv):
            def sleep(self, s):
                super().sleep(s)
                if self.t >= T0 + 100 and not STOP_FILE.exists() and not getattr(self, "sent", False):
                    self.sent = True
                    STOP_FILE.write_text("")

            def cancel(self, ids):
                if getattr(self, "sent", False) and not getattr(self, "sent2", False):
                    self.sent2 = True
                    os.kill(os.getpid(), _signal.SIGHUP)
                return super().cancel(ids)
        before = {sg: _signal.getsignal(sg) for sg in stop_sigs}
        env = StopThenHup(client, True, T0, {cid: spec(1)})
        try:
            s, r = run_cfg(env, True, [cid], minutes=30)
            why = s.stop_reason
        except KeyboardInterrupt:
            r, why = None, "KeyboardInterrupt escaped the shutdown"
        finally:
            if STOP_FILE.exists():
                STOP_FILE.unlink()
        expect("G4: STOP file, then SIGHUP during the cancels: ignored, rc 0, nothing live, one session end, "
               "handlers restored",
               r == 0 and "STOP" in why and getattr(env, "sent2", False) and len(env.posted) >= 2
               and not env.live_orders() and len(recs("session-end")) == 1
               and all(_signal.getsignal(sg) == before[sg] for sg in stop_sigs), f"{why} rc {r}, live {len(env.live_orders())}")

        # ------------------------------------------------------------------ version 1.5
        # sixth review H1: a failing print in the stop handler must not replace KeyboardInterrupt
        real_out = globals()["out"]

        def bad_out(*_a, **_k):
            raise OSError("simulated log failure")
        rst = install_stop_signals()
        got = None
        globals()["out"] = bad_out
        try:
            try:
                os.kill(os.getpid(), _signal.SIGINT)
                time.sleep(0.05)
                got = "no exception"
            except Exception as e:  # noqa: BLE001  (as the exchange-call wrappers do)
                got = f"swallowed as API error: {type(e).__name__}"
        except KeyboardInterrupt:
            got = "KeyboardInterrupt"
        finally:
            globals()["out"] = real_out
            rst()
        expect("H1: out() raising inside the stop handler, SIGINT inside an except-Exception block: KeyboardInterrupt "
               "still raised", got == "KeyboardInterrupt", got)

        # sixth review H2: cancel record closed with state MATCHED and a stale matched size is not terminal
        h2 = tmp / "h2-records.jsonl"
        base_ = {"exp": "h2", "mode": "live", "cid": cid, "side": "yes", "key": "h2key"}
        h2.write_text("\n".join(json.dumps({**base_, **x}) for x in (
            {"type": "placed", "notional": "9.60", "size": "20", "price": "0.48"},
            {"type": "fill", "shares": "5", "total": "5", "cost": "2.40", "how": "state"},
            {"type": "cancel", "closed": True, "state": "MATCHED", "matched": "5", "confirmed": False})) + "\n")
        ce = carried_exposure([str(h2)])
        expect("H2: cancel record closed, state MATCHED, matched 5 of 20: a later run carries Yes at the full 9.60",
               ce.get((cid, "yes")) == P("9.60"), str(ce))
        h2b = tmp / "h2b-records.jsonl"
        h2b.write_text(h2.read_text().replace('"MATCHED"', '"CANCELED"'))
        expect("H2: the same cancel record with state CANCELED is terminal: carried at the fill cost 2.40",
               carried_exposure([str(h2b)]).get((cid, "yes")) == P("2.40"), str(carried_exposure([str(h2b)])))

        # format guard: the token's signing format must agree with its book's format
        v2y, v2n = str((1 << 248) | (123 << 104)), str((1 << 248) | (123 << 104) | 1)
        expect("format guard: the SDK rule reads the test tokens as intended (v2 ids new, CTF-like ids old)",
               signs_v2(v2y) and signs_v2(v2n) and not signs_v2(tok(90, "yes")))

        def pmf(books=True, **kw):
            cidf = "0x" + "7f" * 32
            env = FakeEnv(client, False, T0, {cidf: spec(90, **kw)})
            return plan_market(env, cidf, cfg, T0, books=books)
        check("format guard: agreeing new format (v2 token ids, book version v2) accepted",
              lambda: pmf(yes=v2y, no=v2n)["planned"], False)
        check("format guard: agreeing old format (CTF token ids, no book version) accepted",
              lambda: pmf()["planned"], False)
        check_msg("format guard: old-format token, book reports v2 -> refused with both readings",
                  lambda: pmf(book_version="v2"), "signs old (CTF) but its book reports new (v2)")
        check_msg("format guard: new-format token, book without version -> refused with both readings",
                  lambda: pmf(yes=v2y, no=v2n, book_version=None), "signs new (v2) but its book reports old")
        check_msg("format guard: book format unreadable (read fails) -> refused",
                  lambda: pmf(book_version="fail"), "book format unreadable")
        check_msg("format guard: book version of an unknown value -> refused as unreadable",
                  lambda: pmf(yes=v2y, no=v2n, book_version="v3"), "book format unreadable")
        check_msg("format guard: the periodic re-check (no book checks) refuses a mismatch too",
                  lambda: pmf(books=False, book_version="v2"), "format guard")
        clean()

        class FormatFlip(FakeEnv):
            def book_version(self, token):
                return "v2" if self.t >= T0 + 600 else super().book_version(token)
        env = FormatFlip(client, True, T0, {cid: spec(1)})
        s, r = run_cfg(env, True, [cid], minutes=40)
        rt = recs("retire")
        expect("format guard in a session: the book's format changes; the re-check retires the market, both readings "
               "recorded, nothing left live",
               len(rt) == 1 and "format guard" in rt[0]["reason"] and "reports new (v2)" in rt[0]["reason"]
               and not env.live_orders() and not [x for x in recs("placed") if x["t"] > rt[0]["t"]],
               str([x["reason"][:90] for x in rt]))

        # wide-book market (addendum 2)
        def wcfg(*flags):
            return cfg_obj(markets=[{"condition_id": real_ids[i], "label": f"w{i}", **({"wide_book": f}
                                     if f is not None else {})} for i, f in enumerate(flags)])
        check("wide_book: one market true, others default false -> parses",
              lambda: [m["wide_book"] for m in parse_config(wcfg(True, None, False)).markets], False)
        check_msg("wide_book: two markets true -> refused (MAX_WIDE_MARKETS 1)",
                  lambda: parse_config(wcfg(True, True)), "at most 1")
        check("wide_book: a non-boolean value refused", lambda: parse_config(wcfg("yes")), True)
        cidw = "0x" + "5e" * 32
        cfg_w = parse_config(cfg_obj(markets=[{"condition_id": cidw, "label": "wide", "wide_book": True}]))

        def pmw(c=None, **kw):
            env = FakeEnv(client, False, T0, {cidw: spec(91, half_spread="0.20", **kw)})
            return plan_market(env, cidw, c or cfg_w, T0)
        check_msg("wide book (others 0.30 / 0.70), market without wide_book: refused by the two-band rule",
                  lambda: pmw(c=cfg), "2 x band")
        check("wide book, wide_book true: two-band refusal waived, quote 0.48 / 0.48 (min size 20, worst 9.60) "
              "accepted", lambda: (lambda p_: (p_["analysis"]["yes_target"], p_["analysis"]["no_target"],
                                               p_["wide_book"]))(pmw()), False)
        check_msg("wide book, min size 26: worst case 26 x 0.48 = 12.48 > 12 -> refused by the wide-book cap",
                  lambda: pmw(min_size="26"), "wide-book cap")
        check_msg("wide book, wide_book true, one-sided book still refused", lambda: pmw(one_sided=True),
                  "not two-sided")
        check_msg("wide book, wide_book true, no level of the minimum size still refused", lambda: pmw(min_size="400"),
                  "minimum size")
        pw = pmw()
        pw["label"] = "wide"
        s_w = Session(cfg_w, FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20")}), True, [pw], T0 + 3600)
        check("wide book, before an order: 9.60 passes the caps", lambda: s_w.check_caps(s_w.markets[0], P("9.60"),
                                                                                      "yes"), False)
        check_msg("wide book, before an order: 12.48 refused by the wide-book cap (other caps would allow it)",
                  lambda: s_w.check_caps(s_w.markets[0], P("12.48"), "yes"), "wide-book cap")
        s_w.markets[0].filled["yes"] = True
        check_msg("wide book, before an order: after a fill on one side no further order in that market",
                  lambda: s_w.check_caps(s_w.markets[0], P("9.60"), "no"), "a side was filled")
        s_w.markets[0].filled["yes"] = False
        import httpx as _httpx
        real_get = _httpx.get

        class _BookResp:
            def __init__(self, j): self.j = j
            def raise_for_status(self): return None
            def json(self): return self.j
        replies = {"a": {"asset_id": "111", "bids": [], "asks": [], "version": "v2"},
                   "b": {"asset_id": "111", "bids": [], "asks": []},
                   "c": {"asset_id": "222", "bids": [], "asks": [], "version": "v2"},
                   "d": {"error": "not found"}}
        got_v = {}
        for k_, j_ in replies.items():
            _httpx.get = lambda *a_, j__=j_, **k__: _BookResp(j__)
            try:
                got_v[k_] = RealEnv.book_version(None, "111")
            except Exception as e:  # noqa: BLE001
                got_v[k_] = type(e).__name__
            finally:
                _httpx.get = real_get
        expect("format guard adapter: book version v2 / absent read as 'v2' / None; a book of another token or a "
               "reply that is no book raise (unreadable)",
               got_v == {"a": "v2", "b": None, "c": "ValueError", "d": "ValueError"}, str(got_v))
        bw = {"bids": [(P("0.30"), P(200)), (P("0.48"), P(20))], "asks": [(P("0.70"), P(200))]}
        nbw = {"bids": [(P("0.30"), P(200))], "asks": [(P("0.52"), P(20)), (P("0.70"), P(200))]}
        aw = analyze(bw, nbw, {"yes": P("0.48")}, {}, P(20), P(20), P("0.035"), P("0.01"), wide=True)
        expect("wide book, only our Yes bid rests (best bid 0.48): midpoint 0.50 from the others' 0.30 / 0.70, and "
               "the No book's best ask is the others' 0.70, not our mirrored 0.52",
               aw["ok"] and aw["mid"] == P("0.50") and aw["no_best_ask"] == P("0.70"),
               f"{aw['mid']} {aw['no_best_ask']} {aw['why']}")

        s_w.set_mark(s_w.markets[0], aw, bw, nbw)
        expect("wide book: the loss stop never values the wide-book market at its midpoint (best bid of each token)",
               s_w.markets[0].mark_how.startswith("best bid") and s_w.markets[0].mark["yes"] == P("0.48"),
               f"{s_w.markets[0].mark_how} {s_w.markets[0].mark}")

        def only_side(side_ok):
            class OnlySide(FakeEnv):
                def sign(self, token, price, size, expiration):
                    if token != self.mk[cidw][side_ok]:
                        raise ValueError("simulated SDK refusal of the other side")
                    return super().sign(token, price, size, expiration)
            return OnlySide
        for sd_ in ("yes", "no"):
            clean()
            env = only_side(sd_)(client, True, T0, {cidw: spec(91, half_spread="0.20")})
            s, r = run_cfg(env, True, [cidw], minutes=10, wide=(0,))
            bks = recs("book")
            pl = recs("placed")
            expect(f"wide book, only our {sd_.upper()} order rests (the best level of its side): never chased; one "
                   f"order in 10 minutes, every recorded midpoint 0.50, not retired",
                   len(pl) == 1 and pl[0]["side"] == sd_ and bks and all(b["adj_mid"] == "0.50" for b in bks)
                   and not recs("retire"), f"placed {[(x['side'], x['price']) for x in pl]}, mids "
                   f"{sorted({b['adj_mid'] for b in bks})}, retire {[x['reason'][:60] for x in recs('retire')]}")
        ss = recs("session-start")
        mcw = recs("market-check")
        expect("wide book: the session-start and market-check records name the wide-book market",
               ss and ss[-1]["wide_book_market"] == "mk0" and ss[-1]["markets"][0]["wide_book"] is True
               and mcw and mcw[-1]["wide_book"] is True, f"{ss[-1].get('wide_book_market') if ss else None}")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd_report(argparse.Namespace(files=[], dry_run=False, live=False))
        expect("wide book: the report names the wide-book market", "wide-book market" in buf.getvalue()
               and "mk0 (" in buf.getvalue() and "[wide book]" in buf.getvalue(),
               [x for x in buf.getvalue().splitlines() if "wide" in x][:2])
        clean()
        env = FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20")})
        env.fill_rules = [(cidw, "yes", 60, 5)]
        s, r = run_cfg(env, True, [cidw], minutes=15, wide=(0,))
        rt = recs("retire")
        fl = recs("fill")
        cno = [x for x in recs("cancel") if x["side"] == "no" and str(x["when"]).startswith("retired")]
        expect("wide book: Yes filled 5 of 20 -> No cancelled with confirmation, market retired, no further order in "
               "15 minutes (a GTD refresh would come at 11)",
               fl and rt and "filled in the wide-book market" in rt[0]["reason"] and cno and cno[0]["confirmed"]
               and len(recs("placed")) == 2 and not [x for x in recs("placed") if x["t"] > fl[0]["t"]],
               f"retire {[x['reason'][:50] for x in rt]}, No cancels {cno[:1]}, placed {len(recs('placed'))}")
        mkr = [x for x in recs("mark") if x["cid"] == cidw]
        expect("seventh review: after the fill the retired wide-book market writes a 'mark' record every minute "
               "(best bid of each token without our orders, the mark), the data for the +5/+30/+120 min sale values",
               len(mkr) >= 10 and all(x["yes_best_bid"] == "0.30" and x["no_best_bid"] == "0.30" for x in mkr)
               and all(b["t"] - a_["t"] >= RECORD_EVERY_S for a_, b in zip(mkr, mkr[1:])) and mkr[0]["filled_yes"] == "5",
               f"{len(mkr)} marks, first {mkr[:1]}")
        # seventh review (major): the wide-book rules hold across runs of one experiment name
        t_run2 = env.t + 1200
        env2 = FakeEnv(client, True, t_run2, {cidw: spec(91, half_spread="0.20")})
        check_msg("seventh review: run 2 (same experiment, +20 min) after a Yes fill in the wide-book market: nothing "
                  "to quote", lambda: run_cfg(env2, True, [cidw], minutes=15, wide=(0,)), "no market passed")
        mc2 = [x for x in recs("market-check") if x["verdict"] == "refused"]
        expect("seventh review: run 2 records the wide-book market as refused (earlier fill, no re-entry) and places "
               "nothing in it",
               mc2 and "earlier live run of this experiment had a fill" in mc2[-1]["reason"]
               and not [x for x in recs("placed") if x["t"] >= t_run2] and not env2.live_orders(),
               f"{[x['reason'][:70] for x in mc2]}")
        env3 = FakeEnv(client, True, t_run2 + 60, {cidw: spec(91, half_spread="0.20"), cid2: spec(92, half_spread="0.20")})
        check_msg("seventh review: a later config naming ANOTHER wide-book market under the same experiment name is "
                  "refused (at most one per session)",
                  lambda: run_cfg(env3, True, [cid2], minutes=15, wide=(0,)), "named another wide-book market")
        expect("seventh review: the refused config placed nothing",
               not [x for x in recs("placed") if x["t"] >= t_run2] and not env3.live_orders())
        clean()
        env = FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20",
                                                    mid_fn=lambda t: "0.50" if t < T0 + 120 else "0.56")})
        run_cfg(env, True, [cidw], minutes=10, wide=(0,))
        envr = FakeEnv(client, True, env.t + 600, {cidw: spec(91, half_spread="0.20")})
        check_msg("seventh review: run 2 after the wide-book market was retired (no fill) in run 1: refused",
                  lambda: run_cfg(envr, True, [cidw], minutes=10, wide=(0,)), "no market passed")
        expect("seventh review: the retire of run 1 is the recorded reason; nothing placed in run 2",
               "retired it" in ([x for x in recs("market-check") if x["verdict"] == "refused"] or [{"reason": ""}])[-1]["reason"]
               and not [x for x in recs("placed") if x["t"] >= envr.t - 1] and not envr.live_orders())
        clean()
        env = FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20")})
        run_cfg(env, True, [cidw], minutes=5, wide=(0,))
        t_ok = env.t + 600
        env_ok = FakeEnv(client, True, t_ok, {cidw: spec(91, half_spread="0.20")})
        s_ok, _ = run_cfg(env_ok, True, [cidw], minutes=5, wide=(0,))
        n_ok = len([x for x in recs("placed") if x["t"] >= t_ok])
        env_mv = FakeEnv(client, True, env_ok.t + 600, {cidw: spec(91, half_spread="0.20", mid="0.56")})
        check_msg("seventh review rule (c) across runs: run 1 quoted at midpoint 0.50 and stopped with no fill; run 3 "
                  "finds the others' midpoint at 0.56 (more than one band): refused",
                  lambda: run_cfg(env_mv, True, [cidw], minutes=5, wide=(0,)), "no market passed")
        expect("seventh review: a clean earlier run (no fill, no retire, nothing carried) does not block the wide-book "
               "market (run 2 quoted it), and the moved book of run 3 is the recorded reason",
               n_ok >= 2 and "since the last order of an earlier run" in
               ([x for x in recs("market-check") if x["verdict"] == "refused"] or [{"reason": ""}])[-1]["reason"]
               and not env_mv.live_orders(), f"run 2 placed {n_ok}")
        s_rf = Session(cfg_w, FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20")}), True,
                       [dict(pw, wide_ref={"yes": (P("0.50"), P("0.48"))})], T0 + 3600)
        moved_rf = s_rf.wide_moved(s_rf.markets[0], {"mid": P("0.56"), "yes_target": P("0.54"), "no_target": P("0.42")})
        s_rf2 = Session(cfg_w, FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20")}), True,
                        [dict(pw, wide_ref={"yes": (P("0.50"), P("0.48"))})], T0 + 3600)
        kept_rf = s_rf2.wide_moved(s_rf2.markets[0], {"mid": P("0.52"), "yes_target": P("0.50"), "no_target": P("0.46")})
        expect("seventh review rule (c) across runs inside the session: before its first order of this run the "
               "wide-book market is held to the last order of an earlier run (0.50 -> 0.56 retires, 0.50 -> 0.52 not)",
               moved_rf and s_rf.markets[0].retired and not kept_rf and not s_rf2.markets[0].retired,
               f"{moved_rf} {kept_rf}")
        clean()
        h0 = {"wide_cids": set(), "fills": set(), "retired": set(), "last": {}}
        expect("seventh review: carried exposure alone (no fill or retire record of this experiment) refuses the "
               "wide-book market; nothing carried, no history: allowed",
               "carry exposure" in wide_history_refusal(cidw, h0, {(cidw, "no"): P("4.80")})
               and wide_history_refusal(cidw, h0, {}) == "")
        # seventh review (minor): own orders closed in the last minute still taken out of the wide book
        s_st = Session(cfg_w, FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20")}), True, [dict(pw)],
                       T0 + 3600)
        m_st = s_st.markets[0]
        q_st = Quote("k1", cidw, "yes", m_st.token("yes"), P("0.48"), P(20), P("0.50"), T0, 0, status="posted",
                     order_id="o1", closed=True, cancelled=True)
        m_st.quotes.append(q_st)
        o1 = s_st.own_prices(m_st, T0 + 10)
        o2 = s_st.own_prices(m_st, T0 + 40)
        o3 = s_st.own_prices(m_st, T0 + 80)
        stale = {"bids": [(P("0.30"), P(200)), (P("0.48"), P(20))], "asks": [(P("0.63"), P(200))]}
        a_st = analyze(stale, {"bids": [], "asks": [(P("0.70"), P(200))]}, o2, {}, P(20), P(20), P("0.035"), P("0.01"),
                       wide=True)
        pw_n = dict(pw, wide_book=False)
        s_n = Session(cfg, FakeEnv(client, True, T0, {cidw: spec(91)}), True, [pw_n], T0 + 3600)
        s_n.markets[0].quotes.append(Quote("k2", cidw, "yes", "t", P("0.48"), P(20), P("0.50"), T0, 0,
                                           status="posted", order_id="o2", closed=True))
        o_n = s_n.own_prices(s_n.markets[0], T0 + 10)
        expect("seventh review: a just-cancelled own Yes 0.48 the public book still shows is taken out of the wide book "
               "for 60 s (midpoint 0.465 from the others' 0.30 / 0.63, not 0.555), then no longer; not in other markets",
               o1["yes"] == [P("0.48")] and o2["yes"] == [P("0.48")] and o3["yes"] == [] and a_st["mid"] == P("0.465")
               and o_n["yes"] == [], f"{o1} {o2} {o3} {a_st['mid']} {o_n}")
        clean()

        class FormatBlip(FakeEnv):
            blips = 0

            def book_version(self, token):
                if T0 + 1800 <= self.t < T0 + 1900 and FormatBlip.blips == 0:
                    FormatBlip.blips += 1
                    raise ConnectionError("simulated one-off blip")
                return super().book_version(token)
        env = FormatBlip(client, True, T0, {cid: spec(1)})
        run_cfg(env, True, [cid], minutes=40)
        expect("seventh review: one failed book-format read at the 30-minute re-check is read again after "
               f"{CANCEL_RETRY_S} s; the market is not retired",
               FormatBlip.blips == 1 and not recs("retire") and len(recs("placed")) >= 2,
               str([x["reason"][:80] for x in recs("retire")]))
        clean()
        env = FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20",
                                                    mid_fn=lambda t: "0.50" if t < T0 + 120 else "0.56")})
        s, r = run_cfg(env, True, [cidw], minutes=10, wide=(0,))
        rt = recs("retire")
        expect("wide book: others' midpoint 0.50 -> 0.56 (more than the band 0.035) retires the market instead of "
               "re-quoting; nothing left live",
               rt and "more than one band" in rt[0]["reason"] and len(recs("placed")) == 2 and not env.live_orders(),
               f"retire {[x['reason'][:70] for x in rt]}, placed {[(x['side'], x['price']) for x in recs('placed')]}")
        clean()
        env = FakeEnv(client, True, T0, {cidw: spec(91, half_spread="0.20",
                                                    mid_fn=lambda t: "0.50" if t < T0 + 120 else "0.53")})
        s, r = run_cfg(env, True, [cidw], minutes=10, wide=(0,))
        pl = recs("placed")
        moves = [abs(P(b["price"]) - P(a_["price"])) for a_ in pl for b in pl if a_["side"] == b["side"]
                 and b["t"] > a_["t"]]
        expect("wide book: others' midpoint 0.50 -> 0.53 (within the band): re-quoted once per side, each price "
               "moved by at most the band, not retired",
               len(pl) == 4 and moves and max(moves) <= P("0.035") and not recs("retire"),
               f"placed {[(x['side'], x['price']) for x in pl]}")

        # ------------------------------------------------------------------ signed-order guard
        s5 = Session(cfg, FakeEnv(client, True, T0, {}), True, [], T0 + 3600)
        t_ = tok(1, "yes")
        _register(client, (t_, tok(1, "no")), "0x" + "99" * 32)
        now_ = int(time.time())
        exp_ = now_ + SIGNED_LIFE_S

        def mk(**kw):
            d = dict(asset_id=t_, price=Decimal("0.48"), size=Decimal(20), side="BUY", post_only=True,
                     expiration=exp_)
            d.update(kw)
            if d.get("expiration") is None:
                d.pop("expiration")
            return client.create_limit_order(**d)
        good = mk()
        check("signed BUY 20 @ 0.48 passes the final guard", lambda: s5.guard_signed(good, t_, Decimal("9.60"), exp_,
                                                                                     now_), False)
        check("signed SELL blocked", lambda: s5.guard_signed(mk(side="SELL"), t_, Decimal("9.60"), exp_, now_), True)
        check("signed order without post-only blocked",
              lambda: s5.guard_signed(mk(post_only=False), t_, Decimal("9.60"), exp_, now_), True)
        check("signed GTC (no expiration) blocked",
              lambda: s5.guard_signed(mk(expiration=None), t_, Decimal("9.60"), exp_, now_), True)
        check("signed order for another token blocked",
              lambda: s5.guard_signed(good, tok(1, "no"), Decimal("9.60"), exp_, now_), True)
        check("signed order larger than planned blocked",
              lambda: s5.guard_signed(good, t_, Decimal("9.00"), exp_, now_), True)
        big_ = mk(price=Decimal("0.70"), size=Decimal(50))
        check("signed BUY 50 @ 0.70 = 35 > 30 blocked", lambda: s5.guard_signed(big_, t_, Decimal("35"), exp_, now_),
              True)
        far = mk(expiration=now_ + MAX_SIGNED_LIFE_S + 1)
        check("signed expiration 901 s ahead blocked (order must die within 15 min)",
              lambda: s5.guard_signed(far, t_, Decimal("9.60"), now_ + MAX_SIGNED_LIFE_S + 1, now_), True)

        # ------------------------------------------------------------------ locks and live refusals
        h1 = acquire_lock(LOCK_FILE, "another live exp_rewards.py session is running")
        check("second live exp_rewards session refused while the first holds the lock",
              lambda: run_cfg(FakeEnv(client, True, T0, {cid: spec(1)}), True, [cid], minutes=2), True)
        h1.close()
        h2 = acquire_lock(BIDS_LOCK_FILE, "x")
        check("live start refused while exp_bids / exp_fav / exp_release holds the shared live lock",
              lambda: run_cfg(FakeEnv(client, True, T0, {cid: spec(1)}), True, [cid], minutes=2), True)
        h2.close()
        check("locks free again afterwards", lambda: (lambda h: (h.close(), "acquired")[1])(
            acquire_lock(LOCK_FILE, "x")), False)
        clean()
        env = FakeEnv(client, True, T0, {cid: spec(1)})
        env.orders["0x" + "11" * 32] = {"token": tok(1, "yes"), "price": D("0.30"), "size": D(20), "exp": 0, "t": T0,
                                        "status": "LIVE", "matched": D(0)}
        check("live start refused when this account already has open orders in a configured market",
              lambda: run_cfg(env, True, [cid], minutes=2), True)
        rt = tmp / "cfg-realtime.json"
        rt.write_text(json.dumps(cfg_obj(end_utc=utc(time.time() + 7200))))
        check_msg("--live without a key file refused (real exchange path)",
                  lambda: cmd_run(argparse.Namespace(config=str(rt), live=True, max_minutes=1)), "key file")

        # ------------------------------------------------------------------ three markets, report
        clean()
        cids3 = ["0x" + f"{i:02x}" * 32 for i in (0xb1, 0xb2, 0xb3)]
        env = FakeEnv(client, True, T0, {c: spec(10 + i, mid=["0.30", "0.50", "0.70"][i], min_size="15")
                                         for i, c in enumerate(cids3)})     # worst case 10.20 + 7.20 + 10.20 = 27.60
        env.fill_rules = [(cids3[0], "no", 300, 20)]
        s, _ = run_cfg(env, True, cids3, minutes=20)
        expect("three markets quoted at once, all cancelled at the end", len(s.markets) == 3 and not env.live_orders()
               and len({p[1] for p in env.posted}) == 6)
        text = "".join(p.read_text() for p in OUT_DIR.glob("*.jsonl")).lower()
        expect("records hold no key and no wallet/signer address, no 40-hex string",
               key[2:] not in text and not any(x[2:] in text for x in addrs) and not ADDRESS_RE.search(text))

        class EarnEnv:
            def earnings(self, day):
                return {"per_market": {cids3[1]: Decimal("0.42")}, "total": Decimal("0.42")}
        mark = out.log_path.stat().st_size
        check("report --live (fake earnings) runs: estimate and credited side by side",
              lambda: cmd_report(argparse.Namespace(files=[], dry_run=False, live=True, _env=EarnEnv())), False)
        with open(out.log_path, encoding="utf-8") as f:
            f.seek(mark)
            rep = f.read()
        expect("  ... report shows the credited 0.4200 next to the estimate for that market",
               "0.4200" in rep and "credited" in rep)
        check("report on dry-run records runs", lambda: cmd_report(argparse.Namespace(files=[], dry_run=True,
                                                                                      live=False)), False)

        # earnings parsing through the real adapter and SDK models (no network)
        from polymarket.models.clob.rewards import TotalUserEarning, UserEarning

        class _Pg:
            def __init__(self, items): self.items = items
            def iter_items(self): return iter(self.items)

        class _EarnStub:
            def list_user_earnings_for_day(self, date):
                return _Pg([UserEarning.model_validate({"asset_address": "0x" + "5a" * 20, "asset_rate": 1,
                                                        "condition_id": cids3[1], "date": f"{date}T00:00:00Z",
                                                        "earnings": 1.25, "maker_address": "0x" + "6b" * 20})])

            def get_total_earnings_for_user_for_day(self, date, sponsored):
                return (TotalUserEarning.model_validate({"asset_address": "0x" + "5a" * 20, "asset_rate": 1,
                                                         "date": f"{date}T00:00:00Z", "earnings": 1.25,
                                                         "maker_address": "0x" + "6b" * 20}),)
        e_ = RealEnv(_EarnStub(), True).earnings("2026-12-01")
        # public-data adapters on the SDK's own models, fed with response shapes saved by the lab
        # (data/rewards_yield_map/reward_markets_2026-11-30T204919Z.json row, data/whiskas/book_up.json; trimmed)
        from polymarket.models.clob.order_book import OrderBook
        from polymarket.models.clob.rewards import MarketReward
        from polymarket.models.gamma.market import Market
        rcid = "0x" + "b7" * 32
        rw_row = {"condition_id": rcid, "question": "Will RSA-2048 be factored by December 31, 2027?",
                  "market_slug": "will-rsa-2048-be-factored-by-december-31-2027",
                  "rewards_config": [{"asset_address": "0x" + "27" * 20, "start_date": "2026-11-30",
                                      "end_date": "2500-12-31", "rate_per_day": 1000, "total_rewards": 0, "id": 1},
                                     {"asset_address": "0x" + "27" * 20, "start_date": "2026-10-01",
                                      "end_date": "2026-10-31", "rate_per_day": 50, "total_rewards": 0, "id": 2}],
                  "rewards_max_spread": 4.5, "rewards_min_size": 50,
                  "tokens": [{"token_id": "783845", "outcome": "Yes", "price": 0.105},
                             {"token_id": "113270", "outcome": "No", "price": 0.895}]}
        gm_row = {"id": "7468166", "conditionId": rcid, "question": rw_row["question"], "slug": rw_row["market_slug"],
                  "endDate": "2028-01-01T04:59:00Z", "closed": False, "active": True, "acceptingOrders": True,
                  "enableOrderBook": True, "outcomes": "[\"Yes\", \"No\"]",
                  "clobTokenIds": "[\"783845\", \"113270\"]", "tags": [{"id": "1", "slug": "tech", "label": "Tech"}]}
        bk_row = {"market": rcid, "asset_id": "783845", "timestamp": "1795790550673", "hash": "5a36",
                  "bids": [{"price": "0.10", "size": "800"}, {"price": "0.09", "size": "120"}],
                  "asks": [{"price": "0.11", "size": "900"}], "min_order_size": "5", "neg_risk": False,
                  "tick_size": "0.01", "last_trade_price": "0.105"}

        class _PubStub:
            def list_market_rewards(self, condition_id): return _Pg([MarketReward.model_validate(rw_row)])
            def list_markets(self, **kw): return _Pg([Market.parse_response(gm_row)])
            def get_order_book(self, asset_id): return OrderBook.model_validate(bk_row)
        pe = RealEnv(_PubStub(), False)
        ri, gi, bi = pe.reward_info(rcid), pe.gamma_info(rcid), pe.book("783845")
        expect("public adapters on SDK models: rate = configs in force today only (1000), band 4.5 c, min size 50",
               ri["rate"] == 1000 and ri["max_spread"] == Decimal("4.5") and ri["min_size"] == 50, str(ri)[:160])
        expect("public adapters: gamma end date, tokens, tags; book levels, tick, minimum size",
               gi["end_ts"] == datetime(2028, 1, 1, 4, 59, tzinfo=timezone.utc).timestamp()
               and (gi["yes_token"], gi["no_token"]) == ("783845", "113270") and "tech" in gi["tags"]
               and not category_refusal(gi) and bi["tick"] == Decimal("0.01") and bi["min_size"] == 5
               and (Decimal("0.10"), Decimal("800")) in bi["bids"], f"{gi['tags']} {bi['tick']}")
        expect("earnings adapter: per-market and total parsed from SDK models; no address kept",
               e_["per_market"] == {cids3[1]: Decimal("1.25")} and e_["total"] == Decimal("1.25")
               and "5a5a" not in json.dumps({k: str(v) for k, v in e_["per_market"].items()}), str(e_))
        expect("scrub removes a bare 40-hex address and a 0x one; a 64-hex condition id is kept",
               (lambda t: "<address>" in t and "6b6b6b" not in t and cids3[1] in t)(
                   scrub(f"a {'6b' * 20} b 0x{'7c' * 20} c {cids3[1]}")))
        log = out.log_path.read_text().lower()
        expect("private key absent from the log", key[2:] not in log)
    finally:
        urllib.request.urlopen = real_urlopen
        OUT_DIR, STOP_FILE, LOCK_FILE, BIDS_LOCK_FILE = saved
        if old_key is None:
            os.environ.pop("PM_KEY_FILE", None)
        else:
            os.environ["PM_KEY_FILE"] = old_key
        if client is not None:
            client.close()
        for f in sorted(tmp.rglob("*"), reverse=True):
            f.unlink() if f.is_file() else f.rmdir()
        tmp.rmdir()
    out(f"selftest: {n_checks[0]} checks; {'ALL PASS' if ok else 'FAILURES'}")
    return 0 if ok else 1


class _Resp:
    def __init__(self, body): self.body = body
    def read(self): return self.body
    def __enter__(self): return self
    def __exit__(self, *x): return False


# ----------------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run the measurement (dry-run unless --live)")
    r.add_argument("--config", required=True, help="experiments/rewards/<name>.json")
    r.add_argument("--live", action="store_true", help="post real orders (default: dry-run)")
    r.add_argument("--max-minutes", type=int, default=None,
                   help="end earlier than the config's end_utc (can only shorten the session)")
    rp = sub.add_parser("report", help="estimate per market and UTC day; with --live also the credited reward")
    rp.add_argument("files", nargs="*", help="JSONL files (default: all live exp-rewards files in out/)")
    rp.add_argument("--dry-run", action="store_true", help="summarise dry-run files instead")
    rp.add_argument("--live", action="store_true", help="read the credited reward with the operator's key")
    sub.add_parser("selftest", help="offline checks of every cap and refusal")
    return p


def main(argv=None) -> int:
    global out
    out = ExpOut()
    smoke.out = out
    exp_bids.out = out                     # exp_bids.RealEnv.cancel and exp_bids.scrub print through it
    a = build_parser().parse_args(argv)
    live = getattr(a, "live", False)
    out(f"=== exp_rewards.py v{VERSION} {a.command} {'LIVE' if live else ('dry-run' if a.command == 'run' else '')} "
        f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC")
    try:
        return {"run": cmd_run, "report": cmd_report, "selftest": cmd_selftest}[a.command](a)
    except Refusal as e:
        out(f"REFUSED: {scrub(e)}")
        return 2
    except Exception as e:  # noqa: BLE001
        out(f"ERROR: {type(e).__name__}: {scrub(e)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
