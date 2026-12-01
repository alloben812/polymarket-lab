# R4-04 implementation notes

Written by the executing agent on 2026-12-01 (start 05:41:05 UTC by `date -u`; this file saved at 06:02 UTC by `date -u`), before any deciding
number (D1, D2, D3, their bootstrap, the largest share) or any table of the protocol was computed. protocol.md, round2/COMMON.md and
round1/COMMON.md are not edited (sha256 in PROGRESS.md and results.md, at the start and at the end). What I had looked at before writing:
the three rule files; the notes, protocol and CORRECTION of the exchange sweep; the count of `new_market` rows per category; one test hour
for code testing (5 prints in a handful of hours, no sums); the taker-side check of 50 prints (below). No D1/D2/D3 value, no result per USD.

## 1. Data found (written down before any number)

- `data/exchange_sweep_books/hours/` (240 hours, 20-29 Nov 2026): DERIVED tables only (event, market and new_market tables). The
  per-market table `*.mk.parquet` holds only a trade count and notional per market-hour; there are no prints with price and side, no
  books. The raw hour files were deleted after the sweep (as COMMON.md requires). So the prints cannot be taken from these tables.
  What they hold that I use: `*.nm.parquet` = the `new_market` messages (cid, slug, question) of every hour: 420,555 rows, 280,350
  distinct markets (1 or 2 rows each, same hour). Category = the file name.
- `data/exchange_sweep_tapes/`: Data-API tapes (newest 4,000 fills per market) of markets closed 1 Sep - 29 Nov with volume >= 500,
  chosen by volume (12,300 markets, 82 families), plus `cache_tapes` (other studies). They are the newest fills of the largest markets,
  not the first fills of new markets; created times are not in them. I did not use them for births (a market that was both created
  inside 20-29 Nov and large and closed inside the window would be a biased subsample, and its first 4,000 fills are cut off by the
  newest-first cap). Not used, no number taken.
- `data/rewards_yield_map/gamma.json` (1,387 rewards candidates with createdAt) and `data/exchange_sweep_books/meta/gamma.jsonl`
  (no createdAt field), `data/gaps_calibration_map/listing/*.jsonl.gz` (startDate, not createdAt): not enough, and createdAt is the
  protocol's field. createdAt is requested from gamma for the non-sports candidates (below).
- The yield map's extracted books (`data/rewards_yield_map/ext`, 26-29 Nov) cover only rewards markets: not the whole venue.
- Therefore: the recorded hours are read again from the Hugging Face archive (allowed by COMMON.md), one hour at a time, the raw files
  deleted after each hour (script `s2_extract.py`). Hosts touched: huggingface.co (tree listing and file resolve, which redirects to
  us.aws.cdn.hf.co) and gamma-api.polymarket.com. robots.txt/terms were not read for these hosts: both are on the allowed list of
  COMMON.md (recorded-book archive on Hugging Face; Polymarket's public read-only interfaces). User-Agent research-probe/1.0, one
  archive download in flight, gamma 100 condition ids per request, one request per 2.1 s, 429 -> 90 s pause, 403 -> stop (none seen
  so far). Every gamma request is logged in `data/round4_r04_first_takers/gamma_requests.log` (not in git).
- Files NOT read: the archive's sports files (`sports`, `sports.cfb`, `sports.nba`, ~200 MB an hour, ~210,000 sports births): sports is
  reported apart and excluded from the deciding numbers, so for sports I report only births by new_market hour and the market-hour
  trade counts/notional of the existing `mk` tables (no side, no marks). Said in results.md.

## 2. Candidates, classes, birth

- Candidate = a market with a `new_market` row in some hour of 20-29 Nov in a non-sports category (`s0_cands.py`). Classes by origin:
  `sports` (category sports*; not read), `esports` (category esports: treated as sports class, reported apart, prints read, age from the
  first record, no gamma request), `short_crypto_slug` (category crypto/crypto.bitcoin and slug `<asset>-updown-{5m,15m,1h,4h}-...`;
  lifetime under 24 h by construction; reported apart; age from the first record, no gamma request), `other` (the rest, 27,380
  markets: gamma createdAt requested).
- A market in `other` whose category is crypto* and whose lifetime (closedTime, else endDate, minus createdAt) is under 24 h is
  also "short crypto". Non-crypto markets are never excluded by lifetime (weather and finance daily markets stay in).
- First record of a market (`t_first`) = receive time (timestamp + recv_lag_ms) of the first row of any kind (book, price_change,
  best_bid_ask, last_trade_price) seen for it in the hours read; it is stored once and never changes.
- Birth (deciding set = classes L and S): gamma createdAt in the birth window, and `t_first` - createdAt in [-300 s, +3600 s]
  (the 300 s tolerance is for clock differences). A market with createdAt outside the window, or first record more than one hour
  after createdAt, is not a birth; counts of each are reported. Birth window = [start of the first hour processed, end of the last
  hour processed minus 30 h): 30 h so that the 6-hour first-trade window plus the +24 h mark lie inside the processed hours. If the
  processing stops early the window is shorter; D1 is divided by the number of calendar days of the window (length in hours / 24).
  Hours that were not processed are listed.
- Age = receive time of the print minus createdAt (for esports and short-crypto-slug: minus `t_first`). First trade = age in [0, 6 h).
  Prints at negative age are counted and dropped.
- Event = gamma event id of the market; a market with none is its own event (cid). Class L = the births whose event has at least
  three markets (any candidate market with a gamma record, born or not) with createdAt in the same UTC clock hour as the birth's
  createdAt; class S = every other birth in the deciding set. Events of three or more in different hours are not L.
- Augmented negative-risk "Other": gamma `negRiskOther` true (or the market's event `negRiskAugmented` true and the question starts
  with "Other"): flagged; deciding numbers include them; "without" reported as a sensitivity.

## 3. Prints, side, values

- Source of prints: `last_trade_price` rows, both tokens (a match appears once, on one token: checked on 1,108 other-token prints,
  0 had a mirror print on the stored token, so no double counting).
- Taker-side check (done before any deciding number; `s3_sidecheck.py`, `out/side_check_50.csv`): 50 prints drawn with seed 20261201 from
  all prints of hours 20 Nov 00h-11h that have a two-sided pre-print book. Convention under test: `side` is the TAKER's side. Pre-print
  state = the replayed book of the stored token 100 ms before the print's receive time. FIRST TRY, state taken at the print's own
  time: 28 of 50 consistent. Cause found by reading the raw rows around one print: the price_change rows caused by the match arrive
  about 20 ms before the last_trade_price row, so a state taken at the print is already the state AFTER the fill. The pre-print state
  was therefore changed to 100 ms before the print (a measurement definition, fixed before D1-D3; 1000 ms variant also reported).
  Result with the fixed definition: 50 of 50 hold (taker buy at or above the best offer, taker sell at or below the best bid), 0 of 50
  for the reverse convention, 44 of 50 with the 1000 ms variant (new orders placed within the second). The 95% condition holds.
- Print in token space: a print on the stored token (canonical) keeps price p, side; a print on the other token has its own price p
  and its own side (the token is what the taker bought or sold); its mark is 1 - (mark of the stored token). A taker buy = side BUY, a
  taker sell = side SELL, as printed. USD = price x size.
- Value of a first trade: buy (mark - p) x size; sell (p - mark) x size. Gross (no fee; the protocol's formulas have none). D2 = sum of
  buy values / sum of buy USD (ratio of sums); D3 = sum of sell values / sum of sell notional (price x size).
- Marks of the stored token's price, time q = print time + 24 h (decision), + 7 d, and the outcome:
  - (a) "book": adjusted midpoint of the replayed book of the stored token = (best bid with displayed size >= 5 shares + best ask with
    displayed size >= 5 shares) / 2 (the yield map's adjusted midpoint; 5 shares = the standard minimum order size, I do not have a
    per-market rewards minimum for non-rewards markets; the gamma orderMinSize distribution is reported). Series on a 60 s grid,
    stored only when it changes; the mark is the last stored point at or before q. The series covers the first 50 h after `t_first`.
  - (b) if the adjusted midpoint is not defined at q (a side without 5 shares): the last defined adjusted midpoint at or before q
    after the print (flag "last valid"); this is the "not live" flag.
  - (c) if the market is settled at or before q (archive `market_resolved` row, or gamma closed with outcomePrices exactly 0/1 and
    closedTime at or before q): the settlement value of the token (flag "settled"). It takes precedence over (a) when the market
    resolved before q, because a settled book has no meaningful midpoint.
  - (d) no book and no settlement: the last print before q (flag "last print"; only prints of the first 24 h are kept, so this is a
    stale mark, counted); otherwise missing.
  - +7 d mark: the plain best bid/ask midpoint of the stored token from the archive `best_bid_ask` rows in the window 160-194 h after
    `t_first` (last row at or before q), or settled; plain, flagged; missing where the hours are not processed.
  - Outcome: gamma `outcomePrices` exactly 0/1 of a closed market (as fetched on 1 Dec 2026); the value of the token is 1 if it is
    the winning token (clobTokenIds order). Markets without a 0/1 result are left out of that column.
- The deciding D2 and D3 use mark (a)+(b)+(c)+(d) exactly as listed. Sensitivities (no verdict): only live book marks (a); without
  settled; without the replay-inconsistent prints (a print whose pre-print book contradicts its taker side by more than 0.0005, same
  test as the side check); with/without augmented "Other"; with esports.
- Missing mark rule for INCONCLUSIVE: USD of first trades (buys + sells, deciding set) with no mark of kinds (a)-(d), over total USD.

## 4. Replay of the books

- Per market the stored token (the token of the `price_change` and `book` rows) is the canonical one, fixed at the first such row
  (a `best_bid_ask` majority only for markets with none yet; counted). Rows of the other token in the same market are not applied
  (counted per hour as `off_canon_rows`: about 1% of rows in crypto files; the exchange sweep's convention).
- Clock: receive time; order inside equal times: book snapshot, print, price_change, row_ordinal. A `book` row replaces the book;
  a `price_change` row sets the aggregate size at its price (0 deletes the level). Books start empty at `t_first` (births); no
  opening_state is read. Markets older than 50 h after `t_first` are dropped from the replay.
- Depth for table 5: USD (price x size) within 5 cents of the PLAIN best-price midpoint on each side, at the first grid minute at or
  after `t_first` + 1 h (age 1 h from the first record, not from createdAt: createdAt is not known when the pass runs).
- Liveness (round-1 rule, adapted): the yield map's minute gate (replay best = feed best) is not rebuilt per minute. Used instead:
  the two-sided adjusted book at the mark (flag (b) otherwise), the side-consistency of each print's pre-print book (above), and
  a count of markets with a first record but no book row for the whole first hour. Reported both ways where it can change a number.

## 5. Tables and statistics

- Deciding set = classes L and S (births with createdAt, not sports/esports/short crypto). D1 = USD of taker buys at age [0, 6 h)
  per day of the birth window. D2, D3 as above. Bootstrap over events (event id; markets without one = own event), 2,000 resamples,
  numpy default_rng(20261201), resampled statistic = ratio of sums over the drawn events' prints; 5th and 95th percentile (linear).
  Largest share of one event in D1 = max over events of the event's buy USD / total buy USD; also the largest day, top-3 and top-10 events.
- Verdict applied exactly as in the protocol, INCONCLUSIVE conditions first: (1) fewer than 20 events with a birth (events with at
  least one birth in the deciding set, with or without prints); (2) taker-side check < 95% (it is 50/50); (3) +24 h mark missing for
  more than 30% of the USD of first trades. Then EMPTY (D1 < 50), then SELLERS / BUYERS (D1 >= 50, |D2| >= 0.05 in the right
  direction, the right bootstrap percentile beyond zero, top event <= 50% of D1), else NEUTRAL. All numbers are computed and reported
  even when an INCONCLUSIVE condition fires.
- Table 1: classes L, S, sports (esports prints only; sports files not read), short crypto; age buckets 0-1 h, 1-6 h, 6-24 h; births,
  prints, buy and sell USD, result per USD at +24 h, +7 d, outcome. Table 2: price paid buckets <0.10, 0.10-0.30, 0.30-0.70, 0.70-0.90,
  >0.90, buys and sells, first trades. Table 3: class L, per (event, hour) group: sum over the group's markets of the Yes-token
  midpoint at createdAt + 1 h and + 24 h (adjusted midpoint, Yes token = first clobTokenId; 1 - mid if the stored token is No), split
  exclusive (negRisk) and other groups. Table 4: births per day and per UTC hour by class (createdAt; for esports and short crypto
  slugs the new_market hour). Table 5: median depth at age 1 h by class.
- Chronological halves (first half / second half of the birth window by createdAt) for D1, D2, D3; top-1/3/10 event shares.
- Checks for "untrustworthy": side (above and at scale: share of consistent prints), prices from prints not price history (done: prints
  and replayed books only), frozen recordings (above), augmented Other, one event/day, marks from a last print (counted by USD).

## 6. Limits and stopping

- Stop computing at 08:26 UTC (165 min after the start). The extraction pass has a deadline of 07:50 UTC; hours after it are not
  processed and the birth window shrinks accordingly (stated in results.md). Memory: one process, books of at most the last 50 h of
  candidate markets; raw files deleted after each hour; new files in `data/round4_r04_first_takers/` kept under 1 GB (checked).

## Addenda written after the freeze (NOTES_IMPL.frozen.md is unchanged; none of these was made after a deciding number was seen; a
test run of the analysis scripts on the first 38 hours (births of 20 Nov 00h-07h, 06:29 UTC) had run before addendum 2; it only exercised the code and its numbers are not used)
1. 06:19 UTC. Memory: the first extraction runs reached 4.6-6.9 GB of resident memory on crypto hours (13.6 million candidate rows
   per hour, because the short-crypto slug markets are most of that file), above the 2.5 GB rule; they were killed and everything was
   rerun from the first hour. Changes (code only): (a) markets of class `short_crypto_slug` are no longer replayed (their
   price_change and best_bid_ask rows are dropped at read time); only their prints and resolutions are kept. Consequence for the
   reported-apart short-crypto class: no pre-print book and no depth for them; their marks are settlement values (these markets live
   under 24 h by construction; archive `market_resolved` rows give the winner), and their first record is the first print. This
   departs from section 3 for that class only (marks (a)-(d) for all classes); the deciding classes L and S and esports are
   unchanged. (b) the event loop runs in blocks of 200,000 events; the allocator is glibc malloc with `malloc_trim` after each
   file; (c) any error inside a file aborts the whole run (no hour is written with a missing file); (d) the next archive hour
   is downloaded only when 60% of the bytes of the current hour are processed and each raw file is deleted as soon as it is
   processed (new files stay under 1 GB; first runs had two or three raw hours on disk at once, peak 850 MB).
2. 06:38 UTC. s5_tables.py also writes descriptive tables not listed in section 5 (by category, sensitivities, mark sources, top
   events); none enters the verdict. Table 1 for short crypto comes from the streaming aggregate of `s4_marks.py`
   (settlement marks only; the +7 d column equals the outcome column there).
