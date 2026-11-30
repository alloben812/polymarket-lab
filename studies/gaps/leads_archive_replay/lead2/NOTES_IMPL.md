# Lead 2 archive replay: implementation notes

Written by the executing agent, 2026-11-30 (18:11-19:35 UTC). protocol.md and docs/forward-tests.md are not edited
(sha256 checked at start and end, see results.md). Every choice below was written before any ticket result (USD) was
looked at; the two marked "after the pilot" were made after seeing status counts and replay-match counts of the first
hours, never a profit number.

## Code
- `gamma_list.py` market list: `/events/keyset?tag_slug=mention-markets`, closed=true and closed=false, 50 a page,
  own urllib client, UA `research-probe/1.0`, 0.6 s between requests. Filters: event type by slug (rules file list;
  the month list is written out for all twelve months), startTime - creationDate (createdAt if absent) >= 3600 s,
  market outcomes exactly ["Yes","No"], a quoted word or phrase in the question (straight or curly quotes), no
  `\d+\+\s*times`. Entry window inside the archive: start - 6 h >= 2026-08-18T00:00 and start - 5 min < 2026-11-30T06:00
  (last archive hour 2026-11-30T05). No outcome field is used to select; `outcomePrices` is stored only for the result.
- `where.py` which category files hold the markets (checked on 2026-09-22T08, 2026-10-07T06, 2026-08-24T12,
  2026-11-18T14 with every category file downloaded): pop-culture, tech, politics, finance and sports; nothing in
  crypto, weather, elections, esports, ai, economy, world, geopolitics, science, business, earnings, uncategorised in
  those hours. The opening_state holds both tokens of every market.
- `fetch_hour.sh` one hour: the opening_state (only when some active market has no carried book, see 4) and the lean
  files of the needed categories, split parts `.pN` read as one file; file names built directly (the folder listing API
  answered 429 once, so it is not called per hour); one file at a time; 3 attempts; 429 -> 90 s; 403 final.
- `compute_hour.py` replay and decisions for one hour; `driver.py` hours in time order, one download in flight (the
  next hour is prefetched while the current one is computed: 2 processes), raw files deleted after each hour.
- `analyze.py` tickets, verdict sample, decision, tables, `out/summary.json`, `out/tickets.csv`.

## Choices where the protocol and the rules leave room
1. Clock: receive time = `timestamp + recv_lag_ms`. A message counts for a poll at q if its receive time <= q. Book
   replay as in `studies/gaps/nhl_repricing_follow/compute.py`: snapshots (`book`) and `price_change` of the stored
   token in `row_ordinal` order, each applied only if received by q (late snapshots are therefore placed at receive time).
2. Stored token: per hour, the token of the market with the most rows (book + price_change + best_bid_ask); "No"
   prices come from it directly, or as the mirror of the "Yes" book (No ask = 1 - Yes bid, same size). A market with
   no rows in the hour uses the No token's opening book.
3. Polls: grid t = 0 mod 60 s UTC inside [start - 6 h, start - 5 min], both ends included; for information the grid
   t = 30 mod 60 s, decided independently (its own one ticket per market).
4. Initial book of an hour: the opening_state book for a market's first hour in the run; for later hours of the same
   window the book replayed to the end of the previous hour (all messages of that hour's file, also those received
   after the hour end) is carried over, converted to the No token. The carry is used only from the immediately
   preceding hour; otherwise the opening_state is read. This saves the 55 MB opening_state download on most hours.
5. Trigger: first poll where the best "No" ask is in [0.50, 0.95] (tolerance 1e-9). A poll with no "No" ask (empty
   side) does not trigger. One ticket per market: a missed or below-minimum decision is the market's ticket; there is
   no second try at the next poll (the rules: "one ticket per market", decision at the first such snapshot).
6. Fill: book replayed at poll + 2 s; walk the No asks upward while price <= 0.95 and the 10 USD ticket is not
   spent; the 10 USD is the notional (shares x price), the fee 0.01 x p x (1 - p) x shares per level comes on top;
   cost = notional + fee (the rules' "Стоимость билета"). Fewer shares than gamma `orderMinSize` (5 for all markets) is
   below minimum; zero shares is missed.
7. Resolution: a `market_resolved` row received at or before a poll ends the market's polling (status
   resolved_before, not a decision); one received by the fill moment gives no fill.
8. Outcome: gamma `outcomePrices` ["0","1"] = No won, ["1","0"] = Yes won; anything else is left out and listed.
9. Calendar days of the volume condition: days from the first archive day 2026-08-18 to the day of the ticket's poll,
   inclusive (calendar time of a paper stage started on that day). Distinct days with tickets are also reported.
10. Checkpoint: the mean of the first 210 filled tickets in t_d order (all have known outcomes in the archive).
    The 60-day pause rule is reported with its value; it pauses the paper stage and does not decide here.
11. Cluster = gamma event id. Weekday = event start (UTC) Monday-Friday.
12. Discovery period of the lead: event starts 2026-08-01..2026-11-27 (studies/gaps/mentions_model/protocol.md line 36,
    "Live and earnings events with a valid start in [2026-08-01, 2026-11-28) UTC"; audit/timing.py run2 reuses those
    tapes; the rules file names "август - ноябрь (до 19-го)").
13. Fee variant for information: gamma `feeSchedule.rate` (0.01 for mentions_fees, 0 for zero_fees; markets without a
    feeSchedule keep 0.01).
14. Replay check (after the pilot): the reference is the last recorded `best_bid_ask` row of the stored token received
    by the decision time in that hour. When no such row exists yet (quiet market), the only reference is the start
    state (opening_state columns or the carried book), which checks the opening file against itself rather than the
    replay; those decisions are reported separately and the gate uses the decisions with a recorded row. For the first
    ~60 hours (before the field `rec_src` was added, without changing any decision) "has a row" is approximated by
    "the market had rows in that hour". The match on the side that matters (the No ask) is reported too.
15. Category files per hour (after the pilot): the categories in which the active markets were already seen; for a
    market not yet seen, the small set politics, pop-culture, tech, finance, business, earnings, uncategorised, plus
    sports / sports.cfb for events tagged sports, nfl, ufc or football, esports for esports, elections for midterms,
    economy for fed/fomc.

## Process notes
- First gamma attempt asked for 200 a page and got 406; rerun at 50 a page. No 429 from gamma.
- Hugging Face: one 429 on the folder listing in the pilot (waited 90 s). One hour (2026-08-19T11) failed to download
  in the first main run without an error line; the run was stopped, the results from that hour on were dropped and the
  run restarted with a synchronous retry. The analysis code was debugged on the first hours' status counts.
- The main run was stopped by the clock at 19:10 UTC (838 of 911 hours); after the analysis there was time left, so
  the last 73 hours were processed with the unchanged code (19:13-19:17) and the analysis rerun on all 911 hours.
