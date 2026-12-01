# RND2-02 implementation notes (decisions the protocol leaves open)

Written 2026-12-01 before any trade row of any event was read and before any deciding number was computed. The part
"Decisions" is copied to `NOTES_IMPL.frozen.md` at that moment. Later changes, if any, go only to the section
"Amendments after first data" at the bottom, with time and reason; the frozen copy never changes.

Frozen inputs (sha256, `date -u` at start 2026-12-01 00:11:58 UTC):
`round2/COMMON.md` 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8,
`round2/r02_annual_lists/protocol.md` 88770b391116fa625a4c7c89deef170d91cc0087bd7ca3ca7c40a6e27d209bb2.

## Decisions

### D1. What is a publication, a headline, a side event
- Three publications: Google Year in Search 2025, Spotify Wrapped 2025, TIME Person of the Year 2025.
- Headline event (the event whose winner defines the anchor): Google = "#1 Searched Person on Google this year?";
  Spotify = "Top Spotify Artist 2025"; TIME = "Time 2025 Person of the Year". Each is the largest event of its publication.
- Side event = an event of the same publication whose single winner is fixed by the content of the same release and that
  has exactly one winning leg. Chosen from the gamma descriptions and titles only (before any trade row):
  Google: #2 person, actor, passings, movie, TV show, athlete, song, news, game (9). The two "Top 5" events have five winning
  legs each and are excluded. No "in the US" and no "series/movies US" events of 2025 exist in gamma (searched 18 queries); the
  list in the protocol text is therefore met only as far as gamma has them.
  Spotify: Top Album, Top Song, #2 artist, #3 artist, 2nd song, 3rd song (6).
  TIME: woman (single market), human (single market), release day (ladder). Excluded: shortlist (every leg resolved No, not set
  by the cover), "leaked" and "Jensen flip" (resolved from the headline's own price path, not from a release).
- Winner leg = for a ladder event, the leg whose Yes settled at 1; for a single binary market, the outcome that settled at 1
  (gamma `outcomePrices`, closed). "Winner token" = that outcome of that leg. No event without a 0/1 result is used.
- Tapes are fetched only for winner legs: 3 headline + 18 side = 21 tapes. Loser legs are not needed by any rule.

### D2. Prices and rows
- A tape row (data API v2 `trades?condition=`, one row per fill on the taker side) has outcome, side, price, size, timestamp (s).
  Winner-token price y = p if the row's outcome is the winner outcome, else 1 - p.
- "Print" = any row (any side) for the clock and price tests.
- "Buyable liquidity for a buyer of the winner" = rows with (outcome = winner and side = BUY) or (outcome = other and side = SELL),
  at winner-token price y; cost per share y, shares = row size. (The second kind is a lifted Yes ask in the mirrored book.)
  Sensitivity, reported but not deciding: winner-outcome BUY rows only.
- Fees: gamma `feesEnabled` is False for every used leg, so the fee is 0; the check is printed in the tables.
- Clock: row timestamp (block time, integer seconds). No look-ahead: A, the lag and the pre-A price use only rows up to their
  own time; the winner is known only through gamma outcomes (named as hindsight: the rule is a ceiling, not a blind rule).

### D3. Window and anchor A
- C = earliest `closedTime` among all legs of the publication's headline event (gamma). It is a late proxy for the release time.
- S = C - 48 h (window start). E = C + 6 h (window end for informed prints).
- A = timestamp of the first print of the headline winner token with y >= 0.90 and S <= t <= C + 1 h. This replaces "the first
  block ever", which is meaningless for a favourite that stood at 0.90+ for months; the replacement is a forced reading, named here.
- Headline pre-priced: the last print before S has y >= 0.90, or there is no print before S and the first print in the window
  already has y >= 0.90. Then A is not an information event; the publication's median lag and pool are marked "not computable"
  (verdict order: INCONCLUSIVE). The numbers relative to the first in-window print are still printed, marked non-binding.
- Headline tape complete around A: the walk of pages ended without error AND the oldest row has t <= S, or the oldest row is within 6 h
  of the leg's gamma start date. Otherwise the tape is truncated: INCONCLUSIVE for that publication (clarification of the protocol).
  Also printed: tape notional (sum of size x price of rows) against gamma volume of the leg, and the largest gap between rows in [S, C].

### D4. Side events: informed print, lag, pre-A price
- For side event i with winner token W_i, rows for W_i inside [S, E] are used.
  t_inf_i = first print of W_i with y >= 0.90 in [S, E]. lag_i = t_inf_i - A (seconds; negative = before A).
  No print at y >= 0.90 up to E but other prints exist: censored, lag = +infinity in the median, pool 0, counted and listed.
  No print at all of W_i in [S, E]: event "no tape", excluded from every number and listed (cannot be computed for it).
- Side tape completeness uses the same rule as D3 (oldest row <= S, or within 6 h of the leg's start date). A truncated side
  tape is excluded and listed.
- Pre-A price p_pre_i = y of the last print of W_i strictly before A, if that print is no more than 24 h before A; otherwise none.
  "Leaked / already priced" = p_pre_i >= 0.95.
- Usable side events per publication must be >= 3 (sample condition); fewer: INCONCLUSIVE.

### D5. The 50 USD cell and the pool
- Order placed at A + 5 s, buy of W_i, limit 0.95, size 50 USD, taker against prints only: eligible rows are buyable-liquidity rows
  (D2) with A+5 <= t <= A+35 (both ends inclusive) and y <= 0.95, in time order (then input order). Cost is y per share, no fee.
  fill50_i = min(50, sum of eligible notional y x size) with the last row partially taken; a row is never used twice.
- pool_i = sum of eligible notional (no cap). Pool of a publication = sum over its usable side events; cell of a publication =
  sum over its usable side events of fill50_i (the "50 USD cell").
- Also printed, not deciding: pool with the window [A+5, A+35] for y <= 0.99 and the pool at limit 0.95 after A+35 up to E, to show
  where liquidity sits.

### D6. Conditions (computed per publication, in this order of use)
- Pass (per publication): median lag over usable side events (censored = +infinity) >= 10 s AND cell >= 50 USD.
- K1 (per publication): median |lag| <= 2 s (censored = +infinity, so censored events do not count as quick).
- K2 (per publication): at least half of the usable side events have p_pre >= 0.95 (an event with no p_pre counts as not leaked).
- KILL as written: K1 or K2 holds in at least 2 of the 3 publications.
- Verdict order (round2/COMMON.md): (1) INCONCLUSIVE if any publication has a truncated headline tape around A, a headline that is
  pre-priced / has no A, or fewer than 3 usable side events, or a deciding number that cannot be computed; (2) else KILL if the kill
  rule holds; (3) else CANDIDATE if Pass holds in all three publications; (4) else INCONCLUSIVE (neither). results.md says which.
- Top-1/3/10 shares: of the total pool over all usable side events, by event (cluster = event). Chronological halves: usable side
  events sorted by t_inf (A if censored), split at the median count; per half: median lag, pool, cell. Bootstrap: the protocol
  does not ask for one; none is computed. First paragraph of results.md says the rule buys the leg that later won (a ceiling).

### D7. Requests
- Hosts: gamma-api.polymarket.com and data-api.polymarket.com (public read-only interfaces, allowed by round2/COMMON.md without a
  further check). robots.txt read before the first request: gamma returned 404 (no file), data-api returned HTTP 410 with a JSON
  body about the retired v1 API (no rules). Terms of use: no separate web page of terms for these two API hosts; the lab's local copy
  of the docs (`data/pm_docs`) describes them as public read-only; nothing forbids reading. No other host is requested.
- Neutral User-Agent `research-probe/1.0`; the tape fetcher of this test (`fetch_tapes.py`) enforces >= 2.0 s between requests per
  host and pauses 90 s on a 429; a 403 stops the host. Disclosed deviation: the event search (find_events.py, step 2, gamma only)
  went through `pmlab.http`, whose minimum spacing is 0.04 s, before the 2 s limit was applied in code (about 150 gamma requests, all
  metadata, no 429 and no 403 seen).
- Files: raw tapes in `data/r02_annual_lists/` (git-ignored); small tables in `out/`.
