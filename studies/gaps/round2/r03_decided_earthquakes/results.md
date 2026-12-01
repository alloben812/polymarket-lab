# RND2-03. Earthquakes already decided by the catalogue: results

Executed 2026-12-01 (start 00:11:56 UTC by `date -u`). Rules: `round2/COMMON.md`, `round1/COMMON.md`, `protocol.md` (frozen, not edited;
sha256 at start and at the end are in "Process notes"). Implementation decisions: `NOTES_IMPL.md` (= `NOTES_IMPL.frozen.md`, byte-identical,
written before any deciding number). Code in this folder (run from this folder), tables in `out/`, intermediate files in `data/r03_decided_earthquakes/`.

## Verdict: KILL

Verdict order of `round2/COMMON.md`: sample conditions first, then kill conditions on numbers that could be computed.

Sample conditions (all met on the combined sample T + N + D that NOTES_IMPL fixed before computing):

| Condition | Value | Met |
|---|---|---|
| labelled windows >= 15 (INCONCLUSIVE below) | 203 windows (T 12, N 78, D 113) in 62 gamma events; 328 labelled markets, of which 125 labels came after gamma had closed the market (no window) | yes |
| books for at least half of the windows (coordinator) | 171 of 203 windows have a book (84.2 %): T 9 of 12, N 62 of 78, D 100 of 113; 32 windows have none because their hour was not among the 40 | yes |
| every deciding number computable | D1, D2, depth, maker fills all computed | yes |

Kill conditions of the specification (any one closes):

| Condition | Value | Fired |
|---|---|---|
| D2 >= 1 (labels that differ from the settlement) | D2 = 0: 0 of 328 labelled markets differ from the gamma settlement (0 of 203 windows) | no |
| D1 < 30 USD a month (taker + maker, one account, at most 200 USD open, events in time order) | D1 = 2.09 USD a month (net 7.1982 USD over 171 windows with a book, divided by 3.449 months); scaled to all 203 windows 2.48 USD a month; the threshold is 30 | **yes** |
| median depth at asks <= 0.985 is 0 AND the maker collects nothing | median depth 0.00 USD (4 of 171 windows show any ask <= 0.985); but the maker bid filled 181.13 shares in 6 windows (+5.4339 USD) | no (first half true, second half false) |

So the registry entry closes on D1 alone. The three gating variants give the same verdict: windows with a live book (165): D1 2.09 / scaled 2.57;
live and replay-checked (164): 1.42 / 1.76 USD a month.

Two caveats that the reader needs before using this verdict:

1. **T alone is INCONCLUSIVE by the letter of the specification.** The specification labels only thresholds and countries (class T). That class
   has 12 windows, fewer than 15. The weekly count ladders (class N, 78 windows) and the daily maximum brackets (class D, 113 windows) carry 191 of
   the 203 windows; the critic names the weekly ladders as part of the market set but gives no counting rule for them, and the daily brackets
   are not in the specification. Their labelling rules are my extension of the specified margin rule (NOTES_IMPL, flagged "extension"), fixed
   before any label was computed. The verdict KILL is on T + N + D as NOTES_IMPL declared. For T alone: D1 = 1.12 USD a month (3.85 USD of net over 9 windows
   with a book; scaled to 12 windows 1.49), D2 = 0, and the sample condition fails (12 < 15), so the strict reading is INCONCLUSIVE. The D1 kill does not depend
   on the sample: the most one window can earn here is 2.30 USD (50 USD taken at 0.985 after fee plus a filled 50 USD bid at 0.97), so 12 windows could earn at most
   8.0 USD a month, below 30.
2. D1 is far below 30 USD also without the capital rule (below) and with the most generous bound for the windows without a book (23.4 USD a month).

## Step 0 (before any label): revisions across thresholds

From the one FDSN pull (621 events of magnitude 5.0 and above, 2026-08-18..2026-11-30, `includeallmagnitudes`). First value = the magnitude object with the earliest
`creationTime` among the event's magnitudes (the pull has no revision history, so this is a proxy); final value = preferred magnitude. Events with one magnitude
object (576 of 621) cannot show a revision. 45 events have several; 28 have first != final.

| Threshold set | Events crossing between first and final | Share of 621 | Hours between first and final: median / max |
|---|---|---|---|
| ladder thresholds 5.5 6.0 6.5 7.0 7.5 8.0 8.5 9.0 | 12 | 1.93 % | 508.9 / 1760.0 |
| daily bracket edges 5.3 5.5 5.7 5.9 6.1 | 7 | 1.13 % | 1050.5 / 2064.2 |
| all of them | 16 | 2.58 % | 539.8 / 2064.2 |

The corrections come weeks after the first value, far beyond the markets' revision windows (3 days, or until 14:00 ET next day for daily markets). The list is
`out/step0_crossings.csv`. It does not change the labelling rule. It does mean that labels built from the final catalogue carry hindsight about revisions that the
market could not see in time; the margin of 0.2 and D2 = 0 are the answer, see "untrustworthy".

## Labels (class, side, late) and what was left out

`out/labels_by_class.csv` (late = decision time after gamma closedTime, so no window). Rule moment: origin + 30 min of the triggering event, or window end + 24 h.

| Class | Side | Windows (late = 0) | Late (no window) |
|---|---|---|---|
| T worldwide (Tw) | Yes | 4 | 0 |
| T worldwide (Tw) | No | 3 | 0 |
| T country (Tc) | Yes | 5 | 0 |
| T country (Tc) | No | 0 | 0 |
| N weekly counts (extension) | Yes | 5 | 1 |
| N weekly counts (extension) | No | 73 | 38 |
| D daily brackets (extension) | Yes | 1 | 12 |
| D daily brackets (extension) | No | 112 | 74 |

Left unlabelled (249 markets, `out/unlabelled_summary.csv`): N count in the band 107; D day maximum in the band 101; N and T windows starting before the catalogue pull
(2026-08-17, the pull is 08-18..: No needs full coverage) 16 + 6 + 6; country markets whose month holds a band event or an event with no named country at or above T - 0.2
(sea or boundary trap) 13. Left out as not settled 0/1 by 2026-11-30 or not catalogue markets: 48 rows (`data/.../excluded.csv`): the November "by November 30" and "where ... November"
ladders, December, annual and open markets, Kilauea and similar. The open November ladders, rule label and gamma price at 2026-12-01 00:13 UTC (information, not in D1 or D2;
`out/open_markets_info.csv`): worldwide 6.5+ Yes, price 0.97; 7.0+ Yes, 0.959; 7.5+ band, 0.227; 8.0+ and above No at window end + 24 h; countries: Mexico Yes 0.994, United States Yes 0.9895,
Chile No 0.08, Philippines No 0.15. These are the cases where the 0.97 bid sits at the market's own price; no settlement exists yet.

## Windows and books

171 windows with a book from 40 archive hour files (greedy cover chosen before fetching, `out/hours_plan.csv`). The hours on disk (`exchange_sweep_books/hours`, `ext_hours`) hold derived
tables only, no book levels, so every book came from these 40 hours (all extracted, none failed). 32 windows (T 3, N 16, D 13) are in 30 hours that were not fetched.
Calendar span of the windows: decisions from 2026-08-20 to 2026-11-28; the sample span used for the monthly figure is 2026-08-18..2026-11-30 = 105 days = 3.449 months.

Window length (hours, from decision to gamma close): T median 87.2 for Tc and 615.1 for Tw (up to 1070.3); N median 26; D median 34. Best ask of the decided side at the decision moment
(`out/best_ask_buckets.csv`, windows with a book):

| Class | <= 0.985 | 0.985-0.99 | 0.99-0.995 | above 0.995 |
|---|---|---|---|---|
| T (9) | 2 | 0 | 0 | 7 |
| N (62) | 0 | 3 | 1 | 58 |
| D (100) | 2 | 18 | 0 | 80 |

Depth at asks <= 0.985 in USD (`out/depth_by_class.csv`): T mean 76.35, median 0, max 490.00; N all 0; D mean 1.45, median 0, max 73.36. 4 of 171 windows have any.

## Taker leg (one sweep at the decision moment, up to 50 USD, fee rate 0.01 x p x (1 - p))

| Class | Windows | With ask <= 0.985 | Filled | Shares | Cost USD | Net USD |
|---|---|---|---|---|---|---|
| T | 9 | 2 | 1 | 50.76 | 50.00 | 0.7539 |
| N | 62 | 0 | 0 | 0 | 0 | 0 |
| D | 100 | 2 | 1 | 51.02 | 50.00 | 1.0104 |
| all | 171 | 4 | 2 | 101.78 | 100.00 | 1.7643 |

The other two windows with depth did not fill because the account had no free capital at that moment (200 USD rule).

## Maker leg (bid 0.97, 50 USD, fills only from tape trades at or below 0.97 after the bid, after the displayed size ahead has traded)

`out/maker_by_class.csv`. Bid placed only if the best ask is above 0.97 and capital is free (72 of 171 windows; in 99 windows the 200 USD rule left under 5 USD free, because earlier
windows, including the 356 h and 1070 h ones of T, hold their reserve until close).

| Class | Windows | Placed | Filled | Shares filled (queue rule) | Net USD | Shares (R09 reading, no queue) | Net USD (R09 reading) |
|---|---|---|---|---|---|---|---|
| T | 9 | 6 | 2 | 103.09 | 3.0928 | 103.09 | 3.0928 |
| N | 62 | 16 | 1 | 18.60 | 0.5580 | 23.60 | 0.7080 |
| D | 100 | 50 | 3 | 59.44 | 1.7831 | 73.72 | 2.2115 |
| all | 171 | 72 | 6 | 181.13 | 5.4339 | 200.41 | 6.0123 |

The queue ahead of the bid was 0 in all but two windows (5.00 and 14.28 shares displayed at 0.97), so the queue rule changes the fills by only 19 shares. R09 itself has no queue
model (see NOTES_IMPL); the "R09 reading" column is the upper bound of that study's way of counting.

## D1, D2 and the splits

| Number | Value |
|---|---|
| D2 (all labelled markets) | 0 |
| D1 net, windows with a book (taker 1.7643 + maker 5.4339) | 7.1982 USD in 3.449 months = 2.09 USD a month |
| D1 scaled to 203 windows | 2.48 USD a month |
| D1 T alone, 9 windows with a book (net 3.8467) | 1.12 USD a month (scaled to 12 windows 1.49) |
| D1 by class, scaled to the class window count | T 1.49, N 0.20, D 0.92 |
| D1 live book windows / live and replay-checked | 2.09 (scaled 2.57) / 1.42 (scaled 1.76) |
| chronological halves (86 and 85 windows, split at 2026-10-22) | net 4.8571 and 2.3411 USD |
| top clusters (cluster = gamma event; 48 events with a book window) | top 1 event 2.3003 USD (32.0 %), top 3 4.8571 (67.5 %), top 10 7.1982 (100 %) |
| information: no capital rule (each window 50 + 50 USD) | net 22.1254 USD (taker 3.7951, maker 18.3303) = 6.41 USD a month (scaled 7.61); maker fills 611.01 shares in 20 windows |
| information: bound for the 32 windows without a book | even if each earned the 2.30 USD maximum, D1 would be at most 23.4 USD a month |

The money is in six maker fills and two taker fills: 62 gamma events carry windows, 48 of them a window with a book, and only 6 of those 48 have a net above zero (they carry all of it). Nothing here is a stable stream: both halves are positive and tiny.

## What would make this untrustworthy

Checks done (all in this folder):
- Class extension. 191 of 203 windows come from labelling rules that are mine (N, D). Checked: the kill does not depend on them (T alone cannot reach 30 USD a month even at the maximum per window), but T alone has fewer than 15 windows, so by the letter the verdict for the specified class alone is INCONCLUSIVE. The coordinator should read the KILL as "no money in this idea whatever the window set", not as a verdict about the specified class.
- Labels use the final catalogue pulled on 2026-12-01 (hindsight about revisions). Step 0: 16 of 621 events crossed a threshold between first and final value, weeks later. D2 = 0 on 328 labels, so no decided side lost; the margin of 0.2 absorbed it. First value is a proxy (no revision history).
- Catalogue coverage. The pull starts 2026-08-18; windows that start earlier cannot get a No label (28 markets left out, listed). Yes labels in those windows stay valid (2 of the 12 T windows are such cases and use events inside the pull).
- Country markets. The strict rule leaves 13 country markets unlabelled because a region-name event (Balleny Islands, East Pacific Rise, Scotia Sea) at or above T - 0.2 cannot be tied to a country by the place text. Counted in the labels table above, not guessed.
- The rule's moment lands after gamma closed in 125 of 328 labels (all D Yes brackets at day end, most N weekly No at end + 24 h): the market is gone before the rule says decided. These produce no window.
- Hour cap and greedy choice. 32 windows have no book. The cover is chosen by window count, not at random, so hours with many closing weekly ladders are favoured; scaling D1 to all windows assumes the 32 behave like the 171, which is untested. The maximum possible gain of the 32 (23.4 USD a month) is below 30 regardless.
- Capital rule. The 200 USD rule with full reserves until close blocked the maker in 99 windows. The run without the rule gives 6.41 USD a month. Both far below 30. The reserve, 50 + 50 USD per window and the 5 USD minimum are my choices (NOTES_IMPL).
- One sweep at the decision moment. The specification does not say whether the taker may sweep again later in the window. Not tested (see Ideas). The bid-side tape shows no sells at or below 0.97 in most windows (median eligible volume 0).
- Books: liveness gate (a row in the last 30 min) leaves 165 of 171 windows, replay check (best bid and ask equal the last recorded `best_bid_ask`) leaves 164; verdict identical in all three.
- Tape: all 203 tapes complete in one page each; no trade after gamma closedTime in any tape (closedTime is a sound end of the window); in the 40 fetched hours the archive holds 1,062 prints for these markets against 1,063 trades in the data API (46,746.8 against 46,997.8 shares): the two sources agree (`out/crosscheck_tape.csv`).
- Decision price. At decision time the best ask of the decided side is above 0.985 in 167 of 171 windows (the exchange has repriced within 30 minutes), the RND1-04 picture: nobody sells the decided side.
- Fee. Rate per market from gamma `feeSchedule`: 0.01 for 260 of the 328 labelled markets and 0 for 68 (the daily and weekly markets of late October and November); the two taker fills pay 0.01. Makers pay nothing. A higher rate would only lower the taker net (1.76 USD).
- Mapping of tape trades to winner terms (token or its mirror, side of the taker) follows NOTES_IMPL; a wrong mirror would change maker fills. The 6 maker-filled windows were re-derived by hand from their tapes (eligible trades after the bid, their volume against the displayed queue): the fills match, e.g. the weekly 1-earthquake bucket had 5.00 shares ahead, a 5.00-share sell at 0.97 cleared them and an 18.60-share sell at 0.969 filled the bid.

## Ideas, not tested

- Pull the catalogue from 2026-08-01 to label the early windows (monthly worldwide and country ladders, weekly Aug 17-23) with No labels.
- A place lookup (Flinn-Engdahl region or country polygon) instead of the place text for country markets, to label the 13 sea or boundary months.
- Repeated sweeps of the decided side during a window (asks that appear after the decision moment), and bids at 0.98 or 0.985 where the decided side trades at 0.99 or higher; the median window has a best ask above 0.995, so the money, if any, is at prices the specification does not use.
- The open November ladders (6.5+ at 0.97, 7.0+ at 0.959, United States and Mexico near 0.99) and the "where" closing of 4 December are the live cases for the paper record the registry names.
- A capital-aware selection (skip the multi-day windows that hold the reserve) in a larger window set from a longer archive.

## Process notes

- Time: start 00:11:56 UTC, finish 00:39:00 UTC (`date -u`), about 27 minutes of the 120.
- sha256 at the start (00:11:56 UTC): `round2/COMMON.md` 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8, `protocol.md` 15c3f5383839562ac6eada69e0054e6342fb2b8660930f4cba50013937b77e4f,
  `round1/COMMON.md` 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38. At the end: see the last line of this file.
- NOTES_IMPL.frozen.md saved at 00:20:30 UTC, sha256 ef6b3907316b3b6f040fd0cf1072a55ba3ed12e9a7927c62dfd7fdf1e342b260; it was not changed afterwards (`cmp` equal at the end).
- Order kept: FDSN pull, gamma list and Step 0 before NOTES_IMPL (none is a deciding number); labels, D2, windows, hours plan, fetch, tapes, legs after it.
- Deviation 1: the first fetch run had a bug (the extractor read the hour tag from the folder name, which I had prefixed with `raw_`). 13 hour files were downloaded and deleted without extraction
  before I stopped it; the same 13 were downloaded again. Distinct hour files fetched: 40 (the cap); hour-file downloads in total: 53. 108 requests to the archive host in total (includes 2 list calls).
- Deviation 2: the run without the 200 USD rule (`sim.py nocap`) and the bound for the missing windows were added after I had seen the main numbers; they are information lines and change no verdict.
- Deviation 3: scripts were rewritten to relative paths (no home paths in files) after the run and every script that makes a table was run again with identical numbers.
- Deviation 4: NOTES_IMPL says gamma was read with 5 paged requests; the log shows 7 gamma requests (2 search probes before the paging).
- Requests (log `data/r03_decided_earthquakes/requests.log`): gamma-api.polymarket.com 7; earthquake.usgs.gov 4 (robots.txt answered 404 three times, a retry loop of my helper before I fixed it; one FDSN query);
  data-api.polymarket.com 205 (203 tapes and 2 probes); huggingface.co 108. No 403 or 429 anywhere. robots.txt and terms of the hosts on the "allowed without a further check" list were not read, except USGS robots.txt (404, no restrictions). Hosts never requested: those named in COMMON.
- Files: `labels.py` `step0.py` `parse_fdsn.py` `gamma_pull.py` `hours_select.py` `extract_eq.py` `fetch_hours.py` `tapes.py` `sim.py` `tables.py` `crosscheck.py` `open_info.py` `net.py`; `out/` (csv under 1 MB each, `numbers.json`).
  Disk: data folder 64 MB, raw archive hours deleted right after extraction, no tape holds wallet or profile fields.

sha256 at the end (2026-12-01 00:39:00 UTC): `round2/COMMON.md` 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8, `protocol.md` 15c3f5383839562ac6eada69e0054e6342fb2b8660930f4cba50013937b77e4f, `round1/COMMON.md` 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 (all unchanged).
