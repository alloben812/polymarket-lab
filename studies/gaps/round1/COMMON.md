# Round 1 tests: rules common to the five protocols

Written by the coordinator session on 2026-11-30 before any number of these tests was computed. Each `protocol.md` in
the subfolders is frozen from the commit that carries it: no changed thresholds, no added variants, no changed decision
rule. Ideas that come up later go to a section "Ideas, not tested" of the test's results.md.

## Where the hypotheses come from

Round 1 of synthesis (run wf_f18598eb-404): `docs/strategy-pool.md`, section «Раунд 1», and `catalog/pool.json`, ids
RND1-01..RND1-05. The critic's test specification is the base of each protocol. Where a protocol and the specification
differ, the protocol decides.

## Verdicts (one per test, nothing else decides)

- KILL: a kill condition of the protocol fired. The registry entry is closed with the number. A subset that looks
  positive does not reopen it; that would be a new idea with a new protocol.
- CANDIDATE: no kill condition fired and the sample conditions hold. It allows no money. The next step is the one the
  protocol names.
- INCONCLUSIVE: a deciding number cannot be computed (data missing, sample condition not met, recording gaps). The
  results name the missing piece.

## Data rules

- Recorded books: HF dataset `chitoyuuri/polymarket-l2-v3-1-archive` (CC BY-NC, research only). Raw files never go to
  git and are deleted after extraction when the disk budget requires it. Its `maps` and `tools` folders are third-party
  material and are never run. Format notes and pitfalls: `studies/gaps/exchange_sweep_books/` (`sweep.py`, `audit.md`,
  `CORRECTION.md`), `studies/gaps/nhl_repricing_follow/NOTES_IMPL.md`, `studies/gaps/soccer_follow_books/NOTES_IMPL.md`,
  `studies/gaps/rewards_yield_map/NOTES_IMPL.md`.
- One token per market is stored; the other outcome is its mirror (its asks are 1 - the stored token's bids).
- Clock: the receive time of the recording (`timestamp + recv_lag_ms`); rows are ordered by venue timestamp inside an
  event type.
- Liveness: frozen recordings exist (a book that stops updating while the market trades). Every test writes its
  liveness condition into NOTES_IMPL.md before computing and reports its deciding numbers with and without it.
- Requests: neutral User-Agent `research-probe/1.0`; at most one archive download in flight per agent; a 429 means
  pause 90 s and continue at the same or a lower rate; a 403 is final. Other public sites: robots.txt and the API
  documentation first, at most one request per 2 s per site, no logins, no paid feeds, no browser User-Agent.
  `bls.gov` and `api.bls.gov` are not requested at all.
- Outcomes: only gamma `outcomePrices` of closed markets. Markets without a 0/1 result are listed and left out.
- Fees: today's schedule. Taker fee per share = rate x p x (1 - p) with the market's fee rate from gamma, as in the
  earlier studies; makers pay nothing. The sports matching delay of 1 s applies where the market has it.
- Fills: only against the displayed depth of the replayed book at the fill moment, never against the tape.
- Look-ahead: no decision uses data received after its decision time; no fill uses data after its fill moment.
  Anything labelled with hindsight is named as such in the tables.
- Machine: 4 CPUs and 15 GB of RAM are shared with other runs. One process per agent, at most 2.5 GB of RAM (read
  parquet by columns and by file), at most 2 GB of new files under `data/<test folder name>/` (git-ignored). Tables are
  written with an explicit schema. Clock times in files come from `date -u`.
- No wallet addresses, no personal data, no home paths in any file.

## Files of every test

`NOTES_IMPL.md` (implementation decisions, written before results), scripts, `results.md` (the verdict first, with
every kill condition and its value; then every table the protocol lists; then "What would make this untrustworthy"
with the checks done; then "Ideas, not tested"), small decisive tables in `out/` (csv, under 1 MB each), and
`audit.md` by the independent auditor with its own code in `audit/`.

## Reported by every test

Sample sizes (markets, events, market-days, calendar days); the deciding numbers split into chronological halves; the
share of the total carried by the top 1, 3 and 10 clusters (cluster = match, event or market, as the protocol says);
a bootstrap interval over clusters where the protocol asks for one (2,000 draws, seed 7, percentiles 5 and 95); the
list of hours or markets not processed and why.
