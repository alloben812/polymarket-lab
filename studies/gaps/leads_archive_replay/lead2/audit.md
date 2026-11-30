# Audit: lead 2 (mentions, buy "No" within 6 h before the event) replayed on recorded order books

Auditor: independent agent with a fresh context, 2026-11-30, about 19:25-20:15 UTC. Checklist: `docs/audit-checklist.md`.
Own code in `audit/` (no import of the author's functions); own data in `data/leads_archive_replay/lead2/audit/`
(raw archive files deleted after use; 105 MB kept).

## Verdict: HOLDS

**Corrected decision: ARCHIVE-FAIL (unchanged).** The checkpoint at the first 210 filled tickets fires: they cover
2026-08-18..08-28 (29 events, 11 calendar days) and average about -3.2 USD a ticket (-3.275 in the author's tie order,
-3.21 in mine; any order of the 10 tickets tied at the boundary poll gives -3.18..-3.31); lower 90% bound about -3.9,
t about -5.7. The FAIL does not depend on the checkpoint: had no stop existed, the volume conditions (420 tickets,
100 events, 42 days) are first met at ticket 799 (2026-09-29 07:00 UTC, 111 events, day 43) with mean -1.78 USD,
lower 90% -2.15, which fails both pass conditions. Whole archive: 1,549 filled tickets, 217 events, -2,911.60 USD,
-1.88 USD a ticket (se 0.21, t -8.9).

Every number of the author's I checked reproduces. The decision-by-decision replay on 16 hours that I chose and
downloaded myself matches the author on 98 of 98 decisions and 104 of 104 non-decisions. Nothing I found points to a
false ARCHIVE-FAIL. The caveats below are about what the replay can and cannot see. None of them changes the sign.

## Checks

### 0. Frozen inputs
- `sha256sum protocol.md` = `e214b0801823597dc03f7be4a12ab9d6756ae1bbf4cf67b17cc1f1ab082658a2` (matches). The only
  commit touching it is `4bab15b`, so it is unchanged since it was frozen.
- The rule text read: `docs/forward-tests.md` "Зацепка 2" (rule, markets, execution model Δ = 2 s, fee 0.01, paper
  stage 420 / 100 / 42, checkpoint at 210, pass +0.344 and lower 90% > 0), plus the common "Модель бумажного исполнения"
  and "Как выносится вердикт" sections.

### 1. Independent replay (checklist 6), `audit/replay.py`, `audit/compare.py`
- Hour choice, made before I opened any per-hour author output: `audit/pick_hours.py` / `audit/hours_markets.py` take
  every event's window-opening hour (start - 6 h) from my own gamma list and sort the tags by sha1. I took the first 16:
  2026-08-21T12, 09-06T16, 10-28T12, 09-27T14, 09-09T06, 10-23T12, 08-26T14, 11-14T13, 10-09T10, 10-21T10, 09-24T08,
  10-07T17, 09-23T07, 08-23T16, 09-23T14, 09-16T17. Fifteen of them contain at least one decision.
- Download: `audit/dl_all.sh` / `audit/fetch.sh` (UA `research-probe/1.0`, one file in flight, no 429 or 403). Which
  files to read came from the hour's own `x_market_index` (`audit/needfiles.py`), not from the author's category guess.
  All 211 markets were found in the index, in pop-culture, politics, tech or sports. That supports the author's category
  choice (NOTES_IMPL 15) on these hours.
- Replay: the opening_state book of the stored token, then `book` snapshots and `price_change` rows applied in
  row_ordinal order, each only when it was received (timestamp + recv_lag_ms) by the query time. The No ask is read
  directly, or as 1 - Yes bid when the hour stores the Yes token. The polls are t = 0 mod 60 s in [start - 6 h,
  start - 5 min]. A trigger is the first poll whose best No ask lies in [0.50, 0.95]. The fill walks the No asks up to
  0.95 at poll + 2 s with 10 USD notional, a fee of 0.01·p·(1-p) per level, and orderMinSize 5. The outcome comes from
  my own gamma `outcomePrices`.
- Result (only markets whose window opens in the hour): 98 decisions (97 filled, 1 below minimum), 104 markets with no
  trigger in that hour. **Trigger moment, status, trigger ask, shares, cost, fee and outcome equal the author's on
  98 / 98.** All 104 no-trigger markets have the author's decision later than that hour. The sum of results on the
  96 filled tickets with a 0/1 outcome is -208.863 USD (mine) against -208.863 USD (author's); the fees are 1.902
  against 1.902.
- Replay against the recorded `best_bid_ask` rows: 24 / 24 at decision moments where such a row had been received.
  As a stricter check that the protocol does not require, I compared the replayed best prices at the receive time of
  *every* recorded row of these tokens: 10,845 / 12,180 (89%). The misses fall in bursts of same-millisecond updates.
  The order-independent part is sound, because the author's gate (0.996 on 745, 1.000 on the No-ask side) agrees with
  what I see at decision moments.
- The other token's book: in 19 decisions the non-stored token's opening book (stale, with no messages in the hour)
  disagrees with the mirror of the streaming token. Both I and the author price from the streaming token, which is
  correct.

### 2. Re-aggregation and the decision rule (checklist 3, 4), `audit/reagg.py`
- All 1,550 filled rows: result = shares·[No won] - cost and cost = shares·avg + fee, with 0 mismatches. The 6 rows
  that differ from a one-level fee formula are fills across several levels.
- Verdict sample in t_d order: checkpoint at ticket 210 polled at 2026-08-28 09:00 UTC; 29 events; day 11; total
  -674.6 (mine) or -687.8 (author's). The difference comes only from the order of the 10 tickets tied at that poll
  (207 tickets come before it). Over 2,000 random tie orders the mean is -3.18..-3.31, so the stop fires in all of them.
  My own `ratio_cluster` (ratio of sums, linearised by event, n/(n-1)) gives -3.21, se 0.566, lower 90% -3.94.
- Whole archive: -1.8797, se 0.2103, lower 90% -2.149, t -8.94, 217 events, 602 losing. These are identical to the
  author's. Tickets in the first 60 days: 1,133, so the pause rule does not apply.
- The order the protocol gives (checkpoint, volume, pass) was followed. Even without the checkpoint the outcome is
  ARCHIVE-FAIL (ticket 799, see above). Without the 3 best events of the verdict sample: 187 tickets, -3.82.

### 3. Market list (checklist 5), `audit/gamma_pull.py`, `audit/mylist.py`
- My own gamma pull (`/events/keyset?tag_slug=mention-markets`, closed and open, 1,405 events) and my own filters
  (slug type, startTime ≥ creation + 1 h, Yes/No, a quoted word or phrase, no `\d+\+\s*times`, window inside
  2026-08-18T00..2026-11-30T06) give **2,743 markets in 235 events, identical to `out/markets.csv`: 2,743 in both, none
  on only one side, 0 startTime differences.** Per day, for 11 days spread over the period (08-20, 08-28, 09-08, 09-17,
  09-29, 10-08, 10-16, 10-27, 11-05, 11-14, 11-19), the counts are equal (35/35, 36/36, 25/25, 33/33, 34/34, 23/23,
  25/25, 46/46, 9/9, 12/12, 9/9).
- No outcome field is used in the filters. Closed and open events were both read. Thirteen events whose endDate falls
  in the archive have no startTime at all (for example Leavitt briefings and Mamdani announcements). The rule cannot
  take them, and a live program would not either. Minor.
- Caveat (protocol mapping 6): startTime is today's gamma value. None of the filled tickets belongs to the 40 markets
  flagged "start after first close".

### 4. Look-ahead (checklist 1)
- The decision uses only rows received by the poll, and the fill only rows received by poll + 2 s. My code was written
  that way and reproduces every decision exactly. So the author's code uses no row that arrives later.
- The outcome is used only for the result. The startTime caveat is above. Lead 1's Binance question does not apply here.

### 5. Fills (checklist 2)
- Liquidity: the trigger is the recorded book, and where a recorded best_bid_ask row exists it confirms the replay
  (24/24 here, 745 at 0.996 in the author's run). Trade prints are rare in these markets: 3 of my 97 fills have a print
  within -10..+12 s, all at the fill price (No 0.52 at +250 ms for 5 USD; No 0.52 at +6.5 s twice; No 0.71 at +0.6 s).
  So another small taker sometimes hits the same level at the same moment.
- Opening books: most first-poll decisions are priced on the hour's opening_state (median age 76 s, p90 1,547 s). Those
  decisions cannot be checked against a recorded row. They are not where the loss comes from, though: tickets with a
  recorded reference (row, 652) average -2.67 USD and row(proxy) (88) -2.59, while start-state tickets (809) average
  -1.17. **The verified part loses more.**
- The fill does not depend on the outcome: 1,550 filled out of 1,556 decisions, 602/604 where Yes won and 947/951 where
  No won. The mean entry is 0.764 against a trigger ask of 0.765, so slippage is not the cause.

### 6. Outcomes
- Every one of the 1,550 filled tickets (all 602 losing ones included) was checked against my own gamma
  `outcomePrices`: 1,550 / 1,550 agree. One market is not 0/1 (Caedrel "My ace", 0.42/0.58) and is left out, as the
  author did.

### 7. Departures and choices made after seeing results
- Fee: the protocol's 0.01 is used. Real mention fees were 0.04 until 2026-11-20 (NOTES.md). At 0.04 the loss grows by
  about 0.06 USD a ticket. This flatters the rule and cannot turn a FAIL into a pass.
- The ticket is 10 USD notional with the fee on top. A partial fill above the minimum counts as a ticket (for example
  6.22 shares at 0.95 for 5.91 USD). Both are reasonable readings and immaterial.
- The two "after the pilot" choices (replay reference, category set) are diagnostics and file selection. The x_market
  index confirms the category set on my hours, and neither choice can move a USD result.
- The 73 hours run after the first analysis use unchanged code and lie after the checkpoint, so they cannot affect the
  decision.
- Discovery split: the whole archive (2026-08-18..11-19 starts) lies inside the lead's discovery period
  (2026-08-01..11-27). The "before" and "after" parts are empty, so no split is possible. This is a test of executing
  the rule on the book, not of new time. For a FAIL that is enough: the rule loses on the very events it was found on.
- The author's spread diagnostic reproduces: spread ≤ 0.05: 464 tickets, +0.45, No won 78.9%; 0.05-0.20: 338, -0.33;
  > 0.20: 744 (+3 one-sided), -4.00, No won 44.6%. Later-in-window triggers: 481 at -3.69; first-poll triggers: 1,068 at
  -1.07. The narrow-spread subset is post hoc and is not a reprieve under the protocol ("subsets do not save a fail").

## What a live program on about 200 EUR would get
Zero, or a loss. The frozen rule takes about 16.5 tickets a day (1,549 in 94 days, bunched before events, up to 14 per
event). At 10 USD that is up to 140-200 USD tied up at once before a busy event, which is the whole account. It loses
about 1.9 USD a ticket even at the flattering 0.01 fee, so roughly -30 USD a day, or around -200 USD a week at full
volume. Under the live limits (4 open tickets) it is still about -1.9 USD a ticket. The losing ticket costs about
-10 USD while the typical win at 0.76-0.95 brings +0.5 to +3 USD, and No wins only 61% overall (44% when the book is
wide).

## To trade this live you would need
A new idea with its own frozen protocol and data the lead has not seen. That idea would be something like buying "No"
only on a tight two-sided book (spread of a few cents) at the window's first poll, which is the only subset not losing
here (+0.45 USD on 464 tickets, post hoc on the discovery events). It would also need the real fee for the period, a
forward record of the Mac's own book at poll + 2 s, and a check for the other small takers that hit the same level
within a second. This lead itself is closed.

## Checked and clean
Protocol hash; the market list (complete, no outcome used); decision-by-decision replay on 16 hours (98/98); the
re-aggregation and the decision rule (checkpoint, volume, pass, pause); tie-order sensitivity; look-ahead; fill
versus outcome; all 1,550 outcomes; fees and accounting.

Files: `audit/pick_hours.py`, `audit/hours_markets.py`, `audit/gamma_pull.py`, `audit/mylist.py`, `audit/needfiles.py`,
`audit/fetch.sh`, `audit/dl_all.sh`, `audit/replay.py`, `audit/compare.py`, `audit/reagg.py`, `audit/outcomes.py`.
Data: `data/leads_archive_replay/lead2/audit/{gamma_events.json, mylist.json, hours.json, mine.jsonl}`.
