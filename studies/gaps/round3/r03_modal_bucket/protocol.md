# R3-03 (RND1-12). Is the most expensive bucket of a ladder overpriced a fixed time before the publication?

DRAFT, written 2026-12-01 ~01:12 UTC (`date -u`) before any price, tape or book row of the sample was read. It becomes frozen only when the coordinator commits it as `protocol.md`. Common rules: `studies/gaps/round2/COMMON.md` and `studies/gaps/round1/COMMON.md` through it, except where noted here. Registry id `RND1-12` in `catalog/pool.json`. A taker test: no resting order, so the queue rule does not apply to the main rule.

## Question
In ladders of mutually exclusive buckets (economics numbers, post counters; daily temperature as a negative control), is the bucket with the highest "Yes" price at a fixed time T before the resolving publication overpriced, and does buying its "No" (or the "Yes" of its neighbours) at a price a trader could have got, after the taker fee, make money per ladder on October-November with the rule fixed on August-September?

## What is already known
- Origin, post hoc (`studies/wallets/economics/README.md`, "Calibration", `checks2.py` part 6; 53 scheduled-release events of Sep-Nov 2026, both sides of every market, edge per 1 USD share after fee): bucket 0.50-0.70 at 1 day before: -0.101 (45-54 bets); 0.30-0.50: +0.118 (44-56 bets); at 7 d / 1 h: -0.037 / -0.023 and +0.049 / +0.032; 0.70-0.90: -0.032 / -0.001 / -0.027. The authors call it a pattern among 21 cells. These 53 events overlap both periods of this test.
- Counters (`studies/wallets/culture/README.md`, "Elon post-count events", 24 events 21 Oct-25 Nov, 12 exploratory variants, prices-history + 1 c): pace bucket at T-12h -31.4 c (t -3.5, 5 hits in 23, cost 0.53); pace+1 +13.0 c (t 1.4); pace-1 +13.5 c (t 1.3). `studies/gaps/counter_markets/results.md`: the price beats a pace model in Brier in 15 of 16 cells (0.152 vs 0.159).
- Calibration already measured, not repeated here: `studies/gaps/calibration_map/results.md` (B11, B12 rows, `catalog/pool.json`): 0 of 828 cells; per binary market (token 0, favourite vs long shot, no ladder ranking) long shots lose: economics -2.80 / -1.81 c net (early / late; t -1.3 / -0.5), counters -2.67 / -1.02, weather-temp -2.72 / -2.83 (t -2.4 / -1.7). The modal bucket's "No" is a long shot only when the modal is above 0.50, so this test conditions on rank inside a ladder, which the map did not. R11 (`studies/gaps/maker_edge_map/results.md`): no maker edge outside one cell; not a taker test.
- Decided-side tests (`docs/strategy-pool.md`, "Итоги проверок раунда 1/2"; RND1-04, RND1-05M, RND2-03 KILL) concern after-outcome prices; this test stops at T, long before the outcome is known.

## Data
- Ladder list: `data/gaps_calibration_map/listing/*.jsonl.gz` (gamma closed markets, endDate 2026-08-25..12-03, volume >= 500, with event slug, negRisk, tags, eventStartTime) gives event slugs; markets ending 2026-08-01..08-24 are listed the same way (`s1_list.py` call, closed=true). Every candidate event is then fetched whole with gamma `/events?slug=<slug>` (closed events return all their markets, volume < 500 included). Saved under `data/r3_03_modal_bucket/`.
- Family, first match wins, by `studies/gaps/calibration_map/common.py` `classify()`: economics, counters (tweets / -posts- / truth-social-post), weather-temp (control). Box office and all other families are out.
- Ladder: a gamma event with negRisk true, >= 3 markets, every market binary Yes/No. Economics events must match a row of `studies/gaps/econ_release_lag/release_calendar.py` (67 releases, 2026-09-01..11-25, fixed before any tape; tier A and B both used, split reported); unmatched economics events are left out and listed.
- Prices: CLOB `prices-history` of the "Yes" token of every bucket, bucket_seconds = 1800 for all periods (300 s points are gone beyond 60 days; nothing returns for markets that ended before about 2026-09-02, so the tune period is in practice September). "No" = 1 - "Yes" print.
- Tape for liveness and the tape variant: data API trades by conditionId (as `data/econ_tapes/`, `data/gaps_counter/`); on-disk files first, fetched only for the modal bucket and its two neighbours.
- Control sample: weather-temp ladders ordered by sha1 of the event slug, the first 300 of each period, fixed before any price is read. Economics and counters: all ladders.
- Book audit (spread): hour tags (`%Y-%m-%dT%H`, as `leads_archive_replay/lead1/hours.py`) containing T of every report-period economics and counters ladder, computed from the calendar and gamma only, sorted by sha1 of the tag; the first 40 are fetched (at most 40 archive hour files per executor run; all files of one hour count as one), with opening_state plus the category files that hold these markets (named in NOTES_IMPL.md from the first hour's listing). Each raw hour is deleted after extraction.

## Rule (per ladder; all times UTC)
- Publication P: economics = the calendar row time; counters = gamma endDate (the executor checks on 10 tune events that the rules text names the same window end and reports any mismatch); weather-temp = 00:00 local time of the day after the target day, the day parsed from the slug and the city's time zone from a table written into NOTES_IMPL.md before any price. P never uses closedTime, outcomePrices or any later field.
- Fixed time T = P - H. Variant grid (8, fixed): H in {24 h, 6 h} x leg in {A: buy "No" of the modal bucket; B: buy "Yes" of its two neighbours} x band in {modal print 0.40-0.90; 0.50-0.70}.
- Print of a bucket at T: the last prices-history point with timestamp <= T - 1800 s and >= T - 3 h (the point's bucket is closed before T whatever the API's labelling). A bucket without such a point is not in the ladder at T.
- Modal bucket: the highest print at T; tie: the lower bucket in numeric order. Numeric order: the first number in `groupItemTitle`; "or below"/"<" first, "or above"/">" last; if any bucket fails to parse, leg B is not computed for that ladder (leg A still is).
- Placement checks at T, in this order; the first that fails names the ladder's status: (1) >= 3 buckets in the ladder at T; (2) modal print inside the band; (3) liveness: the modal bucket's market has >= 1 tape trade in [T - 6 h, T]; (4) leg B only: both neighbours exist (one neighbour: the whole stake goes to it); (5) capital.
- Entry price (taker, the spread caveat: a print sits at the bid or the ask and says nothing about the spread): leg A cost per "No" share = 1 - print + c; leg B cost per "Yes" share = print + c; c = 0.01 (main), 0 and 0.02 reported. Fee per share = 0.01 x q x (1 - q), q = cost (today's schedule for these families).
- Stake S = 10 USD per ladder: shares = S / (cost + fee); leg B splits 5 + 5. Result = shares x (payout - cost - fee), payout 1 or 0 by gamma `outcomePrices` of the bought market (0.5/0.5 pays 0.5). Outcomes are read only after all entries of a period are written.
- Capital (one 200 USD account per variant, ladders in order of T): committed = sum of open stakes; a ladder is placed only if 200 - committed >= 10; a stake returns at the bought market's closedTime (P + 48 h if missing; used only for release).
- Tuning: on ladders with P in 2026-08-01..09-30, the variant with the highest mean net per ladder over economics + counters pooled is selected (tie: lower grid index, order as written above); then frozen and applied unchanged to P in 2026-10-01..11-30 (report).

## Deciding numbers (selected variant, report period, economics + counters pooled; each placed ladder counts once)
- D1: mean net USD per ladder; D2: bootstrap p5 of D1 over clusters (cluster = family + P rounded down to the hour; 2,000 draws, seed 7); D3: total net with the family of the largest total removed, and with the top 3 clusters removed.

## Kill conditions (applied only when no INCONCLUSIVE condition holds; that order decides)
KILL if D1 <= 0, or D2 < 0, or either number of D3 <= 0 (one family or three clusters carry the total).

## INCONCLUSIVE conditions (rank above every kill condition)
Fewer than 40 placed report ladders or fewer than 20 report clusters; prices-history missing for more than 25% of report ladders; liveness (3) not computable for more than 25%; no tune ladder placed in any variant. Deliberate exception to the order: if no kill fires but fewer than 20 audited ladders are live in the book audit, or the audit's book-cost D1 (below) is <= 0, the verdict is INCONCLUSIVE (buyability unknown), not CANDIDATE.

## Also reported
All 8 variants on both periods; D1 by family and month and chronological halves; the control (weather-temp) with the selected variant (if its D1 and D2 are >= the test families', the effect is likely a print artefact, said in results.md); D1 without liveness (3); c = 0 / 0.02; fee 0.04 (pre-21 Nov regime); tape variant (entry = last tape trade in [T - 3 h, T] instead of the print); D1 on ladders outside the 53 discovery events and outside the 24 counter events; book audit: book liveness (a `book` or `price_change` row of the market received in [T - 10 min, T], else frozen; frozen recordings exist, `leads_archive_replay/lead1/audit.md`), real "No" ask (1 - best "Yes" bid) vs modelled cost, share where it exceeds cost by > 0.01, D1 with the book cost on live audited ladders (an entry that the book shows empty at <= cost + 0.02 is not placed); hit rate of the modal bucket (count per ladder) against its mean print; status counts; ladders and hours not processed and why.

## What each outcome means
KILL: RND1-12 closes with the numbers; a positive family or band does not reopen it. CANDIDATE: no money; the report is not out of sample for the economics origin (the 53 events cover Sep-Nov), so the next step is a live paper record of the frozen variant on December ladders with recorded books. INCONCLUSIVE: the missing piece is named; more audit hours may be fetched in a new run (next 40 of the sha1 order).

## Traps
Prices-history is a last print or a mid-like snapshot (`calibration_map`): it is not an ask; c and the audit stand in for the spread. Hindsight: P from closedTime or the outcome; modal chosen from a print after T; buckets added to a ladder after T (counters add buckets) must not enter the ranking. Calibration is not repeated: per-market favourite/long-shot is B11/calibration_map. Correlated ladders (CPI m/m, core, y/y on one morning) are one cluster. Weather events before late September often lack eventStartTime: P comes from the slug and time-zone table, not from gamma. Old fee regime (0.036-0.048 on economics before 21 Nov) made past traders pay more. A 0.5 payout or a ladder with no "Yes" winner is counted as settled, never dropped. No wallet addresses in any file.

## Coordinator's rulings (frozen with this file on 2026-12-01 01:14 UTC; they decide where they differ from the text above)

- Out of sample. A CANDIDATE additionally needs D1 above 0 on the report ladders that are outside the 53 economics
  events and the 24 counter events of the discovery studies, with at least 20 such ladders. If that number is at or
  below 0, or there are fewer than 20 such ladders, the verdict is INCONCLUSIVE. No kill condition is added.
- The release calendar is not extended; economics ladders outside it are dropped and listed.
- The main cost is the print + 0.01, and the book audit may turn a would-be CANDIDATE into INCONCLUSIVE, as written.
- The archive categories are named from the first hour's file list. P for counters and for the weather control is
  defined as written.
- Requests follow `studies/gaps/round2/COMMON.md`. Another run may download from the archive at the same time: on a
  429 pause 90 s and continue.
