# RND1-02. Top-league football: buy the side opposite the first jump and hold to the result

Common rules: `../COMMON.md`. Registry id RND1-02 (round-1 number 27). Executor: Codex on the Mac with its own code;
the cloud checks a sample with the cloud driver.

## Question

Does buying the side opposite the first jump in `soccer-top-ml`, held to the official result, make money on archive
hours that no run has read yet?

## Why fresh hours only

The split into top leagues and other leagues, and the fade itself, were looked at after the main run's data was seen
(`studies/gaps/soccer_follow_books/results.md`: fade control +208.2 USD with the interval [-695; 1,317]). The 170
hours the main run processed have no role here.

## Data

- Hours: `fresh_hours.txt` in this folder: the 1,048 candidate hours of the football study that the main run did not
  process, in the study's sha1 order. They are processed in that order until the budget ends. Hours that cannot be
  fetched after three polite attempts are listed.
- Books: the recorded-book archive under the common rules. Results: gamma `outcomePrices`.
- Family: `soccer-top-ml` exactly as `studies/gaps/exchange_sweep_tapes/families.py` defines it.

## Rule

- Event and decision: items 1-3 of the event definition in `studies/gaps/soccer_follow_books/protocol.md` (stable
  level L from the prints of the last 300 s; t0 = the first print at least 0.03 away from L; the event exists at
  t0 + D only if a print in [t0, t0 + D] is at least 0.10 away from L), with every other condition of that protocol
  that defines an event (liveness, one event per market and match period as written there).
- Order: at t0 + D plus the 1 s sports delay, for D = 5 s and D = 30 s, a taker buy of the token opposite to the move
  in the same market (the other outcome of the binary market), at its best ask and up to best ask + 0.02, against
  displayed depth only; 50 USD and 500 USD.
- Values: V_hold = shares x [the bought token won] - cost - fee; second, V_exit10 = the proceeds of selling the shares
  into the displayed bids at t0 + 600 s - cost - fees.

## Deciding number

The total of V_hold at D = 5 s and 50 USD, with a bootstrap interval over matches.

KILL if the total is at or below 0, or the 5th percentile of the bootstrap is below 0, or either chronological half
is negative, or the three best matches carry more than 50% of the total.
CANDIDATE if none fires, with at least 150 filled orders in at least 100 matches and at least 300 fresh hours
processed. INCONCLUSIVE otherwise.

## Also reported

D = 30 s; 500 USD; V_exit10; the fill share and the price paid over the best ask; by month and by phase of the match
(first 45 minutes, 45-75, later); the per-match table; events dropped by the liveness condition.

## What each outcome means

CANDIDATE: a paper stage on live books. KILL: the entry is closed.

## Traps

The opposite ask right after a goal is thin: fills only against displayed depth, never the tape. Hours with recording
gaps around t0 are dropped, not filled in. The result rests on later goals, so the variance per match is reported.
The top-league list must be the family file's, not a new one.
