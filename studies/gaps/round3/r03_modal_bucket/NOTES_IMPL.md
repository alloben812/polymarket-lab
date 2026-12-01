# R3-03 implementation notes (written before any price, tape or outcome of the sample was read)

Executor 2 (after a restart; the first executor left only protocol.md in this folder, nothing in the data folder). Start of this
executor: 2026-12-01 02:04 UTC (`date -u`); the 120-minute budget is counted from this start (hard stop of fetching at 03:44 UTC,
write-up at the latest by 04:04 UTC). Frozen files (protocol.md sha256 962c0f45078f390d46f89417538913149d286f3d56cece3c0780dc14e91a8e66,
round2/COMMON.md sha256 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8, both at 02:04:11 UTC) are not edited.
Data folder: `data/r03_modal_bucket/` (the task names this folder; the protocol text says `data/r3_03_modal_bucket/`; same purpose).

## 1. Hosts and request rules
- gamma-api.polymarket.com, data-api.polymarket.com, clob.polymarket.com (all on the allowed list of round2/COMMON.md). Hugging Face
  (the recorded-book archive, allowed) only for the book audit, which comes last. No other host.
- `net.py`: User-Agent research-probe/1.0, one request per 2 s per host (thread-safe lock), 429 -> pause 90 s, 403 -> final for the host,
  every request logged (host, path, status) in `data/r03_modal_bucket/requests.log`. gamma `/events*` pages above 50 rows need
  `Accept-Encoding: gzip` (the API answers 406 otherwise); sent always.

## 2. Candidate ladders (s0, s1, s2; no price read)
- Listing: calibration_map listing files (endDate 2026-08-25..12-03, volume >= 500) plus own listing for 08-01..08-24. The
  markets/keyset listing is capped at 100 rows a page (about 45 requests a day), so August is read through gamma `/events/keyset`
  (closed=true, event endDate 08-01..08-24, volume_min=500, tag_slug in {tweets-markets, weather}; events come whole). DEVIATION: August
  economics is not listed (the calendar has no August row, so no August economics ladder could match) and August counters/weather
  events without these two tags are not found. Market rows below volume 500 are dropped from the listing exactly as in the protocol;
  candidate events are afterwards fetched whole.
- Family: `calibration_map/common.py classify()` on every listed market, the family of an event = the most frequent one; only
  economics, counters, weather-temp are kept. Candidate = any market of the event has negRisk true.
- Ladder (after the whole event is fetched with gamma `/events?slug=`): event negRisk true (or any market), >= 3 markets in the event,
  every market has outcomes ["Yes","No"] (any order; the Yes token is looked up by name). Other events: status listed in ladders.csv.
- Economics: slug matched by `release_calendar.match()` (calendar not extended); the P is the calendar row time; no match -> dropped
  and listed with the reason (candidates.csv). Tier A and B reported separately. Non-negRisk economics events are not ladders.
- Counters: P = gamma endDate (max over the listed markets of the event). Check on 10 tune counter events (the first 10 of the tune
  sample by sha1 of the slug): the event description is parsed for the window end ("to <Month> <day>, <year> <h:mm AM/PM> ET") and
  converted from America/New_York to UTC; mismatches are reported, P is never changed.
- Weather-temp: slug `(highest|lowest)-temperature-in-<city>-on-<month>-<day>-<year>`; P = 00:00 local time of the day after the
  target day in the city's IANA time zone (`city_tz.csv`, 51 cities, written before any price; zoneinfo handles DST). eventStartTime
  and gamma dates are not used. Sample: eligible candidates (negRisk) with P in a period ordered by sha1(slug), first 300 per period.
- Periods by P (UTC): tune 2026-08-01 <= P < 2026-10-01; report 2026-10-01 <= P < 2026-12-01. Others are dropped (listed).
- Fee rate for the three families: 0.01 (today's schedule); the 0.04 variant is reported separately.

## 3. Prices
- Source: CLOB `POST /batch-prices-history` (up to 20 Yes tokens per request, fidelity 30 min, start_ts = P - 28 h, end_ts = P - 6 h),
  the CLOB prices-history named in the protocol. The data-api v2 `prices-history` (bucket_seconds=1800) returns nothing for markets that
  ended before about 2026-09-02, appends a terminal point with resolution_seconds 0 that carries the settled value (never used), and
  returns points only for buckets with trades; CLOB returns a point about every 30 minutes (timestamp = sampling second) also for
  August markets. Because the window ends at P - 6 h = T of the later horizon, no point after any T is ever requested. A cross-check on
  about 30 tokens against data-api v2 is reported in results.md (not deciding). So the tune period is not limited to September.
- Print of a bucket at T: the last point with t_ts <= T - 1800 and t_ts >= T - 10800 (inclusive both ends). A bucket without such a
  point is not in the ladder at T (this also removes buckets added after T). "No" = 1 - Yes print.
- History-missing ladder (for the 25% condition): fewer than 3 of its buckets have any point in [P - 28 h, P - 6 h].

## 4. Rule details the protocol leaves open
- Numeric order of buckets: key = (class, number) with class 0 for titles containing "or below", "or less", "or lower", or starting with
  "<", "≤", "under", "below"; class 2 for "or above", "or more", "or higher", "or greater", "+", starting with ">", "≥", "over", "above";
  class 1 otherwise; number = the first number of `groupItemTitle` (optional minus sign, commas removed, decimals kept). A title with
  no number (and no class 0/2 marker) is a parse failure; then leg B is not computed for that ladder, and ties of the modal print are
  broken by `groupItemThreshold` (then by slug). The parse check is over the buckets in the ladder at T.
- Modal = highest print at T; tie -> lower bucket in numeric order. Band edges are inclusive: wide 0.40 <= print <= 0.90, narrow
  0.50 <= print <= 0.70.
- Neighbours = the adjacent buckets in numeric order among the buckets in the ladder at T (so nothing added after T is ever a neighbour,
  and a bucket without a print at T is not a neighbour). One neighbour: the whole 10 USD goes to it.
- Check (3) liveness: >= 1 trade (any size, side, token) of the modal bucket's market in [T - 6 h, T] (inclusive). Tape sources, in this
  order: (a) own cache `data/r03_modal_bucket/tapes/<cid>.json.gz` (rows t, price of the Yes token, size, side; no wallet fields kept);
  (b) on-disk tapes of earlier studies (`data/gaps_counter/tapes`, `data/econ_tapes`, `data/gaps_econ/tapes`, `data/culture_tapes`),
  accepted only if the oldest row is at or before the lowest time needed (T - 6 h for the earlier horizon); (c) data-api `/v2/trades?condition=`
  newest first (start/end are ignored by the API for this shape), cursor pages of 1000 rows, until the oldest row is at or before
  the lowest time needed, at most 15 pages. A tape that cannot reach back far enough is "liveness not computable": status
  `liveness_na`, the ladder is NOT placed in the main rule (reported with the share; the "without liveness" variant places it).
  Tapes are fetched only for modal markets of ladders that pass checks (1) and (2) at that horizon in the wide band. The 25% rule
  for liveness uses as denominator the report ladders that reach check (3) in the selected variant.
- Tape variant: entry price of the bought market = the last tape trade (Yes-equivalent: Yes price, or 1 - No price) in [T - 3 h, T]; band,
  modal and neighbours stay by print; no such trade -> not placed in that variant. Neighbour tapes are fetched only for the selected
  variant's horizon on the report period.
- Entry: leg A cost = 1 - print + c; leg B cost = print + c, c = 0.01 main (0 and 0.02 reported); fee per share = rate x cost x (1 - cost);
  shares = stake / (cost + fee); net = shares x (payout - cost - fee). Payout = gamma outcomePrices of the bought token's market after
  the event is closed; any value is used as given (0.5 counts as 0.5; a ladder where no bucket resolved Yes is settled by the same
  numbers). A market whose outcomePrices are missing or are not a probability pair is listed as `unsettled` and the ladder is not placed
  in any variant (counted and listed; its stake would never be released).
- Capital: one 200 USD account per variant and per period (tune and report separately), ladders processed in order of (T, event slug);
  a ladder is placed if 200 - committed >= 10, committed = sum of open stakes; each leg's stake is released at the bought market's
  closedTime (P + 48 h if missing or earlier than T); a stake open at time T (closedTime > T) counts as open. Outcomes are read only
  after all entries of a period are written (the entries file is written before the outcome step starts).
- Variant grid index (tie-break "lower grid index", order as written): 0 H24/A/0.40-0.90, 1 H24/A/0.50-0.70, 2 H24/B/0.40-0.90,
  3 H24/B/0.50-0.70, 4 H6/A/0.40-0.90, 5 H6/A/0.50-0.70, 6 H6/B/0.40-0.90, 7 H6/B/0.50-0.70. Tuning: highest mean net per placed ladder
  (c = 0.01, liveness on) over economics + counters pooled on the tune period; a variant with no placed tune ladder cannot be selected.
- Statistics: D1 = mean net per placed ladder (economics + counters, report). Clusters = family + P rounded down to the hour (UTC).
  D2 = 5th percentile of the bootstrap mean (resample clusters with replacement, 2,000 draws, numpy default_rng(7), D1* = sum of net /
  number of ladders of the drawn clusters). D3a = total net without the family with the largest total net; D3b = total net without the 3
  clusters with the largest total net (largest = most positive). Chronological halves = placed report ladders split at the median T.
  Months by P: October and November (tune: August and September).
- Out-of-sample set (coordinator ruling): ladders whose event slug is not among the 53 economics events of `studies/wallets/economics/
  release_events.json` (the same slug list) and, for counters, not among the 24 Elon post-count events of `studies/wallets/culture/elon_all.py`
  (event slug = marketLink of the xtracker trackings, the same filters, evaluated offline from the saved xtracker trackings). The 53/24
  lists are written to out/ before any outcome.
- INCONCLUSIVE conditions as in the protocol, in this order: placed report ladders < 40 or report clusters (of placed ladders) < 20;
  history-missing > 25% of report ladders; liveness not computable > 25% (denominator above); no tune ladder placed in any variant; then
  the kill rule; then the audit exception and the out-of-sample ruling for a would-be CANDIDATE.

## 5. Book audit (last)
- Hour tags `%Y-%m-%dT%H` containing T = P - H_selected of every report-period economics and counters ladder (all ladders of the sample, from
  the calendar and gamma only), sorted by sha1 of the tag, first 40; at most 40 hour files; category files named from the first hour's
  listing; each raw hour deleted after extraction. If time or a robots/terms check does not allow it, the audit is reported as not
  done and the verdict follows the protocol's INCONCLUSIVE exception where it applies.

## 6. Files
`net.py`, `s0_list_aug.py`, `s1_candidates.py`, `s2_events.py`, later scripts named in results.md; `candidates.csv`, `city_tz.csv`,
`ladders.csv`; `out/*.csv`. Big files in `data/r03_modal_bucket/` (events, ph, tapes, listing).

## After the restart (dated additions; the frozen copy NOTES_IMPL.frozen.md, saved 2026-12-01 02:16 UTC, is unchanged)
- 2026-12-01 02:33:29 UTC: tune period run on economics + counters pooled (197 tune ladders: 31 economics, 166 counters), tapes for the
  178 modal markets of the tune period fetched or read from disk before that (own cache). Result file `out/tune_variants.csv`.
  FROZEN VARIANT: grid index 4 = `v4:H6/A/0.40-0.90` (H = 6 h, leg A: buy "No" of the modal bucket, band 0.40-0.90), tune D1 = -1.7613 USD per
  placed ladder over 94 placed tune ladders (all 8 variants have a negative tune D1; the rule picks the largest). Written to
  `out/tune_selected.json` at 02:33:29 UTC. Nothing of the report period was computed before this time; report-period prices (not
  outcomes) had been downloaded in the background while the tune period was being computed, and no report entry or outcome was looked at.
- Outcome rule refinement (does not change any placement): a placed ladder whose bought market has no valid outcomePrices pair stays
  placed (placement cannot depend on an outcome) and is excluded from the net statistics as `unsettled` and listed; the frozen notes said
  such a ladder would not be placed, which would need the outcome before the entry.
- 2026-12-01 02:37 UTC, book audit: the first hour of the sha1 order (2026-10-28T12) holds only the FOMC ladders, so its file list/scan
  named `economy` and `uncategorised`; the second hour (2026-10-09T10, counters) named `pop-culture` and `politics`. Categories used for
  all 40 hours: economy, politics, pop-culture, uncategorised, plus the hour's opening_state (all other category files are not read).
  Hours are processed in sha1 order; audit extraction keeps only rows of the markets of the report ladders whose T falls in the hour.
  Audited ladders = placed ladders of the selected variant (report) whose T hour is among the 40 hours; the book check uses top of book
  only (best_bid_ask of the stored token, mirrored for the other token; opening_state if no row before T), size at the touch is not checked, so
  the book-cost D1 is an upper bound on fills. "Empty at <= cost + 0.02" = the touch is worse than modelled cost + 0.02 or absent.
- 2026-12-01 02:50 UTC, control and tapes: weather-temp control run with the frozen variant only (control sample of 300 ladders per period, all sample
  ladders passed the ladder test); weather tapes fetched for the selected horizon (H = 6 h) only, page cap 6 per market. Tapes of the report
  economics/counters modal markets came from disk (146) or the API (6), those of the tune period from disk (20) or the API (158); no
  ladder had "liveness not computable" in any variant.
- 2026-12-01 02:47 UTC, book audit: all 40 hours extracted (79 distinct T hours in the report sample; the first 40 of the sha1 order; the other 39 are not processed
  because of the 40-hour cap). Limitation found when reading the result: a T on the exact hour start (46 of the 49 audited placed ladders) has its
  10-minute liveness window [T - 10 min, T] in the previous hour file, which is not part of the 40 hours, so those ladders are "not evaluable" (neither live
  nor confirmed frozen); the book state at T then comes from opening_state (the book at the hour start, i.e. at T). Reported separately in results.md.
- Interpretation notes: (1) the 54 economics slugs of the discovery list come from the same filter as `checks2.py` (sched_T non-null); the README says 53 (one
  event not identified), so the out-of-sample economics set is at most one ladder smaller than strictly necessary; (2) the 24 Elon events are the trackings of
  xtracker with end before 2026-11-26.
