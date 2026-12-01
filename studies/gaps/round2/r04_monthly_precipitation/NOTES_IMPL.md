# RND2-04 implementation notes

Written by the executing agent on 2026-12-01, before any deciding number (D1 net value, the median winner ask, the label check) of
this test was computed. A byte copy is saved as `NOTES_IMPL.frozen.md` at the moment this file is finished. The frozen rules are not edited
(sha256 at start, 2026-12-01T00:32:40Z by `date -u`: round2/COMMON.md 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8,
protocol.md 073d34a98506b8ed45de9aa1e57cc9c52f7da29375e3f61697eaccc816a5feec, round1/COMMON.md
1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38).

## What was looked at before this file (disclosed)

- Gamma event records of the nine events and of their 60 legs: titles, rule texts, bracket labels, `closed`, `closedTime`,
  `outcomePrices` (settled for September and October; live prices for November), fee schedule, reward fields. The printout that listed
  the legs carried `outcomePrices`, so the settled winners of September and October were seen before this file. They are used only to score
  (right or wrong label) and to run the label check, never to build a label.
- The IEM text archive was fetched once per product for the whole window (CLINYC, CLISEA, CLMNYC, CLMSEA, CF6NYC, CF6SEA, 2026-08-31 to
  2026-12-01 02:00Z) and the three CLM headers and the PRECIPITATION "TOTALS" line of each CLM were printed for the format. So the monthly totals
  of August, September and October (NYC: 8.64, 5.31, 2.22; Seattle: 0.56, 1.46, 1.29) were seen. The first look at them showed that the
  September Seattle CLM total (1.46) sits in the bracket 1-1.5" while gamma's settled winner is 1.5-2". That is one label disagreement known
  before the notes; the rules below were written without any change for it.
- No order book, no quote, no ask and no fee value of any leg was looked at.
- Disk survey for recorded books of the 60 legs (condition ids and token ids from gamma): `data/datasets/pflow_weather` (2026-10-02..12),
  `data/datasets/houroux_weather` (markets files 10-02..10-11), `data/datasets/houroux` (discovery file: 4 rows of 2 conditions, no book rows
  of any leg token), `data/rewards_yield_map/candidates.json` (1,399 candidates, 0 legs), `data/exchange_sweep_books/ext_hours` (market files, no weather
  category). Result: no leg of the nine events has a recorded book on disk. Books therefore come from the archive hours (below).

## Hosts

- Allowed without a further check (round2/COMMON.md): gamma (Polymarket public read-only), Hugging Face recorded-book archive, Iowa Environmental Mesonet.
  IEM robots.txt read (disallows /usage/, /tmp/, /archive/nexrad/, /archive/raw/; `/cgi-bin/afos/` is open); its disclaimer page says the
  materials are public domain and may be used freely for any lawful purpose.
- Met Office (`www.metoffice.gov.uk`, needed for the London events through `heathrowdata.txt`): robots.txt read (it does not disallow
  `/pub/data/`); the website terms of use (`/policies/tandc`) say: "you may not use any robot, spider, deep-link, page-scrape or any other
  automated device to monitor or copy any Content from the Site". Under round2/COMMON.md ("if either forbids automated reading ... the host is not used")
  and the protocol ("the Met Office file is used only if its robots.txt and terms allow programs; otherwise the London events are left out and
  counted") the file `heathrowdata.txt` is NOT requested. The three London events (21 legs of the 60) are left out and counted. Requests made
  to that host: robots.txt, the legal index, one failed guess of a terms URL, the terms page (all HTML pages of legal text, no data file).

## Events and legs

Nine events, found through gamma (tag `weather`, closed true and false, paged; slug check): NYC, Seattle, London x September, October, November 2026
(event ids 941972, 941971, 941961, 1108649, 1108666, 1108627, 1283559, 1283558, 1283557); 60 legs (NYC 6, Seattle 7, London 7 per month).
Bracket bounds are read from the leg's `groupItemTitle` (`<2"`, `2-3"`, `>6"`, `<35mm`, `110mm+`). A bracket is [lo, hi): a value exactly
at a boundary belongs to the higher bracket (rule text: "falls exactly between two brackets ... resolve to the higher"). Upper bound of the
top bracket = none (never dead by accumulation); lower bound of the bottom bracket = 0.

## Text products (IEM AFOS archive, the CLI/CLM/CF6 of the two US stations)

- Products: Central Park = CLINYC / CLMNYC / CF6NYC (KOKX); Seattle = CLISEA / CLMSEA / CF6SEA (KSEW; Seattle-Tacoma Intl Airport). The market's
  source text says "Seattle City Area" on the WRH climate page; the IEM archive holds the Sea-Tac products only, so Sea-Tac is the label station
  (assumption, flagged; the label check against gamma tests it).
- Archive timestamp of a product = the WMO header time DDHHMM (UTC) placed in the month and year that make it fall within 3 days of the local
  issue line of the product text; this is the `entered` time of the IEM listing (minute resolution). The decision time is that + 600 s. For every
  product that fixes a decision time (first dead CLI per basket, the CLM) the timestamp is checked against `api/1/nws/afos/list.json` (`entered`).
- CLI value: block "PRECIPITATION (IN)", row "MONTH TO DATE", first number. The month of the product is the month of its "CLIMATE SUMMARY FOR <MONTH> <D> <YEAR>"
  line (so the early-morning report of the 1st, which summarises the last day of the previous month, counts for the previous month). "T"
  (trace) counts as 0.00; "M" or no value: the product is skipped and counted. All CLI versions are used (the 4 PM preliminary,
  evening, early-morning final), each at its own archive time, corrections ("COR"/"RRA" headers) as separate products at their own time.
- Dead rule (as written): a bracket with a finite upper bound U is dead from the first CLI product (by archive time) of its month whose MONTH TO DATE >= U + 0.05
  (inches; inclusive); label: its NO token wins. Decision time = archive time + 10 min. Brackets that reach U <= value < U + 0.05 are never
  dead and are listed. Brackets above the winner are not "dead by the rule" (no accumulation can kill them); they are decided only by the CLM and are shown as an
  information line, not in the deciding number.
- Winner rule (as written): the bracket containing the TOTALS value of the PRECIPITATION (INCHES) block of the FIRST CLM of the month for the station by archive time;
  decision time = that archive time + 10 min. Later CLM versions (corrections) are tabulated; if one changes the bracket, it is reported (the deciding number
  keeps the first one, as a trader acting at +10 min would have).
- CF6 is used only as a cross-check table (monthly total of the CF6 of the first day of the next month vs the CLM vs the last CLI month to date).
- London: no label source is readable under the rules, so no London number is computed.

## Books (recorded hours) and the 40-hour cap

- Archive: `chitoyuuri/polymarket-l2-v3-1-archive`, v3.1, per hour `<tag>.weather.parquet` (or its `weather.pN` parts, listing API) plus
  `<tag>.opening_state.parquet`; both downloaded, rows of the leg assets extracted with code adapted from
  `studies/gaps/round2/r03_decided_earthquakes/extract_eq.py`, then both raw files are deleted at once. If a leg's rows are not in the weather
  category file the extractor reports 0 rows; the window counts as missing (other categories are not searched).
- Windows: one per (dead leg, decision time) and one per (winner leg, CLM decision time), only where the decision time is before the market's gamma `closedTime`.
  Hours: the hour containing the decision time. The cap is 40 hour files at most, chosen before any hour is fetched: first all hours that contain a
  CLM decision time of a US event with an open window; then greedy by the number of not-yet-covered windows (ties: earlier hour first), until 40.
  A failed download is skipped and the next greedy hour is used, up to 40 downloads (counting failures).
- Replay (receive clock = timestamp + recv_lag_ms, order by venue timestamp, snapshots before changes at the same time, then row_ordinal, running maximum so the
  receive time is non-decreasing): book of the stored token = opening state of the hour, then every `book` snapshot (replaces both sides) and
  `price_change` (new absolute size of a level). Stored token = the one with more price_change rows of the leg in the fetched hours; the other
  outcome is its mirror (its asks = 1 - stored bids). Prices as integer thousandths. A leg with no row at all in the hour (no opening state, no row) = book missing.
- Evaluation times: the decision time, then every 60 s, only inside fetched hours and before the leg's `closedTime`. Every evaluation time of a leg that lies inside any fetched hour and
  before its closedTime counts; unfetched hours are reported as not evaluated, so D is a lower bound on the full-life value.
- Takeable level at evaluation time t: the ask level in winner terms (dead leg: the NO token; winner leg: the YES token) with price q <= 0.985, displayed at t and
  displayed without a zero-size interruption over (t - 5 s, t]; depth = the smallest size displayed at that level during [t - 5 s, t]. Taken-level memory as in
  round1/r05_decided_rewarded: a taken level is flagged, the flag clears when its size becomes 0, only then it counts again; all depth is taken at once, no impact
  between levels, no size cap.
- Fee per share = 0.01 x q x (1 - q) (gamma `feeSchedule`: rate 0.01, exponent 1, takerOnly; makers pay nothing). Net value of a take of size s at q: label right
  s x (1 - q) - fee, label wrong - s x q - fee (the coordinator's clarification: a wrong label is a full loss of the size taken). Right/wrong = gamma `closed` and
  `outcomePrices` exactly ["1","0"]/["0","1"] (YES first), used only to score. A leg without a settled price (November) is unscored: shown at the label value, not counted
  in D, not in a kill.
- Liveness (written before computing): an evaluation time is "live" when the replayed book of the leg is known, its best bid and best ask equal the latest
  `best_bid_ask` row received at or before t whenever that row is newer than the latest snapshot, and at least one row of the market (any of book, price_change,
  best_bid_ask, last_trade_price) was received within 30 minutes before t, the opening state counting as a row at the hour start. D is reported for all evaluation
  times and for live ones; the verdict uses all (the protocol names no filter).

## Deciding numbers (as the protocol names them)

- D = total net available value (USD) over all legs of all events, dead-leg NO takes plus winner-leg takes, on scored legs.
- M = the median over events of the best displayed ask of the winner's YES token at the first evaluation time (CLM + 10 min). No ask displayed or event whose
  market had closed before CLM + 10 min: no value for that event; an event with a book but an empty ask side counts as 1.00 (nothing buyable). Reported both ways.
- L = the number of labels (dead legs and winner legs) that differ from the settlement (gamma). Dead leg: label NO, wrong if the market settled YES. Winner: wrong if
  the market settled NO. Also reported: the count of events whose winning bracket by CLM differs from the gamma winner.
- Reported with them: sample sizes (events, legs, windows, hours, evaluation times), halves by decision time (earlier and later half of the windows), share of D in the top 1, 3 and 10 clusters
  (cluster = event; with at most 9 events the top 10 is all of them), the CLI / CLM / CF6 consistency table, the list of hours not processed. The protocol asks for no bootstrap.

## Verdict rule (as written in the protocol and round2/COMMON.md, with the reading of the open points)

Order: INCONCLUSIVE ranks above every kill condition. INCONCLUSIVE if (a) books exist for fewer than 6 of the 9 events (the specification: "no books for more than 3 of 9 events"), where an event without a
readable label source (London: terms forbid the file; an event whose CLM does not yet exist: November) is unusable for the books count as well as for D, because the number of events
with both label and book is what the specification's 6-of-9 is about; or (b) no CLI archive; or (c) a deciding number that cannot be computed on all nine events (round2/COMMON.md: "a deciding number that cannot be
computed gives INCONCLUSIVE"). The date of the run is 2026-12-01 00:3x UTC: the November CLM (issued on 1-2 December) is not in the archive, and the Met Office file is not used, so (a) and (c) are known to
hold before any number is computed. D, M and L are still computed on the events that can be computed (the four US events of September and October; for November only the
dead-leg part that rests on the CLIs of 1-30 November, unscored), and reported as information with the sentence "would have fired / not fired if the sample had been complete", never as the verdict.
If, against the expectation, the November CLM appears in the archive before the run ends, it is used (re-read at the end of the run) and the November events count.
If the verdict is INCONCLUSIVE the results name exactly what a live log on 1-2 December (and 1-2 January for December) would have to record.

## Code

`studies/gaps/round2/r04_monthly_precipitation/`: `net.py` (rate-limited requests), `fetch_text.py` (IEM products), `s1_products.py` (parse, labels, decision times, CLI/CLM/CF6 tables), `s2_hours.py` (hour plan), `fetch_hours.py`
+ `extract_leg.py` (archive hours), `s3_replay.py` (replay, takeable levels), `s4_tables.py` (D, M, L, tables, results csv). Intermediate files: `data/r04_monthly_precipitation/` (git-ignored).

## Process notes (added after the deciding numbers; no rule changed; the frozen copy is not touched)

- 00:41Z NOTES_IMPL.frozen.md saved (sha256 dda0aaa4922c39e8c4c28fb389507c56cfcc4d9c646df05ec8dd04fc48031491). After that, in this order: `s1_products.py` (labels, dead times), `NOTES_ADDENDUM.md` + `s2_hours.py` (hour plan: 13 core hours + 27 round-robin extension hours = 40),
  the 40 hours fetched and extracted (no failure), `s3_replay.py`, `s4_tables.py`, `s5_info.py` (hindsight quote table).
- Parser fixes before any deciding number (all in product parsing, none in a rule): CF6 time placement and daily-table sum; trailing "R" flag on two Seattle CLI values; the first parse of CF6 failed on products without a local-time line.
  The first run of `s1_products.py` printed the dead times; no table of nets existed yet.
- After the first replay run: columns `bba_seen`, `bba_match`, `rows_30min` were added to evals.csv and the run repeated; the taken levels were byte-identical (file compared). `s4_tables.py` got the columns `window_minutes` and `eval_share_of_window`.
- The IEM listing check (`s1b_verify_times.py`) found the NYC October CLM entered at 15:33 (header 15:40). The labels file keeps the header time; the window is closed before the decision either way.
- The November CLMs were looked for again at 00:49Z (IEM, CLMNYC and CLMSEA, window 30 Nov to 1 Dec 12:00Z): "Could not Find". Not in the archive, as expected.
- The Met Office terms text read for the host check was deleted from the data folder after reading (no content kept).
