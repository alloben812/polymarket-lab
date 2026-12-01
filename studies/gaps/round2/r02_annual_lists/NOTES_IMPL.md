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

## Step 2: events, legs and eventual winners (gamma metadata, written 2026-12-01 before any trade row was read)

Source: gamma public-search (closed and active) for 18 queries, then the event objects it returned. Full table with condition ids: `out/events_legs.csv`.
C_h below = earliest closedTime of any leg of the headline event (rule D3); from the gamma data now: Google 2025-12-04 07:25:53 UTC, Spotify 2025-12-03 16:39:31 UTC, TIME 2025-12-11 16:17:49 UTC.

| publication | role | event id | title | legs | winner leg (outcome) | winner leg closedTime | leg gamma volume USD |
|---|---|---|---|---|---|---|---|
| GOOGLE_YIS_2025 | headline | 59297 | #1 Searched Person on Google this year? | 37 | d4vd (Yes) | 2025-12-08 01:42:01+00 | 13950282 |
| GOOGLE_YIS_2025 | side | 64121 | #2 Searched Person on Google this year? | 85 | Kendrick Lamar (Yes) | 2025-12-04 07:44:41+00 | 153339 |
| GOOGLE_YIS_2025 | side | 59787 | #1 Searched Actor on Google this year? | 41 | Mikey Madison (Yes) | 2025-12-04 07:35:41+00 | 306433 |
| GOOGLE_YIS_2025 | side | 59790 | #1 Searched Passings on Google this year? | 42 | Charlie Kirk (Yes) | 2025-12-04 08:15:33+00 | 343387 |
| GOOGLE_YIS_2025 | side | 63198 | #1 Searched Movie on Google this year? | 53 | Anora (Yes) | 2025-12-04 07:47:21+00 | 74090 |
| GOOGLE_YIS_2025 | side | 63206 | #1 Searched TV Show on Google this year? | 41 | Other (Yes) | 2025-12-04 10:24:39+00 | 0 |
| GOOGLE_YIS_2025 | side | 63211 | #1 Searched Athlete on Google this year? | 41 | Terence Crawford (Yes) | 2025-12-04 07:57:41+00 | 60096 |
| GOOGLE_YIS_2025 | side | 63212 | #1 Searched Song on Google this year? | 41 | Other (Yes) | 2025-12-04 11:32:45+00 | 0 |
| GOOGLE_YIS_2025 | side | 63532 | #1 Searched News on Google this year? | 64 | Charlie Kirk assassination (Yes) | 2025-12-08 01:44:47+00 | 605763 |
| GOOGLE_YIS_2025 | side | 83915 | #1 Searched Game on Google this year? | 42 | ARC Raiders (Yes) | 2025-12-04 07:28:47+00 | 23348 |
| GOOGLE_YIS_2025 | EXCLUDED: multi-winner (top 5 list) | 62580 | Top 5 Most Searched People on Google 2025 | 47 | - | - | - |
| GOOGLE_YIS_2025 | EXCLUDED: multi-winner (top 5 list) | 85772 | Top 5 Most Searched Actors on Google 2025 | 21 | - | - | - |
| SPOTIFY_WRAPPED_2025 | headline | 35754 | Top Spotify Artist 2025 | 36 | Bad Bunny (Yes) | 2025-12-03 16:43:33+00 | 2848029 |
| SPOTIFY_WRAPPED_2025 | side | 53297 | Top Spotify Album 2025 | 31 | DeBÍ TiRAR MáS FOToS by Bad Bunny (Yes) | 2025-12-03 16:56:51+00 | 89110 |
| SPOTIFY_WRAPPED_2025 | side | 79034 | Top Spotify Song 2025 | 27 | Die With a Smile by Lady Gaga and Bruno Mars (Yes) | 2025-12-03 17:09:15+00 | 58754 |
| SPOTIFY_WRAPPED_2025 | side | 79112 | #2 Most Streamed Spotify Artist 2025 | 36 | Taylor Swift (Yes) | 2025-12-03 16:49:35+00 | 114009 |
| SPOTIFY_WRAPPED_2025 | side | 79118 | #3 Most Streamed Spotify Artist 2025 | 36 | The Weeknd (Yes) | 2025-12-03 17:08:35+00 | 371573 |
| SPOTIFY_WRAPPED_2025 | side | 81652 | 2nd Most Streamed Spotify Song 2025 | 27 | BIRDS OF A FEATHER by Billie Eilish (Yes) | 2025-12-03 16:51:37+00 | 42959 |
| SPOTIFY_WRAPPED_2025 | side | 81653 | 3rd Most Streamed Spotify Song 2025 | 27 | APT. - Rosé and Bruno Mars (Yes) | 2025-12-03 16:53:45+00 | 9114 |
| TIME_POY_2025 | headline | 28833 | Time 2025 Person of the Year | 18 | Architects of AI / Other (Yes) | 2025-12-11 16:17:49+00 | 3992555 |
| TIME_POY_2025 | side | 32288 | Will TIME's Person of the Year for 2025 be a woman? | 1 | Will TIME's Person of the Year for 2025 be a  (No) | 2025-12-11 14:59:03+00 | 1484875 |
| TIME_POY_2025 | side | 53041 | Will TIME's Person of the Year for 2025 be a human? | 1 | Will TIME's Person of the Year for 2025 be a  (Yes) | 2025-12-11 14:59:01+00 | 301702 |
| TIME_POY_2025 | side | 101164 | What day will Time 2025 Person of the Year be released? | 10 | December 11 (Yes) | 2025-12-11 16:18:13+00 | 503858 |
| TIME_POY_2025 | EXCLUDED: shortlist: all legs No, not set by the cover | 98286 | Who makes TIME’s 2025 Person of the Year Shortlist? | 33 | - | - | - |
| TIME_POY_2025 | EXCLUDED: resolved from the headline price, not from a release | 101179 | Will Time 2025 Person of the Year be leaked? | 1 | - | - | - |
| TIME_POY_2025 | EXCLUDED: resolved from the headline price, not from a release | 97387 | Will Jensen Huang flip AI for Time Person of the Year by Fri | 1 | - | - | - |

Notes before trades are read: the winners of the TV-show and the song events are the catch-all leg "Other"; gamma shows volume 0 for both, so they may have no tape (rule D4 handles it). The TIME headline winner leg is "Architects of AI / Other". Gamma has no "#1 in the US" Year in Search event for 2025 and no 2025 series/movies-US split; none was found by 18 queries.

## Amendments after first data

2026-12-01 about 00:26 UTC, after the first run of `analyze.py`. No decision of D1-D7 was changed and the verdict uses them as frozen.
Two facts found in the data, reported in results.md as sensitivities only:
1. Gamma `volume` of a leg is in shares, not USD (sum of tape row sizes equals it to the share on every tape that the walk exhausted).
   D3 said "tape notional against gamma volume"; the check printed is therefore shares over gamma volume (`out/tapes.csv`).
2. The completeness proxy of D3 (oldest row <= S, or within 6 h of the leg start) marks the TIME headline tape as truncated although
   its row sizes add up to gamma's leg volume exactly (ratio 1.0000): the leg simply had no trade before 2025-12-10 21:13 UTC. The frozen
   verdict keeps the proxy's reading; `analyze.py` prints a second verdict with a completeness test that also accepts a shares ratio
   within 0.5% on an exhausted walk. Both verdicts are INCONCLUSIVE.
Scripts were edited once after their runs only to replace absolute paths by paths relative to the script folder (no logic change).
