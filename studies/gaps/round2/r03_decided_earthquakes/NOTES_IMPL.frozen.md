# RND2-03 implementation notes (decisions the protocol leaves open)

Written by the executing agent on 2026-12-01 before any deciding number (D1, D2, depth, windows, fills) was computed.
Start 00:11:56 UTC by `date -u`. sha256 of `round2/COMMON.md`, `round2/r03_decided_earthquakes/protocol.md` and
`round1/COMMON.md` were recorded at the start (see results.md). The protocol is not edited. A copy of this file is saved
as `NOTES_IMPL.frozen.md` at the moment it is complete (later changes go to the "Process notes" section of results.md,
never into this file).

Computed before this file was written (none of them is a deciding number): the FDSN pull and its parse (621 events,
magnitude 5.0+, 2026-08-18..2026-11-30), the gamma event list (tag earthquake / earthquakes, 188 events), and Step 0.

## Data sources actually used
- Lab listings on disk: `data/exchange_sweep_books/meta/markets*.parquet` (slugs) and `data/exchange_sweep_tapes/sample_full.json.gz`
  show earthquake markets (family weather-other) but are partial (about 130 earthquake slugs). Gamma is therefore the market list
  (public read-only, `/events?tag_slug=earthquake|earthquakes`, 5 paged requests). The lab listing is used only as a cross-check.
- Recorded hours on disk (`data/exchange_sweep_books/hours`, `ext_hours`, 20-29 Nov and 2-6 Nov): these hold derived tables only
  (`mk` per-market trade counts, `ev` jump events, `rt` round trips, `index`), no book levels and no trades. They cannot give
  depth or queue. So no raw book exists on disk for any earthquake market; every book comes from archive hours fetched under the
  40-hour cap (rule below). The `mk` tables are used only as a cross-check of which earthquake markets traded in an hour.
- Tapes: the Polymarket data API `/v2/trades?condition=<cid>` (public, taker-only rows, keyset paging), one tape per labelled market.
  Wallet and profile fields are dropped on read and never written. Tape rows are mapped to winner-token terms (below).
- Catalogue: one FDSN pull, QuakeML, `includeallmagnitudes=true`, `eventtype=earthquake`, 2026-08-18T00:00..2026-12-01T00:00,
  magnitude >= 5.0, 621 events. Preferred magnitude = the magnitude object named by `preferredMagnitudeID`; place = the
  `earthquake name` description; origin = preferred origin time. The pull is of 2026-12-01 (final values): labels therefore carry
  hindsight about revisions after the decision moment; the rule's margin of 0.2 is the answer to that and the number of events that
  were revised across a threshold is Step 0.
- R09 queue rule, quoted before computing. The registry entry R09 (`catalog/pool.json`, id R09-sports-postgame-bid) points to
  `catalog/raw/r3_structure.md` and `NOTES.md` (check of 27.11). The resting-bid leg there reads: "Maker-bid capacity: taker SELLs of
  the eventual winner at price >= 0.90 in the same window: shares, $ and the maker's gain (1 - price) per share, zero maker fee"
  (section "Protocol written before the resolution-window study"), reported as "Resting bids (taker sells at >= 0.90, zero maker fee): at
  0.99-1, $17.36M of the eventual winner was sold in 237 markets ... maker gain $24.6K ... +0.135% on turnover". That study has no
  queue model at all: every taker sell at or above the price is counted as the bid's fill. `NOTES.md` says: "No dataset gives queue
  position. Past depth exists only where someone recorded the WebSocket." and "Queue position is not observable on the tape: needs an
  L2 replay before anyone believes it." So "queue as in R09" has no content beyond "fills come from taker sells in the tape". The
  coordinator's clarification supplies the rule used here (below): a bid fills only after the displayed size ahead of it at that price
  has traded; fills are tape trades at or below 0.97 after the bid time. The R09 reading (every tape sell counts, queue ignored) is
  computed as an information line (maker upper bound), not as the verdict leg.

## Market classes and window geometry (all from gamma descriptions)
Universe: gamma events with the earthquake tags whose observation window ends after 2026-08-18 and whose markets are closed on
gamma with outcomePrices exactly [1,0] or [0,1] and a `closedTime` <= 2026-11-30T23:59Z. Markets still open on 2026-12-01 (the November
"by November 30" and "where ... November" ladders, weekly Nov 30-Dec 6, annual markets) are listed as information with their label and
current gamma price and are not in D1 or D2 (no settlement to compare). Not earthquake-catalogue markets (Kilauea, natural-disaster,
is-earth-flat, megaquake text markets whose description does not name a magnitude) are excluded and listed.
- Class T (threshold ladders): "Will a M+ earthquake occur worldwide by <date>" (`how-strong-of-an-earthquake...`, `megaquake...`
  where the description gives a magnitude) and "Will a M+ earthquake occur in <country> this month" (`where-will-a-6pt0...`).
  Window start: market `startDate` (worldwide) or the first instant of the month in ET (country); window end: last instant of the month
  in ET (worldwide: gamma endDate which equals it; country: the month named in the slug). ET = UTC-4 until 2026-11-01T06:00Z, UTC-5 after.
- Class N (count ladders): weekly "How many 5.5+ / 6.5+ earthquakes worldwide <Mon d - Sun d>": window = Monday 00:00 ET to Sunday
  24:00 ET (end = start + 7 days). Bucket from the question: "<=K", "N", "more than K".
  The critic calls these the weekly ladders and puts them in the market set, but gives no labelling rule for counts; the rule below is
  my extension of the specified margin rule and is flagged "extension" in every table. Verdict is computed on T + N + D together and on
  T alone, and both are printed; where they differ in verdict the difference is stated.
- Class D (daily maxima): `biggest-earthquake-<date>`, brackets Under 5.3 / 5.3-5.4 / 5.5-5.6 / 5.7-5.8 / 5.9-6.0 / 6.1 or more, UTC day,
  rounded to a tenth, revisions count until 14:00 ET next day. Also an extension of the rule (interval logic below).
Class D and N windows: defined by labelling rules only; extension flagged.

## Labelling rules (frozen before any label is computed)
Margin delta = 0.2 on the magnitude (the specification's +/-0.2). An event is "robustly in" for threshold T if mag >= T + 0.2, "robustly
out" if mag < T - 0.2, else in the band (ambiguous). Count of events from the 621-event pull with origin in the window.
- T worldwide: decided Yes at origin + 30 min of the earliest event in the window with mag >= T + 0.2. Decided No at window end + 24 h if no
  event in the window has mag >= T - 0.2. Otherwise unlabelled (band).
- T country: same, with the country named by the place. Place text is split at its last comma; the last part is the country, or a US state
  (50 states and DC -> "United States"). Anything else (a place with no comma, i.e. a region name, or "Puerto Rico" and similar) is
  "unplaced". Yes needs an event >= T + 0.2 that names the country. No needs: no event >= T - 0.2 that names the country AND no
  unplaced event >= T - 0.2 in the window (sea / boundary trap); an unplaced event >= T - 0.2 makes the country No unlabelled. A named-country
  event in the band [T - 0.2, T + 0.2) for the country makes it unlabelled.
- N: robust count r(t) = events with mag >= T + 0.2 (T = 5.5 or 6.5) with origin + 30 min <= t; possible count p = events with mag >= T - 0.2.
  During the window, counts only grow: "more than K" is decided Yes and "<=K" and exact "N<=K" decided No at origin + 30 min of the
  (K+1)-th robust event. Exact N with N < r is decided No at that moment as well. At window end + 24 h, if r == p (no band event) the count is c = r
  and every still-undecided bucket is labelled by c (exact N: Yes iff c == N; "<=K": Yes iff c <= K; "more than K": Yes iff c > K); if r < p the
  still-undecided buckets whose answer depends on c in [r, p] are unlabelled, the others are labelled.
- D: for the day, the interval of possible day maxima is [L, U] with L = max(mag - 0.2), U = max(mag + 0.2) over the day's events (a day with
  no pulled event: [0, 5.2]). Bracket b has the real interval [lo - 0.05, hi + 0.05) (Under 5.3: (-inf, 5.25); 6.1 or more: [6.05, inf)).
  During the day L(t) only grows: bracket b is decided No at origin + 30 min of the first event after which hi + 0.05 <= L(t). At day end + 24 h
  (always after gamma closes for class D, so it makes no window): Yes iff [L,U] inside b, No iff disjoint, else unlabelled.
- Decision time = origin + 30 min of the triggering event or window end + 24 h, but not before the market `startDate`.
- Window = [decision time, gamma `closedTime`]. A label with closedTime <= decision time is "late" (counted, no window). Settlement = the
  winner of gamma outcomePrices. The decided (winning) token is Yes or No by the label.
- A labelled window is counted for the sample condition if the market is settled 0/1, the label exists, and closedTime > decision time.
  Sample condition: >= 15 labelled windows, and books for at least half of them (COMMON, coordinator).
- D2 = number of labels (market x side) whose side differs from the gamma settlement, over all labelled settled markets (late labels
  included); also printed over windows only. Each disagreement is listed with market, event, magnitude and the catalogue rows.

## Books and the 40 hour files
- Archive: `chitoyuuri/polymarket-l2-v3-1-archive` v3.1, per hour `<tag>.weather.parquet` (and split parts `weather.pN` if any) plus the
  `opening_state.parquet` of the hour. Both are downloaded, rows of the earthquake assets extracted (extract code copied from
  `studies/gaps/soccer_follow_books/extract.py`, category weather instead of sports), then BOTH raw files are deleted. If the earthquake
  markets of a window are in another category file the extractor reports 0 rows and the window is counted as missing (it is not searched
  in other categories).
- One hour file = one hour tag. Hour of a window = the hour containing its decision time. Cap: 40 hours, chosen greedily by the number of
  not-yet-covered windows (ties: earlier hour first), computed before any hour is fetched. Hours whose download fails stay missing and
  the next greedy hour is taken, up to 40 downloads. Windows whose decision hour is not fetched: book missing, taker leg not computed.
- Replay: receive clock (timestamp + recv_lag_ms), state at decision time q = latest snapshot received by q (else opening_state) plus eligible
  price changes (copy of `Book.at` of `soccer_follow_books/compute.py`). Stored asset per market = the one with most price_change rows;
  the other outcome is its mirror (asks = 1 - stored bids). Winner-token book: the stored book if the decided token is the stored asset,
  else the mirror. Tick from the book (0.001 near the edges).
- Liveness / quality: a window book is "live" if the market had at least one row (book, price_change, best_bid_ask or last_trade_price)
  with receive time in [q - 1800 s, q], the opening_state counting as a row at the hour start; and "replay-checked" if the replayed best
  bid and best ask equal the last recorded best_bid_ask row (empty side = 0 / 1). Deciding numbers are reported for all windows with a
  book, and for live windows, and for live+replay-checked windows. The verdict uses all windows with a book unless a condition flips
  between the three; then both are printed and the flip is stated.

## Legs (per window with a book)
- Taker: one sweep at q = decision time (no extra latency; earthquake markets have no matching delay: gamma `secondsDelay` is checked and a
  non-zero value is added to q) over the winner-token asks at price <= 0.985, in price order, up to USD 50 of cost and up to the free capital.
  Fee per share = rate x p x (1 - p), rate = gamma `feeSchedule.rate` of the market (0.01 for these markets, read per market). Held to
  settlement: payout 1 per winner share. Net = shares x (1 - p) - fee. Depth = sum of price x size over those asks (USD), also over the
  asks <= 0.985 shown at q+60 s as a diagnostic (not used).
- Maker: one bid for the winner token at 0.97 placed at q for USD 50 / 0.97 shares (if capital allows >= USD 5), only if the best ask > 0.97
  at q (otherwise it would cross: the shares at asks <= 0.97 already belong to the taker leg and the bid is not placed). It rests until
  closedTime. Tape trades are mapped to winner-token terms: price pw = price if the traded token is the winner else 1 - price; the taker
  is selling winner exposure if (winner token, SELL) or (loser token, BUY). A fill needs a trade of that kind with pw <= 0.97, tape time
  > q (block timestamp, epoch seconds, trade time in the same second as q does not count) and <= closedTime. Queue: displayed size of the
  winner-token bids at exactly 0.97 at q (also 0 if no such level); cumulative size of eligible trades after q must exceed it before any
  share of ours fills; our filled shares = min(our size, cum - ahead) at the end of the window (counted as fills at 0.97, zero maker fee).
  Displayed size changes after q are ignored (cancellations ahead of us do not help). Bids above 0.97 are not ahead of us.
  Maker net = filled x (1 - 0.97). Information line "R09 reading": the same without the queue (ahead = 0).
- Account (D1): one account, events in time order of the decision time; open positions + resting-bid reserve <= USD 200 at any time; the
  taker cost and the maker reserve (USD 50 per bid, released at fill-to-position conversion: a filled share stays as position at cost until
  closedTime; the unfilled reserve is released at closedTime) are taken from the free capital in that order; a leg that does not fit is cut to what
  fits (taker) or skipped (maker, under USD 5). Capital returns at closedTime of the window.
- D1 = net USD (taker + maker, over windows with a book) / (105 days / 30.44 = 3.449 months). Because the hour cap covers only part of the
  windows the number is also scaled: D1_scaled = D1 x (all labelled windows) / (windows with a book); the kill D1 < 30 is applied to D1_scaled
  (the more generous one; a kill needs it too). Both are printed. The scaling assumes windows without a book behave like windows with one,
  which is not tested; it is information.
- Third closing condition: median depth (USD at asks <= 0.985 at q, over windows with a book) equal to 0 AND maker fills (queue rule) equal to 0 shares.
- INCONCLUSIVE if labelled windows < 15, or windows with a book < half of the labelled windows (maker leg on tapes alone then printed as information),
  or if a deciding number cannot be computed.
- Verdict order: round2/COMMON.md (a sample condition not met beats every kill; kills only on computable numbers; no kill -> CANDIDATE).

## Reported besides (round 1 COMMON)
Sample sizes (events, markets, windows, hours, calendar days), D1 in two chronological halves (windows sorted by decision time, first
ceil(n/2) vs the rest), share of the total net carried by the top 1, 3 and 10 clusters (cluster = gamma event), the hours not processed
and why, and the tables the protocol lists: Step 0, labels by class and side, divergences, depth distribution, taker fills, maker fills
(queue rule and R09 reading), D1, per-class split.

## Requests
User-Agent research-probe/1.0, one request per 2 s per host, 429 -> 90 s, 403 final; hosts: gamma-api.polymarket.com, earthquake.usgs.gov
(robots.txt returns 404, no robots restrictions; no terms page forbids programs; FDSN is a public service), data-api.polymarket.com,
huggingface.co. Every request is logged to `data/r03_decided_earthquakes/requests.log` (counts are in results.md).
