# R4-05 implementation notes

Written by the executing agent on 2026-12-01 (start 08:04:57 UTC by `date -u`; this file is saved as `NOTES_IMPL.frozen.md` at the time
stated at its end), before any deciding number (N entries, RET, bootstrap, shares) and before any table of the protocol was computed.
What I had looked at before writing: the three rule files, R4-04's notes, scripts, audit and out/table2 (descriptive, the source of the
hypothesis), counts of candidate markets per class and hour, and the progress log of the extraction (hours done, number of prints, number of
books; no prices, no triggers, no entries). The extraction was already running when this file was written; its code (trigger engine and
snapshots, section 2) was fixed before it started and was written from the protocol text alone. protocol.md, round2/COMMON.md and
round1/COMMON.md are not edited (sha256 in PROGRESS.md, at the start and at the end).

## 1. Data and reuse

- Extraction code: `s2_extract.py` is built by `mk_extract.py` from R4-04's final `s2_extract.py` (the pass that peaked at about 1.5 GB:
  prints only for short crypto slugs, event loop in blocks of 200,000, system allocator with `malloc_trim` after each file, abort on any
  file error, raw files deleted as processed, next hour downloaded after 60% of the current one). Changed: the output path, the hour list
  (command line: 2026-11-25T02 to 2026-11-29T23, 118 hours), and one added block (section 2). Replay, marks series (`mid`), depth near the
  midpoint (`dep`), late rows, resolutions, first-seen times: unchanged.
- Candidate set: R4-04's `cands.parquet` restricted to rows with `nm_hour` >= 2026-11-25T01 and class not sports (copy in my data folder). The
  candidates of 20-25 Nov cannot be births of this window (a birth needs a creation time inside the window), so reading them would only cost
  memory; the restriction cannot change the book or the prints of any birth. This is the only change to R4-04's inputs and is disclosed as a
  deviation. Sports (`sports`, `sports.cfb`, `sports.nba`) are not read, as in R4-04 (about 200 MB an hour); table 4 "sports if read": not read.
- Market records: R4-04's copy `gamma_births.jsonl` (27,233 records, fetched 1 Dec about 06:00-06:10 UTC; every `other` candidate of
  20-29 Nov was asked, found ones kept) is copied from its data folder (read only). Missing: the esports candidates of the window (R4-04 did not
  ask for them): 2,006 ids requested once from `gamma-api.polymarket.com` (`s1_gamma_esports.py`, copy of R4-04's `s1_gamma.py`; 100 ids per
  request, one request per 2.1 s, User-Agent research-probe/1.0, 429 -> 90 s, 403 -> stop). After the entries are known I request once more
  the records of the entry markets that were not closed in R4-04's copy (outcomes may have appeared since; `s3_refresh.py`), same rules, and
  merge them over the old ones. All gamma requests are logged in `data/round4_r05_birth_favourite/gamma_requests.log`; the count in
  results.md comes from that log. Hosts: `huggingface.co` (tree listing and file downloads, redirected to `us.aws.cdn.hf.co`) and
  `gamma-api.polymarket.com`; both are on the allowed list of round2/COMMON.md, so their robots.txt was not read first (as in R4-04). Nothing
  else is requested (no data API, no CLOB).
- Category: the archive's category (file name of the hour file, as in R4-04) is "the market's category". Outcomes, scheduled end, event id,
  token ids, closed time: gamma fields as in R4-04.

## 2. What the extraction adds (the trigger engine) and why it is look-ahead free

The protocol needs the full displayed book 60 s after a trigger and 24 h after the entry; R4-04's tables hold only best prices. The pass
therefore detects triggers while it replays and stores full snapshots of the replayed book.

- Births in the loop: a candidate with a gamma `createdAt` in [2026-11-25 02:00, 2026-11-28 18:00) UTC, in the replayed set (classes `other` and
  `esports`; short crypto slug markets are not replayed), whose first record (receive time of its first row) lies in [-300 s, +3600 s] of
  createdAt. Same rule as R4-04's `s4_marks.py`. If the extraction stops before the last hour, the window end becomes (end of the last hour
  processed) minus 30 h and the analysis drops the births after it (the extraction still stores their triggers; they are not used).
- Trigger (reading fixed here, the protocol's sentence allows two): a **taker buy print** (printed side BUY = taker side, checked by R4-04) on
  either token of a birth, at market age 0 <= age < 6 h (age = receive time of the print minus createdAt), with the printed price of that token
  in [0.70, 0.90] inclusive. The trigger of a market is its **first print that satisfies all of this** ("its first trigger"); one entry per
  market. The stricter reading (the first taker buy of the token in the market's life must itself be in the band) is not a second variant:
  every trigger carries a descriptive flag `first_buy_of_token` (the print is the first taker buy of its token at age >= 0 in the record) in
  the entries csv so a reader can see how many triggers satisfy it; no number is decided by it.
- Rule G trigger: the same, with the printed price strictly under 0.30; the first such print per market. Rule H uses G's trigger.
- Snapshot: the state of the replayed book of the stored (canonical) token after every event with receive time <= due, taken before the first
  event with receive time > due (the heap is checked before each event is applied). Both sides, all levels, plus the time of the last
  book update of the stored token and the time of the last print of the market before due. Dues: for F, trigger + {5 s, 60 s, 300 s} (entry)
  and the same + 24 h (exit); for G, trigger + 60 s and + 24 h. Pending dues of a market are carried across files and hours in the state
  and taken at the first event with time > due of a file that contains the market (its book cannot change in between); after the last hour,
  dues <= 2026-11-30 00:00 UTC that are still pending are taken from the final state (flag `finalized`); dues after that are "after the
  record" (no snapshot). The order of events inside equal receive times is R4-04's (book, print, price_change, row ordinal); the price_change
  rows of a match arrive about 20 ms before its print, so a snapshot 5 s or more after a trigger never mixes in the trigger.
- Memory and processes: one extraction process; resident memory sampled every 30 s by a shell loop (`rss.log`, not a second Python process);
  the extraction aborts above 2.3 GB as in R4-04. Hours are not skipped on error (abort).

## 3. Reading the book: asks at entry, bids at exit, the walk

- Token space. The snapshot is of the canonical token A. If the trigger's token is A: its asks are A's asks, its bids A's bids. If it is the
  other token B: B's asks are (1 - price, size) of A's bids and B's bids are (1 - price, size) of A's asks (the mirror of round1/COMMON.md).
  Prices are rounded to 4 decimals.
- Entry: budget 20 USD of notional (price x shares, **fees on top**). Levels of the token's asks with price <= cap, ascending by price (cap 0.90
  for F and H, 0.30 for G: G's band, see 9). At each level shares = min(level size, remaining budget / price). Fractional shares are allowed
  (no minimum order size). Partial fill counts with what was filled; no level at or under the cap, or zero fill = no entry. Entry price =
  notional / shares. Cost = notional + entry fees.
- Entry time = trigger time + 60 s (5 s and 300 s in the sensitivities). The entry book is the snapshot due at that time (see 2).
- Exit time X = entry time + 24 h. (a) If the market has settled at or before X (resolution time known, see 5), the position is valued at the
  settlement value of the token (1 or 0 per share), no fee, exit source `settled_before_exit`; it is not an exit from displayed bids (a settled
  book has no tradable bids; same precedence as R4-04). (b) Otherwise sell all shares into the token's displayed bids at X, descending by
  price, no price floor: at each level sold = min(level size, remaining shares); proceeds = sum(sold x price); sale fee on each level. What the
  bids cannot absorb (remainder shares) is valued at the outcome (1 or 0 per share, no fee) if the market has settled inside the record (resolution
  at or before 2026-11-30 00:00 UTC and a 0/1 outcome), and at zero otherwise; remainders are counted (shares and entries). No snapshot at X
  because X lies after the record: the entry is excluded from the deciding numbers and counted (`exit_after_record`).
- RET (decision) = (sum over entries of net proceeds at the decision exit - sum of cost) / sum of cost, where net proceeds = bid proceeds - sale fee
  + remainder value (+ settlement value for settled-before-exit entries). Entry result in USD = net proceeds - cost.
- Midpoint mark at X: the adjusted midpoint of the token at X = (best bid with displayed size >= 5 shares + best ask with size >= 5 shares) / 2
  from the snapshot at X (R4-04's definition, mirrored for token B); if it is not defined at X, the last defined adjusted midpoint of the stored token
  between the entry and X from R4-04's `mid` series (flag `last_valid`); if the market settled at or before X, the settlement value (flag
  `settled`). Value = shares x mark, no sale fee (it is a mark, not a sale). Entries with no mark are listed and left out of that column.
- Outcome mark: shares x (1 if the token won else 0) where the market has a 0/1 outcome (gamma `outcomePrices` of a closed market exactly 0/1, or the
  archive `market_resolved` winner), no sale fee. Markets without a 0/1 outcome are left out of that column and counted. The cost includes entry fees.
- Share of USD whose decision exit came from displayed bids (INCONCLUSIVE condition): sum over entries of entry notional x (shares sold into bids /
  shares bought) divided by the sum of entry notional. An entry settled before X contributes 0; an entry with a remainder contributes in proportion to
  the shares the bids absorbed. The entry-level version (entry counts as "bids" if the market was not settled before X) is reported next to it
  but does not decide.

## 4. Fees

Formula and table: `data/pm_docs/trading_fees.md`, formula at line 22 (`fee = C x feeRate x p x (1 - p)`), rates at lines 35-50, rounding at the
section "Fee Precision" (5 decimals, minimum 0.00001; I do not round: the difference is below 1e-5 USD per fill). Taker only, on the buy and on the sale,
per level. Rate by archive category:
`weather` 0.01 (line 46); `crypto`, `crypto.bitcoin` 0.01 (line 38, "all other markets"; the BTC 5/15-minute up/down markets at 0.05 are short crypto
slug markets and are not simulated); `finance` 0.05 (line 40); `tech` 0.05 (line 41); `elections` 0.05 (line 42); `geopolitics` 0 (line 48);
`economy` 0.01 (line 45, "Economics"); `pop-culture` 0.01 (line 46, "Culture"); `esports` 0.05 (line 39, esports are under Sports in the venue's
taxonomy as R4-04 treated them). Not established from the documentation file, so the highest documented rate 0.05 is used and the entries are counted:
`politics` (the file splits elections 0.05 from the rest 0.01 and the archive category does not say which), `ai`, `earnings`, `world`, `science`,
`business`, and any other name. The per-market `feeSchedule` of gamma is not used (not in R4-04's copy; the protocol names the documentation).

## 5. Settlement, outcome, scheduled life, classes

- Resolution time of a market: the archive `market_resolved` row's receive time if present, else gamma `closedTime` where the market is closed with a 0/1
  `outcomePrices` (R4-04's `settle_info`). Settled inside the record: resolution time <= 2026-11-30 00:00 UTC. Outcome token: archive winner, else gamma.
- Scheduled life = gamma `endDate` minus `createdAt`, in hours. Under 25 h = class `short_life` (excluded, table 4). `endDate` missing: life unknown,
  the market stays in the deciding sample and is counted. Short crypto slug markets (`<asset>-updown-{5m,15m,1h,4h}-`) are short life by construction;
  they are not replayed, so for them table 4 reports only births, trigger-like prints (taker buys at 0.70-0.90 inside the first 6 h of their first
  record, price and USD) and no entry (no book). Esports: gamma createdAt used for age and for the birth rule (table 4). Sports: not read.
- Classes L and S: R4-04's definition (`s4_marks.py` logic, copied): L when the event has at least three candidate markets (class `other`, any
  with a gamma record, born or not) with createdAt in the same UTC clock hour as the birth's, S otherwise; event = gamma event id, a market without
  one is its own event. Deciding sample = births of classes L and S with scheduled life >= 25 h or unknown, not esports, not sports.
- Augmented negative-risk "Other" markets: flagged as in R4-04; included in the deciding numbers; reported without them as a sensitivity row.

## 6. Statistics

- Bootstrap: resample events (gamma event id; a market without one is its own event) with replacement, 2,000 resamples, `numpy.random.default_rng(20261201)`,
  statistic = ratio of sums over the drawn events, 5th and 95th percentile (linear). Used for RET and for every interval in the tables. The events of a
  subset (a bucket of a table) are the events that have an entry in that subset.
- Largest share of one event in the sum of positive entry results = max over events of (sum of positive entry results of the event) / (sum of all
  positive entry results), decision-exit result. Largest share of one creation day: the same by UTC calendar day of createdAt. Top 1, 3 and 10 events and
  halves by creation time also reported (round1/COMMON.md).
- Events = events with at least one entry in the deciding sample. N entries = entries with a fill in the deciding sample and an exit inside the record.
  USD spent including fees = sum of cost.
- Verdict in this order, applied as written: INCONCLUSIVE if N < 100, or events < 30, or the bids share of 3 is under 0.60. Then KILL if RET <= 0, or
  the 5th percentile <= 0, or the top event share > 0.30, or the top day share > 0.70. Then CANDIDATE if RET >= 0.03, else WEAK. All numbers are computed
  and shown even when INCONCLUSIVE fires.
- Table 1 splits: class (L, S), category, creation day (UTC), price paid by the first taker (the trigger print price: 0.70-0.80 = [0.70, 0.80), 0.80-0.90 =
  [0.80, 0.90]), market age at the trigger (0-1 h, 1-6 h); three marks each (exit bids = decision, midpoint, outcome); outcome and midpoint columns use only
  entries that have the mark, the cost of those entries in the denominator.
- Table 2 (replication of R4-04): R4-04's code path (`s4_marks.py`, `s5_tables.py` logic copied with my paths) on this sample: all prints at age < 6 h of births
  of classes L and S (R4-04's "first trades"), price buckets with R4-04's edges (right-open: [0, 0.10), [0.10, 0.30), [0.30, 0.70), [0.70, 0.90), [0.90, 1]), buys and
  sells, gross result per USD at +24 h (adjusted midpoint / settled / last valid / last print, as R4-04) and at the outcome, event bootstrap intervals. Note: the
  bucket 0.70-0.90 there excludes 0.90 itself, rule F includes it.
- Table 3: rule G (buy 20 USD of the trigger token at asks <= 0.30, entry +60 s, exit at +24 h as in F) and rule H (at G's entry moment, buy 20 USD of the other
  token of the market at its asks, only if its best ask lies in [0.70, 0.90], walking up to 0.90; exit +24 h as in F). Deciding sample classes L and S. No verdict.
- Table 4: excluded classes apart: `short_life` (replayed markets with endDate-createdAt < 25 h, rule F with the same code), short crypto slugs (descriptive only,
  no book), esports (rule F), sports (not read). Entries of `short_life` and esports are not in the deciding numbers.
- Table 5: depth. USD offered at or under 0.90 = sum of price x size of the token's ask levels with price <= 0.90 in the +60 s entry snapshot; USD bid at exit = sum of
  price x size of all the token's bid levels in the exit snapshot; medians over entries; share of entries filled in full (notional >= 20 USD - 1e-6).
- Table 6 (decide nothing): entry 5 s and 300 s after the trigger (own snapshots, exit +24 h after that entry); entry size 5 and 100 USD at 60 s; no fees (entry and sale);
  also: without augmented "Other", live-only (below), without exit_after_record handling changes (none).

## 7. Checks for "untrustworthy"

- Side mislabelling: for each trigger print with a two-sided pre-print book (R4-04's `pbb`/`pbk`, state 100 ms before the print, mirrored for the other token)
  the buy is consistent if price >= best ask - 0.0005. Share reported, and RET without inconsistent triggers as a check row.
- Look-ahead in the entry: by construction (section 2); checked on the entries: snapshot due = trigger + delay exactly, no snapshot time after due, the entry book's last update
  <= due. Exit from midpoint instead of bids: no (the decision uses the bid walk; the midpoint is a separate mark).
- Liveness (written before computing, round1/COMMON.md): a snapshot of time S is frozen if the market had a print at a time T with last book update of the stored token + 60 s < T <= S
  (the book did not move for a print). An entry is `live` if neither its entry snapshot nor its exit snapshot is frozen. Deciding numbers are reported with and without this condition
  (the verdict uses all entries). Also reported: the share of entries whose entry book is empty on the ask side at or under 0.90 (no entry) and the share of entries with a last update
  older than 10 minutes at the entry snapshot.
- Common movement: results by event family (family = event slug, else market slug, with digits, month names and `am`, `pm`, `et` removed) and by creation day; share of the top 1, 3,
  10 events and top families; a bootstrap over families as a check row; without the three largest events by entry USD.
- Memory under 2.5 GB, raw hours deleted right after extraction (checked at the end that no raw file is left), new files under 1 GB (checked with `du`).
- Hours not processed and why: listed in results.md.

## 8. Limits and stopping

Budget 200 min wall clock from 08:04:57; at 180 min (11:04) I stop extracting and computing and write up. The extraction has a deadline argument of 10:45 UTC. If it stops early the
birth window shrinks as in section 2 and results.md says exactly which hours were processed.

## 9. Open choices, fixed

- Rule G cap: 0.30 (the band the trigger came from); rule H cap 0.90 and the best ask must be at or above 0.70. The protocol says only "same entry mechanics".
- G and H exits: +24 h after the entry, same walk, same remainder rules.
- Table 6 sensitivities apply to rule F only.
- A trigger whose entry has no ask under the cap counts as "triggered, no entry"; the count is reported (it is not in N).
- An entry whose exit snapshot cannot be taken because the record ends first is excluded from the deciding numbers and counted; the protocol's window end (18:00 on 28 Nov) leaves
  a trigger at age 6 h plus 60 s plus 24 h about 1 min after the end of the record for the last minutes of the window.

Frozen copy saved at Tue Dec  1 08:14:46 UTC 2026 by `date -u` (NOTES_IMPL.frozen.md is byte-identical to NOTES_IMPL.md at that moment; later additions go to an addendum at the end of NOTES_IMPL.md only).

## Addenda written after the freeze (NOTES_IMPL.frozen.md is unchanged; none of these was written after a deciding number of the full sample was seen; a code test of s4/s5/s6 ran on the first 33 hours at 08:27 UTC, 12 rule F triggers of 25 Nov 02h-05h, its numbers are not used)
1. 08:34 UTC. Memory: the first run reached 2,383,348 KiB (2.27 GiB) resident on esports hours (0.5 s sampler; the 30 s sampler had seen 2.16 GiB), below 2.5 GB but with little margin. The pass was stopped right after a completed hour
   (26T20, state saved) and restarted with the esports file in 2 market batches (as weather has 4); hours 25T02-26T20 came from the first run, 26T21-29T23 from the second (peak of the per-minute maxima 1,883 MiB; repair pass 1,350 MiB). Code change in `mk_extract.py` only.
2. 09:30 UTC. The main pass finished with 117 of 118 hours: the download of 2026-11-29T19 failed four times and R4-04's loop (kept unchanged) skips such an hour and goes on, which leaves the replayed books stale
   after the hole. Repair: `s2b_extract_fix.py` (built by `mk_extract_fix.py`, same code plus a retry and an abort on a failed hour) re-reads hours 28T12-29T23 for the markets with `nm_hour` >= 28T12 only (candidates
   `cands_fix.parquet`, fresh state, output `hours_fix/`). These markets are the only ones with an entry or exit moment after 29T19:00 (a trigger is at most 6 h after creation, an exit 24 h after the entry).
   `s2c_merge.py` builds `hours_final/`: for those markets every table row comes from the repair pass, for all other markets from the main pass; the two passes must agree on every snapshot and trigger before 29T19:00 (check in
   out/check_repair_overlap.json). All analysis scripts read `hours_final/`. Hosts and request rules are unchanged; the repair downloads hours 28T12-29T23 a second time (36 hour listings and their files).
3. Record end. In `s5_entries.py` the end of the record is the end of the last hour processed (2026-11-30 00:00 UTC), and an entry whose exit moment lies after it is `exit_after_record` even when the market has settled before
   that moment (section 3 said so only for the missing snapshot); the entries concerned are the last minutes of the window.
4. The refresh of gamma outcomes (`s3_refresh.py`) ran at 09:32 UTC while the repair pass was running (a second, light process; 14 gamma requests); 359 of 1,512 trigger markets were not settled in R4-04's copy, 13 records came back closed.
5. Extra checks written after the freeze and before the full-sample numbers: `check/c1_snapcheck.py` (second replay of one raw hour), `check/c2_midcheck.py` (snapshots against R4-04's minute series), `check/c3_walkcheck.py`
   (second implementation of the walks).
6. 10:05 UTC. Scripts: the absolute repo path was replaced by a path derived from the script location in every script by a mechanical text substitution after all runs; s4, s5 and s6 were rerun and every output table is byte-identical.
   Repo-root literals reappear only if `mk_extract.py` is run again (it patches R4-04's file).
